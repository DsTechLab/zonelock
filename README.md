# ZoneLock: VPN kill switch and time zone sync

**English** · [فارسی](README.fa.md) · [简体中文](README.zh.md) · [Русский](README.ru.md)

[![Build](https://github.com/sadeghdarbandsarysd-glitch/zonelock/actions/workflows/build.yml/badge.svg)](https://github.com/sadeghdarbandsarysd-glitch/zonelock/actions/workflows/build.yml)
[![Release](https://img.shields.io/github/v/release/sadeghdarbandsarysd-glitch/zonelock)](https://github.com/sadeghdarbandsarysd-glitch/zonelock/releases/latest)
[![License: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-0b6b55)](LICENSE)
![Windows and Linux](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-1d4f86)

A free, open-source VPN kill switch for Windows and Linux that also sets your system time zone to your VPN location.

- **Lock:** when the VPN drops, it closes the internet, so your traffic does not continue with your real IP address.
- **Zone:** the system time zone, and with it the clock and date you see, follows the VPN location. Your own setting comes back afterwards.

It works with the VPN client you already use. Until version 1.2.0 the name was "VPN Kill Switch".

![The panel turns from protected to blocked when the VPN drops](docs/demo.gif)

**[Download for Windows](https://github.com/sadeghdarbandsarysd-glitch/zonelock/releases/latest/download/ZoneLock-Setup.exe)** ·
**[Download for Linux (.deb, .rpm)](https://github.com/sadeghdarbandsarysd-glitch/zonelock/releases/latest)** · [Website](https://sadeghdarbandsarysd-glitch.github.io/zonelock/)

## Why this one
Many VPN apps have a kill switch, but it only works inside that app. This one is separate: it works with **WireGuard,
OpenVPN, and TUN mode in sing-box, v2rayN and Hiddify**, including your own server.

- **Checks your real public IP**, not only whether the VPN app says "connected"
- **Matches the time zone** (and on Windows the region) to the VPN location and restores it afterwards
- **Check now** looks at your IP first, then corrects the time zone and region if they do not match it
- Blocks IPv6 outside the VPN; keeps the local network reachable if you want
- Signed updates: one click, or automatic if you turn that on
- No account and no telemetry
- English, فارسی, 简体中文 and Русский

![Control panel in English, Persian, Chinese and Russian](docs/screenshot.png)

## Install
Download the file for your system from the Releases page.

| System | File |
|---|---|
| Windows | `ZoneLock-Setup.exe` |
| Debian, Ubuntu, Mint | `sudo apt install ./zonelock_*_all.deb` |
| RHEL, Rocky, AlmaLinux, Fedora | `sudo dnf install ./zonelock-*.noarch.rpm` |

Connect your VPN first, then open the app and add your VPN server. More about Linux: [linux/README.md](linux/README.md).

The Windows installer is not code-signed yet, so SmartScreen shows a warning. Compare the file with
`SHA256SUMS.txt` on the Releases page. Do not turn off your antivirus or SmartScreen.

## Limits
- The VPN client must create a network adapter: WireGuard, OpenVPN, or TUN mode in sing-box, v2rayN or Hiddify.
  Proxy-only mode does not work.
- **Windows:** the app reacts after it notices that the VPN dropped, so traffic can leave with your real IP for a
  few seconds. The same is true for the first seconds after the app starts.
- **Linux:** traffic outside the tunnel is always blocked by default, so split routing needs `AlwaysOn` off.
- IPv6 blocking has not been tested on a real IPv6 network yet.

## Questions
**Does it replace my VPN?** No. It has no servers. It watches the VPN you already have.

**The internet stays closed. What now?** Reconnect the VPN. To open the internet without it, use **Emergency Unlock** in
the Windows Start menu, or `sudo zonelock unlock` on Linux.

**Does it work with a proxy or a browser extension?** No, the VPN must create a network adapter.

**Does it stop WebRTC or browser fingerprinting?** No. It works on the network, not inside the browser.

## Privacy
There is no account and no telemetry. To check your public IP the app contacts ipify.org, icanhazip.com and
amazonaws.com (Windows) or 1.1.1.1, 1.0.0.1, ipify.org and amazonaws.com (Linux). To find the time zone it sends the
VPN IP to ipwho.is, or to ip-api.com if that fails. Once a day it asks github.com for a new version, only while the
VPN is connected; you can turn this off under "Updates and support".

`config.json`, `state.json` and `killswitch.log` contain your IP addresses. Remove them before you share these files in an issue.

## Build
On Debian or Ubuntu, all packages:

    sudo apt install nsis mono-mcs libmono-system-windows-forms4.0-cil rpm python3
    bash build-all.sh

On Windows, only the installer: install NSIS 3 and run `src\build.cmd`.

Translations are in `i18n/make_lang.py`. Run it after a change; it checks the texts and writes `lang.json`.

## Release a new version
1. Change `version` in `project/project.json` and describe the change in `CHANGELOG.md`. The app shows that text.
2. Commit, then push a tag with the same number, for example `git tag v1.2.1 && git push origin main v1.2.1`.
3. GitHub builds everything and makes a draft release. Test the files, then choose **Publish release**.
   Installed copies find the new version within a day.

If only the last number changes (1.2.0 to 1.2.1), the app calls it a patch.

Updates are signed. Run `bash tools/make-key.sh` once before the first release and follow what it prints. Without a key
the app announces new versions but does not install them.

## Help the project
- Star the repository so that other people can find it
- [Report a problem or suggest an idea](https://github.com/sadeghdarbandsarysd-glitch/zonelock/issues/new/choose)
- Test it with your VPN client and tell us the result, or correct a translation: see [CONTRIBUTING.md](CONTRIBUTING.md)

## License
[GPL-3.0](LICENSE)
