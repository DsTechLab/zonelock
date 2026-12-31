; ZoneLock installer (NSIS 3)
Unicode true
!include MUI2.nsh
!include x64.nsh
!include WinVer.nsh
!include LogicLib.nsh
!include FileFunc.nsh

!define APP       "ZoneLock"
!define OLDAPP    "VPN Kill Switch"
!define ID        "VpnKillSwitch"        ; internal name: do not change it, updates and settings depend on it
!ifndef VERSION
  !error "Use build-all.sh or build.cmd: they read the version from project/project.json"
!endif
!define PUBLISHER "DsTechLab"
!define UNKEY     "Software\Microsoft\Windows\CurrentVersion\Uninstall\${ID}"
!define PS        '"$WINDIR\sysnative\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File'

Name "${APP}"
OutFile "..\out\ZoneLock-Setup.exe"
; Fixed folder on purpose: the app runs as administrator, so its files must not be user-writable
InstallDir "$PROGRAMFILES64\${ID}"
RequestExecutionLevel admin
SetCompressor /SOLID lzma
ShowInstDetails nevershow
ShowUninstDetails nevershow
BrandingText "${APP} ${VERSION}"
VIProductVersion "${VERSION}.0"
VIAddVersionKey ProductName "${APP}"
VIAddVersionKey FileDescription "${APP} Setup"
VIAddVersionKey FileVersion "${VERSION}"
VIAddVersionKey ProductVersion "${VERSION}"
VIAddVersionKey LegalCopyright "${PUBLISHER}"
VIAddVersionKey CompanyName "${PUBLISHER}"

!define MUI_ICON "app.ico"
!define MUI_UNICON "app.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "welcome.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "welcome.bmp"
!define MUI_ABORTWARNING
!define MUI_LANGDLL_ALLLANGUAGES
!define MUI_LANGDLL_REGISTRY_ROOT HKLM
!define MUI_LANGDLL_REGISTRY_KEY "Software\${ID}"
!define MUI_LANGDLL_REGISTRY_VALUENAME "InstallerLanguage"
!define MUI_COMPONENTSPAGE_NODESC
!define MUI_FINISHPAGE_RUN "$INSTDIR\VpnKillSwitch.exe"
!define MUI_FINISHPAGE_RUN_TEXT "$(T_RUN)"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
!insertmacro MUI_LANGUAGE "Farsi"
!insertmacro MUI_LANGUAGE "SimpChinese"
!insertmacro MUI_LANGUAGE "Russian"

LangString T_REQ     ${LANG_ENGLISH} "${APP} (required)"
LangString T_LOGON   ${LANG_ENGLISH} "Start automatically with Windows"
LangString T_DESK    ${LANG_ENGLISH} "Desktop shortcut"
LangString T_RUN     ${LANG_ENGLISH} "Start now (connect your VPN first)"
LangString T_STOPPING ${LANG_ENGLISH} "Stopping the running copy..."
LangString T_REG     ${LANG_ENGLISH} "Registering the app..."
LangString T_UNREG   ${LANG_ENGLISH} "Removing firewall rules and restoring settings..."
LangString T_E_PREP  ${LANG_ENGLISH} "Setup could not prepare the installation (code $0). Nothing was installed."
LangString T_E_TASK  ${LANG_ENGLISH} "The app was installed, but the startup task could not be created (code $0).$\r$\nIt still works from the Start menu, with a UAC prompt."
LangString T_E_WIN   ${LANG_ENGLISH} "${APP} needs 64-bit Windows 10 or later."
LangString T_E_UN    ${LANG_ENGLISH} "The internet block could not be removed (code $0), so the app was not uninstalled.$\r$\nRun Emergency Unlock from the Start menu, then try again."
LangString T_Q_DATA  ${LANG_ENGLISH} "Delete your settings and the log too?"
LangString T_UNLOCK  ${LANG_ENGLISH} "Emergency Unlock"

