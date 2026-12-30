#Requires -Version 5.1
<#
    Helper for the installer. Not meant to be started by hand.
      Prepare    stop a running copy and take over its settings (portable or installed)
      Finish     protect the data folder and register the scheduled task
      Task       re-register the task with or without the logon trigger
      Uninstall  remove firewall rules, restore time zone / region, remove the task
#>
param(
    [Parameter(Mandatory)][ValidateSet('Prepare', 'Finish', 'Task', 'Uninstall')][string]$Action,
    [switch]$AtLogon,
    [switch]$KeepLogon,      # update: keep the user's own choice
    [ValidateSet('en', 'fa', 'zh', 'ru')][string]$Language = 'en'
)

$ErrorActionPreference = 'Stop'
$env:PSModulePath = Join-Path $PSHOME 'Modules'   # Windows modules only, even when started from PowerShell 7
$TaskName = 'VpnKillSwitch'
$Root     = Split-Path -Parent $MyInvocation.MyCommand.Path
$DataDir  = Join-Path $env:ProgramData 'VpnKillSwitch'

# The person at the screen, who can differ from the admin account that approved the UAC prompt
function Get-InteractiveUser {
    $session = [Diagnostics.Process]::GetCurrentProcess().SessionId
    $shell = Get-CimInstance Win32_Process -Filter "Name='explorer.exe' AND SessionId=$session" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($shell) {
        $o = Invoke-CimMethod -InputObject $shell -MethodName GetOwner -ErrorAction SilentlyContinue
        if ($o -and $o.User) { return "$($o.Domain)\$($o.User)" }
    }
    $u = (Get-CimInstance Win32_ComputerSystem).UserName
    if ($u) { return $u }
    "$env:USERDOMAIN\$env:USERNAME"
}

function Get-UserSid([string]$User) {
    (New-Object Security.Principal.NTAccount $User).Translate([Security.Principal.SecurityIdentifier]).Value
}

function Initialize-DataDir {
    if (-not (Test-Path $DataDir)) { New-Item -ItemType Directory -Path $DataDir | Out-Null }
    $sid = Get-UserSid (Get-InteractiveUser)
    # Only administrators may change the settings; the user can read them and the log
    & "$env:SystemRoot\System32\icacls.exe" $DataDir /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' "*${sid}:(OI)(CI)RX" /Q | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Could not set permissions on $DataDir" }
}

function Get-ScriptPathFromCommand([string]$CommandLine) {
    if ($CommandLine -match '-File\s+"([^"]+KillSwitch\.ps1)"') { return $Matches[1] }
    if ($CommandLine -match '-File\s+(\S+KillSwitch\.ps1)') { return $Matches[1] }
}

function Register-KsTask([bool]$WithLogon) {
    $user = Get-InteractiveUser
    # $(Arg0) is filled in by the task scheduler: "show" from the Start menu, empty at logon
    $p = @{
        TaskName  = $TaskName
        Action    = New-ScheduledTaskAction -Execute (Join-Path $Root 'VpnKillSwitch.exe') -Argument '/host $(Arg0)' -WorkingDirectory $Root
        Principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Highest
        Settings  = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances Parallel -ExecutionTimeLimit ([TimeSpan]::Zero)
        Force     = $true
    }
    if ($WithLogon) { $p.Trigger = New-ScheduledTaskTrigger -AtLogOn -User $user }
    Register-ScheduledTask @p | Out-Null

    # Let this user start the task without a UAC prompt, but not change it
    try {
        $svc = New-Object -ComObject Schedule.Service
        $svc.Connect()
        $sddl = 'D:P(A;;FA;;;BA)(A;;FA;;;SY)(A;;GRGX;;;{0})' -f (Get-UserSid $user)
        $svc.GetFolder('\').GetTask($TaskName).SetSecurityDescriptor($sddl, 0)
    } catch { Write-Output "Task permissions not changed: $($_.Exception.Message)" }
}

switch ($Action) {
    'Prepare' {
        $running = @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" |
            Where-Object { $_.ProcessId -ne $PID -and (Get-ScriptPathFromCommand $_.CommandLine) })
        $oldScripts = @($running | ForEach-Object { Get-ScriptPathFromCommand $_.CommandLine })
        $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
        if ($task) { $oldScripts += @($task.Actions | ForEach-Object { Get-ScriptPathFromCommand $_.Arguments }) }

        # Firewall rules stay as they are, so a blocked connection does not open during the update
        foreach ($r in $running) { Stop-Process -Id $r.ProcessId -Force -ErrorAction SilentlyContinue }
        Get-Process -Name 'VpnKillSwitch' -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
        Start-Sleep -Milliseconds 700

        Initialize-DataDir
        $old = $oldScripts | Where-Object { $_ } | ForEach-Object { Split-Path -Parent $_ } |
            Where-Object { -not (Test-Path -LiteralPath (Join-Path $_ 'installed.marker')) -and (Test-Path -LiteralPath (Join-Path $_ 'config.json')) } |
            Select-Object -First 1
        if ($old) {
            # state.json holds the original time zone and region, so it must move together with config.json
            foreach ($f in 'config.json', 'state.json') {
                $src = Join-Path $old $f
                $dst = Join-Path $DataDir $f
                if ((Test-Path -LiteralPath $src) -and -not (Test-Path -LiteralPath $dst)) { Copy-Item -LiteralPath $src -Destination $dst }
            }
            Write-Output "Settings taken over from $old"
        }
    }
    'Finish'    {
        Initialize-DataDir
        # Language chosen in the installer; a language already chosen in the app stays
        $file = Join-Path $DataDir 'config.json'
        $cfg = if (Test-Path $file) { Get-Content $file -Raw -Encoding UTF8 | ConvertFrom-Json } else { [pscustomobject]@{} }
        if (-not $cfg.PSObject.Properties['Language']) {
            $cfg | Add-Member -NotePropertyName Language -NotePropertyValue $Language
            $cfg | ConvertTo-Json -Depth 5 | Set-Content -Path $file -Encoding UTF8
        }
        if ($KeepLogon) {
            $t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
            $AtLogon = [bool]($t -and @($t.Triggers | Where-Object { $_ }).Count)
        }
        Register-KsTask ([bool]$AtLogon)
    }
    'Task'      { Register-KsTask ([bool]$AtLogon) }
    'Uninstall' {
        & "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File (Join-Path $Root 'KillSwitch.ps1') -Unlock -Quiet
        if ($LASTEXITCODE -ne 0) { throw 'The internet block could not be removed.' }
        Get-Process -Name 'VpnKillSwitch' -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
        foreach ($n in $TaskName, 'VpnKillSwitchUpdate') {
            if (Get-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue) { Unregister-ScheduledTask -TaskName $n -Confirm:$false }
        }
        Start-Sleep -Milliseconds 700
    }
}
