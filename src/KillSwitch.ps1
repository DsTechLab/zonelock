#Requires -Version 5.1
<#
    VPN Kill Switch for Windows
    - Internet stays open only while your public IP is one of the allowed IPs (VPN server).
    - If the VPN drops or the IP changes, Windows Firewall blocks the internet and a notification is shown.
    - Windows Time Zone and Home Location follow the VPN server country and are restored afterwards.

    Installed by VpnKillSwitch-Setup.exe and started by VpnKillSwitch.exe (Start menu or Windows logon).
    Program files:     C:\Program Files\VpnKillSwitch
    Settings and log:  C:\ProgramData\VpnKillSwitch
#>
param(
    [switch]$Unlock,     # remove all rules and restore settings (emergency)
    [switch]$Quiet,      # with -Unlock: no message box (used by the uninstaller)
    [switch]$Show,       # open the control panel after start
    [switch]$SelfTest    # test helpers without changing anything
)

$ErrorActionPreference = 'Stop'
$AppName    = 'VPN Kill Switch'
$Root       = Split-Path -Parent $MyInvocation.MyCommand.Path
# Installed copy: data lives in ProgramData. Portable copy: data stays next to the script.
$Installed  = Test-Path (Join-Path $Root 'installed.marker')
$DataDir    = if ($Installed) { Join-Path $env:ProgramData 'VpnKillSwitch' } else { $Root }
$ConfigPath = Join-Path $DataDir 'config.json'
$StatePath  = Join-Path $DataDir 'state.json'
$LogPath    = Join-Path $DataDir 'killswitch.log'
$UpdateDir  = Join-Path $DataDir 'updates'
$Project    = Get-Content -Path (Join-Path $Root 'project.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$Version    = [string]$Project.version
$ProjectUrl = [string]$Project.github
if ($ProjectUrl -notmatch '^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$') { $ProjectUrl = '' }
$UpdateKey  = ([string](Get-Content -Path (Join-Path $Root 'update-key.txt') -Raw -ErrorAction SilentlyContinue)).Trim()
$Donate     = @($Project.donate | Where-Object { $_ -and $_.address })
$RuleGroup  = 'VpnKillSwitch'
$UpdateTask = 'VpnKillSwitchUpdate'
$TaskName   = 'VpnKillSwitch'
$TzAutoKey  = 'HKLM:\SYSTEM\CurrentControlSet\Services\tzautoupdate'
$LocKey     = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\location'
$IpServices = @('https://api.ipify.org', 'https://ipv4.icanhazip.com', 'https://checkip.amazonaws.com')
$ProbeIP    = '1.1.1.1'

[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

# ---------------------------------------------------------------- elevation
function Test-Admin {
    $p = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

if (-not $SelfTest -and -not (Test-Admin)) {
    $argList = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', "`"$PSCommandPath`"")
    if ($Unlock) { $argList += '-Unlock' }
    if ($Quiet)  { $argList += '-Quiet' }
    if ($Show)   { $argList += '-Show' }
    Start-Process -FilePath 'powershell.exe' -Verb RunAs -WindowStyle Hidden -ArgumentList $argList
    exit
}

Add-Type -AssemblyName System.Windows.Forms, System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()
[Windows.Forms.Application]::SetCompatibleTextRenderingDefault($false)    # clearer text, correct Persian and Chinese

Add-Type -TypeDefinition @'
using System;
using System.Text;
using System.Runtime.InteropServices;
using System.Net.NetworkInformation;

public static class KsNative {
    [DllImport("iphlpapi.dll")]
    private static extern int GetBestInterface(uint dwDestAddr, out uint pdwBestIfIndex);

    [DllImport("icu.dll", CharSet = CharSet.Unicode, CallingConvention = CallingConvention.Cdecl)]
    private static extern int ucal_getWindowsTimeZoneID(string id, int len, StringBuilder winid, int winidCapacity, ref int status);

    // Name of the network adapter internet traffic (to ip) leaves through
    public static string BestInterfaceAlias(string ip) {
        try {
            uint idx;
            uint addr = BitConverter.ToUInt32(System.Net.IPAddress.Parse(ip).GetAddressBytes(), 0);
            if (GetBestInterface(addr, out idx) != 0) return null;
            foreach (NetworkInterface ni in NetworkInterface.GetAllNetworkInterfaces()) {
                try {
                    IPv4InterfaceProperties p = ni.GetIPProperties().GetIPv4Properties();
                    if (p != null && p.Index == idx) return ni.Name;
                } catch { }
            }
        } catch { }
        return null;
    }

    // Convert IANA time zone (Europe/Berlin) to Windows id (W. Europe Standard Time)
    public static string IanaToWindows(string iana) {
        try {
            StringBuilder sb = new StringBuilder(128);
            int status = 0;
            int n = ucal_getWindowsTimeZoneID(iana, iana.Length, sb, sb.Capacity, ref status);
            if (status > 0 || n <= 0) return null;
            return sb.ToString(0, n);
        } catch { return null; }
    }
}
'@

# ---------------------------------------------------------------- logging / config / state
function Write-Log([string]$Message) {
    # With the UTC offset: the app changes the time zone, so local times alone jump back and forth
    $line = '{0:yyyy-MM-dd HH:mm:ss zzz}  {1}' -f (Get-Date), $Message
    try {
        $f = Get-Item -LiteralPath $LogPath -ErrorAction SilentlyContinue
        if ($f -and $f.Length -gt 1MB) { Move-Item -LiteralPath $LogPath -Destination ($LogPath -replace '\.log$', '.old.log') -Force }
    } catch { }
    try { Add-Content -Path $LogPath -Value $line -Encoding UTF8 } catch { }
}

# Load the Windows modules up front. Right after logon auto-loading can fail for a moment
# ("Get-NetIPInterface is not recognized"), so retry instead of failing later during a lockdown.
if (-not $SelfTest) {
    foreach ($m in 'NetTCPIP', 'NetAdapter', 'NetSecurity', 'ScheduledTasks') {
        for ($try = 1; $try -le 5; $try++) {
            try { Import-Module $m -ErrorAction Stop; break }
            catch {
                if ($try -eq 5) { Write-Log "Module $m could not be loaded: $($_.Exception.Message)" }
                else { Start-Sleep -Milliseconds 800 }
            }
        }
    }
}

# ---------------------------------------------------------------- language (texts are in lang.json; the log stays English)
$Lang = Get-Content -Path (Join-Path $Root 'lang.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$script:LangCode = 'en'
$RLM = [string][char]0x200F; $LRE = [string][char]0x202A; $PDF = [string][char]0x202C

function Set-Language([string]$Code) {
    $script:LangCode = if ($Code -and $Lang.names.PSObject.Properties[$Code]) { $Code } else { 'en' }
}
function Test-Rtl { $script:LangCode -eq 'fa' }

# Text in the chosen language. Persian lines get a right-to-left mark and inserted values stay left-to-right.
function T([string]$Key, [object[]]$Values = @()) {
    $text = [string]$Lang.strings.$Key.($script:LangCode)
    if (Test-Rtl) {
        $text = $RLM + ($text.Replace([string][char]0x2066, $LRE).Replace([string][char]0x2069, $PDF) -replace "`n", "`n$RLM")
        $Values = @($Values | ForEach-Object { if ("$_".Contains($RLM)) { $_ } else { "$LRE$_$PDF" } })
    }
    if ($Values.Count) { $text -f $Values } else { $text }
}
function T-En([string]$Key, [object[]]$Values = @()) {
    $text = [string]$Lang.strings.$Key.en
    if ($Values.Count) { $text -f $Values } else { $text }
}

function Show-Box([string]$Text, [string]$Buttons = 'OK', [string]$Icon = 'None', [string]$Default = 'Button1') {
    $opt = if (Test-Rtl) { [Windows.Forms.MessageBoxOptions]'RightAlign, RtlReading' } else { [Windows.Forms.MessageBoxOptions]0 }
    [string][Windows.Forms.MessageBox]::Show($Text, $AppName, $Buttons, $Icon, $Default, $opt)
}

$ConfigDefaults = [ordered]@{
    Language                        = 'en'
    VpnServers                      = @()
    AllowedPublicIPs                = @()
    VpnServerPorts                  = ''
    VpnInterfaceAlias               = ''
    RouteCheckSeconds               = 2
    IpCheckSeconds                  = 8
    FailuresBeforeKill              = 3
    AutoUnlockWhenVpnBack           = $true
    BlockIPv6Leak                   = $true
    AllowLan                        = $true
    SyncTimeZone                    = $true
    SyncHomeLocation                = $true
    DisableLocationServiceOnVpn     = $true
    RestoreSettingsWhenDisconnected = $true
    CheckUpdates                    = $true
    AutoInstallUpdates              = $false
}

function Read-Config {
    $c = [ordered]@{}
    foreach ($k in $ConfigDefaults.Keys) { $c[$k] = $ConfigDefaults[$k] }
    if (Test-Path $ConfigPath) {
        $j = Get-Content -Path $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($p in $j.PSObject.Properties) { $c[$p.Name] = $p.Value }
    }
    $c.VpnServers       = @($c.VpnServers | Where-Object { $_ })
    $c.AllowedPublicIPs = @($c.AllowedPublicIPs | Where-Object { $_ })
    $c
}

function Save-Config {
    $Config | ConvertTo-Json -Depth 5 | Set-Content -Path $ConfigPath -Encoding UTF8
}

function Read-State {
    $h = @{}
    if (Test-Path $StatePath) {
        try {
            $o = Get-Content -Path $StatePath -Raw -Encoding UTF8 | ConvertFrom-Json
            foreach ($p in $o.PSObject.Properties) { $h[$p.Name] = $p.Value }
        } catch { Write-Log "state.json unreadable: $_" }
    }
    $h
}

function Save-State {
    $script:State | ConvertTo-Json -Depth 5 | Set-Content -Path $StatePath -Encoding UTF8
}

# ---------------------------------------------------------------- network helpers
function Get-HttpText([string]$Url, [int]$TimeoutMs = 5000) {
    try {
        $req = [Net.HttpWebRequest]::Create($Url)
        $req.Proxy = $null          # measure the real network path, not the system proxy
        $req.Timeout = $TimeoutMs
        $req.ReadWriteTimeout = $TimeoutMs
        $req.UserAgent = 'curl/8.0'
        $resp = $req.GetResponse()
        try {
            $sr = New-Object IO.StreamReader($resp.GetResponseStream())
            return $sr.ReadToEnd()
        } finally { $resp.Close() }
    } catch { return $null }
}

# Runs in a separate runspace so the UI does not freeze
$IpCheckScript = {
    param($urls)
    foreach ($u in $urls) {
        try {
            $r = [Net.HttpWebRequest]::Create($u)
            $r.Proxy = $null
            $r.Timeout = 4000
            $r.ReadWriteTimeout = 4000
            $r.UserAgent = 'curl/8.0'
            $resp = $r.GetResponse()
            $sr = New-Object IO.StreamReader($resp.GetResponseStream())
            $t = $sr.ReadToEnd().Trim()
            $resp.Close()
            $ip = $null
            if ([Net.IPAddress]::TryParse($t, [ref]$ip) -and $ip.AddressFamily -eq [Net.Sockets.AddressFamily]::InterNetwork) { return $t }
        } catch { }
    }
    return ''
}

function Get-PublicIPSync {
    $ps = [PowerShell]::Create()
    try {
        [void]$ps.AddScript($IpCheckScript).AddArgument($IpServices)
        [string](@($ps.Invoke()) | Select-Object -Last 1)
    } finally { $ps.Dispose() }
}

function Get-RouteAlias { [KsNative]::BestInterfaceAlias($ProbeIP) }

# Allowing the real IP would switch the protection off without anyone noticing
function Test-PhysicalRoute {
    $route = Get-RouteAlias
    [bool]($route -and @(Get-NetAdapter -Physical -ErrorAction SilentlyContinue | ForEach-Object { $_.Name }) -contains $route)
}

function Confirm-VpnRoute([string]$ip) {
    if (-not (Test-PhysicalRoute)) { return $true }
    (Show-Box (T 'q_realip' $ip) 'YesNo' 'Warning' 'Button2') -eq 'Yes'
}

function ConvertTo-HostName([string]$s) {
    $s = $s.Trim() -replace '^[a-zA-Z][a-zA-Z0-9+.-]*://', ''
    $s = $s -replace '/.*$', ''
    if ($s -match '^[^:]+:\d+$') { $s = $s -replace ':\d+$', '' }   # host:port
    $s
}

function Update-ServerIPs {
    $ips = @()
    foreach ($entry in $Config.VpnServers) {
        $h = ConvertTo-HostName ([string]$entry)
        if (-not $h) { continue }
        $parsed = $null
        if ([Net.IPAddress]::TryParse($h, [ref]$parsed)) {
            if ($parsed.AddressFamily -eq 'InterNetwork') { $ips += $parsed.ToString() }
        } else {
            try {
                $ips += [Net.Dns]::GetHostAddresses($h) |
                    Where-Object { $_.AddressFamily -eq 'InterNetwork' } |
                    ForEach-Object { $_.IPAddressToString }
            } catch { Write-Log "DNS resolve failed for $h" }
        }
    }
    $changed = $false
    if ($ips.Count) {
        $new = @($ips | Select-Object -Unique | Sort-Object)
        if (($new -join ',') -ne (@($script:ServerIPs) -join ',')) { $changed = $true }
        $script:ServerIPs = $new
    }
    $script:AllowedIPs = @(@($script:ServerIPs) + @($Config.AllowedPublicIPs) | Where-Object { $_ } | Select-Object -Unique)
    $script:LastResolve = Get-Date
    $changed
}

# ---------------------------------------------------------------- IPv4 range math
function ConvertTo-UInt64Ip([string]$ip) {
    $b = ([Net.IPAddress]::Parse($ip)).GetAddressBytes()
    [Array]::Reverse($b)
    [uint64][BitConverter]::ToUInt32($b, 0)
}

function ConvertFrom-UInt64Ip([uint64]$n) {
    $b = [BitConverter]::GetBytes([uint32]$n)
    [Array]::Reverse($b)
    (New-Object Net.IPAddress (, $b)).ToString()
}

function Get-Ipv4Complement([string[]]$Cidrs) {
    $ranges = foreach ($c in $Cidrs) {
        $parts = $c.Split('/')
        $len = 32
        if ($parts.Count -gt 1) { $len = [int]$parts[1] }
        $base = ConvertTo-UInt64Ip $parts[0]
        $size = [uint64][math]::Pow(2, 32 - $len)
        $start = $base - ($base % $size)
        [pscustomobject]@{ S = $start; E = $start + $size - 1 }
    }
    $out = @()
    [uint64]$cur = 0
    foreach ($r in ($ranges | Sort-Object S)) {
        if ($r.S -gt $cur) { $out += '{0}-{1}' -f (ConvertFrom-UInt64Ip $cur), (ConvertFrom-UInt64Ip ($r.S - 1)) }
        if ($r.E + 1 -gt $cur) { $cur = $r.E + 1 }
    }
    if ($cur -le 4294967295) { $out += '{0}-255.255.255.255' -f (ConvertFrom-UInt64Ip $cur) }
    $out
}

# ---------------------------------------------------------------- ports
# "443, 51820, 1000-2000" -> list of port ranges NOT in the spec (what to block). Empty spec -> empty list.
function Get-PortComplement([string]$Spec) {
    $ranges = @()
    foreach ($tok in @($Spec -split '[,;\s]+' | Where-Object { $_ })) {
        if ($tok -match '^(\d+)-(\d+)$') { $a = [int]$Matches[1]; $b = [int]$Matches[2] }
        elseif ($tok -match '^\d+$') { $a = [int]$tok; $b = $a }
        else { throw (T 'e_port' $tok) }
        if ($a -lt 1 -or $b -gt 65535 -or $a -gt $b) { throw (T 'e_port' $tok) }
        $ranges += [pscustomobject]@{ S = $a; E = $b }
    }
    $out = @()
    if (-not $ranges.Count) { return $out }
    $cur = 1
    foreach ($r in ($ranges | Sort-Object S)) {
        if ($r.S -gt $cur) {
            if ($r.S - 1 -eq $cur) { $out += "$cur" } else { $out += "$cur-$($r.S - 1)" }
        }
        if ($r.E + 1 -gt $cur) { $cur = $r.E + 1 }
    }
    if ($cur -lt 65535) { $out += "$cur-65535" } elseif ($cur -eq 65535) { $out += '65535' }
    $out
}

# ---------------------------------------------------------------- firewall
function Save-FirewallOriginal {
    if ($script:State.FirewallSaved) { return }
    $script:State.OrigFirewall = @(Get-NetFirewallProfile | ForEach-Object { @{ Name = [string]$_.Name; Enabled = [string]$_.Enabled } })
    $script:State.FirewallSaved = $true
    Save-State
}

function Restore-FirewallOriginal {
    if (-not $script:State.FirewallSaved) { return }
    foreach ($p in @($script:State.OrigFirewall)) {
        try { Set-NetFirewallProfile -Name $p.Name -Enabled $p.Enabled } catch { Write-Log "restore profile $($p.Name): $_" }
    }
    $script:State.FirewallSaved = $false
    $script:State.Remove('OrigFirewall')
    Save-State
}

function Get-BlockAdapters {
    # Only interfaces that really exist in the IP stack (adapters shown as "Not Present" make the firewall fail).
    # VPN adapter known: all interfaces except VPN. Otherwise: physical adapters only (virtual VPN adapters stay open).
    $ipIfs = @(Get-NetIPInterface -ErrorAction SilentlyContinue |
        Where-Object { $_.InterfaceAlias -notlike 'Loopback*' } |
        ForEach-Object { $_.InterfaceAlias } | Select-Object -Unique)
    if ($script:ManualBlock) {
        $ipIfs                                   # manual block: close the VPN adapter too
    } elseif ($script:VpnAlias) {
        @($ipIfs | Where-Object { $_ -ne $script:VpnAlias })
    } else {
        $phys = @(Get-NetAdapter -Physical -ErrorAction SilentlyContinue | ForEach-Object { $_.Name })
        @($ipIfs | Where-Object { $phys -contains $_ })
    }
}

function Remove-KsRules([string]$Prefix) {
    Get-NetFirewallRule -Group $RuleGroup -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -like "$Prefix*" } |
        Remove-NetFirewallRule -ErrorAction SilentlyContinue
}

function New-KsBlockRule([string]$Name, [string]$Display, [string[]]$Remote, [string[]]$Adapters, [hashtable]$Extra = @{}) {
    Remove-KsRules $Name
    $p = @{
        Name = $Name; DisplayName = $Display; Group = $RuleGroup
        Direction = 'Outbound'; Action = 'Block'; Profile = 'Any'; RemoteAddress = $Remote
    }
    foreach ($k in $Extra.Keys) { $p[$k] = $Extra[$k] }
    if (-not $Adapters.Count) { New-NetFirewallRule @p | Out-Null; return }
    try {
        $p.InterfaceAlias = @($Adapters | ForEach-Object { [WildcardPattern]::Escape($_) })
        New-NetFirewallRule @p | Out-Null
    } catch {
        # One bad interface fails the whole rule: fall back to one rule per interface and skip the bad ones
        Write-Log "Combined rule $Name failed ($($_.Exception.Message)); creating per-interface rules"
        $ok = 0
        foreach ($a in $Adapters) {
            $p.Name = "$Name-$a"; $p.DisplayName = "$Display ($a)"
            $p.InterfaceAlias = @([WildcardPattern]::Escape($a))
            try { New-NetFirewallRule @p | Out-Null; $ok++ } catch { Write-Log "  skip interface '$a': $($_.Exception.Message)" }
        }
        if ($ok -eq 0) { throw "Could not create firewall rule $Name on any interface" }
    }
}

# Block rules override Allow rules, so existing Windows Allow rules cannot leak
function Enable-Lockdown {
    Save-FirewallOriginal
    Set-NetFirewallProfile -All -Enabled True

    $allowed = @('127.0.0.0/8', '169.254.0.0/16', '224.0.0.0/4', '255.255.255.255/32')
    if ($Config.AllowLan) { $allowed += @('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '100.64.0.0/10') }
    $allowed += @($script:ServerIPs | ForEach-Object { "$_/32" })

    $adapters = Get-BlockAdapters
    $script:AdapterSig = (@($adapters | Sort-Object) -join '|') + '#' + (@($script:ServerIPs) -join ',')

    New-KsBlockRule 'VpnKillSwitch-Block4' "$AppName - Block IPv4" (Get-Ipv4Complement $allowed) $adapters
    New-KsBlockRule 'VpnKillSwitch-Block6' "$AppName - Block IPv6" @('2000::/3', 'fc00::/7') $adapters

    # Optional: while blocked, allow the VPN server only on the listed ports
    Remove-KsRules 'VpnKillSwitch-Srv'
    $portBlock = @(Get-PortComplement ([string]$Config.VpnServerPorts))
    if ($portBlock.Count -and @($script:ServerIPs).Count) {
        foreach ($proto in 'TCP', 'UDP') {
            New-KsBlockRule "VpnKillSwitch-Srv$proto" "$AppName - VPN server other ports ($proto)" @($script:ServerIPs) $adapters @{ Protocol = $proto; RemotePort = $portBlock }
        }
    }
    Write-Log ("Lockdown on adapters: {0}; allowed servers: {1}" -f ($adapters -join ', '), (@($script:ServerIPs) -join ', '))
}

function Update-LockdownIfChanged {
    $sig = (@(Get-BlockAdapters | Sort-Object) -join '|') + '#' + (@($script:ServerIPs) -join ',')
    if ($sig -ne $script:AdapterSig) { Enable-Lockdown }
}

function Disable-Lockdown {
    Remove-KsRules 'VpnKillSwitch-Block4'
    Remove-KsRules 'VpnKillSwitch-Block6'
    Remove-KsRules 'VpnKillSwitch-Srv'
    if (-not $Config.BlockIPv6Leak) { Restore-FirewallOriginal }
}

# Block IPv6 on the real adapter when the VPN tunnels IPv4 only
function Set-IPv6LeakRule {
    if (-not ($Config.BlockIPv6Leak -and $script:VpnAlias)) { return }
    Save-FirewallOriginal
    Set-NetFirewallProfile -All -Enabled True
    New-KsBlockRule 'VpnKillSwitch-V6Leak' "$AppName - IPv6 leak guard" @('2000::/3') (Get-BlockAdapters)
}

function Remove-AllRules {
    Remove-NetFirewallRule -Group $RuleGroup -ErrorAction SilentlyContinue
    Restore-FirewallOriginal
}

# ---------------------------------------------------------------- geo / time zone / location
$IanaFallback = @{
    'Europe/Berlin' = 'W. Europe Standard Time'; 'Europe/Amsterdam' = 'W. Europe Standard Time'
    'Europe/Vienna' = 'W. Europe Standard Time'; 'Europe/Zurich' = 'W. Europe Standard Time'
    'Europe/Stockholm' = 'W. Europe Standard Time'; 'Europe/Rome' = 'W. Europe Standard Time'
    'Europe/Paris' = 'Romance Standard Time'; 'Europe/Madrid' = 'Romance Standard Time'
    'Europe/Brussels' = 'Romance Standard Time'; 'Europe/London' = 'GMT Standard Time'
    'Europe/Helsinki' = 'FLE Standard Time'; 'Europe/Warsaw' = 'Central European Standard Time'
    'Europe/Istanbul' = 'Turkey Standard Time'; 'Europe/Moscow' = 'Russian Standard Time'
    'America/New_York' = 'Eastern Standard Time'; 'America/Chicago' = 'Central Standard Time'
    'America/Denver' = 'Mountain Standard Time'; 'America/Los_Angeles' = 'Pacific Standard Time'
    'America/Toronto' = 'Eastern Standard Time'; 'Asia/Tokyo' = 'Tokyo Standard Time'
    'Asia/Dubai' = 'Arabian Standard Time'; 'Asia/Tehran' = 'Iran Standard Time'
    'Asia/Singapore' = 'Singapore Standard Time'; 'Asia/Hong_Kong' = 'China Standard Time'
    'Asia/Seoul' = 'Korea Standard Time'; 'Asia/Kolkata' = 'India Standard Time'
    'Australia/Sydney' = 'AUS Eastern Standard Time'; 'UTC' = 'UTC'
}

function Convert-IanaToWindows([string]$Iana, $OffsetSeconds) {
    if (-not $Iana) { return $null }
    $w = [KsNative]::IanaToWindows($Iana)
    if (-not $w -and $IanaFallback.ContainsKey($Iana)) { $w = $IanaFallback[$Iana] }
    if (-not $w -and $null -ne $OffsetSeconds) {
        $now = [DateTime]::UtcNow
        $tz = [TimeZoneInfo]::GetSystemTimeZones() | Where-Object { $_.GetUtcOffset($now).TotalSeconds -eq [double]$OffsetSeconds } | Select-Object -First 1
        if ($tz) { $w = $tz.Id }
    }
    if ($w) { try { [void][TimeZoneInfo]::FindSystemTimeZoneById($w) } catch { $w = $null } }
    $w
}

function Get-GeoInfo([string]$ip) {
    if ($script:GeoCache.ContainsKey($ip)) { return $script:GeoCache[$ip] }
    $g = $null
    $t = Get-HttpText "https://ipwho.is/$ip" 6000
    if ($t) {
        try {
            $j = $t | ConvertFrom-Json
            if ($j.success) {
                $g = [pscustomobject]@{ TimeZone = $j.timezone.id; Offset = $j.timezone.offset; CountryCode = $j.country_code; Country = $j.country; City = $j.city }
            }
        } catch { }
    }
    if (-not $g) {
        $t = Get-HttpText "http://ip-api.com/json/$($ip)?fields=status,country,countryCode,city,timezone,offset" 6000
        if ($t) {
            try {
                $j = $t | ConvertFrom-Json
                if ($j.status -eq 'success') {
                    $g = [pscustomobject]@{ TimeZone = $j.timezone; Offset = $j.offset; CountryCode = $j.countryCode; Country = $j.country; City = $j.city }
                }
            } catch { }
        }
    }
    if ($g) { $script:GeoCache[$ip] = $g }
    $g
}

function Save-OriginalGeo {
    if ($script:State.GeoSaved) { return }
    $script:State.OrigTimeZone = (Get-TimeZone).Id
    $script:State.OrigGeoId = (Get-WinHomeLocation).GeoId
    $script:State.OrigTzAuto = (Get-ItemProperty -Path $TzAutoKey -Name Start -ErrorAction SilentlyContinue).Start
    $script:State.OrigLocationConsent = (Get-ItemProperty -Path $LocKey -Name Value -ErrorAction SilentlyContinue).Value
    $script:State.GeoSaved = $true
    Save-State
}

function Set-GeoFromIP([string]$ip) {
    if (-not ($Config.SyncTimeZone -or $Config.SyncHomeLocation -or $Config.DisableLocationServiceOnVpn)) { return }
    if ($script:AppliedGeoIp -eq $ip) { return }
    $geo = Get-GeoInfo $ip
    if (-not $geo) { Write-Log "Geo lookup failed for $ip"; return }
    Save-OriginalGeo
    $msg = @(); $note = @()

    if ($Config.SyncTimeZone) {
        $win = Convert-IanaToWindows $geo.TimeZone $geo.Offset
        if ($win) {
            # Turn off automatic time zone so Windows does not switch it back
            try { Set-ItemProperty -Path $TzAutoKey -Name Start -Value 4 } catch { }
            if ((Get-TimeZone).Id -ne $win) { Set-TimeZone -Id $win }
            $msg += "Time Zone: $win"; $note += (T 'f_tz') + ': ' + $win
        } else { Write-Log "No Windows time zone for $($geo.TimeZone)" }
    }
    if ($Config.SyncHomeLocation -and $geo.CountryCode) {
        try {
            $gid = (New-Object Globalization.RegionInfo $geo.CountryCode).GeoId
            Set-WinHomeLocation -GeoId $gid
            $msg += "Region: $($geo.Country)"; $note += (T 'f_region') + ': ' + $geo.Country
        } catch { Write-Log "Set home location failed: $_" }
    }
    if ($Config.DisableLocationServiceOnVpn) {
        try {
            if (-not (Test-Path $LocKey)) { New-Item -Path $LocKey -Force | Out-Null }
            Set-ItemProperty -Path $LocKey -Name Value -Value 'Deny'
            $msg += 'Location service: Off'; $note += (T 'f_locsvc') + ': ' + (T 'v_off')
        } catch { Write-Log "Location service change failed: $_" }
    }
    $script:AppliedGeoIp = $ip
    $script:GeoLabel = "$($geo.City), $($geo.Country)"
    Write-Log ("Geo applied for {0} ({1}): {2}" -f $ip, $script:GeoLabel, ($msg -join '; '))
    Show-Notify (T 'n_geo') ("{0}`n{1}" -f $script:GeoLabel, ($note -join "`n")) 'Info'
}

function Restore-Geo {
    if (-not $script:State.GeoSaved) { return }
    try { if ($script:State.OrigTimeZone) { Set-TimeZone -Id $script:State.OrigTimeZone } } catch { Write-Log "restore tz: $_" }
    try { if ($script:State.OrigGeoId) { Set-WinHomeLocation -GeoId ([int]$script:State.OrigGeoId) } } catch { Write-Log "restore geo: $_" }
    try { if ($null -ne $script:State.OrigTzAuto) { Set-ItemProperty -Path $TzAutoKey -Name Start -Value ([int]$script:State.OrigTzAuto) } } catch { }
    try { if ($null -ne $script:State.OrigLocationConsent) { Set-ItemProperty -Path $LocKey -Name Value -Value $script:State.OrigLocationConsent } } catch { }
    foreach ($k in 'OrigTimeZone', 'OrigGeoId', 'OrigTzAuto', 'OrigLocationConsent') { $script:State.Remove($k) }
    $script:State.GeoSaved = $false
    $script:AppliedGeoIp = $null
    $script:GeoLabel = ''
    Save-State
    Write-Log 'Original time zone / region restored'
}

# ---------------------------------------------------------------- self test (no changes)
if ($SelfTest) {
    $Config = Read-Config
    $script:State = @{}; $script:ServerIPs = @(); $script:GeoCache = @{}
    "Admin              : $(Test-Admin)"
    "Route to $ProbeIP  : $(Get-RouteAlias)"
    "Physical adapters  : $((Get-NetAdapter -Physical -ErrorAction SilentlyContinue | ForEach-Object Name) -join ', ')"
    $script:VpnAlias = $null
    "Block (no VPN)     : $((Get-BlockAdapters) -join ', ')"
    $script:VpnAlias = Get-RouteAlias
    "Block (VPN=$($script:VpnAlias)): $((Get-BlockAdapters) -join ', ')"
    "Europe/Berlin      : $(Convert-IanaToWindows 'Europe/Berlin' 3600)"
    "Asia/Tokyo         : $(Convert-IanaToWindows 'Asia/Tokyo' 32400)"
    "America/New_York   : $(Convert-IanaToWindows 'America/New_York' $null)"
    "GeoId DE           : $((New-Object Globalization.RegionInfo 'DE').GeoId)"
    "Complement sample  : $((Get-Ipv4Complement @('10.0.0.0/8','192.168.0.0/16','5.6.7.8/32')) -join '  ')"
    "Host parse         : $(ConvertTo-HostName 'https://de.example.com:443/path')"
    $ip = Get-PublicIPSync
    "Public IP          : $ip"
    if ($ip) { $g = Get-GeoInfo $ip; "Geo                : $($g.City), $($g.Country) / $($g.TimeZone) -> $(Convert-IanaToWindows $g.TimeZone $g.Offset)" }
    return
}

# ---------------------------------------------------------------- state init
$Config = Read-Config
Set-Language $Config.Language
$script:State      = Read-State
$script:ServerIPs  = @()
$script:AllowedIPs = @()
$script:GeoCache   = @{}
$script:GeoLabel   = ''
$script:AppliedGeoIp = $null
$script:VpnAlias   = $null
$script:AdapterSig = ''
$script:Mode       = 'Starting'   # Starting | Connected | Killed
$script:Paused     = $false
$script:OpenOnce   = $false       # "Resume" while blocked: open as soon as the VPN is confirmed
$script:ManualBlock = $false      # "Block internet now": stays blocked until the user opens it
$script:Fail       = 0
$script:IpJob      = $null
$script:LastIpCheck = [DateTime]::MinValue
$script:LastResolve = [DateTime]::MinValue
$script:Busy       = $false
$script:BackNotified = $false
$script:CurrentIP  = ''
$script:LastKillError = [DateTime]::MinValue
$script:Check         = ''          # text key of the last "Check now" result
$script:CheckIp       = ''
$script:CheckTime     = [DateTime]::MinValue
$script:KillText      = $null       # why the internet is blocked: key and values
$script:Upd           = @{ State = 'idle'; Info = $null; Error = '' }
$script:UpdJob        = $null
$script:UpdatingUntil = $null
$script:LastUpdateTry = [DateTime]::MinValue
$UpdateSource         = $ProjectUrl

# ---------------------------------------------------------------- emergency unlock
if ($Unlock) {
    Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -like '*KillSwitch.ps1*' } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Remove-AllRules
    Restore-Geo
    $script:State.Killed = $false; Save-State
    Write-Log 'Emergency unlock done'
    if ($Quiet) { return }
    [void](Show-Box (T 'i_unlocked'))
    return
}

# ---------------------------------------------------------------- drawn controls of the home page
Add-Type -ReferencedAssemblies System.Windows.Forms, System.Drawing -TypeDefinition @'
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;

public static class KsDraw {
    public static readonly Color Page = Color.FromArgb(244, 247, 248);
    public static readonly Color Line = Color.FromArgb(197, 208, 215);
    public static readonly Color Dark = Color.FromArgb(52, 66, 77);
    public static GraphicsPath Round(RectangleF r, float d) {
        GraphicsPath p = new GraphicsPath();
        p.AddArc(r.X, r.Y, d, d, 180, 90); p.AddArc(r.Right - d, r.Y, d, d, 270, 90);
        p.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90); p.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
        p.CloseFigure(); return p;
    }
    public static Pen RoundPen(Color c, float w) {
        Pen p = new Pen(c, w); p.StartCap = LineCap.Round; p.EndCap = LineCap.Round; p.LineJoin = LineJoin.Round; return p;
    }
}

// The big round button: blocks, opens or resumes
public class KsShield : Button {
    Color tone = Color.Gray, halo = Color.LightGray; string mark = "";
    public Color Tone { get { return tone; } set { if (tone != value) { tone = value; Invalidate(); } } }
    public Color Halo { get { return halo; } set { if (halo != value) { halo = value; Invalidate(); } } }
    public string Mark { get { return mark; } set { if (mark != value) { mark = value; Invalidate(); } } }
    bool over;
    public KsShield() { SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true); Cursor = Cursors.Hand; }
    protected override void OnMouseEnter(EventArgs e) { over = true; Invalidate(); base.OnMouseEnter(e); }
    protected override void OnMouseLeave(EventArgs e) { over = false; Invalidate(); base.OnMouseLeave(e); }
    protected override void OnPaint(PaintEventArgs e) {
        Graphics g = e.Graphics; g.SmoothingMode = SmoothingMode.AntiAlias; g.Clear(KsDraw.Page);
        float n = Math.Min(Width, Height) - 2;
        using (SolidBrush b = new SolidBrush(halo)) g.FillEllipse(b, 1, 1, n, n);
        Color c = over ? ControlPaint.Dark(tone, 0.02f) : tone;
        using (SolidBrush b = new SolidBrush(c)) g.FillEllipse(b, 11, 11, n - 20, n - 20);
        if (Focused) using (Pen p = new Pen(Color.White, 2)) { p.DashStyle = DashStyle.Dot; g.DrawEllipse(p, 17, 17, n - 32, n - 32); }
        GraphicsState st = g.Save();
        g.TranslateTransform(Width / 2f - 36, 30); g.ScaleTransform(3f, 3f);
        using (Pen p = KsDraw.RoundPen(Color.White, 1.6f)) {
            using (GraphicsPath s = new GraphicsPath()) {
                s.AddLine(12, 2.5f, 20, 5.5f); s.AddLine(20, 5.5f, 20, 11.5f); s.AddBezier(20, 11.5f, 20, 16.5f, 16.6f, 20.1f, 12, 21.5f);
                s.AddBezier(12, 21.5f, 7.4f, 20.1f, 4, 16.5f, 4, 11.5f); s.AddLine(4, 11.5f, 4, 5.5f); s.CloseFigure(); g.DrawPath(p, s);
            }
            if (mark == "ok") g.DrawLines(p, new PointF[] { new PointF(8.5f, 11.8f), new PointF(11.1f, 14.4f), new PointF(15.7f, 9.4f) });
            else if (mark == "x") { g.DrawLine(p, 9.2f, 9.2f, 14.8f, 14.8f); g.DrawLine(p, 14.8f, 9.2f, 9.2f, 14.8f); }
            else if (mark == "pause") { g.DrawLine(p, 10, 9, 10, 15); g.DrawLine(p, 14, 9, 14, 15); }
            else { g.DrawLine(p, 9, 12, 9.01f, 12); g.DrawLine(p, 12, 12, 12.01f, 12); g.DrawLine(p, 15, 12, 15.01f, 12); }
        }
        g.Restore(st);
        TextFormatFlags f = TextFormatFlags.HorizontalCenter | TextFormatFlags.Top | TextFormatFlags.WordBreak | TextFormatFlags.NoPrefix;
        if (RightToLeft == RightToLeft.Yes) f |= TextFormatFlags.RightToLeft;
        TextRenderer.DrawText(g, Text, Font, new Rectangle(30, 106, Width - 60, 40), Color.White, f);
    }
}

// This computer - VPN - internet. The line moves while traffic flows.
public class KsRoute : Control {
    Timer timer = new Timer(); int shift; bool open; Color tone = Color.Gray;
    public Color Tone { get { return tone; } set { if (tone != value) { tone = value; Invalidate(); } } }
    public bool Open { get { return open; } set { if (open != value) { open = value; Invalidate(); } Run(); } }
    public bool Moving { get { return timer.Enabled; } }
    public KsRoute() {
        SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer, true);
        SetStyle(ControlStyles.Selectable, false);
        timer.Interval = 50; timer.Tick += delegate { shift = (shift + 1) % 20; Invalidate(new Rectangle(0, Height / 2 - 6, Width, 12)); };
    }
    // Stands still when Windows animations are turned off or the page is hidden
    void Run() { timer.Enabled = open && Visible && SystemInformation.UIEffectsEnabled; }
    protected override void OnVisibleChanged(EventArgs e) { base.OnVisibleChanged(e); Run(); }
    protected override void Dispose(bool d) { if (d) timer.Dispose(); base.Dispose(d); }
    void Flow(Graphics g, int x1, int x2, bool on) {
        int y = Height / 2;
        using (Pen p = new Pen(on ? tone : KsDraw.Line, 6)) {
            p.DashPattern = on ? new float[] { 2f, 1.3333f } : new float[] { 0.5f, 2.8333f };
            p.DashOffset = on ? -shift / 6f : 0; g.DrawLine(p, x1, y, x2, y);
        }
    }
    protected override void OnPaint(PaintEventArgs e) {
        Graphics g = e.Graphics; g.Clear(KsDraw.Page); int m = Width / 2, y = Height / 2;
        Flow(g, m - 196, m - 90, open || tone.R > tone.G); Flow(g, m + 90, m + 196, open);
        g.SmoothingMode = SmoothingMode.AntiAlias;
        foreach (int cx in new int[] { m - 234, m + 234 }) {
            g.FillEllipse(Brushes.White, cx - 38, y - 38, 76, 76);
            using (Pen p = new Pen(KsDraw.Line, 2)) g.DrawEllipse(p, cx - 38, y - 38, 76, 76);
        }
        using (Pen p = KsDraw.RoundPen(KsDraw.Dark, 2.2f)) {
            int x = m - 234;
            using (GraphicsPath s = KsDraw.Round(new RectangleF(x - 14, y - 13, 28, 18), 4)) g.DrawPath(p, s);
            g.DrawLine(p, x, y + 5, x, y + 12); g.DrawLine(p, x - 6, y + 12, x + 6, y + 12);
            x = m + 234;
            g.DrawEllipse(p, x - 14, y - 14, 28, 28); g.DrawEllipse(p, x - 6, y - 14, 12, 28); g.DrawLine(p, x - 14, y, x + 14, y);
        }
    }
}

// Name, value and a short verdict
public class KsTile : Control {
    string note = "", value = ""; Color edge = KsDraw.Line, noteColor = KsDraw.Dark; Font big;
    public string Note { get { return note; } set { if (note != value) { note = value; Named(); } } }
    public string Value { get { return this.value; } set { if (this.value != value) { this.value = value; Named(); } } }
    public Color Edge { get { return edge; } set { if (edge != value) { edge = value; Invalidate(); } } }
    public Color NoteColor { get { return noteColor; } set { if (noteColor != value) { noteColor = value; Invalidate(); } } }
    public KsTile() {
        SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer, true);
        SetStyle(ControlStyles.Selectable, false); AccessibleRole = AccessibleRole.StaticText;
    }
    void Named() { AccessibleName = Text + ": " + value + ", " + note; Invalidate(); }
    protected override void Dispose(bool d) { if (d && big != null) big.Dispose(); base.Dispose(d); }
    public int NeedTop() { return TextRenderer.MeasureText(Text, Font).Width + TextRenderer.MeasureText(note, Font).Width + 20; }
    public int NeedValue() { Prepare(); return TextRenderer.MeasureText(value, big).Width + 16; }
    void Prepare() { if (big == null) big = new Font(Font.FontFamily, 12f, FontStyle.Bold); }
    protected override void OnPaint(PaintEventArgs e) {
        Prepare();
        Graphics g = e.Graphics; g.Clear(KsDraw.Page); g.SmoothingMode = SmoothingMode.AntiAlias;
        using (GraphicsPath p = KsDraw.Round(new RectangleF(1, 1, Width - 3, Height - 3), 16)) {
            g.FillPath(Brushes.White, p); using (Pen n = new Pen(edge, 2)) g.DrawPath(n, p);
        }
        bool rtl = RightToLeft == RightToLeft.Yes;
        TextFormatFlags b = TextFormatFlags.NoPrefix | TextFormatFlags.EndEllipsis | TextFormatFlags.SingleLine; if (rtl) b |= TextFormatFlags.RightToLeft;
        TextFormatFlags start = rtl ? TextFormatFlags.Right : TextFormatFlags.Left, end = rtl ? TextFormatFlags.Left : TextFormatFlags.Right;
        Rectangle top = new Rectangle(10, 10, Width - 20, 20);
        TextRenderer.DrawText(g, Text, Font, top, Color.FromArgb(86, 100, 111), b | start);
        TextRenderer.DrawText(g, note, Font, top, noteColor, b | end);
        TextRenderer.DrawText(g, value, big, new Rectangle(8, 32, Width - 16, 28), Color.FromArgb(24, 34, 43), b | start);
    }
}
'@

