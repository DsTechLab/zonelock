# ZoneLock: VPN kill switch и часовой пояс по VPN

[English](README.md) · [فارسی](README.fa.md) · [简体中文](README.zh.md) · **Русский**

[![Build](https://github.com/sadeghdarbandsarysd-glitch/zonelock/actions/workflows/build.yml/badge.svg)](https://github.com/sadeghdarbandsarysd-glitch/zonelock/actions/workflows/build.yml)
[![Release](https://img.shields.io/github/v/release/sadeghdarbandsarysd-glitch/zonelock)](https://github.com/sadeghdarbandsarysd-glitch/zonelock/releases/latest)
[![License: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-0b6b55)](LICENSE)
![Windows and Linux](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-1d4f86)

Бесплатный kill switch с открытым исходным кодом для VPN-клиента, которым вы уже пользуетесь. Когда VPN отключается, программа закрывает интернет, чтобы трафик не шёл дальше с вашего настоящего IP-адреса. Когда VPN снова работает, интернет открывается. Программа также ставит часовой пояс системы по расположению VPN, а потом возвращает ваш.

До версии 1.2.0 программа называлась VPN Kill Switch.

![ZoneLock](docs/demo.gif)

**[Скачать для Windows](https://github.com/sadeghdarbandsarysd-glitch/zonelock/releases/latest/download/ZoneLock-Setup.exe)** · **[Скачать для Linux (.deb, .rpm)](https://github.com/sadeghdarbandsarysd-glitch/zonelock/releases/latest)** · [Сайт](https://sadeghdarbandsarysd-glitch.github.io/zonelock/ru/)

## Возможности
- Работает с WireGuard, OpenVPN и режимом TUN в sing-box, v2rayN и Hiddify, в том числе с вашим собственным сервером
- Проверяет настоящий внешний IP, а не только статус «подключено» в VPN-клиенте
- Меняет часовой пояс (в Windows также регион) в соответствии с расположением VPN, а потом возвращает ваши настройки
- «Проверить сейчас» сначала проверяет IP, затем исправляет часовой пояс и регион
- Блокирует IPv6 вне VPN; доступ к локальной сети можно оставить
- Обновления подписаны; без учётной записи и без телеметрии

## Установка
1. Windows: запустите `ZoneLock-Setup.exe`
2. Debian, Ubuntu: `sudo apt install ./zonelock_*_all.deb`
3. RHEL, Rocky, Fedora: `sudo dnf install ./zonelock-*.noarch.rpm`
4. Сначала подключите VPN, затем откройте программу и добавьте свой VPN-сервер

## Ограничения
- VPN-клиент должен создавать сетевой адаптер. Режим только прокси не поддерживается.
- В Windows программа закрывает интернет после того, как заметит отключение VPN, поэтому несколько секунд трафик может идти с настоящего IP.
- Установщик для Windows пока не подписан, поэтому SmartScreen покажет предупреждение. Сверьте файл с `SHA256SUMS.txt` на странице релиза.

Полное описание — в [английской версии](README.md). Нашли ошибку в переводе? [Сообщите нам](https://github.com/sadeghdarbandsarysd-glitch/zonelock/issues/new/choose).
