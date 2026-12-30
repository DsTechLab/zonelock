#!/bin/bash
# Builds the Windows installer, the .deb and the .rpm into out/ (Debian or Ubuntu).
# Needs: nsis mono-mcs libmono-system-windows-forms4.0-cil rpm python3
set -euo pipefail
cd "$(dirname "$0")"
rm -rf out && mkdir out
V=$(python3 -c "import json;print(json.load(open('project/project.json'))['version'])")
python3 tools/check_project.py
python3 i18n/make_lang.py
python3 -m py_compile linux/killswitch.py linux/panel.py
cp i18n/lang.json src/
mcs -langversion:5 -sdk:4.5 -target:winexe -platform:anycpu -win32icon:src/app.ico \
    -r:System.Windows.Forms.dll -out:out/VpnKillSwitch.exe src/Launcher.cs
(cd src && makensis -V2 -DVERSION="$V" installer.nsi)
rm out/VpnKillSwitch.exe          # it is inside the installer
sh linux/build.sh
(cd out && sha256sum * > SHA256SUMS.txt && cat SHA256SUMS.txt)
