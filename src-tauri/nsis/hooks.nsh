; Always show the installer language dialog on interactive installs (silent /S skips it automatically).
!define MUI_LANGDLL_ALWAYSSHOW

; Declare uninstaller string helpers (StrFunc.nsh is already included by Tauri's installer.nsi).
${UnStrRep}
${UnStrLoc}

; Persist the chosen installer language beside pandashot.exe so first launch opens in that language.
!macro NSIS_HOOK_POSTINSTALL
  ${If} $LANGUAGE == 1055
    StrCpy $0 "tr"
  ${ElseIf} $LANGUAGE == 1036
    StrCpy $0 "fr"
  ${Else}
    StrCpy $0 "en"
  ${EndIf}
  FileOpen $1 "$INSTDIR\install-language.txt" w
  FileWrite $1 $0
  FileClose $1
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  Delete "$INSTDIR\install-language.txt"

  ; Remove Chrome native messaging host entry ONLY if its manifest points to this install's binary.
  ReadRegStr $R0 HKCU "Software\Google\Chrome\NativeMessagingHosts\${BUNDLEID}" ""
  ${If} $R0 != ""
    IfFileExists "$R0" 0 _ps_skip_chrome_cleanup
    ${UnStrRep} $R1 "$INSTDIR\${MAINBINARYNAME}.exe" "\" "\\"
    StrCpy $R5 "0"
    FileOpen $R2 "$R0" r
    ${If} $R2 != ""
      ${Do}
        ClearErrors
        FileRead $R2 $R3
        IfErrors _ps_chrome_eof
        ${UnStrLoc} $R4 "$R3" "$R1" ">"
        ${If} $R4 != ""
          StrCpy $R5 "1"
          ${ExitDo}
        ${EndIf}
      ${Loop}
      _ps_chrome_eof:
      FileClose $R2
    ${EndIf}
    ${If} $R5 == "1"
      DeleteRegKey HKCU "Software\Google\Chrome\NativeMessagingHosts\${BUNDLEID}"
      Delete "$R0"
    ${EndIf}
    _ps_skip_chrome_cleanup:
  ${EndIf}
!macroend