# ---------------------------------------------------------------- window helpers
# Places a control. For Persian the position is mirrored, so the whole window reads from right to left.
function Add-Ctl($Parent, $Ctl, [int]$X, [int]$Y, [int]$W, [int]$H) {
    if (Test-Rtl) { $X = $Parent.ClientSize.Width - $X - $W }
    $Ctl.Location = New-Object Drawing.Point($X, $Y)
    $Ctl.Size = New-Object Drawing.Size($W, $H)
    $Parent.Controls.Add($Ctl)
    $Ctl
}

function New-Lbl([string]$Text) {
    $l = New-Object Windows.Forms.Label
    $l.Text = $Text
    $l.UseMnemonic = $false
    $l.AutoEllipsis = $true
    $l
}

function New-LangBox {
    $cb = New-Object Windows.Forms.ComboBox
    $cb.DropDownStyle = 'DropDownList'
    foreach ($p in $Lang.names.PSObject.Properties) { [void]$cb.Items.Add($p.Value) }
    $cb.SelectedItem = $Lang.names.($script:LangCode)
    $cb
}

function Get-LangCode([string]$Name) {
    foreach ($p in $Lang.names.PSObject.Properties) { if ($p.Value -eq $Name) { return $p.Name } }
    'en'
}

# ---------------------------------------------------------------- single instance
# Starting the app again opens the control panel of the copy that is already running
$script:ShowEvent = New-Object Threading.EventWaitHandle($false, [Threading.EventResetMode]::AutoReset, 'Global\VpnKillSwitchShow')
$script:Mutex = New-Object Threading.Mutex($false, 'Global\VpnKillSwitchTray')
if (-not $script:Mutex.WaitOne(0)) {
    [void]$script:ShowEvent.Set()
    return
}

