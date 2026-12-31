#!/bin/sh
# Builds the .deb and .rpm into ../out. Needs dpkg-deb and rpmbuild.
set -eu
cd "$(dirname "$0")"
V=$(python3 -c "import json;print(json.load(open('../project/project.json'))['version'])")
MAINT=${MAINT:-"DsTechLab <DsTechLab@users.noreply.github.com>"}
cp ../i18n/lang.json .
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; OUT=$(cd .. && pwd)/out; mkdir -p "$OUT"; umask 022
R=$T/root
install -Dm755 killswitch.py "$R/usr/lib/vpn-killswitch/killswitch.py"
install -Dm755 panel.py "$R/usr/lib/vpn-killswitch/panel.py"
for f in lang.json ../project/project.json ../project/update-key.txt; do install -Dm644 "$f" "$R/usr/lib/vpn-killswitch/$(basename "$f")"; done
mkdir -p "$R/usr/bin"
printf '#!/bin/sh\nexec /usr/bin/python3 /usr/lib/vpn-killswitch/killswitch.py "$@"\n' > "$R/usr/bin/vpn-killswitch"
ln -s vpn-killswitch "$R/usr/bin/zonelock"          # short name of the command
printf '#!/bin/sh\nexec /usr/bin/python3 /usr/lib/vpn-killswitch/panel.py "$@"\n' > "$R/usr/bin/vpn-killswitch-panel"
chmod 755 "$R"/usr/bin/*
install -Dm644 vpn-killswitch.service "$R/usr/lib/systemd/system/vpn-killswitch.service"
install -Dm644 org.vpnkillswitch.Panel.desktop "$R/usr/share/applications/org.vpnkillswitch.Panel.desktop"
install -Dm644 autostart.desktop "$R/etc/xdg/autostart/org.vpnkillswitch.Panel.desktop"
install -Dm644 README.md "$R/usr/share/doc/vpn-killswitch/README.md"
install -Dm644 ../LICENSE "$R/usr/share/doc/vpn-killswitch/LICENSE"
for i in icons/*.png; do install -Dm644 "$i" "$R/usr/share/icons/hicolor/256x256/apps/$(basename "$i")"; done

for i in img/*.png; do install -Dm644 "$i" "$R/usr/lib/vpn-killswitch/$i"; done

# --- shared package scripts
cat > "$T/post" <<'X'
if [ -d /run/systemd/system ]; then
    systemctl daemon-reload || :
    if [ "$FIRST" = 1 ]; then systemctl enable vpn-killswitch.service || :; fi
    # Keep the rules in place while an update restarts the service
    if systemctl is-active --quiet vpn-killswitch.service; then touch /run/vpn-killswitch/keep-rules || :; fi
    if [ "$FIRST" = 1 ] || systemctl is-active --quiet vpn-killswitch.service; then systemctl restart vpn-killswitch.service || :; fi
elif [ "$FIRST" = 1 ]; then
    systemctl enable vpn-killswitch.service >/dev/null 2>&1 || :
fi
X
cat > "$T/remove" <<'X'
if [ -d /run/systemd/system ]; then
    rm -f /run/vpn-killswitch/keep-rules
    systemctl disable --now vpn-killswitch.service || :
    /usr/bin/python3 /usr/lib/vpn-killswitch/killswitch.py cleanup || :
fi
rm -rf /usr/lib/vpn-killswitch/__pycache__
X

# --- deb
D=$T/deb; cp -a "$R" "$D"; mkdir "$D/DEBIAN"
cat > "$D/DEBIAN/control" <<X
Package: vpn-killswitch
Version: $V
Section: net
Priority: optional
Architecture: all
Maintainer: $MAINT
Homepage: https://github.com/DsTechLab/zonelock
Installed-Size: $(du -sk "$R" | cut -f1)
Depends: python3 (>= 3.6), nftables, iproute2, systemd, tzdata, ca-certificates
Recommends: python3-gi, gir1.2-gtk-3.0
Suggests: gir1.2-ayatanaappindicator3-0.1
Description: ZoneLock - VPN kill switch and time zone sync
 Keeps the internet closed unless traffic leaves through a VPN tunnel whose
 public IP is on the allowed list. Includes a service, a command line tool
 and a control panel.
X
echo /etc/xdg/autostart/org.vpnkillswitch.Panel.desktop > "$D/DEBIAN/conffiles"
{ printf '#!/bin/sh\nset -e\n[ "$1" = configure ] || exit 0\nif [ -z "$2" ]; then FIRST=1; else FIRST=0; fi\n'; cat "$T/post"; echo 'exit 0'; } > "$D/DEBIAN/postinst"
{ printf '#!/bin/sh\nset -e\n[ "$1" = remove ] || exit 0\n'; cat "$T/remove"; echo 'exit 0'; } > "$D/DEBIAN/prerm"
cat > "$D/DEBIAN/postrm" <<'X'
#!/bin/sh
set -e
if [ -d /run/systemd/system ]; then systemctl daemon-reload || :; fi
if [ "$1" = purge ]; then rm -rf /etc/vpn-killswitch /var/lib/vpn-killswitch; fi
exit 0
X
chmod 755 "$D"/DEBIAN/post* "$D/DEBIAN/prerm"
dpkg-deb --root-owner-group -Zxz --build "$D" "$OUT/zonelock_${V}_all.deb" >/dev/null

# --- rpm
{ cat <<X
Name: vpn-killswitch
Version: $V
Release: 1
Summary: ZoneLock - VPN kill switch and time zone sync
License: GPL-3.0-only
Vendor: DsTechLab
URL: https://github.com/DsTechLab/zonelock
BuildArch: noarch
AutoReqProv: no
Requires: python3 >= 3.6, nftables, iproute, systemd, tzdata, ca-certificates
Recommends: python3-gobject, gtk3
Suggests: libayatana-appindicator-gtk3
%description
Keeps the internet closed unless traffic leaves through a VPN tunnel whose
public IP is on the allowed list. Includes a service, a command line tool
and a control panel.
%install
cp -a $R/. %{buildroot}/
%post
if [ "\$1" = 1 ]; then FIRST=1; else FIRST=0; fi
X
cat "$T/post"
echo '%preun'; echo '[ "$1" = 0 ] || exit 0'; cat "$T/remove"
echo '%postun'; echo 'if [ -d /run/systemd/system ]; then systemctl daemon-reload || :; fi'
echo '%files'; echo '%defattr(-,root,root,-)'; echo '%dir /usr/lib/vpn-killswitch'; echo '%dir /usr/lib/vpn-killswitch/img'
(cd "$R" && find . -type f -o -type l | sed 's/^\.//' | sort | sed 's|^/etc/xdg|%config(noreplace) /etc/xdg|; s|^/usr/share/doc|%doc /usr/share/doc|')
} > "$T/s.spec"
rpmbuild -bb --quiet --define "_topdir $T/rpm" --define '_binary_payload w9.gzdio' --define '__os_install_post %{nil}' --define '_build_id_links none' "$T/s.spec"
cp "$T"/rpm/RPMS/noarch/*.rpm "$OUT/zonelock-$V-1.noarch.rpm"   # the package itself keeps its name, so updates work
ls -1 "$OUT"
