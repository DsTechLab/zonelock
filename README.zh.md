# VPN Kill Switch（Windows 和 Linux）

[English](README.md) · [فارسی](README.fa.md) · **简体中文** · [Русский](README.ru.md)

[![Build](https://github.com/sadeghdarbandsarysd-glitch/vpn-kill-switch/actions/workflows/build.yml/badge.svg)](https://github.com/sadeghdarbandsarysd-glitch/vpn-kill-switch/actions/workflows/build.yml)
[![Release](https://img.shields.io/github/v/release/sadeghdarbandsarysd-glitch/vpn-kill-switch)](https://github.com/sadeghdarbandsarysd-glitch/vpn-kill-switch/releases/latest)
[![License: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-0b6b55)](LICENSE)
![Windows and Linux](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-1d4f86)

免费开源的 VPN 断网保护工具，配合您正在使用的 VPN 客户端工作。VPN 断开时，它会阻断互联网，防止流量继续以您的真实 IP 传输；VPN 恢复后，会自动重新开放网络。

![VPN Kill Switch](docs/demo.gif)

**[下载 Windows 版](https://github.com/sadeghdarbandsarysd-glitch/vpn-kill-switch/releases/latest/download/VpnKillSwitch-Setup.exe)** · **[下载 Linux 版（.deb、.rpm）](https://github.com/sadeghdarbandsarysd-glitch/vpn-kill-switch/releases/latest)** · [网站](https://sadeghdarbandsarysd-glitch.github.io/vpn-kill-switch/zh/)

## 功能
- 支持 WireGuard、OpenVPN，以及 sing-box、v2rayN、Hiddify 的 TUN 模式，也支持自建服务器
- 检查真实的公网 IP，而不只是 VPN 客户端显示的“已连接”
- 让时区（Windows 上还包括区域）与 VPN 所在位置一致，断开后恢复原设置
- “立即检查”先检查 IP，再修正不一致的时区和区域
- 阻断 VPN 之外的 IPv6；可选择保留局域网访问
- 更新文件带有签名；无需账号，不收集数据

## 安装
1. Windows：运行 `VpnKillSwitch-Setup.exe`
2. Debian、Ubuntu：`sudo apt install ./vpn-killswitch_*_all.deb`
3. RHEL、Rocky、Fedora：`sudo dnf install ./vpn-killswitch-*.noarch.rpm`
4. 先连接 VPN，再打开本程序并添加 VPN 服务器

## 限制
- VPN 客户端必须创建虚拟网卡。仅代理模式不受支持。
- 在 Windows 上，程序在发现 VPN 断开后才会阻断网络，因此可能有几秒钟的流量以真实 IP 传输。
- Windows 安装程序尚未进行代码签名，SmartScreen 会显示警告。请用发布页面上的 `SHA256SUMS.txt` 核对文件。

完整说明见[英文版](README.md)。发现翻译错误？欢迎[提交 issue](https://github.com/sadeghdarbandsarysd-glitch/vpn-kill-switch/issues/new/choose)。