# ---------------------------------------------------------------- first run
function Show-FirstSetup([string]$current, [bool]$realIp) {
    $value = if ($realIp) { '' } else { $current }      # never suggest the real IP
    while ($true) {
        $rtl = Test-Rtl
        $f = New-Object Windows.Forms.Form
        $f.Text = "$AppName - $(T 's_title')"
        $f.ClientSize = New-Object Drawing.Size(520, 268)
        $f.FormBorderStyle = 'FixedDialog'; $f.MaximizeBox = $false; $f.MinimizeBox = $false
        $f.StartPosition = 'CenterScreen'; $f.TopMost = $true
        $f.Font = New-Object Drawing.Font('Segoe UI', 9)
        if ($rtl) { $f.RightToLeft = 'Yes' }
        $cb = Add-Ctl $f (New-LangBox) 380 12 128 24
        $cb.add_SelectedIndexChanged({ param($c, $e) $c.FindForm().DialogResult = 'Retry' })
        $note = if ($realIp) { T 's_novpn' } else { T 's_ip' $current }
        $l = Add-Ctl $f (New-Lbl ((T 's_text') + "`n`n" + $note)) 12 46 496 140
        $l.AutoEllipsis = $false
        $tb = Add-Ctl $f (New-Object Windows.Forms.TextBox) 12 192 496 24
        $tb.RightToLeft = 'No'; $tb.Text = $value
        $ok = Add-Ctl $f (New-Object Windows.Forms.Button) 286 228 108 30
        $ok.Text = T 'ok'; $ok.DialogResult = 'OK'; $f.AcceptButton = $ok
        $no = Add-Ctl $f (New-Object Windows.Forms.Button) 400 228 108 30
        $no.Text = T 'cancel'; $no.DialogResult = 'Cancel'; $f.CancelButton = $no
        $f.add_Shown({ param($c, $e) $c.Activate() })
        $f.ActiveControl = $tb
        $res = [string]$f.ShowDialog()
        $value = $tb.Text
        $code = Get-LangCode ([string]$cb.SelectedItem)
        $f.Dispose()
        if ($res -eq 'Retry') { Set-Language $code; $Config.Language = $script:LangCode; continue }
        if ($res -eq 'OK') { return $value }
        return ''
    }
}

