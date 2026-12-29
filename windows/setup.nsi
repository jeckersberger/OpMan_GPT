; Installationsassistent für Windows. Gebaut von windows/bauen.sh, Benutzerinstallation ohne Admin-Rechte.
Unicode true
!include "MUI2.nsh"
!include "Sections.nsh"

Name "OpMan"
OutFile "${AUSGABE}"
InstallDir "$LOCALAPPDATA\Programs\OpMan"
InstallDirRegKey HKCU "Software\OpMan" "Ordner"
RequestExecutionLevel user
SetCompressor /SOLID lzma
BrandingText "OpMan ${VERSION}"
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "OpMan"
VIAddVersionKey "FileDescription" "OpMan Setup"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" ""

!define REG_UN "Software\Microsoft\Windows\CurrentVersion\Uninstall\OpMan"
!define MUI_ICON "${QUELLE}\opman.ico"
!define MUI_UNICON "${QUELLE}\opman.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "${BILD}"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "${BILD}"
!define MUI_ABORTWARNING

!define MUI_WELCOMEPAGE_TITLE "OpMan ${VERSION} einrichten"
!define MUI_WELCOMEPAGE_TEXT "Der Assistent installiert die Leitstelle für eure Funkübungen auf diesem PC.$\r$\n$\r$\nPython und alles Weitere ist enthalten, Admin-Rechte sind nicht nötig.$\r$\n$\r$\nBei einem Update bleiben Übungen, Einstellungen und Zugangsdaten erhalten."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "OpMan jetzt starten"
!define MUI_FINISHPAGE_RUN_FUNCTION Starten
!define MUI_FINISHPAGE_SHOWREADME "$INSTDIR\Anleitung.html"
!define MUI_FINISHPAGE_SHOWREADME_TEXT "Anleitung öffnen"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "German"

Function Starten
  SetOutPath "$INSTDIR"
  ExecShell "open" "$INSTDIR\python\python.exe" '"$INSTDIR\starten.py"'
FunctionEnd

; Ein laufendes Programm lässt sich nicht zum Schreiben öffnen
!macro WARTE_BIS_BEENDET
  StrCpy $1 0
  pruefen:
  IfFileExists "$INSTDIR\python\python.exe" 0 frei
  ClearErrors
  FileOpen $0 "$INSTDIR\python\python.exe" a
  IfErrors 0 zu
  IntOp $1 $1 + 1
  Sleep 500
  IntCmp $1 20 0 pruefen 0
  MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "OpMan läuft noch. Bitte das OpMan-Fenster schließen und dann auf „Wiederholen“ klicken." /SD IDCANCEL IDRETRY pruefen
  Abort "Abgebrochen, weil OpMan noch läuft."
  zu:
  FileClose $0
  frei:
!macroend

Section "OpMan" SEC_APP
  SectionIn RO
  !insertmacro WARTE_BIS_BEENDET
  ; Nur Programmteile ersetzen. app\instance (Übungen, Zugangsdaten) bleibt unberührt.
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\app\templates"
  RMDir /r "$INSTDIR\app\static"
  SetOutPath "$INSTDIR"
  File /r "${QUELLE}\*.*"
  CreateDirectory "$SMPROGRAMS\OpMan"
  CreateShortCut "$SMPROGRAMS\OpMan\OpMan starten.lnk" "$INSTDIR\python\python.exe" '"$INSTDIR\starten.py"' "$INSTDIR\opman.ico"
  CreateShortCut "$SMPROGRAMS\OpMan\Anleitung.lnk" "$INSTDIR\Anleitung.html"
  CreateShortCut "$SMPROGRAMS\OpMan\Zugangsdaten.lnk" "$WINDIR\notepad.exe" '"$INSTDIR\app\instance\zugangsdaten.json"'
  CreateShortCut "$SMPROGRAMS\OpMan\OpMan deinstallieren.lnk" "$INSTDIR\Deinstallieren.exe"
  WriteUninstaller "$INSTDIR\Deinstallieren.exe"
  WriteRegStr HKCU "Software\OpMan" "Ordner" "$INSTDIR"
  WriteRegStr HKCU "${REG_UN}" "DisplayName" "OpMan"
  WriteRegStr HKCU "${REG_UN}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${REG_UN}" "DisplayIcon" "$INSTDIR\opman.ico"
  WriteRegStr HKCU "${REG_UN}" "UninstallString" '"$INSTDIR\Deinstallieren.exe"'
  WriteRegDWORD HKCU "${REG_UN}" "NoModify" 1
  WriteRegDWORD HKCU "${REG_UN}" "NoRepair" 1
SectionEnd

Section "Symbol auf dem Desktop" SEC_DESKTOP
  SetOutPath "$INSTDIR"
  CreateShortCut "$DESKTOP\OpMan.lnk" "$INSTDIR\python\python.exe" '"$INSTDIR\starten.py"' "$INSTDIR\opman.ico"
SectionEnd

Section /o "Zugang für unterwegs (cloudflared)" SEC_TUNNEL
  DetailPrint "cloudflared wird über winget installiert ..."
  ClearErrors
  ExecWait 'winget install --id Cloudflare.cloudflared -e' $0
  IfErrors fehlt
  IntCmp $0 0 fertig
  fehlt:
  MessageBox MB_OK|MB_ICONINFORMATION "cloudflared wurde nicht installiert. OpMan funktioniert trotzdem im WLAN. In der Anleitung steht, wie du es nachholst." /SD IDOK
  fertig:
SectionEnd

LangString D_APP ${LANG_GERMAN} "Leitstelle samt Python. Wird immer installiert."
LangString D_DESK ${LANG_GERMAN} "Startet OpMan per Doppelklick."
LangString D_TUN ${LANG_GERMAN} "Damit Handys OpMan über Mobilfunk erreichen. Lädt das kostenlose Programm von Cloudflare, Windows fragt dabei nach Admin-Rechten."
!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SEC_APP} $(D_APP)
  !insertmacro MUI_DESCRIPTION_TEXT ${SEC_DESKTOP} $(D_DESK)
  !insertmacro MUI_DESCRIPTION_TEXT ${SEC_TUNNEL} $(D_TUN)
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Section "Uninstall"
  !insertmacro WARTE_BIS_BEENDET
  RMDir /r "$INSTDIR\python"
  MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "Auch Übungen, Einstellungen und Zugangsdaten löschen?" /SD IDNO IDNO behalten
  RMDir /r "$INSTDIR\app\instance"
  behalten:
  RMDir /r "$INSTDIR\app\templates"
  RMDir /r "$INSTDIR\app\static"
  RMDir /r "$INSTDIR\app\__pycache__"
  Delete "$INSTDIR\app\*.*"
  RMDir "$INSTDIR\app"
  Delete "$INSTDIR\starten.py"
  Delete "$INSTDIR\Anleitung.html"
  Delete "$INSTDIR\opman.ico"
  Delete "$INSTDIR\Deinstallieren.exe"
  RMDir "$INSTDIR"
  Delete "$DESKTOP\OpMan.lnk"
  RMDir /r "$SMPROGRAMS\OpMan"
  DeleteRegKey HKCU "${REG_UN}"
  DeleteRegKey HKCU "Software\OpMan"
SectionEnd
