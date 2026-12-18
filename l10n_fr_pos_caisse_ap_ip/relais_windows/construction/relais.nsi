; Installeur du relais Caisse-AP. Fabrique par construire.sh (ne pas lancer a la main).
; Contient le Python officiel (version "embeddable") : rien d'autre a installer.
;
; Installation sans question, pour plusieurs caisses (en administrateur) :
;   RelaisCaisseAP-Setup.exe /S /ORIGINES=https://sicalait.odoo.com
; Codes retour : 0 ok, 2 adresse Odoo absente ou incorrecte, 3 installation en echec.

Unicode true
!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "LogicLib.nsh"
!include "nsDialogs.nsh"
!include "x64.nsh"

!define NOM "Relais Caisse-AP"
!define CLE "Software\Microsoft\Windows\CurrentVersion\Uninstall\RelaisCaisseAP"

Name "${NOM}"
OutFile "${SORTIE}"
BrandingText "${NOM} ${VERSION}"
RequestExecutionLevel admin
SetCompressor /SOLID lzma
ShowInstDetails show
ShowUninstDetails show
VIProductVersion "${VERSION}.0.0"
VIAddVersionKey "ProductName" "${NOM}"
VIAddVersionKey "FileDescription" "Installation du relais Caisse-AP pour Odoo"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "AGPL-3.0 or later"

Var Origines
Var Champ

!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "Installation du relais Caisse-AP"
!define MUI_WELCOMEPAGE_TEXT "Ce programme fait le lien entre la caisse Odoo (dans Chrome ou Edge) et le terminal de paiement du magasin.$\r$\n$\r$\nInstallez-le sur chaque ordinateur de caisse. Il démarre ensuite tout seul avec Windows.$\r$\n$\r$\nAucun paiement ne doit être en cours pendant l'installation."
!insertmacro MUI_PAGE_WELCOME
Page custom PageAdresse PageAdresseSuite
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TEXT_LARGE
!define MUI_FINISHPAGE_TITLE "Le relais est installé et fonctionne"
!define MUI_FINISHPAGE_TEXT "Dernière étape, dans Odoo : ouvrez la fiche du moyen de paiement depuis cet ordinateur et cliquez sur « Tester la connexion ».$\r$\n$\r$\nSi le navigateur demande l'accès au réseau local, cliquez sur « Autoriser »."
!define MUI_FINISHPAGE_SHOWREADME "$INSTDIR\LISEZMOI.txt"
!define MUI_FINISHPAGE_SHOWREADME_TEXT "Afficher le mode d'emploi"
!define MUI_FINISHPAGE_SHOWREADME_NOTCHECKED
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "French"

; Arrete la tache et attend que Windows libere les fichiers du relais.
; $0 = 1 si le relais est arrete, 0 sinon.
!macro ARRETER un
Function ${un}Arreter
  ; Desactivee d'abord : sinon Windows pourrait la relancer pendant la copie.
  nsExec::ExecToStack '"$SYSDIR\schtasks.exe" /Change /TN "${NOM}" /DISABLE'
  Pop $0
  Pop $0
  nsExec::ExecToStack '"$SYSDIR\schtasks.exe" /End /TN "${NOM}"'
  Pop $0
  Pop $0
  StrCpy $0 0
  StrCpy $1 0
  ${While} $1 < 20
    ${IfNot} ${FileExists} "$INSTDIR\python\pythonw.exe"
      StrCpy $0 1
      ${Break}
    ${EndIf}
    ; Ouverture en ecriture : impossible tant que le relais tourne.
    ClearErrors
    FileOpen $2 "$INSTDIR\python\pythonw.exe" a
    ${IfNot} ${Errors}
      FileClose $2
      StrCpy $0 1
      ${Break}
    ${EndIf}
    Sleep 500
    IntOp $1 $1 + 1
  ${EndWhile}
FunctionEnd
!macroend
!insertmacro ARRETER ""
!insertmacro ARRETER "un."