if ($Config.VpnServers.Count -eq 0 -and $Config.AllowedPublicIPs.Count -eq 0) {
    $answer = Show-FirstSetup (Get-PublicIPSync) (Test-PhysicalRoute)
    if (-not $answer) { return }
    $Config.VpnServers = @($answer.Split(',') | ForEach-Object { $_.Trim() } | Where-Object { $_ })
    Save-Config
}

[void](Update-ServerIPs)
if ($Config.VpnInterfaceAlias) { $script:VpnAlias = [string]$Config.VpnInterfaceAlias }
elseif ($script:State.LastVpnAlias) { $script:VpnAlias = [string]$script:State.LastVpnAlias }
Write-Log ("Started. Servers={0} Allowed={1} VpnAlias={2}" -f ($Config.VpnServers -join ','), ($script:AllowedIPs -join ','), $script:VpnAlias)

# ---------------------------------------------------------------- tray UI
$script:UI = $null
$script:NewLang = ''
$script:Exiting = $false
# Any error in a menu click is logged and shown as a notification instead of the .NET crash dialog
[Windows.Forms.Application]::SetUnhandledExceptionMode([Windows.Forms.UnhandledExceptionMode]::CatchException)
[Windows.Forms.Application]::add_ThreadException({
    param($s, $e)
    $m = $e.Exception.Message
    if ($e.Exception.InnerException) { $m = $e.Exception.InnerException.Message }
    Write-Log "UI error: $m"
    Show-Notify (T 'n_error') $m 'Error'
})

