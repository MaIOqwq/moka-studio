; Moka Studio Windows Installer
; Build with: makensis scripts/setup.nsi
; Requires: NSIS 3.x (https://nsis.sourceforge.io/)

!define PRODUCT_NAME "Moka Studio"
!define PRODUCT_VERSION "1.0.0"
!define PRODUCT_PUBLISHER "Moka Studio"
!define PRODUCT_WEB_SITE "https://github.com/moka-studio/moka-studio"
!define PRODUCT_UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${PRODUCT_NAME}"

SetCompressor /SOLID lzma
SetCompressorDictSize 128

; ── Installer appearance ──
Name "${PRODUCT_NAME} ${PRODUCT_VERSION}"
OutFile "..\installer_output\MokaStudio_Setup.exe"
InstallDir "$PROGRAMFILES\MokaStudio"
InstallDirRegKey HKLM "${PRODUCT_UNINST_KEY}" "InstallLocation"
RequestExecutionLevel admin

; ── Modern UI ──
!include "MUI2.nsh"
!define MUI_ABORTWARNING
!define MUI_ICON "..\assets\icons\app.ico"
!define MUI_UNICON "..\assets\icons\app.ico"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "..\LICENSE"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "SimpChinese"

; ── Install section ──
Section "Install"
    SetOutPath "$INSTDIR"

    ; Main application (PyInstaller output)
    File /r "..\dist\MokaStudio\*.*"

    ; External engines
    SetOutPath "$INSTDIR\external\RVC\Retrieval-based-Voice-Conversion-WebUI-main"
    File /r "..\external\RVC\Retrieval-based-Voice-Conversion-WebUI-main\*.*"

    SetOutPath "$INSTDIR\external\GSV\GPT_SoVITS"
    File /r "..\external\GSV\GPT_SoVITS\*.*"

    ; MOSS
    SetOutPath "$INSTDIR\MOSS-TTS-Nano"
    File /r "..\MOSS-TTS-Nano-src\*.*"

    SetOutPath "$INSTDIR\moss_audio_tokenizer"
    File /r "..\moss_audio_tokenizer\*.*"

    ; Python runtime for subprocess training
    SetOutPath "$INSTDIR\runtime\python-3.11"
    File /r "..\runtime\python-3.11\*.*"

    ; Voice models
    SetOutPath "$INSTDIR\models"
    File /r "..\models\*.*"

    ; Default config
    SetOutPath "$INSTDIR\data"
    File "..\data\settings.example.json"
    Rename "$INSTDIR\data\settings.example.json" "$INSTDIR\data\settings.json"

    ; Empty output directory
    CreateDirectory "$INSTDIR\output\inference"
    CreateDirectory "$INSTDIR\output\training\rvc"
    CreateDirectory "$INSTDIR\output\training\gsv"
    CreateDirectory "$INSTDIR\output\cache"

    ; ── Shortcuts ──
    CreateDirectory "$SMPROGRAMS\${PRODUCT_NAME}"
    CreateShortCut "$SMPROGRAMS\${PRODUCT_NAME}\Moka Studio.lnk" "$INSTDIR\MokaStudio.exe"
    CreateShortCut "$SMPROGRAMS\${PRODUCT_NAME}\Uninstall.lnk" "$INSTDIR\uninstall.exe"
    CreateShortCut "$DESKTOP\Moka Studio.lnk" "$INSTDIR\MokaStudio.exe"

    ; ── Uninstaller ──
    WriteUninstaller "$INSTDIR\uninstall.exe"
    WriteRegStr HKLM "${PRODUCT_UNINST_KEY}" "DisplayName" "${PRODUCT_NAME}"
    WriteRegStr HKLM "${PRODUCT_UNINST_KEY}" "UninstallString" "$INSTDIR\uninstall.exe"
    WriteRegStr HKLM "${PRODUCT_UNINST_KEY}" "DisplayIcon" "$INSTDIR\MokaStudio.exe"
    WriteRegStr HKLM "${PRODUCT_UNINST_KEY}" "DisplayVersion" "${PRODUCT_VERSION}"
    WriteRegStr HKLM "${PRODUCT_UNINST_KEY}" "Publisher" "${PRODUCT_PUBLISHER}"
    WriteRegStr HKLM "${PRODUCT_UNINST_KEY}" "URLInfoAbout" "${PRODUCT_WEB_SITE}"
    WriteRegStr HKLM "${PRODUCT_UNINST_KEY}" "InstallLocation" "$INSTDIR"
    WriteRegDWORD HKLM "${PRODUCT_UNINST_KEY}" "NoModify" 1
    WriteRegDWORD HKLM "${PRODUCT_UNINST_KEY}" "NoRepair" 1
SectionEnd

; ── Uninstall section ──
Section "Uninstall"
    RMDir /r "$INSTDIR"

    Delete "$SMPROGRAMS\${PRODUCT_NAME}\Moka Studio.lnk"
    Delete "$SMPROGRAMS\${PRODUCT_NAME}\Uninstall.lnk"
    RMDir "$SMPROGRAMS\${PRODUCT_NAME}"
    Delete "$DESKTOP\Moka Studio.lnk"

    DeleteRegKey HKLM "${PRODUCT_UNINST_KEY}"
SectionEnd