LangString T_REQ     ${LANG_FARSI} "${APP} (ضروری)"
LangString T_LOGON   ${LANG_FARSI} "اجرای خودکار با شروع Windows"
LangString T_DESK    ${LANG_FARSI} "میان‌بر روی دسکتاپ"
LangString T_RUN     ${LANG_FARSI} "اجرای برنامه؛ اول VPN را وصل کنید"
LangString T_STOPPING ${LANG_FARSI} "در حال توقف نسخهٔ در حال اجرا..."
LangString T_REG     ${LANG_FARSI} "در حال ثبت برنامه..."
LangString T_UNREG   ${LANG_FARSI} "در حال حذف قوانین فایروال و بازگردانی تنظیمات..."
LangString T_E_PREP  ${LANG_FARSI} "آماده‌سازی نصب ناموفق بود (کد $0). چیزی نصب نشد."
LangString T_E_TASK  ${LANG_FARSI} "برنامه نصب شد، اما ساخت وظیفهٔ اجرای خودکار ناموفق بود (کد $0).$\r$\nبرنامه از Start Menu همچنان با تأیید UAC اجرا می‌شود."
LangString T_E_WIN   ${LANG_FARSI} "برای ${APP} به Windows 10 نسخهٔ ۶۴ بیتی یا جدیدتر نیاز است."
LangString T_E_UN    ${LANG_FARSI} "رفع مسدودی اینترنت ناموفق بود (کد $0)، پس برنامه حذف نشد.$\r$\nگزینهٔ «باز کردن اضطراری اینترنت» را از Start Menu اجرا و دوباره تلاش کنید."
LangString T_Q_DATA  ${LANG_FARSI} "تنظیمات و گزارش هم حذف شود؟"
LangString T_UNLOCK  ${LANG_FARSI} "باز کردن اضطراری اینترنت"

LangString T_REQ     ${LANG_SIMPCHINESE} "${APP}（必需）"
LangString T_LOGON   ${LANG_SIMPCHINESE} "随 Windows 自动启动"
LangString T_DESK    ${LANG_SIMPCHINESE} "桌面快捷方式"
LangString T_RUN     ${LANG_SIMPCHINESE} "立即启动（请先连接 VPN）"
LangString T_STOPPING ${LANG_SIMPCHINESE} "正在停止运行中的程序..."
LangString T_REG     ${LANG_SIMPCHINESE} "正在注册程序..."
LangString T_UNREG   ${LANG_SIMPCHINESE} "正在移除防火墙规则并还原设置..."
LangString T_E_PREP  ${LANG_SIMPCHINESE} "安装准备失败（代码 $0）。未安装任何内容。"
LangString T_E_TASK  ${LANG_SIMPCHINESE} "程序已安装，但无法创建启动任务（代码 $0）。$\r$\n您仍可从“开始”菜单启动，届时会出现 UAC 提示。"
LangString T_E_WIN   ${LANG_SIMPCHINESE} "${APP} 需要 64 位 Windows 10 或更高版本。"
LangString T_E_UN    ${LANG_SIMPCHINESE} "无法解除互联网阻断（代码 $0），因此未卸载程序。$\r$\n请从“开始”菜单运行“紧急解除阻断”，然后重试。"
LangString T_Q_DATA  ${LANG_SIMPCHINESE} "是否同时删除您的设置和日志？"
LangString T_UNLOCK  ${LANG_SIMPCHINESE} "紧急解除阻断"