function New-DotIcon([Drawing.Color]$Color) {
    $bmp = New-Object Drawing.Bitmap 16, 16
    $g = [Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = 'AntiAlias'
    $g.Clear([Drawing.Color]::Transparent)
    $g.FillEllipse((New-Object Drawing.SolidBrush $Color), 1, 1, 14, 14)
    $g.DrawEllipse((New-Object Drawing.Pen ([Drawing.Color]::White), 1.5), 1, 1, 13, 13)
    $g.Dispose()
    [Drawing.Icon]::FromHandle($bmp.GetHicon())
}

$Icons = @{
    Connected = New-DotIcon ([Drawing.Color]::FromArgb(34, 160, 80))
    Killed    = New-DotIcon ([Drawing.Color]::FromArgb(210, 40, 40))
    Starting  = New-DotIcon ([Drawing.Color]::FromArgb(230, 170, 20))
    Paused    = New-DotIcon ([Drawing.Color]::FromArgb(130, 130, 130))
}

$Tray = New-Object Windows.Forms.NotifyIcon
$Tray.Icon = $Icons.Starting
$Tray.Text = $AppName
$Tray.Visible = $true

function Show-Notify([string]$Title, [string]$Text, [string]$Kind = 'Info') {
    try {
        $Tray.ShowBalloonTip(6000, $Title, $Text, [Windows.Forms.ToolTipIcon]::$Kind)
        if ($Kind -eq 'Warning' -or $Kind -eq 'Error') { [Media.SystemSounds]::Exclamation.Play() }
    } catch { }
}

$Menu = New-Object Windows.Forms.ContextMenuStrip
$miOpen    = $Menu.Items.Add('')
$miOpen.Font = New-Object Drawing.Font($miOpen.Font, [Drawing.FontStyle]::Bold)
[void]$Menu.Items.Add('-')
$miStatus  = $Menu.Items.Add('...');  $miStatus.Enabled = $false
$miIp      = $Menu.Items.Add('...');  $miIp.Enabled = $false
[void]$Menu.Items.Add('-')
$miKill    = $Menu.Items.Add('')
$miUnlock  = $Menu.Items.Add('')
$miResume  = $Menu.Items.Add('')
[void]$Menu.Items.Add('-')
$miUpdate  = $Menu.Items.Add('')
$miLog     = $Menu.Items.Add('')
$miExit    = $Menu.Items.Add('')
$Tray.ContextMenuStrip = $Menu

function Set-MenuText {
    $Menu.RightToLeft = if (Test-Rtl) { 'Yes' } else { 'No' }
    $miOpen.Text = T 'm_open'; $miKill.Text = T 'm_block'; $miUnlock.Text = T 'm_unlock'
    $miResume.Text = T 'm_resume'; $miUpdate.Text = T 'b_checkupd'; $miLog.Text = T 'm_log'; $miExit.Text = T 'm_exit'
}
Set-MenuText

# The installed copy always has a task (it starts the app without a UAC prompt); autostart = the task has a logon trigger
function Test-Autostart {
    $t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    [bool]($t -and @($t.Triggers | Where-Object { $_ }).Count)
}

function Get-StateKey { if ($script:Paused) { 'Paused' } else { $script:Mode } }

function Get-StateText {
    if ($script:Paused) { return T 'st_paused' }
    if ($script:ManualBlock) { return T 'st_blocked_manual' }
    switch ($script:Mode) { 'Connected' { T 'st_connected' } 'Killed' { T 'st_blocked_vpn' } default { T 'st_starting' } }
}
$StateColor = @{
    Connected = [Drawing.Color]::FromArgb(34, 140, 70)
    Killed    = [Drawing.Color]::FromArgb(200, 40, 40)
    Starting  = [Drawing.Color]::FromArgb(200, 140, 0)
    Paused    = [Drawing.Color]::FromArgb(110, 110, 110)
}

function Update-Tray {
    $key = Get-StateKey
    $Tray.Icon = $Icons[$key]
    $label = Get-StateText
    $miStatus.Text = $label
    $ipText = 'IP: ' + $(if ($script:CurrentIP) { $script:CurrentIP } else { '-' })
    if ($script:GeoLabel) { $ipText += "  ($($script:GeoLabel))" }
    if ($script:VpnAlias) { $ipText += "  [$($script:VpnAlias)]" }
    $miIp.Text = $ipText
    $miKill.Enabled = -not $script:ManualBlock
    $miUnlock.Enabled = -not $script:Paused
    $miResume.Enabled = $script:Paused -or $script:ManualBlock -or $script:BackNotified
    $t = "$AppName - $label"
    if ($t.Length -gt 63) { $t = $t.Substring(0, 63) }
    $Tray.Text = $t
    if ($script:UI -and $script:UI.Form.Visible) { Update-ManagerStatus }
}

# ---------------------------------------------------------------- core transitions
function Invoke-Kill([string]$Key, [object[]]$Values = @()) {
    if ($script:Mode -eq 'Killed') { return }
    $Reason = T $Key @($Values | ForEach-Object { if ($_ -eq 'none') { T 'none' } else { $_ } })
    $script:KillText = @($Key, $Values)
    Write-Log "KILL: $(T-En $Key $Values)"
    try {
        Enable-Lockdown
    } catch {
        Write-Log "LOCKDOWN FAILED: $($_.Exception.Message)"
        if (((Get-Date) - $script:LastKillError).TotalSeconds -ge 30) {
            $script:LastKillError = Get-Date
            Show-Notify (T 'n_killfail') ("$Reason`n" + (T 'n_fwerr' $_.Exception.Message)) 'Error'
        }
        return
    }
    $script:Mode = 'Killed'
    $script:BackNotified = $false
    $script:State.Killed = $true; Save-State
    if ($Config.RestoreSettingsWhenDisconnected) { Restore-Geo }
    Update-Tray
    $next = if ($script:ManualBlock) { T 'n_resume' } else { T 'n_reconnect' }
    Show-Notify (T 'n_blocked') "$Reason`n$next" 'Warning'
}

function Enter-Connected([string]$ip) {
    $wasKilled = ($script:Mode -eq 'Killed')
    if (-not $Config.VpnInterfaceAlias) {
        $alias = Get-RouteAlias
        if ($alias) {
            $script:VpnAlias = $alias
            $script:State.LastVpnAlias = $alias
            $phys = @(Get-NetAdapter -Physical -ErrorAction SilentlyContinue | ForEach-Object { $_.Name })
            if ($phys -contains $alias) {
                Write-Log "WARNING: route interface '$alias' looks physical. Set VpnInterfaceAlias in config.json."
            }
        }
    }
    if ($wasKilled) { Disable-Lockdown }
    $script:Mode = 'Connected'
    if ($script:Check -ne 'c1_ip') { $script:Check = '' }
    $script:OpenOnce = $false
    $script:BackNotified = $false
    $script:Fail = 0
    $script:State.Killed = $false; Save-State
    try { Set-IPv6LeakRule } catch { Write-Log "IPv6 leak rule failed: $($_.Exception.Message)" }
    Write-Log "CONNECTED: ip=$ip interface=$($script:VpnAlias)"
    Update-Tray
    if ($wasKilled) { Show-Notify (T 'n_restored') (T 'n_restored_x' $ip) 'Info' }
    else { Show-Notify (T 'n_active') (T 'n_active_x' $ip, $script:VpnAlias) 'Info' }
    Set-GeoFromIP $ip
    Update-Tray
}

function Invoke-IpResult([string]$ip) {
    $script:LastIpCheck = Get-Date
    if ($script:Paused) { return }
    if ($ip) { $script:CurrentIP = $ip }
    $ok = [bool]$ip -and ($script:AllowedIPs -contains $ip)

    switch ($script:Mode) {
        'Killed' {
            if ($ok -and -not $script:ManualBlock) {
                if ($Config.AutoUnlockWhenVpnBack -or $script:OpenOnce) { Enter-Connected $ip }
                elseif (-not $script:BackNotified) {
                    $script:BackNotified = $true
                    Show-Notify (T 'n_restored') (T 'r_back') 'Info'
                }
            }
        }
        default {
            if ($ok) {
                $script:Fail = 0
                if ($script:Mode -ne 'Connected') { Enter-Connected $ip } else { Set-GeoFromIP $ip }
            } elseif ($ip) {
                Invoke-Kill 'r_ip' $ip
            } else {
                $script:Fail++
                if ($script:Fail -ge [int]$Config.FailuresBeforeKill) { Invoke-Kill 'r_noresp' }
            }
        }
    }
    if ($script:Check -eq 'c1_ip') { Complete-Check $ip $ok }
    Update-Tray
}

function Start-IpCheck {
    $ps = [PowerShell]::Create()
    [void]$ps.AddScript($IpCheckScript).AddArgument($IpServices)
    $script:IpJob = @{ PS = $ps; Handle = $ps.BeginInvoke() }
}

function Invoke-Tick {
    if ($script:Busy) { return }
    $script:Busy = $true
    try {
        if (((Get-Date) - $script:LastResolve).TotalMinutes -ge 10) {
            if ((Update-ServerIPs) -and $script:Mode -eq 'Killed') { Enable-Lockdown }
        }

        if ($script:IpJob -and $script:IpJob.Handle.IsCompleted) {
            $res = ''
            try { $res = [string](@($script:IpJob.PS.EndInvoke($script:IpJob.Handle)) | Select-Object -Last 1) } catch { }
            $script:IpJob.PS.Dispose()
            $script:IpJob = $null
            if (-not $script:UpdatingUntil) { Invoke-IpResult $res }
        }

        Complete-UpdateJob
        if ($script:Paused) { return }
        if ($script:UpdatingUntil) {
            if ((Get-Date) -lt $script:UpdatingUntil) { return }     # this copy is about to be replaced
            Stop-Updating 'The installer did not finish'
        }

        if ($script:Mode -eq 'Connected' -and $script:VpnAlias) {
            $route = Get-RouteAlias
            if ($route -ne $script:VpnAlias) {
                Invoke-Kill 'r_route' $(if ($route) { $route } else { 'none' })
                if ($script:Check -eq 'c1_ip') { $script:Check = 'c1_noresp'; $script:CheckTime = Get-Date }
                return
            }
        }
        if ($script:Mode -eq 'Killed') { Update-LockdownIfChanged }

        if (-not $script:IpJob -and ((Get-Date) - $script:LastIpCheck).TotalSeconds -ge [int]$Config.IpCheckSeconds) {
            Start-IpCheck
        }
        Invoke-AutoUpdateCheck
    } catch {
        Write-Log "Tick error: $_"
    } finally {
        $script:Busy = $false
    }
}

function Invoke-Cleanup {
    $Timer.Stop()
    try { Remove-AllRules } catch { Write-Log "cleanup rules: $_" }
    try { Restore-Geo } catch { Write-Log "cleanup geo: $_" }
    $script:State.Killed = $false
    Save-State
}

# ---------------------------------------------------------------- updates
# update.json comes from the newest GitHub release. Its signature must match update-key.txt, and the installer
# must match the size and SHA-256 written in update.json. Everything runs in separate runspaces.
$UpdateCheckScript = {
    param([string]$Base, [string]$KeyHex, [string]$Current)
    $ErrorActionPreference = 'Stop'
    function Get-Bytes([string]$Url, [int]$Max) {
        $q = [Net.HttpWebRequest]::Create($Url)
        $q.Proxy = $null; $q.Timeout = 15000; $q.ReadWriteTimeout = 15000; $q.UserAgent = 'VpnKillSwitch'
        $p = $q.GetResponse()
        try {
            if ($p.ResponseUri.Scheme -ne 'https' -and -not $p.ResponseUri.IsLoopback) { throw 'The server sent an insecure address' }
            $m = New-Object IO.MemoryStream; $buf = New-Object byte[] 8192; $in = $p.GetResponseStream()
            while (($n = $in.Read($buf, 0, $buf.Length)) -gt 0) { $m.Write($buf, 0, $n); if ($m.Length -gt $Max) { throw 'The answer is too large' } }
            , $m.ToArray()
        } finally { $p.Close() }
    }
    $out = @{ Status = 'failed'; Version = ''; Notes = ''; Url = ''; Size = 0; Sha256 = ''; Signed = $false; Error = '' }
    try {
        try { $data = Get-Bytes "$Base/releases/latest/download/update.json" 65536 }
        catch {
            $web = $_.Exception.GetBaseException()
            if ($web -is [Net.WebException] -and $web.Response -and [int]$web.Response.StatusCode -eq 404) { $out.Status = 'none'; return $out }
            throw
        }
        if ($KeyHex) {
            $out.Status = 'badsig'
            try { $sig = Get-Bytes "$Base/releases/latest/download/update.json.sig" 4096 }
            catch {
                $web = $_.Exception.GetBaseException()
                if ($web -is [Net.WebException] -and $web.Response -and [int]$web.Response.StatusCode -eq 404) { return $out }
                $out.Status = 'failed'; throw
            }
            $mod = New-Object byte[] ($KeyHex.Length / 2)
            for ($i = 0; $i -lt $mod.Length; $i++) { $mod[$i] = [Convert]::ToByte($KeyHex.Substring($i * 2, 2), 16) }
            $par = New-Object Security.Cryptography.RSAParameters
            $par.Modulus = $mod; $par.Exponent = [byte[]](1, 0, 1)
            $rsa = [Security.Cryptography.RSA]::Create(); $rsa.ImportParameters($par)
            if (-not $rsa.VerifyData([byte[]]$data, [byte[]]$sig, [Security.Cryptography.HashAlgorithmName]::SHA256, [Security.Cryptography.RSASignaturePadding]::Pkcs1)) { return $out }
            $out.Signed = $true
        }
        $out.Status = 'failed'
        $j = [Text.Encoding]::UTF8.GetString($data) | ConvertFrom-Json
        $f = $j.files.windows
        if ("$($j.version)" -notmatch '^\d{1,5}\.\d{1,5}\.\d{1,5}$' -or "$($f.name)" -notmatch '^[A-Za-z0-9_-][A-Za-z0-9_.-]*\.exe$' -or
            "$($f.sha256)" -notmatch '^[0-9a-f]{64}$' -or [long]$f.size -le 0 -or [long]$f.size -gt 100MB) { throw 'update.json is not valid' }
        $out.Version = [string]$j.version; $out.Notes = [string]$j.notes
        $out.Url = "$Base/releases/download/v$($j.version)/$($f.name)"; $out.Size = [long]$f.size; $out.Sha256 = [string]$f.sha256
        $out.Status = if ([version]$j.version -gt [version]$Current) { 'new' } else { 'latest' }
    } catch { $out.Error = $_.Exception.GetBaseException().Message }
    $out
}

$UpdateDownloadScript = {
    param([string]$Url, [string]$Dir, [long]$Size, [string]$Sha256)
    $ErrorActionPreference = 'Stop'
    $out = @{ Status = 'failed'; Path = ''; Error = '' }
    try {
        if (Test-Path $Dir) { Remove-Item $Dir -Recurse -Force }
        [void](New-Item -ItemType Directory -Path $Dir -Force)
        $path = Join-Path $Dir 'VpnKillSwitch-Setup.exe'
        $q = [Net.HttpWebRequest]::Create($Url)
        $q.Proxy = $null; $q.Timeout = 20000; $q.ReadWriteTimeout = 30000; $q.UserAgent = 'VpnKillSwitch'
        $p = $q.GetResponse()
        $file = [IO.File]::Create($path)
        try {
            $buf = New-Object byte[] 65536; $in = $p.GetResponseStream(); [long]$sum = 0
            while (($n = $in.Read($buf, 0, $buf.Length)) -gt 0) { $sum += $n; if ($sum -gt $Size) { break }; $file.Write($buf, 0, $n) }
        } finally { $file.Close(); $p.Close() }
        $sha = [Security.Cryptography.SHA256]::Create(); $file = [IO.File]::OpenRead($path)
        try { $hash = -join ($sha.ComputeHash($file) | ForEach-Object { $_.ToString('x2') }) } finally { $file.Close() }
        if ($sum -ne $Size -or $hash -ne $Sha256) { Remove-Item $path -Force; $out.Status = 'badfile'; return $out }
        $out.Status = 'ready'; $out.Path = $path
    } catch { $out.Error = $_.Exception.GetBaseException().Message }
    $out
}

function Start-UpdateJob([string]$Kind, [scriptblock]$Script, [object[]]$Arguments) {
    $ps = [PowerShell]::Create()
    [void]$ps.AddScript($Script)
    foreach ($a in $Arguments) { [void]$ps.AddArgument($a) }
    $script:UpdJob = @{ Kind = $Kind; PS = $ps; Handle = $ps.BeginInvoke() }
}

function Set-UpdateState([string]$State, [string]$ErrorText = '') {
    $script:Upd.State = $State
    $script:Upd.Error = $ErrorText
    if ($script:UI) { Update-SupportPage }
}

# Only through the verified VPN, so GitHub never sees the real IP
function Start-UpdateCheck([bool]$ByUser) {
    if ($script:UpdJob -or -not $ProjectUrl -or $script:Upd.State -eq 'install') { return }
    if ($script:Mode -ne 'Connected' -or $script:Paused) {
        if ($ByUser) { Set-UpdateState 'needvpn' }
        return
    }
    $script:LastUpdateTry = Get-Date
    Set-UpdateState 'checking'
    Start-UpdateJob 'check' $UpdateCheckScript @($UpdateSource, $UpdateKey, $Version)
}

function Test-CanInstall { [bool]($Installed -and $script:Upd.Info -and $script:Upd.Info.Signed) }

function Start-UpdateInstall {
    if ($script:UpdJob -or -not $script:Upd.Info) { return }
    if (-not (Test-CanInstall)) { Open-Url "$ProjectUrl/releases/latest"; return }
    if ($script:Mode -ne 'Connected' -or $script:Paused) { Set-UpdateState 'needvpn'; return }
    Set-UpdateState 'download'
    $i = $script:Upd.Info
    Start-UpdateJob 'download' $UpdateDownloadScript @($i.Url, $UpdateDir, $i.Size, $i.Sha256)
}

# Everything outside the VPN is blocked first, so nothing leaks while the app is replaced. The new copy finds
# State.Killed and opens the internet after it has checked the VPN.
function Start-Installer([string]$Path) {
    try {
        Enable-Lockdown
        $script:State.Killed = $true; Save-State
        # A task of its own: the installer must survive when this app is stopped
        $main = Get-ScheduledTask -TaskName $TaskName
        $action = New-ScheduledTaskAction -Execute $Path -Argument '/S /UPDATE'
        $set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
        Register-ScheduledTask -TaskName $UpdateTask -Action $action -Principal $main.Principal -Settings $set -Force | Out-Null
        Start-ScheduledTask -TaskName $UpdateTask
        $script:UpdatingUntil = (Get-Date).AddSeconds(120)
        Write-Log "Installing update $($script:Upd.Info.Version)"
        Set-UpdateState 'install'
    } catch { Stop-Updating $_.Exception.Message }
}

# The installer did not replace this copy: go back to normal work
function Stop-Updating([string]$Reason) {
    Write-Log "UPDATE FAILED: $Reason"
    $script:UpdatingUntil = $null
    $script:Mode = 'Killed'          # opens by itself after the next IP check
    $script:OpenOnce = $true
    $script:LastIpCheck = [DateTime]::MinValue
    Set-UpdateState 'failed' $Reason
}

function Complete-UpdateJob {
    $job = $script:UpdJob
    if (-not $job -or -not $job.Handle.IsCompleted) { return }
    $script:UpdJob = $null
    try { $res = @($job.PS.EndInvoke($job.Handle)) | Select-Object -Last 1 } catch { $res = @{ Status = 'failed'; Error = $_.Exception.Message } }
    $job.PS.Dispose()
    if (-not $res) { $res = @{ Status = 'failed'; Error = '' } }
    if ($res.Error) { Write-Log "Update $($job.Kind): $($res.Error)" }

    if ($job.Kind -eq 'download') {
        if ($res.Status -eq 'ready') {
            if ($script:Mode -eq 'Connected' -and -not $script:Paused) { Start-Installer $res.Path } else { Set-UpdateState 'needvpn' }
        } else { Set-UpdateState $res.Status $res.Error }
        return
    }
    if ($res.Status -in 'new', 'latest', 'none') { $script:State.LastUpdateCheck = (Get-Date).ToUniversalTime().ToString('o'); Save-State }
    $script:Upd.Info = if ($res.Status -eq 'new') { $res } else { $null }
    Set-UpdateState $res.Status $res.Error
    if ($res.Status -eq 'new') {
        Write-Log "Update available: $($res.Version)"
        if ($Config.AutoInstallUpdates -and (Test-CanInstall)) { Start-UpdateInstall }
        elseif ($script:State.NotifiedVersion -ne $res.Version) {
            $script:State.NotifiedVersion = $res.Version; Save-State
            Show-Notify (T 'n_newver') (Get-UpdateText) 'Info'
        }
    }
}

function Get-LastUpdateCheck {
    $d = [DateTime]::MinValue
    if ($script:State.LastUpdateCheck) {
        try { $d = if ($script:State.LastUpdateCheck -is [DateTime]) { $script:State.LastUpdateCheck.ToLocalTime() } else { [DateTime]::Parse($script:State.LastUpdateCheck, [Globalization.CultureInfo]::InvariantCulture, 'RoundtripKind').ToLocalTime() } } catch { }
    }
    $d
}

function Invoke-AutoUpdateCheck {
    if (-not $Config.CheckUpdates -or $script:UpdJob -or $script:Mode -ne 'Connected') { return }
    $now = Get-Date
    if (($now - (Get-LastUpdateCheck)).TotalHours -lt 24 -or ($now - $script:LastUpdateTry).TotalMinutes -lt 60) { return }
    Start-UpdateCheck $false
}

# 1.1.0 -> 1.1.1 is a patch, everything else an update
function Get-UpdateText {
    $u = $script:Upd
    switch ($u.State) {
        'new' {
            $a = [version]$Version; $b = [version]$u.Info.Version
            T $(if ($a.Major -eq $b.Major -and $a.Minor -eq $b.Minor) { 'u_patch' } else { 'u_new' }) $u.Info.Version
        }
        'failed' { T 'u_failed' $u.Error }
        default { T "u_$($u.State)" }
    }
}

# ---------------------------------------------------------------- actions (shared by tray menu and control panel)
# Through Explorer, so the browser does not get administrator rights
function Open-Url([string]$Url) {
    if ($Url -like 'https://github.com/*') { Start-Process -FilePath (Join-Path $env:SystemRoot 'explorer.exe') -ArgumentList "`"$Url`"" }
}

function Invoke-ManualKill {
    $script:Check = ''
    $script:Paused = $false
    $script:ManualBlock = $true
    if ($script:Mode -eq 'Killed') { Enable-Lockdown } else { Invoke-Kill 'r_manual' }
    Update-Tray
}

function Invoke-ManualUnlock {
    $script:Check = ''
    $script:Paused = $true
    $script:ManualBlock = $false
    Remove-AllRules
    if ($Config.RestoreSettingsWhenDisconnected) { Restore-Geo }
    $script:Mode = 'Starting'
    $script:State.Killed = $false; Save-State
    Write-Log 'Manual unlock + pause'
    Update-Tray
    Show-Notify (T 'n_paused') (T 'n_paused_x') 'Warning'
}

function Invoke-Resume {
    $script:Check = ''
    $script:Paused = $false
    if ($script:Mode -eq 'Killed') {
        # Stay blocked until the next IP check confirms the VPN, then open
        $script:ManualBlock = $false
        $script:BackNotified = $false
        $script:OpenOnce = $true
        Enable-Lockdown
    } else { $script:Mode = 'Starting' }
    $script:Fail = 0
    $script:LastIpCheck = [DateTime]::MinValue
    Write-Log 'Monitoring resumed'
    Update-Tray
    Invoke-Tick
}

# "Check now": the IP comes first. Only when it is allowed are the real time zone and region compared with it.
function Invoke-CheckNow {
    if ($script:Paused -or $script:ManualBlock) { $script:Check = 'c1_closed'; $script:CheckTime = Get-Date; Update-Tray; return }
    $script:Check = 'c1_ip'
    $script:CheckIp = ''
    $script:LastIpCheck = [DateTime]::MinValue
    Update-Tray
    Invoke-Tick                          # looks at the traffic route at once and starts the IP check
}

function Complete-Check([string]$ip, [bool]$ok) {
    $script:CheckIp = $ip
    $script:CheckTime = Get-Date
    if (-not $ip) { $script:Check = 'c1_noresp'; return }
    if (-not $ok) { $script:Check = 'c1_badip'; return }
    if ($script:Mode -ne 'Connected') { $script:Check = 'c1_iponly'; return }
    if (-not ($Config.SyncTimeZone -or $Config.SyncHomeLocation)) { $script:Check = 'c1_iponly'; return }
    $before = Get-GeoMatch
    if (-not $before.Known) {            # the location may not have been found before: try again
        $script:AppliedGeoIp = $null
        Set-GeoFromIP $ip
        $before = Get-GeoMatch
        if (-not $before.Known) { $script:Check = 'c1_nogeo'; return }
    }
    if ($before.Zone -and $before.Region) { $script:Check = 'c1_ok'; return }
    Write-Log 'Check: time zone or region did not match the IP, setting them again'
    $script:AppliedGeoIp = $null
    Set-GeoFromIP $ip
    $after = Get-GeoMatch
    $script:Check = if ($after.Zone -and $after.Region) { 'c1_fixed' } else { 'k_wrong' }
}

# Compares the real Windows settings with the location of the current IP. A setting that is not synchronised counts as fine.
function Get-GeoMatch {
    $m = @{ Known = $false; Zone = $true; Region = $true; City = ''; Country = '' }
    $ip = $script:CurrentIP
    if (-not $ip -or -not $script:GeoCache.ContainsKey($ip)) { return $m }
    $geo = $script:GeoCache[$ip]
    $m.Known = $true
    $m.Country = [string]$geo.Country
    $m.City = (([string]$geo.TimeZone) -split '/')[-1].Replace('_', ' ')
    if ($Config.SyncTimeZone) {
        $want = Convert-IanaToWindows $geo.TimeZone $geo.Offset
        if ($want) { $m.Zone = (Get-TimeZone).Id -eq $want }
    }
    if ($Config.SyncHomeLocation -and $geo.CountryCode) {
        try { $m.Region = (Get-WinHomeLocation).GeoId -eq (New-Object Globalization.RegionInfo $geo.CountryCode).GeoId } catch { }
    }
    $m
}

function Get-GeoFlags { '{0}{1}{2}{3}' -f $Config.SyncTimeZone, $Config.SyncHomeLocation, $Config.DisableLocationServiceOnVpn, $Config.RestoreSettingsWhenDisconnected }

# Re-read config.json and apply it to the running app
function Invoke-ApplyConfig {
    $geoBefore = Get-GeoFlags
    $script:Config = Read-Config
    if ($Config.VpnInterfaceAlias) {
        $script:VpnAlias = [string]$Config.VpnInterfaceAlias
    } elseif ($script:Mode -eq 'Connected') {
        $a = Get-RouteAlias
        if ($a) { $script:VpnAlias = $a }
    }
    [void](Update-ServerIPs)
    if ($script:Mode -eq 'Killed') { Enable-Lockdown }
    elseif ($script:Mode -eq 'Connected' -and -not $script:Paused) {
        Remove-KsRules 'VpnKillSwitch-V6Leak'
        try { Set-IPv6LeakRule } catch { Write-Log "IPv6 leak rule failed: $($_.Exception.Message)" }
    }
    if ($geoBefore -ne (Get-GeoFlags)) {
        Restore-Geo                       # re-applied with the new options on the next check
    }
    $script:AppliedGeoIp = $null
    $Timer.Interval = [Math]::Max(1, [int]$Config.RouteCheckSeconds) * 1000
    $script:LastIpCheck = [DateTime]::MinValue
    Write-Log ("Config applied. Allowed={0} Ports={1} Adapter={2}" -f ($script:AllowedIPs -join ','), $Config.VpnServerPorts, $script:VpnAlias)
    Update-Tray
}

function Set-Autostart([bool]$On) {
    if ($On -eq (Test-Autostart)) { return }
    if ($Installed) {
        & (Join-Path $Root 'Setup.ps1') -Action Task -AtLogon:$On
        return
    }
    if (-not $On) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        return
    }
    $user = "$env:USERDOMAIN\$env:USERNAME"
    $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$PSCommandPath`""
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Highest
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero)
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null
}

function Open-Log { if (Test-Path $LogPath) { Start-Process notepad.exe -ArgumentList "`"$LogPath`"" } }

function Invoke-Exit {
    if ((Show-Box (T 'q_exit') 'YesNo' 'Warning') -ne 'Yes') { return }
    Invoke-Cleanup
    Write-Log 'Exit'
    $script:Exiting = $true
    if ($script:UI) { $script:UI.Form.Close() }
    $Tray.Visible = $false
    [Windows.Forms.Application]::Exit()
}

# ---------------------------------------------------------------- control panel window
function New-Button([string]$Key) {
    $b = New-Object Windows.Forms.Button
    $b.Text = T $Key
    $b.UseMnemonic = $false
    $b
}

function New-ManagerForm {
    $script:UI = @{ Status = @{} }
    $f = New-Object Windows.Forms.Form
    $script:UI.Form = $f
    $f.Text = "$AppName - $(T 'panel')"
    $donateHeight = if ($Donate.Count) { 72 + 30 * $Donate.Count } else { 0 }
    $pageHeight = [Math]::Max(446, 270 + $donateHeight)
    $f.ClientSize = New-Object Drawing.Size(760, ($pageHeight + 64))
    $f.BackColor = [KsDraw]::Page
    $f.FormBorderStyle = 'FixedSingle'
    $f.MaximizeBox = $false
    $f.StartPosition = 'CenterScreen'
    $f.Font = New-Object Drawing.Font('Segoe UI', 9)
    $f.Icon = $Icons.Starting
    if (Test-Rtl) { $f.RightToLeft = 'Yes' }

    # --- language
    $script:UI.Language = Add-Ctl $f (New-LangBox) 560 14 130 24
    $script:UI.Language.AccessibleName = T 'language'
    $script:UI.Title = Add-Ctl $f (New-Lbl $AppName) 22 16 300 24
    $script:UI.Title.Font = New-Object Drawing.Font('Segoe UI', 10, [Drawing.FontStyle]::Bold)
    $script:UI.BtnGear = Add-Ctl $f (New-Object Windows.Forms.Button) 700 8 44 36
    $script:UI.BtnGear.FlatStyle = 'Flat'; $script:UI.BtnGear.FlatAppearance.BorderSize = 0
    $script:UI.BtnGear.AccessibleName = T 'g_settings'
    $script:UI.BtnGear.add_Paint({ param($c, $e) Show-GearIcon $c $e.Graphics })
    $script:UI.BtnBack = Add-Ctl $f (New-Button 'b_back') 10 11 86 30

    # --- pages
    $script:UI.Pages = @{}; $script:UI.Tabs = @{}
    $x = 104
    foreach ($p in @(@('home', '', 0), @('settings', 'g_settings', 104), @('status', 'g_details', 114), @('support', 't_support', 218))) {
        $page = Add-Ctl $f (New-Object Windows.Forms.Panel) 10 54 740 $pageHeight
        $page.Visible = $false
        $script:UI.Pages[$p[0]] = $page
        if (-not $p[1]) { continue }
        $tab = Add-Ctl $f (New-Object Windows.Forms.RadioButton) $x 11 $p[2] 30
        $tab.Appearance = 'Button'; $tab.TextAlign = 'MiddleCenter'; $tab.UseMnemonic = $false
        $tab.Text = T $p[1]; $tab.Tag = $p[0]
        $tab.add_CheckedChanged({ param($c, $e) if ($c.Checked) { Show-Page $c.Tag } })
        $script:UI.Tabs[$p[0]] = $tab
        $x += $p[2] + 4
    }

    # --- home
    $hm = $script:UI.Pages.home
    $script:UI.Route = Add-Ctl $hm (New-Object KsRoute) 0 4 740 180
    $script:UI.BtnMain = Add-Ctl $script:UI.Route (New-Object KsShield) 281 1 178 178
    $script:UI.BtnMain.Font = New-Object Drawing.Font('Segoe UI', 10, [Drawing.FontStyle]::Bold)
    $script:UI.Headline = Add-Ctl $hm (New-Lbl '') 10 194 720 46
    $script:UI.Headline.Font = New-Object Drawing.Font('Segoe UI', 21, [Drawing.FontStyle]::Bold)
    $script:UI.Headline.TextAlign = 'MiddleCenter'
    $script:UI.Detail = Add-Ctl $hm (New-Lbl '') 10 242 720 42
    $script:UI.Detail.AutoEllipsis = $false
    $script:UI.Detail.Font = New-Object Drawing.Font('Segoe UI', 10.5)
    $script:UI.Detail.TextAlign = 'TopCenter'; $script:UI.Detail.ForeColor = [Drawing.Color]::FromArgb(70, 84, 95)
    $script:UI.Tiles = @{}
    $x = 14
    foreach ($k in 'f_ip', 'f_tz', 'f_region') {
        $tile = Add-Ctl $hm (New-Object KsTile) $x 296 230 70
        $tile.Text = T $k
        $script:UI.Tiles[$k] = $tile
        $x += 241
    }
    $script:UI.CheckText = Add-Ctl $hm (New-Lbl '') 14 382 520 40
    $script:UI.CheckText.AutoEllipsis = $false; $script:UI.CheckText.TextAlign = 'MiddleLeft'
    $script:UI.BtnCheck = Add-Ctl $hm (New-Button 'b_check') 552 382 174 42
    $script:UI.BtnCheck.FlatStyle = 'Flat'; $script:UI.BtnCheck.FlatAppearance.BorderSize = 0
    $script:UI.BtnCheck.BackColor = [Drawing.Color]::FromArgb(29, 79, 134); $script:UI.BtnCheck.ForeColor = [Drawing.Color]::White
    $script:UI.BtnCheck.Font = New-Object Drawing.Font('Segoe UI', 10, [Drawing.FontStyle]::Bold)

    # --- details
    $gs = Add-Ctl $script:UI.Pages.status (New-Object Windows.Forms.GroupBox) 0 0 740 262
    $gs.Text = T 'g_details'
    $rows = 'f_state', 'f_ip', 'f_allowed', 'f_adapter', 'f_route', 'f_location', 'f_tz', 'f_region', 'f_locsvc', 'f_last'
    for ($i = 0; $i -lt $rows.Count; $i++) {
        $y = 24 + $i * 23
        $cap = Add-Ctl $gs (New-Lbl ((T $rows[$i]) + ":")) 12 $y 178 20
        $cap.ForeColor = [Drawing.Color]::DimGray
        $script:UI.Status[$rows[$i]] = Add-Ctl $gs (New-Lbl "-") 194 $y 534 20
    }
    $script:UI.Status['f_state'].Font = New-Object Drawing.Font('Segoe UI', 10, [Drawing.FontStyle]::Bold)

    # --- actions
    $ga = Add-Ctl $script:UI.Pages.status (New-Object Windows.Forms.GroupBox) 0 272 740 62
    $ga.Text = T 'g_conn'
    $script:UI.BtnUnlock = Add-Ctl $ga (New-Button 'm_unlock') 12 22 196 30
    $script:UI.BtnResume = Add-Ctl $ga (New-Button 'm_resume') 214 22 174 30
    $script:UI.BtnLog    = Add-Ctl $ga (New-Button 'm_log') 394 22 164 30
    $script:UI.BtnExit   = Add-Ctl $ga (New-Button 'b_exit') 564 22 164 30

    # --- settings
    $gc = Add-Ctl $script:UI.Pages.settings (New-Object Windows.Forms.GroupBox) 0 0 740 366
    $gc.Text = T 'g_settings'
    [void](Add-Ctl $gc (New-Lbl (T 'l_servers')) 12 20 350 18)
    $script:UI.Servers = Add-Ctl $gc (New-Object Windows.Forms.TextBox) 12 40 350 80
    [void](Add-Ctl $gc (New-Lbl (T 'l_ips')) 378 20 350 18)
    $script:UI.Ips = Add-Ctl $gc (New-Object Windows.Forms.TextBox) 378 40 350 80
    foreach ($t in $script:UI.Servers, $script:UI.Ips) { $t.Multiline = $true; $t.ScrollBars = 'Vertical'; $t.AcceptsReturn = $true; $t.RightToLeft = 'No' }
    $script:UI.BtnAddIp = Add-Ctl $gc (New-Button 'b_addip') 378 125 200 26

    [void](Add-Ctl $gc (New-Lbl (T 'l_ports')) 12 158 350 18)
    $script:UI.Ports = Add-Ctl $gc (New-Object Windows.Forms.TextBox) 12 178 350 24
    $script:UI.Ports.RightToLeft = 'No'
    $hint = Add-Ctl $gc (New-Lbl (T 'l_ports_hint')) 12 204 350 18
    $hint.ForeColor = [Drawing.Color]::DimGray
    [void](Add-Ctl $gc (New-Lbl (T 'l_iface')) 378 158 350 18)
    $script:UI.Adapter = Add-Ctl $gc (New-Object Windows.Forms.ComboBox) 378 178 350 24
    $script:UI.Adapter.DropDownStyle = 'DropDownList'

    $checks = @(
        @('AutoUnlockWhenVpnBack', 12, 232), @('AllowLan', 12, 256), @('BlockIPv6Leak', 12, 280), @('Autostart', 12, 304),
        @('SyncTimeZone', 378, 232), @('SyncHomeLocation', 378, 256), @('DisableLocationServiceOnVpn', 378, 280), @('RestoreSettingsWhenDisconnected', 378, 304)
    )
    $script:UI.Checks = @{}
    foreach ($c in $checks) {
        $cb = Add-Ctl $gc (New-Object Windows.Forms.CheckBox) $c[1] $c[2] 356 22
        $cb.Text = T "c_$($c[0])"
        $cb.UseMnemonic = $false
        $script:UI.Checks[$c[0]] = $cb
    }
    $script:UI.BtnReset = Add-Ctl $gc (New-Button 'b_undo') 378 331 160 28
    $script:UI.BtnSave = Add-Ctl $gc (New-Button 'b_save') 544 331 184 28
    $script:UI.BtnSave.Font = New-Object Drawing.Font('Segoe UI', 9, [Drawing.FontStyle]::Bold)

    # --- new update
    $sp = $script:UI.Pages.support
    $gu = Add-Ctl $sp (New-Object Windows.Forms.GroupBox) 0 0 740 198
    $gu.Text = T 'g_update'
    [void](Add-Ctl $gu (New-Lbl (T 'u_version' $Version)) 12 22 350 20)
    $script:UI.UpdLast = Add-Ctl $gu (New-Lbl '') 378 22 350 20
    $script:UI.UpdState = Add-Ctl $gu (New-Lbl '') 12 46 716 22
    $script:UI.UpdState.Font = New-Object Drawing.Font('Segoe UI', 10, [Drawing.FontStyle]::Bold)
    $script:UI.UpdNotes = Add-Ctl $gu (New-Object Windows.Forms.TextBox) 12 72 716 56
    $script:UI.UpdNotes.Multiline = $true; $script:UI.UpdNotes.ReadOnly = $true; $script:UI.UpdNotes.ScrollBars = 'Vertical'
    $script:UI.UpdNotes.RightToLeft = 'No'; $script:UI.UpdNotes.AccessibleName = T 'u_notes'
    $script:UI.UpdChecks = @{}
    foreach ($c in @(@('CheckUpdates', 12), @('AutoInstallUpdates', 378))) {
        $cb = Add-Ctl $gu (New-Object Windows.Forms.CheckBox) $c[1] 134 356 22
        $cb.Text = T "c_$($c[0])"; $cb.UseMnemonic = $false; $cb.Tag = $c[0]
        $cb.Checked = [bool]$Config[$c[0]]
        $cb.add_Click({ param($c, $e) $Config[$c.Tag] = $c.Checked; Save-Config })
        $script:UI.UpdChecks[$c[0]] = $cb
    }
    $script:UI.UpdChecks.AutoInstallUpdates.Enabled = [bool]($Installed -and $UpdateKey)
    $script:UI.BtnUpdCheck = Add-Ctl $gu (New-Button 'b_checkupd') 12 162 190 28
    $script:UI.BtnInstall  = Add-Ctl $gu (New-Button 'b_install') 208 162 160 28
    $script:UI.BtnDownload = Add-Ctl $gu (New-Button 'b_download') 374 162 170 28

    # --- project
    $gp = Add-Ctl $sp (New-Object Windows.Forms.GroupBox) 0 204 740 60
    $gp.Text = T 'g_project'
    [void](Add-Ctl $gp (New-Lbl (T 'p_text')) 12 26 360 20)
    $script:UI.BtnProject = Add-Ctl $gp (New-Button 'b_project') 378 21 170 28
    $script:UI.BtnBug     = Add-Ctl $gp (New-Button 'b_bug') 554 21 174 28

    # --- donate (hidden while project.json has no address)
    if ($Donate.Count) {
        $gd = Add-Ctl $sp (New-Object Windows.Forms.GroupBox) 0 270 740 ($donateHeight)
        $gd.Text = T 'g_donate'
        [void](Add-Ctl $gd (New-Lbl (T 'd_text')) 12 20 716 20)
        $y = 42
        $script:UI.CopyButtons = @()
        foreach ($d in $Donate) {
            [void](Add-Ctl $gd (New-Lbl ([string]$d.name)) 12 ($y + 4) 130 20)
            $tb = Add-Ctl $gd (New-Object Windows.Forms.TextBox) 148 $y 454 24
            $tb.ReadOnly = $true; $tb.RightToLeft = 'No'; $tb.Text = [string]$d.address
            $cp = Add-Ctl $gd (New-Button 'b_copy') 608 ($y - 1) 120 26
            $cp.Tag = [string]$d.address
            $cp.add_Click({ param($c, $e) [Windows.Forms.Clipboard]::SetText($c.Tag); $c.Text = T 'd_copied' })
            $script:UI.CopyButtons += $cp
            $y += 30
        }
        $w = Add-Ctl $gd (New-Lbl (T 'd_warn')) 12 $y 716 20
        $w.ForeColor = [Drawing.Color]::DimGray
    }

    # --- events (handlers must use $script:UI: this function's variables are gone when they run)
    $script:UI.BtnMain.add_Click({ Invoke-MainButton })
    $script:UI.BtnGear.add_Click({ Show-Page $(if ($script:Upd.Info) { 'support' } else { 'settings' }) })
    $script:UI.BtnBack.add_Click({ Show-Page 'home' })
    $script:UI.BtnUnlock.add_Click({ Invoke-ManualUnlock })
    $script:UI.BtnResume.add_Click({ Invoke-Resume })
    $script:UI.BtnCheck.add_Click({ Invoke-CheckNow; Update-ManagerStatus })
    $script:UI.BtnAddIp.add_Click({ Add-CurrentIpToForm })
    $script:UI.BtnSave.add_Click({ Save-ManagerSettings })
    $script:UI.BtnReset.add_Click({ Import-ManagerSettings })
    $script:UI.BtnLog.add_Click({ Open-Log })
    $script:UI.BtnUpdCheck.add_Click({ Start-UpdateCheck $true })
    $script:UI.BtnInstall.add_Click({ Start-UpdateInstall })
    $script:UI.BtnDownload.add_Click({ Open-Url "$ProjectUrl/releases/latest" })
    $script:UI.BtnProject.add_Click({ Open-Url $ProjectUrl })
    $script:UI.BtnBug.add_Click({ Open-Url "$ProjectUrl/issues" })
    $script:UI.BtnExit.add_Click({ Invoke-Exit })
    $script:UI.Language.add_SelectedIndexChanged({ $script:NewLang = Get-LangCode ([string]$script:UI.Language.SelectedItem) })
    $f.add_FormClosing({
        param($s, $e)
        if (-not $script:Exiting) { $e.Cancel = $true; $script:UI.Form.Hide() }
    })

    $script:UI.Refresh = New-Object Windows.Forms.Timer
    $script:UI.Refresh.Interval = 1500
    $script:UI.Refresh.add_Tick({ if ($script:UI.Form.Visible) { Update-ManagerStatus } })
    $script:UI.Refresh.Start()
    Update-SupportPage
    Show-Page 'home'
}

function Show-Page([string]$Name) {
    $script:UI.Page = $Name
    foreach ($k in @($script:UI.Pages.Keys)) { $script:UI.Pages[$k].Visible = ($k -eq $Name) }
    $home_ = $Name -eq 'home'
    $script:UI.Title.Visible = $home_; $script:UI.BtnGear.Visible = $home_
    $script:UI.BtnBack.Visible = -not $home_
    foreach ($k in @($script:UI.Tabs.Keys)) {
        $script:UI.Tabs[$k].Visible = -not $home_
        if ($home_) { $script:UI.Tabs[$k].Checked = $false }
    }
    if (-not $home_ -and -not $script:UI.Tabs[$Name].Checked) { $script:UI.Tabs[$Name].Checked = $true }
}

# Two sliders, with a dot when an update is waiting
function Show-GearIcon($Button, $g) {
    $g.SmoothingMode = 'AntiAlias'
    $x = [int]($Button.Width / 2) - 11; $y = [int]($Button.Height / 2)
    $p = [KsDraw]::RoundPen([KsDraw]::Dark, 2)
    $g.DrawLine($p, $x, $y - 5, $x + 11, $y - 5); $g.DrawEllipse($p, $x + 12, $y - 8, 6, 6); $g.DrawLine($p, $x + 19, $y - 5, $x + 22, $y - 5)
    $g.DrawLine($p, $x, $y + 6, $x + 3, $y + 6); $g.DrawEllipse($p, $x + 4, $y + 3, 6, 6); $g.DrawLine($p, $x + 11, $y + 6, $x + 22, $y + 6)
    $p.Dispose()
    if ($script:Upd.Info) {
        $b = New-Object Drawing.SolidBrush ([Drawing.Color]::FromArgb(194, 87, 12))
        $g.FillEllipse($b, $x + 21, $y - 15, 9, 9); $b.Dispose()
    }
}

# What the big button does depends on the state it shows
function Invoke-MainButton {
    if ($script:Paused -or $script:ManualBlock -or $script:BackNotified) { Invoke-Resume }
    elseif ($script:Mode -eq 'Connected') { Invoke-ManualKill }
    else { Invoke-CheckNow }
}

function Update-HomePage {
    $ui = $script:UI
    $green = [Drawing.Color]::FromArgb(11, 107, 85); $red = [Drawing.Color]::FromArgb(168, 50, 15); $grey = [Drawing.Color]::FromArgb(85, 99, 109)
    $on = $script:Mode -eq 'Connected' -and -not $script:Paused
    $m = Get-GeoMatch
    if ($script:Paused) { $tone = $grey; $mark = 'pause'; $press = 'p_resume'; $head = T 'h_paused'; $text = T 'h_paused_x' }
    elseif ($script:ManualBlock) { $tone = $red; $mark = 'x'; $press = 'p_open'; $head = T 'st_blocked'; $text = T 'h_manual_x' }
    elseif ($on) { $tone = $green; $mark = 'ok'; $press = 'p_block'; $head = T 'h_on'; $text = $(if ($m.Country) { T 'h_on_x' $m.Country } else { T 'h_on_0' }) }
    elseif ($script:Mode -eq 'Killed') {
        $tone = $red; $mark = 'x'; $head = T 'st_blocked'
        if ($script:BackNotified) { $press = 'p_open'; $text = T 'r_back' }
        else {
            $press = 'p_wait'; $text = T 'n_reconnect'
            if ($script:KillText) { $text = (T $script:KillText[0] @($script:KillText[1] | ForEach-Object { if ($_ -eq 'none') { T 'none' } else { $_ } })) + "`n" + $text }
        }
    }
    else { $tone = $grey; $mark = ''; $press = 'k_wait'; $head = T 'st_starting'; $text = '' }
    $halo = [Drawing.Color]::FromArgb([int](255 - (255 - $tone.R) * 0.27), [int](255 - (255 - $tone.G) * 0.27), [int](255 - (255 - $tone.B) * 0.27))
    $b = $ui.BtnMain; $b.Tone = $tone; $b.Halo = $halo; $b.Mark = $mark; $b.Text = T $press; $b.AccessibleName = (T $press) + '. ' + $head
    $ui.Route.Tone = $tone; $ui.Route.Open = $on -or $script:Paused
    $ui.Headline.Text = $head; $ui.Headline.ForeColor = $tone; $ui.Detail.Text = $text

    $line = [KsDraw]::Line; $okEdge = [Drawing.Color]::FromArgb(169, 211, 198); $badEdge = [Drawing.Color]::FromArgb(217, 102, 58); $blue = [Drawing.Color]::FromArgb(29, 79, 134)
    $checking = $script:Check -eq 'c1_ip'
    $ip = $script:CurrentIP
    $tile = $ui.Tiles.f_ip
    $tile.Value = $(if ($ip -and -not $script:ManualBlock) { $ip } else { '-' })
    if ($checking) { $n = 'k_wait'; $c = $blue; $e = $blue }
    elseif ($script:Paused -or $script:ManualBlock -or -not $ip) { $n = ''; $c = $grey; $e = $line }
    elseif ($script:AllowedIPs -contains $ip) { $n = 'k_allowed'; $c = $green; $e = $okEdge }
    else { $n = 'k_notallowed'; $c = $red; $e = $badEdge }
    $tile.Note = $(if ($n) { T $n } else { '' }); $tile.NoteColor = $c; $tile.Edge = $e

    $zone = Get-TimeZone
    $o = $zone.GetUtcOffset([DateTime]::UtcNow)
    $city = $(if ($on -and $m.Known -and $m.Zone -and $Config.SyncTimeZone) { $m.City } else { (($zone.DisplayName -replace '^\(.*?\)\s*', '') -split ',')[0] })
    $ui.Tiles.f_tz.Value = '{0} (UTC{1}{2}:{3:00})' -f $city, $(if ($o.Ticks -lt 0) { '-' } else { '+' }), [Math]::Abs($o.Hours), [Math]::Abs($o.Minutes)
    $region = ''
    try { $region = [string](Get-WinHomeLocation).HomeLocation } catch { }
    $ui.Tiles.f_region.Value = $(if ($region) { $region } else { '-' })
    foreach ($q in @(@('f_tz', $m.Zone, $Config.SyncTimeZone), @('f_region', $m.Region, $Config.SyncHomeLocation))) {
        $tile = $ui.Tiles[$q[0]]
        if ($checking) { $n = ''; $c = $grey; $e = $line }
        elseif (-not $on -or -not $q[2]) { $n = 'k_own'; $c = $grey; $e = $line }
        elseif (-not $m.Known) { $n = ''; $c = $grey; $e = $line }
        elseif ($q[1]) { $n = 'k_match'; $c = $green; $e = $okEdge }
        else { $n = 'k_wrong'; $c = $red; $e = $badEdge }
        $tile.Note = $(if ($n) { T $n } else { '' }); $tile.NoteColor = $c; $tile.Edge = $e
    }

    # An old result must not stand next to newer facts
    if ($script:Check -and -not $checking -and ((((Get-Date) - $script:CheckTime).Duration().TotalSeconds -gt 60) -or
        ($script:Check -in 'c1_ok', 'c1_fixed' -and -not ($on -and $m.Zone -and $m.Region)))) { $script:Check = '' }
    $ui.CheckText.Text = $(
        if ($script:Check -eq 'c1_badip') { T 'c1_badip' $script:CheckIp }
        elseif ($script:Check) { T $script:Check }
        elseif ($script:LastIpCheck -gt [DateTime]::MinValue) { T 'u_last' $script:LastIpCheck.ToString('HH:mm:ss') }
        else { '' })
    $ui.BtnCheck.Enabled = -not $checking
    $ui.BtnGear.Invalidate()
}

