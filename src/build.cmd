@echo off
rem Builds ..\out\VpnKillSwitch-Setup.exe on Windows. Needs NSIS 3 (nsis.sourceforge.io).
cd /d "%~dp0"
if not exist ..\out mkdir ..\out
for /f %%v in ('powershell -NoProfile -Command "(Get-Content ..\project\project.json -Raw | ConvertFrom-Json).version"') do set VER=%%v
"%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /platform:anycpu /win32icon:app.ico /win32manifest:app.manifest /r:System.Windows.Forms.dll /out:..\out\VpnKillSwitch.exe Launcher.cs || exit /b 1
copy /y ..\i18n\lang.json . >nul 2>nul
"%ProgramFiles(x86)%\NSIS\makensis.exe" /V2 /DVERSION=%VER% installer.nsi || exit /b 1
echo Done: ..\out\VpnKillSwitch-Setup.exe