LangString T_REQ     ${LANG_RUSSIAN} "${APP} (обязательно)"
LangString T_LOGON   ${LANG_RUSSIAN} "Запускать вместе с Windows"
LangString T_DESK    ${LANG_RUSSIAN} "Ярлык на рабочем столе"
LangString T_RUN     ${LANG_RUSSIAN} "Запустить (сначала подключите VPN)"
LangString T_STOPPING ${LANG_RUSSIAN} "Остановка запущенной копии..."
LangString T_REG     ${LANG_RUSSIAN} "Регистрация программы..."
LangString T_UNREG   ${LANG_RUSSIAN} "Удаление правил брандмауэра и восстановление настроек..."
LangString T_E_PREP  ${LANG_RUSSIAN} "Не удалось подготовить установку (код $0). Ничего не установлено."
LangString T_E_TASK  ${LANG_RUSSIAN} "Программа установлена, но создать задачу запуска не удалось (код $0).$\r$\nЕё можно запускать из меню «Пуск» с запросом UAC."
LangString T_E_WIN   ${LANG_RUSSIAN} "Для ${APP} нужна 64-разрядная Windows 10 или новее."
LangString T_E_UN    ${LANG_RUSSIAN} "Не удалось снять блокировку интернета (код $0), поэтому программа не удалена.$\r$\nЗапустите «Аварийная разблокировка» из меню «Пуск» и повторите попытку."
LangString T_Q_DATA  ${LANG_RUSSIAN} "Удалить также настройки и журнал?"
LangString T_UNLOCK  ${LANG_RUSSIAN} "Аварийная разблокировка"
!insertmacro MUI_RESERVEFILE_LANGDLL

Var AtLogon
Var AppLang
Var IsUpdate      ; 1 when the app started this installer to update itself