function Update-SupportPage {
    $ui = $script:UI; $u = $script:Upd
    $last = Get-LastUpdateCheck
    $ui.UpdLast.Text = T 'u_last' $(if ($last -gt [DateTime]::MinValue) { $last.ToString('yyyy-MM-dd HH:mm') } else { '-' })
    $ui.UpdState.Text = Get-UpdateText
    $ui.UpdState.ForeColor = $(if ($u.State -in 'failed', 'badsig', 'badfile', 'needvpn') { $StateColor.Killed } elseif ($u.State -in 'new', 'latest') { $StateColor.Connected } else { $StateColor.Paused })
    $ui.UpdNotes.Text = $(if ($u.Info) { ([string]$u.Info.Notes) -replace "`r?`n", "`r`n" } else { '' })
    $busy = $u.State -in 'checking', 'download', 'install'
    $ui.BtnUpdCheck.Enabled = -not $busy -and [bool]$ProjectUrl
    $ui.BtnInstall.Enabled = -not $busy -and (Test-CanInstall)
    $ui.BtnDownload.Enabled = [bool]$ProjectUrl
    $ui.Tabs.support.Text = (T 't_support') + $(if ($u.Info) { ' (1)' } else { '' })
}

# Rebuild the window in the new language. Runs from a timer, not from the event of a control that is about to go away.
function Switch-Language([string]$Code) {
    if ($Code -eq $script:LangCode) { return }
    $old = $script:UI
    $kept = @{ Servers = $old.Servers.Text; Ips = $old.Ips.Text; Ports = $old.Ports.Text; Adapter = $old.Adapter.SelectedIndex; Checks = @{} }
    foreach ($k in $old.Checks.Keys) { $kept.Checks[$k] = $old.Checks[$k].Checked }
    $pos = $old.Form.Location

    Set-Language $Code
    $Config.Language = $script:LangCode
    try { Save-Config } catch { Write-Log "Language not saved: $($_.Exception.Message)" }
    Set-MenuText
    $old.Refresh.Stop(); $old.Refresh.Dispose()
    $script:UI = $null
    $old.Form.Dispose()

    New-ManagerForm
    $script:UI.Form.StartPosition = 'Manual'
    $script:UI.Form.Location = $pos
    Show-Manager
    Show-Page $old.Page
    # Keep what was typed but not saved
    $script:UI.Servers.Text = $kept.Servers; $script:UI.Ips.Text = $kept.Ips; $script:UI.Ports.Text = $kept.Ports
    if ($kept.Adapter -ge 0 -and $kept.Adapter -lt $script:UI.Adapter.Items.Count) { $script:UI.Adapter.SelectedIndex = $kept.Adapter }
    foreach ($k in $kept.Checks.Keys) { $script:UI.Checks[$k].Checked = $kept.Checks[$k] }
    Update-Tray
}

