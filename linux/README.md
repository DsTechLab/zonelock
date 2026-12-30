# VPN Kill Switch for Linux

Closes the internet unless traffic leaves through your VPN and the public IP is on your allowed list.
Uses its own nftables table, so ufw and firewalld rules are not changed.

## Install
Debian, Ubuntu, Mint:              sudo apt install ./vpn-killswitch_*_all.deb
RHEL, Rocky, AlmaLinux, Fedora:    sudo dnf install ./vpn-killswitch-*.noarch.rpm

Nothing is blocked until you set your VPN server.

## First setup
Connect the VPN, then open "VPN Kill Switch" from the application menu, or run:

    vpn-killswitch setup current

If the VPN server address differs from its public IP, give both:

    vpn-killswitch setup vpn.example.com 203.0.113.5

## Language
The control panel is in English. Choose فارسی, 简体中文 or Русский at the top of the window.
Commands and the log stay in English.

## Commands
Run "vpn-killswitch help". "vpn-killswitch check" looks at your IP first and then corrects the time zone. Members of the group sudo or wheel can use them without a password.
Emergency unlock, also when the service is not running: sudo vpn-killswitch unlock

## Good to know
- The VPN client must create a tunnel interface: WireGuard, OpenVPN, or TUN mode in sing-box, v2rayN, Hiddify.
  Proxy-only mode is blocked.
- "AlwaysOn" (default) blocks everything outside the tunnel at all times. If your VPN client sends some
  sites directly (split routing), those sites do not open. Turn AlwaysOn off if you need them; a leak of
  a few seconds is then possible when the VPN drops.
- Answers to connections opened from outside, such as SSH into this machine, are allowed.
- While AllowLan is on, DNS queries to a server in your local network are allowed.
- "unlock" lasts until "resume" or the next restart of the system.

Settings: /etc/vpn-killswitch/config.json    Log: vpn-killswitch log
