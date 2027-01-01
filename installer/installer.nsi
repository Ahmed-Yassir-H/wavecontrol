; Recipe for the Windows installer. Run it through scripts/build_app.py.
; It installs for the current user only, so no administrator rights are needed.

Unicode true
!include "MUI2.nsh"
!include "LogicLib.nsh"

Name "WaveControl"
OutFile "${OUTPUT}"
RequestExecutionLevel user
SetCompressor /SOLID lzma

; The folder is fixed on purpose. The uninstaller deletes this whole folder, so
; nobody should be able to choose one that also holds their own files.
InstallDir "$LOCALAPPDATA\Programs\WaveControl"

VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "WaveControl"
VIAddVersionKey "FileDescription" "WaveControl installer"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "MIT License"

!define UNINSTALL "Software\Microsoft\Windows\CurrentVersion\Uninstall\WaveControl"
!define MUI_ICON "icon.ico"
!define MUI_UNICON "icon.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\WaveControl.exe"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "..\LICENSE"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

; Windows does not let anyone delete a program that is running.
!macro CheckNotRunning un
Function ${un}CheckNotRunning
  ${If} ${FileExists} "$INSTDIR\WaveControl.exe"
    again:
    ClearErrors
    FileOpen $0 "$INSTDIR\WaveControl.exe" a
    ${If} ${Errors}
      MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "WaveControl is open. Close it, then choose Retry." /SD IDCANCEL IDRETRY again
      Abort
    ${EndIf}
    FileClose $0
  ${EndIf}
FunctionEnd
!macroend
!insertmacro CheckNotRunning ""
!insertmacro CheckNotRunning "un."

Function .onInit
  ; Ignore a folder given on the command line, for the reason above.
  StrCpy $INSTDIR "$LOCALAPPDATA\Programs\WaveControl"
FunctionEnd

Function un.onInit
  StrCpy $INSTDIR "$LOCALAPPDATA\Programs\WaveControl"
FunctionEnd

Section
  Call CheckNotRunning
  ; Remove the old version first, so no outdated parts stay behind.
  RMDir /r "$INSTDIR"
  SetOutPath "$INSTDIR"
  File /r "${APP}\*.*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$SMPROGRAMS\WaveControl.lnk" "$INSTDIR\WaveControl.exe"
  WriteRegStr HKCU "${UNINSTALL}" "DisplayName" "WaveControl"
  WriteRegStr HKCU "${UNINSTALL}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINSTALL}" "DisplayIcon" "$INSTDIR\WaveControl.exe"
  WriteRegStr HKCU "${UNINSTALL}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${UNINSTALL}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTALL}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  Call un.CheckNotRunning
  RMDir /r "$INSTDIR"
  Delete "$SMPROGRAMS\WaveControl.lnk"
  DeleteRegKey HKCU "${UNINSTALL}"
  MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "Also delete your WaveControl settings and your own gestures?" /SD IDNO IDNO keep
    Delete "$LOCALAPPDATA\WaveControl\settings.json"
    Delete "$LOCALAPPDATA\WaveControl\settings.damaged"
    Delete "$LOCALAPPDATA\WaveControl\settings.new"
    Delete "$LOCALAPPDATA\WaveControl\gestures.json"
    Delete "$LOCALAPPDATA\WaveControl\gestures.damaged"
    Delete "$LOCALAPPDATA\WaveControl\gestures.new"
    Delete "$LOCALAPPDATA\WaveControl\low-light.txt"
    Delete "$LOCALAPPDATA\WaveControl\running.lock"
    RMDir "$LOCALAPPDATA\WaveControl"
  keep:
SectionEnd