function Import-ManagerSettings {
    $ui = $script:UI
    $ui.Servers.Text = (@($Config.VpnServers) -join "`r`n")
    $ui.Ips.Text = (@($Config.AllowedPublicIPs) -join "`r`n")
    $ui.Ports.Text = [string]$Config.VpnServerPorts
    $ui.Adapter.Items.Clear()
    [void]$ui.Adapter.Items.Add((T 'auto_detect'))
    $names = @(Get-NetIPInterface -ErrorAction SilentlyContinue | Where-Object { $_.InterfaceAlias -notlike 'Loopback*' } |
        ForEach-Object { $_.InterfaceAlias } | Select-Object -Unique | Sort-Object)
    if ($Config.VpnInterfaceAlias -and $names -notcontains $Config.VpnInterfaceAlias) { $names += [string]$Config.VpnInterfaceAlias }
    foreach ($n in $names) { [void]$ui.Adapter.Items.Add($n) }
    $ui.Adapter.SelectedIndex = 0
    if ($Config.VpnInterfaceAlias) { $ui.Adapter.SelectedItem = [string]$Config.VpnInterfaceAlias }
    foreach ($k in $ui.Checks.Keys) {
        if ($k -eq 'Autostart') { $ui.Checks[$k].Checked = Test-Autostart }
        else { $ui.Checks[$k].Checked = [bool]$Config[$k] }
    }
}