; /ORIGINES=... de la ligne de commande. ${GetOptions} ne convient pas : il coupe
; la valeur au premier "/" (https:).
Function LireOrigines
  ${GetParameters} $0
  StrCpy $1 -1
  ${Do}
    IntOp $1 $1 + 1
    StrCpy $2 $0 10 $1
    ${If} $2 == ""
      Return
    ${EndIf}
  ${LoopUntil} $2 == "/ORIGINES="
  IntOp $1 $1 + 10
  StrCpy $2 $0 1 $1
  ${If} $2 == '"'
    IntOp $1 $1 + 1
  ${EndIf}
  ; La valeur s'arrete au guillemet, a l'option suivante (" /") ou a la fin.
  StrCpy $Origines ""
  ${Do}
    StrCpy $2 $0 1 $1
    StrCpy $3 $0 2 $1
    ${If} $2 == ""
    ${OrIf} $2 == '"'
    ${OrIf} $3 == " /"
      ${Break}
    ${EndIf}
    StrCpy $Origines "$Origines$2"
    IntOp $1 $1 + 1
  ${Loop}
FunctionEnd

Function .onInit
  ${If} ${RunningX64}
    StrCpy $INSTDIR "$PROGRAMFILES64\RelaisCaisseAP"
  ${Else}
    StrCpy $INSTDIR "$PROGRAMFILES\RelaisCaisseAP"
  ${EndIf}
  ; Reinstallation : l'adresse deja saisie est reprise.
  ReadINIStr $Origines "$INSTDIR\relais_caisse_ap.ini" "relais" "origines_autorisees"
  Call LireOrigines
  ${If} ${Silent}
  ${AndIf} $Origines == ""
    SetErrorLevel 2
    Quit
  ${EndIf}
FunctionEnd

Function PageAdresse
  !insertmacro MUI_HEADER_TEXT "Adresse de votre Odoo" "Seule cette adresse pourra utiliser le relais."
  nsDialogs::Create 1018
  Pop $0
  ${If} $0 == error
    Abort
  ${EndIf}
  ${NSD_CreateLabel} 0 0 100% 34u "Ouvrez la caisse Odoo dans le navigateur, puis copiez ici l'adresse affichée en haut de la fenêtre. La fin de l'adresse (après le nom du site) est retirée automatiquement."
  Pop $0
  ${NSD_CreateText} 0 38u 100% 13u "$Origines"
  Pop $Champ
  ${NSD_CreateLabel} 0 58u 100% 50u "Exemples :$\r$\n   https://sicalait.odoo.com$\r$\n   http://172.17.240.172:8069$\r$\nPlusieurs adresses : séparez-les par une virgule."
  Pop $0
  ${NSD_SetFocus} $Champ
  nsDialogs::Show
FunctionEnd

Function PageAdresseSuite
  ${NSD_GetText} $Champ $Origines
  ${If} $Origines == ""
    MessageBox MB_ICONEXCLAMATION "L'adresse de votre Odoo est obligatoire."
    Abort
  ${EndIf}
FunctionEnd

; Lance l'outil Python fourni. $0 = code retour, $1 = message a afficher.
!macro OUTIL arguments
  nsExec::ExecToStack '"$INSTDIR\python\python.exe" "$INSTDIR\outil_installation.py" ${arguments}'
  Pop $0
  Pop $1
  DetailPrint "$1"
!macroend

!macro ECHEC code titre
  DetailPrint "${titre}"
  SetErrorLevel ${code}
  MessageBox MB_ICONSTOP "${titre}$\r$\n$\r$\n$1" /SD IDOK
  Abort "${titre}"
!macroend