Section "$(T_REQ)" SecMain
  SectionIn RO
  DetailPrint "$(T_STOPPING)"
  InitPluginsDir
  SetOutPath "$PLUGINSDIR"
  File "Setup.ps1"
  nsExec::ExecToLog '${PS} "$PLUGINSDIR\Setup.ps1" -Action Prepare'
  Pop $0
  ${If} $0 != 0
    MessageBox MB_ICONSTOP "$(T_E_PREP)" /SD IDOK
    ${If} $IsUpdate == 1
      Exec '"$INSTDIR\VpnKillSwitch.exe" /start'       ; bring the old copy back
    ${EndIf}
    SetErrorLevel 2
    Abort
  ${EndIf}

  SetOutPath "$INSTDIR"
  File "KillSwitch.ps1"
  File "Setup.ps1"
  File "installed.marker"
  File "lang.json"
  File "..\project\project.json"
  File "..\project\update-key.txt"
  File "/oname=LICENSE.txt" "..\LICENSE"
  File "app.ico"
  File "..\out\VpnKillSwitch.exe"
  WriteUninstaller "$INSTDIR\Uninstall.exe"

  WriteRegStr   HKLM "${UNKEY}" "DisplayName" "${APP}"
  WriteRegStr   HKLM "${UNKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr   HKLM "${UNKEY}" "Publisher" "${PUBLISHER}"
  WriteRegStr   HKLM "${UNKEY}" "URLInfoAbout" "https://github.com/DsTechLab/zonelock"
  WriteRegStr   HKLM "${UNKEY}" "DisplayIcon" "$INSTDIR\app.ico"
  WriteRegStr   HKLM "${UNKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr   HKLM "${UNKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr   HKLM "${UNKEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKLM "${UNKEY}" "NoModify" 1
  WriteRegDWORD HKLM "${UNKEY}" "NoRepair" 1
  !insertmacro MUI_LANGDLL_SAVELANGUAGE

  Delete "$SMPROGRAMS\${OLDAPP}\*.lnk"          ; shortcuts with the name used until 1.2.0
  RMDir "$SMPROGRAMS\${OLDAPP}"
  ${If} ${FileExists} "$DESKTOP\${OLDAPP}.lnk"
    Delete "$DESKTOP\${OLDAPP}.lnk"
    CreateShortcut "$DESKTOP\${APP}.lnk" "$INSTDIR\VpnKillSwitch.exe" "" "$INSTDIR\app.ico"
  ${EndIf}
  CreateDirectory "$SMPROGRAMS\${APP}"
  Delete "$SMPROGRAMS\${APP}\*.lnk"
  CreateShortcut "$SMPROGRAMS\${APP}\${APP}.lnk" "$INSTDIR\VpnKillSwitch.exe" "" "$INSTDIR\app.ico"
  CreateShortcut "$SMPROGRAMS\${APP}\$(T_UNLOCK).lnk" "$INSTDIR\VpnKillSwitch.exe" "/unlock" "$INSTDIR\app.ico"
SectionEnd

Section "$(T_LOGON)" SecLogon
  ${If} $IsUpdate != 1
    StrCpy $AtLogon "-AtLogon"
  ${EndIf}
SectionEnd

Section /o "$(T_DESK)" SecDesktop
  CreateShortcut "$DESKTOP\${APP}.lnk" "$INSTDIR\VpnKillSwitch.exe" "" "$INSTDIR\app.ico"
SectionEnd

Section "-Finish"
  StrCpy $AppLang "en"
  ${If} $LANGUAGE == ${LANG_FARSI}
    StrCpy $AppLang "fa"
  ${ElseIf} $LANGUAGE == ${LANG_SIMPCHINESE}
    StrCpy $AppLang "zh"
  ${ElseIf} $LANGUAGE == ${LANG_RUSSIAN}
    StrCpy $AppLang "ru"
  ${EndIf}
  DetailPrint "$(T_REG)"
  nsExec::ExecToLog '${PS} "$INSTDIR\Setup.ps1" -Action Finish -Language $AppLang $AtLogon'
  Pop $0
  ${If} $0 != 0
    MessageBox MB_ICONEXCLAMATION "$(T_E_TASK)" /SD IDOK
  ${EndIf}
  ${If} $IsUpdate == 1
    Exec '"$INSTDIR\VpnKillSwitch.exe" /start'
  ${EndIf}
SectionEnd

Function .onInit
  ${IfNot} ${RunningX64}
  ${OrIfNot} ${AtLeastWin10}
    MessageBox MB_ICONSTOP "$(T_E_WIN)" /SD IDOK
    Abort
  ${EndIf}
  SetRegView 64
  SetShellVarContext all
  StrCpy $AtLogon ""
  StrCpy $IsUpdate 0
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/UPDATE" $1
  ${IfNot} ${Errors}
    StrCpy $IsUpdate 1
    StrCpy $AtLogon "-KeepLogon"
  ${EndIf}
  StrCpy $LANGUAGE ${LANG_ENGLISH}          ; English is preselected
  !insertmacro MUI_LANGDLL_DISPLAY
FunctionEnd

Function un.onInit
  SetRegView 64
  SetShellVarContext all
  !insertmacro MUI_UNGETLANGUAGE
FunctionEnd

Section "Uninstall"
  DetailPrint "$(T_UNREG)"
  nsExec::ExecToLog '${PS} "$INSTDIR\Setup.ps1" -Action Uninstall'
  Pop $0
  ${If} $0 != 0
    MessageBox MB_ICONSTOP "$(T_E_UN)" /SD IDOK
    SetErrorLevel 2
    Abort
  ${EndIf}
  Delete "$INSTDIR\KillSwitch.ps1"
  Delete "$INSTDIR\Setup.ps1"
  Delete "$INSTDIR\installed.marker"
  Delete "$INSTDIR\lang.json"
  Delete "$INSTDIR\project.json"
  Delete "$INSTDIR\update-key.txt"
  Delete "$INSTDIR\LICENSE.txt"
  Delete "$INSTDIR\app.ico"
  Delete "$INSTDIR\VpnKillSwitch.exe"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\${APP}\*.lnk"
  RMDir "$SMPROGRAMS\${APP}"
  Delete "$DESKTOP\${APP}.lnk"
  DeleteRegKey HKLM "${UNKEY}"
  DeleteRegKey HKLM "Software\${ID}"
  MessageBox MB_YESNO|MB_ICONQUESTION "$(T_Q_DATA)" /SD IDNO IDNO keep
  ReadEnvStr $1 ProgramData
  ${If} $1 != ""
    Delete "$1\${ID}\config.json"
    Delete "$1\${ID}\state.json"
    Delete "$1\${ID}\killswitch.log"
    Delete "$1\${ID}\killswitch.old.log"
    RMDir /r "$1\${ID}\updates"
    RMDir "$1\${ID}"
  ${EndIf}
  keep:
SectionEnd
