#!/bin/bash
# Fabrique ../RelaisCaisseAP-Setup.exe sous Linux. Il faut : makensis (paquet
# "nsis"), curl, unzip, python3.
#   construction/construire.sh [dossier_de_travail]
set -euo pipefail

# Python officiel pour Windows, 32 bits : fonctionne sur Windows 10/11 32 et 64 bits.
PYTHON_VERSION=3.13.14
PYTHON_SHA256=dfa69c8fe09c10a725a8f7311d5ce2bb24cddfabcae660cca9d70539ff0b3dab

ICI="$(cd "$(dirname "$0")" && pwd)"
SOURCE="$(dirname "$ICI")"
TRAVAIL="${1:-$(mktemp -d)}"
PREPARATION="$TRAVAIL/preparation"
ARCHIVE="$TRAVAIL/python-$PYTHON_VERSION-embed-win32.zip"
VERSION="$(sed -n 's/^VERSION = "\(.*\)"$/\1/p' "$SOURCE/relais_caisse_ap.py")"

[ -f "$ARCHIVE" ] || curl -fsSL -o "$ARCHIVE" \
    "https://www.python.org/ftp/python/$PYTHON_VERSION/$(basename "$ARCHIVE")"
echo "$PYTHON_SHA256  $ARCHIVE" | sha256sum -c -

rm -rf "$PREPARATION"
mkdir -p "$PREPARATION/python"
unzip -q "$ARCHIVE" -d "$PREPARATION/python"
cp "$SOURCE"/{relais_caisse_ap.py,outil_installation.py} "$PREPARATION/"
# Fins de ligne Windows pour les fichiers ouverts dans le Bloc-notes.
for fichier in relais_caisse_ap.ini.exemple LISEZMOI.md; do
    sed 's/\r$//; s/$/\r/' "$SOURCE/$fichier" > "$PREPARATION/${fichier/%.md/.txt}"
done

makensis -V2 -INPUTCHARSET UTF8 -DVERSION="$VERSION" -DPREPARATION="$PREPARATION" \
    -DSORTIE="$SOURCE/RelaisCaisseAP-Setup.exe" "$ICI/relais.nsi"
(cd "$SOURCE" && sha256sum RelaisCaisseAP-Setup.exe && ls -lh RelaisCaisseAP-Setup.exe)
