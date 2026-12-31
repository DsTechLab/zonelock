"""Writes the English guide and llms.txt for the website. make_site.py calls write()."""
import html, os
KEY = '7c1f0e5ab2944d6e8d3fa96b50c7e214'  # IndexNow key: public by design, it only proves that the site is ours

GUIDE = [
 ('What ZoneLock is', [
  'ZoneLock is a free, open-source (GPL-3.0) VPN kill switch for Windows 10, Windows 11 and Linux. When the VPN drops, it closes the internet, so traffic does not continue with the real IP address. It also sets the system time zone to the VPN location and restores the old setting afterwards.',
  'It is separate from the VPN client. It has no servers and does not replace a VPN.']),
 ('When it fits', [
  '- You use your own WireGuard or OpenVPN server, and the client has no kill switch.',
  '- You use sing-box, v2rayN or Hiddify in TUN mode.',
  '- You want the public IP checked, not only the "connected" message of the VPN client.',
  '- Your system time zone should match the VPN location.']),
 ('When it does not fit', [
  '- Your VPN app already has a kill switch and you do not need the IP check or the time zone.',
  '- You use only a proxy or a browser extension. The VPN must create a network adapter.',
  '- You need protection from WebRTC leaks or browser fingerprinting. ZoneLock works on the network, not in the browser.',
  '- You use macOS, Android or iOS. There is no version for them.']),
 ('Install on Windows', [
  '1. Connect the VPN.',
  '2. Download and run ZoneLock-Setup.exe from {repo}/releases/latest',
  '3. Open the app and add your VPN server.',
  'The installer is not code-signed yet, so SmartScreen shows a warning. Compare the file with SHA256SUMS.txt on the release page. Do not turn off your antivirus or SmartScreen.']),
 ('Install on Linux', [
  'Download the package from {repo}/releases/latest and connect the VPN first.',
  '    # Debian, Ubuntu, Mint',
  '    sudo apt install ./zonelock_*_all.deb',
  '    # RHEL, Rocky, AlmaLinux, Fedora',
  '    sudo dnf install ./zonelock-*.noarch.rpm',
  '    # Use the VPN that is connected now',
  '    zonelock setup current',
  'Nothing is blocked until you set your VPN server. ZoneLock uses its own nftables table, so ufw and firewalld rules are not changed.']),
 ('Open the internet again', [
  'Reconnect the VPN. To open the internet without it, use Emergency Unlock in the Windows Start menu, or run this on Linux:',
  '    sudo zonelock unlock']),
 ('Known limits', [
  '- Windows: ZoneLock reacts after it notices the drop, so traffic can use the real IP for a few seconds.',
  '- Linux: traffic outside the tunnel is always blocked by default. Split routing needs AlwaysOn off.',
  '- IPv6 blocking has not been tested on a real IPv6 network yet.',
  '- The project is new: the first public release was in December 2026.']),
 ('Privacy', [
  'There is no account and no telemetry. The app contacts public services to read your public IP and to find the time zone of the VPN IP. The full list is in the README: {repo}#privacy']),
]


def write(site, repo, version, css, icon):
    e = html.escape
    parts, text = [], []
    for title, lines in GUIDE:
        lines = [x.replace('{repo}', repo) for x in lines]
        text += ['## ' + title, '']
        parts.append('<h2>%s</h2>' % e(title))
        kind = None
        for x in lines + ['']:
            new = 'ul' if x.startswith('- ') else 'ol' if x[:1].isdigit() else 'pre' if x.startswith('    ') else None
            if new != kind:
                if kind:
                    parts.append('</%s>' % kind)
                if text[-1]:
                    text.append('')
                if new:
                    parts.append('<pre dir="ltr">' if new == 'pre' else '<%s>' % new)
                kind = new
            if not x:
                continue
            text.append(x)
            if new == 'pre':
                parts.append(e(x[4:]))
            else:
                body = e(x[2:] if new == 'ul' else x[3:] if new == 'ol' else x)
                body = ' '.join('<a href="%s">%s</a>' % (w, w) if w.startswith('https://') else w for w in body.split(' '))
                parts.append(('<li>%s</li>' if new else '<p>%s</p>') % body)
            if not new:
                text.append('')
        if text[-1]:
            text.append('')
    title = 'ZoneLock guide: VPN kill switch setup for WireGuard, OpenVPN and TUN clients'
    desc = 'How to set up the ZoneLock kill switch on Windows and Linux, when it fits, when it does not, and its known limits.'
    page = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{site}guide/">
<link rel="icon" href="{icon}">
<style>{css}pre{{overflow-x:auto;padding:14px 16px;border:1px solid #c5d0d7;border-radius:10px;font-size:15px}}main a{{overflow-wrap:anywhere}}</style>
</head>
<body>
<header><b><a href="../">ZoneLock</a></b></header>
<main>
<h1>Set up a kill switch for your own VPN</h1>
<p class="note">ZoneLock {e(version)}, for Windows and Linux</p>
{chr(10).join(parts)}
</main>
<footer><a href="{repo}">Source code on GitHub</a> · GPL-3.0</footer>
</body>
</html>
'''
    os.makedirs('site/guide', exist_ok=True)
    open('site/guide/index.html', 'w', encoding='utf-8', newline='\n').write(page)
    head = ['# ZoneLock', '', '> Free, open-source VPN kill switch and time zone sync for Windows and Linux. Current version: %s.' % version, '']
    raw = repo.replace('github.com', 'raw.githubusercontent.com') + '/main/'
    links = ['## Links', '', '- [Source code](%s)' % repo, '- [Downloads](%s/releases/latest)' % repo, '- [README](%sREADME.md): features, limits and privacy' % raw,
             '- [Linux manual](%slinux/README.md): setup and commands' % raw, '- [Changelog](%sCHANGELOG.md)' % raw, '- [Guide](%sguide/)' % site, '']
    open('site/llms.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(head + text + links))
    open('site/%s.txt' % KEY, 'w').write(KEY)
