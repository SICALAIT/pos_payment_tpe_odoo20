"""Installation helper, called by RelaisCaisseAP-Setup.exe (see construction/).

    outil_installation.py config  FICHIER_ORIGINES   write relais_caisse_ap.ini
    outil_installation.py tache   FICHIER_XML        write the scheduled task
    outil_installation.py verifier                   check that the relay answers

Messages are printed for the person who installs the relay. Exit code 0 = ok.
Standard library only.
"""

import ipaddress
import json
import ntpath
import os
import re
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit
from xml.sax.saxutils import escape

DOSSIER = os.path.dirname(os.path.abspath(__file__))
# The bundled Python (python*._pth file) does not add the script folder.
if DOSSIER not in sys.path:
    sys.path.insert(0, DOSSIER)

import relais_caisse_ap as relais  # noqa: E402

INI = os.path.join(DOSSIER, "relais_caisse_ap.ini")
MODELE = os.path.join(DOSSIER, "relais_caisse_ap.ini.exemple")
DELAI_VERIFICATION = 30  # seconds
_HOTE = re.compile(r"(\*\.)?[a-z0-9-]+(\.[a-z0-9-]+)*")

TACHE = """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Relais entre le point de vente Odoo et le terminal de paiement (Caisse-AP).</Description>
  </RegistrationInfo>
  <Triggers>
    <BootTrigger>
      <Enabled>true</Enabled>
    </BootTrigger>
    <TimeTrigger>
      <Enabled>true</Enabled>
      <StartBoundary>2024-01-01T00:00:00</StartBoundary>
      <Repetition>
        <Interval>PT5M</Interval>
        <StopAtDurationEnd>false</StopAtDurationEnd>
      </Repetition>
    </TimeTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>S-1-5-18</UserId>
      <RunLevel>HighestAvailable</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings>
      <StopOnIdleEnd>false</StopOnIdleEnd>
      <RestartOnIdle>false</RestartOnIdle>
    </IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>5</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{commande}</Command>
      <Arguments>{arguments}</Arguments>
      <WorkingDirectory>{dossier}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


class ErreurInstallation(Exception):
    """Message to show as is to the person who installs the relay."""


def _est_une_ip(hote):
    try:
        ipaddress.ip_address(hote)
    except ValueError:
        return False
    return True


def normaliser_origine(saisie):
    """Turn what people paste (often a whole page address) into the origin sent
    by the browser: scheme://host[:port], lower case, no default port."""
    erreur = ErreurInstallation(
        "Adresse Odoo incorrecte : « %s ».\nExemple : https://sicalait.odoo.com" % saisie
    )
    if "://" not in saisie:
        hote = re.split(r"[:/]", saisie)[0]
        saisie = ("http://" if _est_une_ip(hote) else "https://") + saisie
    try:
        url = urlsplit(saisie)
        port = url.port
    except ValueError:
        raise erreur from None
    hote = (url.hostname or "").lower()
    if (
        url.scheme not in ("http", "https")
        or "@" in url.netloc
        or url.netloc.endswith(":")
    ):
        raise erreur
    if not _HOTE.fullmatch(hote):
        raise erreur
    # "https://*.com" would open the relay to the whole web.
    if hote.startswith("*.") and hote.count(".") < 2:
        raise erreur
    if port is None or port == {"http": 80, "https": 443}[url.scheme]:
        return "%s://%s" % (url.scheme, hote)
    return "%s://%s:%d" % (url.scheme, hote, port)


def normaliser_origines(texte):
    origines = []
    for saisie in re.split(r"[,;\s]+", texte.strip()):
        if saisie:
            origine = normaliser_origine(saisie)
            if origine not in origines:
                origines.append(origine)
    if not origines:
        raise ErreurInstallation(
            "L'adresse de votre Odoo est obligatoire.\n"
            "Exemple : https://sicalait.odoo.com"
        )
    return origines


def ecrire_config(chemin, origines):
    """Set `origines_autorisees`; the other settings and comments are kept."""
    source = chemin if os.path.exists(chemin) else MODELE
    with open(source, encoding="utf-8-sig") as f:
        texte = f.read()
    ligne = "origines_autorisees = " + ", ".join(origines)
    # The value may go on over indented lines.
    texte, trouve = re.subn(
        r"(?mi)^origines_autorisees[ \t]*[=:].*(?:\n[ \t]+\S.*)*",
        lambda _m: ligne,
        texte,
        count=1,
    )
    if not trouve:
        texte, trouve = re.subn(
            r"(?m)^\[relais\].*$", lambda m: m.group(0) + "\n" + ligne, texte, count=1
        )
    if not trouve:
        texte = "[relais]\n%s\n" % ligne
    with open(chemin, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(texte)
    try:
        relais.load_config(chemin)
    except relais.ConfigError as erreur:
        raise ErreurInstallation(
            "Le fichier de réglages est incorrect :\n%s\n%s" % (chemin, erreur)
        ) from erreur


def ecrire_tache(chemin, dossier=DOSSIER):
    # schtasks /XML only reads UTF-16 reliably.
    contenu = TACHE.format(
        commande=escape(ntpath.join(dossier, "python", "pythonw.exe")),
        arguments=escape('"%s"' % ntpath.join(dossier, "relais_caisse_ap.py")),
        dossier=escape(dossier),
    )
    with open(chemin, "w", encoding="utf-16", newline="\r\n") as f:
        f.write(contenu)


def _fin_du_journal(ini):
    journal = os.path.join(os.path.dirname(ini), "relais_caisse_ap.log")
    try:
        with open(journal, encoding="utf-8", errors="replace") as f:
            return "".join(f.readlines()[-3:]).strip()
    except OSError:
        return "(pas de journal : le relais ne s'est pas lancé)"


def verifier(ini, delai=DELAI_VERIFICATION, version=relais.VERSION):
    """Wait until the relay answers /hello. Return the success message."""
    port = relais.load_config(ini).port
    # No proxy: the request must stay on this computer.
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    limite = time.monotonic() + delai
    autre = None
    while True:
        try:
            with client.open("http://127.0.0.1:%d/hello" % port, timeout=3) as reponse:
                hello = json.loads(reponse.read().decode("utf-8"))
            if hello.get("version") == version:
                return "Le relais fonctionne : http://localhost:%d/hello" % port
            autre = "un ancien relais (version %s)" % hello.get("version")
        except (urllib.error.HTTPError, ValueError, AttributeError):
            autre = "un autre programme"
        except OSError:
            autre = None
        if time.monotonic() >= limite:
            break
        time.sleep(0.5)
    if autre:
        raise ErreurInstallation(
            "Le port %d est occupé par %s. Fermez-le (ou redémarrez "
            "l'ordinateur), puis relancez l'installation." % (port, autre)
        )
    raise ErreurInstallation(
        "Le relais est installé mais ne répond pas sur le port %d.\n"
        "Dernières lignes du journal :\n%s" % (port, _fin_du_journal(ini))
    )


def main(argv):
    try:
        if argv[:1] == ["config"] and len(argv) == 2:
            # NSIS writes the text typed by the user in UTF-16.
            with open(argv[1], encoding="utf-16") as f:
                origines = normaliser_origines(f.read())
            ecrire_config(INI, origines)
            print("Adresses Odoo autorisées : %s" % ", ".join(origines))
        elif argv[:1] == ["tache"] and len(argv) == 2:
            ecrire_tache(argv[1])
        elif argv == ["verifier"]:
            print(verifier(INI))
        else:
            print(__doc__)
            return 2
    except (ErreurInstallation, relais.ConfigError, OSError) as erreur:
        print(erreur)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