Section "Relais"
  SetShellVarContext all
  DetailPrint "Arrêt du relais s'il tourne déjà..."
  Call Arreter
  ${If} $0 != 1
    ; Rien n'a encore ete modifie : on remet le relais en service.
    nsExec::ExecToStack '"$SYSDIR\schtasks.exe" /Change /TN "${NOM}" /ENABLE'
    Pop $0
    Pop $0
    StrCpy $1 "Redémarrez l'ordinateur, puis relancez l'installation."
    !insertmacro ECHEC 3 "Le relais déjà installé ne s'arrête pas."
  ${EndIf}

  ; Un Python d'une version precedente ne doit pas se melanger au nouveau.
  RMDir /r "$INSTDIR\python"
  ClearErrors
  SetOutPath "$INSTDIR\python"
  File /r "${PREPARATION}/python/*"
  SetOutPath "$INSTDIR"
  File "${PREPARATION}/relais_caisse_ap.py"
  File "${PREPARATION}/outil_installation.py"
  File "${PREPARATION}/relais_caisse_ap.ini.exemple"
  File "${PREPARATION}/LISEZMOI.txt"
  ${If} ${Errors}
    StrCpy $1 "Fermez le relais ou redémarrez l'ordinateur, puis recommencez."
    !insertmacro ECHEC 3 "Les fichiers n'ont pas pu être copiés."
  ${EndIf}

  ; Adresse passee par un fichier : aucun probleme de guillemets ou d'accents.
  InitPluginsDir
  FileOpen $2 "$PLUGINSDIR\origines.txt" w
  FileWriteUTF16LE /BOM $2 "$Origines"
  FileClose $2
  !insertmacro OUTIL 'config "$PLUGINSDIR\origines.txt"'
  ${If} $0 != 0
    !insertmacro ECHEC 2 "L'adresse Odoo n'a pas pu être enregistrée."
  ${EndIf}

  WriteUninstaller "$INSTDIR\Desinstaller.exe"
  WriteRegStr HKLM "${CLE}" "DisplayName" "${NOM}"
  WriteRegStr HKLM "${CLE}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKLM "${CLE}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKLM "${CLE}" "UninstallString" '"$INSTDIR\Desinstaller.exe"'
  WriteRegStr HKLM "${CLE}" "QuietUninstallString" '"$INSTDIR\Desinstaller.exe" /S'
  WriteRegDWORD HKLM "${CLE}" "NoModify" 1
  WriteRegDWORD HKLM "${CLE}" "NoRepair" 1

  CreateDirectory "$SMPROGRAMS\${NOM}"
  WriteINIStr "$SMPROGRAMS\${NOM}\Vérifier le relais.url" "InternetShortcut" "URL" "http://localhost:8099/hello"
  CreateShortCut "$SMPROGRAMS\${NOM}\Journal du relais.lnk" "$SYSDIR\notepad.exe" '"$INSTDIR\relais_caisse_ap.log"'
  CreateShortCut "$SMPROGRAMS\${NOM}\Mode d'emploi.lnk" "$INSTDIR\LISEZMOI.txt"
  CreateShortCut "$SMPROGRAMS\${NOM}\Désinstaller.lnk" "$INSTDIR\Desinstaller.exe"

  DetailPrint "Démarrage automatique avec Windows..."
  !insertmacro OUTIL 'tache "$PLUGINSDIR\tache.xml"'
  ${If} $0 != 0
    !insertmacro ECHEC 3 "La tâche planifiée n'a pas pu être préparée."
  ${EndIf}
  nsExec::ExecToStack '"$SYSDIR\schtasks.exe" /Create /TN "${NOM}" /XML "$PLUGINSDIR\tache.xml" /F'
  Pop $0
  Pop $1
  ${If} $0 != 0
    !insertmacro ECHEC 3 "La tâche planifiée n'a pas pu être créée."
  ${EndIf}
  nsExec::ExecToStack '"$SYSDIR\schtasks.exe" /Run /TN "${NOM}"'
  Pop $0
  Pop $1

  DetailPrint "Vérification du relais (30 secondes au plus)..."
  !insertmacro OUTIL "verifier"
  ${If} $0 != 0
    !insertmacro ECHEC 3 "Le relais ne fonctionne pas encore."
  ${EndIf}
SectionEnd

Section "Uninstall"
  SetShellVarContext all
  Call un.Arreter
  ${If} $0 != 1
    MessageBox MB_ICONSTOP "Le relais ne s'arrête pas. Redémarrez l'ordinateur, puis recommencez." /SD IDOK
    SetErrorLevel 3
    Abort
  ${EndIf}
  nsExec::ExecToStack '"$SYSDIR\schtasks.exe" /Delete /TN "${NOM}" /F'
  Pop $0
  Pop $0
  ; Seulement nos fichiers, jamais le dossier entier a l'aveugle.
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\__pycache__"
  Delete "$INSTDIR\relais_caisse_ap.py"
  Delete "$INSTDIR\outil_installation.py"
  Delete "$INSTDIR\relais_caisse_ap.ini.exemple"
  Delete "$INSTDIR\relais_caisse_ap.ini"
  Delete "$INSTDIR\relais_caisse_ap.log*"
  Delete "$INSTDIR\LISEZMOI.txt"
  Delete "$INSTDIR\Desinstaller.exe"
  RMDir "$INSTDIR"
  RMDir /r "$SMPROGRAMS\${NOM}"
  DeleteRegKey HKLM "${CLE}"
SectionEnd