function Add-CurrentIpToForm {
    $ip = Get-PublicIPSync
    if (-not $ip) { $ip = $script:CurrentIP }
    if (-not $ip) { [void](Show-Box (T 'e_noip')); return }
    if (-not (Confirm-VpnRoute $ip)) { return }
    $lines = @($script:UI.Ips.Lines | ForEach-Object { $_.Trim() } | Where-Object { $_ })
    if ($lines -notcontains $ip) { $script:UI.Ips.Text = (@($lines + $ip) -join "`r`n") }
}

function Save-ManagerSettings {
    $ui = $script:UI
    try {
        $servers = @($ui.Servers.Lines | ForEach-Object { $_.Trim() } | Where-Object { $_ })
        $ips = @($ui.Ips.Lines | ForEach-Object { $_.Trim() } | Where-Object { $_ })
        foreach ($s in $servers) { if (-not (ConvertTo-HostName $s)) { throw (T 'e_server' $s) } }
        foreach ($i in $ips) {
            $p = $null
            if (-not ([Net.IPAddress]::TryParse($i, [ref]$p) -and $p.AddressFamily -eq 'InterNetwork')) { throw (T 'e_ipv4' $i) }
        }
        if (-not ($servers.Count + $ips.Count)) { throw (T 'e_empty') }
        $ports = ($ui.Ports.Text.Trim() -replace '\s*,\s*', ', ')
        [void](Get-PortComplement $ports)   # validates, throws on bad input

        $Config.VpnServers = $servers
        $Config.AllowedPublicIPs = $ips
        $Config.VpnServerPorts = $ports
        $Config.VpnInterfaceAlias = if ($ui.Adapter.SelectedIndex -gt 0) { [string]$ui.Adapter.SelectedItem } else { '' }
        foreach ($k in $ui.Checks.Keys) { if ($k -ne 'Autostart') { $Config[$k] = $ui.Checks[$k].Checked } }
        Save-Config
        Invoke-ApplyConfig
        try { Set-Autostart $ui.Checks['Autostart'].Checked } catch { Write-Log "Autostart: $_"; throw (T 'e_autostart' $_.Exception.Message) }
        Import-ManagerSettings
        Update-ManagerStatus
        Show-Notify (T 'n_saved') (T 'n_saved_x' ($script:AllowedIPs -join ', ')) 'Info'
    } catch {
        [void](Show-Box $_.Exception.Message 'OK' 'Warning')
    }
}

function Update-ManagerStatus {
    $ui = $script:UI
    if (-not $ui) { return }
    $s = $ui.Status
    $key = Get-StateKey
    $s['f_state'].Text = Get-StateText
    $s['f_state'].ForeColor = $StateColor[$key]
    $ui.Form.Icon = $Icons[$key]

    $ip = $script:CurrentIP
    if ($ip) {
        $isOk = $script:AllowedIPs -contains $ip
        $s['f_ip'].Text = T $(if ($isOk) { 'v_allowed' } else { 'v_notallowed' }) $ip
        $s['f_ip'].ForeColor = $(if ($isOk) { [Drawing.Color]::Black } else { $StateColor.Killed })
    } else { $s['f_ip'].Text = '-' }

    $allowed = $(if (@($script:AllowedIPs).Count) { $script:AllowedIPs -join ', ' } else { T 'none' })
    if ($Config.VpnServerPorts) { $allowed += '    |  ' + (T 'v_ports' $Config.VpnServerPorts) }
    $s['f_allowed'].Text = $allowed

    $s['f_adapter'].Text = $(if (-not $script:VpnAlias) { T 'v_undetected' } elseif ($Config.VpnInterfaceAlias) { T 'v_manual' $script:VpnAlias } else { T 'v_auto' $script:VpnAlias })

    $route = Get-RouteAlias
    if (-not $route) { $s['f_route'].Text = T 'v_noroute'; $s['f_route'].ForeColor = $StateColor.Killed }
    elseif ($route -eq $script:VpnAlias) { $s['f_route'].Text = T 'v_viavpn' $route; $s['f_route'].ForeColor = $StateColor.Connected }
    else { $s['f_route'].Text = T 'v_notvpn' $route; $s['f_route'].ForeColor = $StateColor.Killed }

    $geo = $null
    if ($ip -and $script:GeoCache.ContainsKey($ip)) { $geo = $script:GeoCache[$ip] }
    $s['f_location'].Text = $(if ($geo) { "$($geo.City), $($geo.Country)   ($($geo.TimeZone))" } else { '-' })

    $tz = Get-TimeZone
    $tzText = ($tz.DisplayName -replace '\).*$', ')') + ' ' + $tz.Id
    $s['f_tz'].Text = $(if ($script:State.GeoSaved -and $Config.SyncTimeZone -and $tz.Id -ne $script:State.OrigTimeZone) { T 'v_normally' $tzText, $script:State.OrigTimeZone } else { T 'v_yours' $tzText })

    $region = ''
    try { $region = [string](Get-WinHomeLocation).HomeLocation } catch { }
    $s['f_region'].Text = T $(if ($script:State.GeoSaved -and $Config.SyncHomeLocation) { 'v_setby' } else { 'v_yours' }) $region

    $loc = (Get-ItemProperty -Path $LocKey -Name Value -ErrorAction SilentlyContinue).Value
    $locText = T $(if ($loc -eq 'Deny') { 'v_off' } elseif ($loc -eq 'Allow') { 'v_on' } else { 'v_unknown' })
    if ($script:State.GeoSaved -and $Config.DisableLocationServiceOnVpn) { $locText = T 'v_setby' $locText }
    $s['f_locsvc'].Text = $locText

    $s['f_last'].Text = T 'v_interval' $(if ($script:LastIpCheck -gt [DateTime]::MinValue) { $script:LastIpCheck.ToString('HH:mm:ss') } else { '-' }), $Config.RouteCheckSeconds, $Config.IpCheckSeconds

    Update-HomePage
    $ui.BtnUnlock.Enabled = -not $script:Paused
    $ui.BtnResume.Enabled = $script:Paused -or $script:ManualBlock -or $script:BackNotified
}

function Show-Manager {
    if (-not $script:UI) { New-ManagerForm }
    if (-not $script:UI.Form.Visible) {
        Show-Page 'home'
        Import-ManagerSettings
        Update-ManagerStatus
        $script:UI.Form.Show()
    }
    $script:UI.Form.WindowState = 'Normal'
    $script:UI.Form.TopMost = $true      # bring to front even when started by the task scheduler
    $script:UI.Form.Activate()
    $script:UI.Form.TopMost = $false
}

# ---------------------------------------------------------------- tray handlers
$miOpen.add_Click({ Show-Manager })
$miKill.add_Click({ Invoke-ManualKill })
$miUnlock.add_Click({ Invoke-ManualUnlock })
$miResume.add_Click({ Invoke-Resume })
$miUpdate.add_Click({ Show-Manager; Show-Page 'support'; Start-UpdateCheck $true })
$miLog.add_Click({ Open-Log })
$miExit.add_Click({ Invoke-Exit })
$Tray.add_MouseClick({
    param($s, $e)
    if ($e.Button -eq [Windows.Forms.MouseButtons]::Left) { Show-Manager }
})

# ---------------------------------------------------------------- start
# If the app was closed while blocked, stay blocked to avoid a leak
if ($script:State.Killed) {
    $script:Mode = 'Killed'
    Enable-Lockdown
}

# Clean up after an update
if ($Installed) {
    if (Get-ScheduledTask -TaskName $UpdateTask -ErrorAction SilentlyContinue) { Unregister-ScheduledTask -TaskName $UpdateTask -Confirm:$false -ErrorAction SilentlyContinue }
    if (Test-Path $UpdateDir) { Remove-Item $UpdateDir -Recurse -Force -ErrorAction SilentlyContinue }
}
if ($script:State.LastVersion -ne $Version) {
    if ($script:State.LastVersion) { Write-Log "Updated from $($script:State.LastVersion) to $Version"; Show-Notify (T 'n_updated' $Version) ' ' 'Info' }
    $script:State.LastVersion = $Version; Save-State
}

$Timer = New-Object Windows.Forms.Timer
$Timer.Interval = [Math]::Max(1, [int]$Config.RouteCheckSeconds) * 1000
$Timer.add_Tick({ Invoke-Tick })
$Timer.Start()

$ShowTimer = New-Object Windows.Forms.Timer
$ShowTimer.Interval = 400
$ShowTimer.add_Tick({
    if ($script:NewLang) { $code = $script:NewLang; $script:NewLang = ''; Switch-Language $code }
    if ($script:ShowEvent.WaitOne(0)) { Show-Manager }
})
$ShowTimer.Start()

Update-Tray
Invoke-Tick
if ($Show) { Show-Manager }

[Windows.Forms.Application]::Run()

$Tray.Dispose()
$script:Mutex.ReleaseMutex()
