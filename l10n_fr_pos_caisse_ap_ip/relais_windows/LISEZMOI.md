# Relais Caisse-AP : mode d'emploi

## 1. À quoi sert ce programme

La caisse Odoo s'affiche dans Chrome ou Edge. Un navigateur ne sait pas parler
directement au terminal de paiement (TPE). Le relais est un petit programme
installé sur l'ordinateur de la caisse, qui fait le lien :

    Caisse Odoo (Chrome) --> relais (ce PC) --> TPE (réseau du magasin)

- Il s'installe sur **chaque ordinateur de caisse** qui encaisse par carte.
- Il démarre tout seul avec Windows. Il n'a pas de fenêtre : c'est normal.
- Il n'est joignable que depuis cet ordinateur, et seulement par votre Odoo.
- Il n'y a **rien d'autre à installer** : pas de Python, pas de pilote.

Il faut Windows 10 ou 11, et Chrome ou Edge à jour (version 142 ou plus).

## 2. Installer

1. Copiez `RelaisCaisseAP-Setup.exe` sur l'ordinateur de la caisse et
   double-cliquez dessus.
2. Windows peut afficher « Windows a protégé votre ordinateur », car le
   programme n'est pas signé par un éditeur connu. Cliquez sur
   **Informations complémentaires**, puis **Exécuter quand même**.
3. Répondez **Oui** à la demande d'autorisation (il faut un compte
   administrateur).
4. **Adresse de votre Odoo** : copiez l'adresse affichée en haut du navigateur
   quand la caisse est ouverte. Exemples :
   - `https://sicalait.odoo.com`
   - `http://172.17.240.172:8069`
5. Cliquez sur **Installer**. L'installeur vérifie lui-même que le relais
   répond. La page « Le relais est installé et fonctionne » confirme que tout
   est bon.

Si un ancien relais (installé avec `installer.bat`) existe, il est remplacé.

## 3. Régler Odoo

Menu **Point de vente > Configuration > Moyens de paiement**, sur le moyen
« carte » de cette caisse, onglet **Caisse-AP** :

| Champ | Quoi mettre |
|---|---|
| Marque du terminal | `PAX` ou `Ingenico ou autre marque`, selon ce qui est écrit sur le TPE |
| Transport | Relais local sur le PC de caisse |
| URL du relais | `http://localhost:8099` (ne changez rien) |
| Adresse IP du terminal de paiement Caisse-AP | L'adresse du TPE dans le magasin, par exemple `172.17.240.136` |
| Port du terminal de paiement Caisse-AP | `8888` |

N'écrivez **pas** l'adresse du TPE dans « URL du relais » : le relais est
toujours sur l'ordinateur de la caisse, donc `localhost`.

L'adresse du TPE se lit dans son menu réseau (Ingenico : F > Telium Manager >
Initialisation > Réseau) ou se demande à la personne qui l'a installé.

Puis, **depuis l'ordinateur de la caisse**, cliquez sur **Tester la
connexion**. Aucun paiement n'est envoyé. Si le navigateur demande l'accès au
réseau local, cliquez sur **Autoriser**.

| Message | Ce que ça veut dire | Que faire |
|---|---|---|
| Relais OK et terminal joignable | Tout fonctionne | Rien, vous pouvez encaisser |
| Relais OK, mais le terminal ne répond pas | Le relais marche, pas le TPE | TPE allumé ? Câble réseau ? Bonne adresse IP ? |
| Le relais refuse cette adresse Odoo | Votre Odoo n'est pas dans la liste | Relancez l'installeur avec la bonne adresse |
| Le Relais Caisse-AP ne répond pas | Relais arrêté, ou navigateur qui bloque | Voir « Dépannage » |

## 4. Au quotidien

Il n'y a rien à faire. Le menu Démarrer contient un dossier
**Relais Caisse-AP** :

- **Vérifier le relais** : ouvre `http://localhost:8099/hello`. Si une ligne
  contenant `"ok": true` s'affiche, le relais tourne. `"origin_allowed": false`
  est normal sur cette page.
- **Journal du relais** : ce que le relais a fait, avec les erreurs. Les
  numéros de carte n'y sont jamais écrits.
- **Mode d'emploi** : ce document.
- **Désinstaller**.

Si le relais s'arrête, Windows le relance tout seul en 5 minutes au plus.

## 5. Changer l'adresse d'Odoo, mettre à jour, désinstaller

- **Changer l'adresse d'Odoo** : relancez `RelaisCaisseAP-Setup.exe`. L'adresse
  actuelle est déjà remplie, corrigez-la. Les autres réglages sont conservés.
- **Mettre à jour** : lancez le nouvel installeur par-dessus l'ancien, en
  dehors d'un paiement.
- **Désinstaller** : menu Démarrer, ou « Applications installées » de Windows.

Plusieurs Odoo (par exemple test et production) : séparez les adresses par une
virgule.

## 6. Dépannage

**La page « Vérifier le relais » ne s'ouvre pas**

1. Attendez 5 minutes ou redémarrez l'ordinateur.
2. Ouvrez « Journal du relais » et regardez les dernières lignes. Une ligne
   `cannot start` donne la cause.
3. Relancez l'installeur. S'il échoue, il affiche la raison.
4. Vérifiez que l'antivirus n'a pas mis en quarantaine le dossier
   `C:\Program Files\RelaisCaisseAP`.

**La page s'ouvre, mais Odoo dit que le relais ne répond pas**

Le navigateur bloque l'accès. Cliquez sur l'icône à gauche de l'adresse
d'Odoo > Paramètres du site > « Accès au réseau local » (ou « Applications sur
l'appareil ») > **Autoriser**, puis rechargez la page avec Ctrl+F5.

**« a payment is already running on this terminal »**

Un paiement est déjà en cours sur ce TPE. Terminez-le ou annulez-le sur le TPE
(bouton rouge), puis recommencez.

**La connexion est bonne, mais chaque achat est refusé aussitôt** (« type
d'action demandé inconnu »)

C'est un TPE Ingenico réglé en « PAX ». Dans Odoo, mettez « Marque du terminal »
sur **Ingenico ou autre marque**.

**« destination not allowed »**

L'adresse du TPE n'est pas une adresse de réseau local. Vérifiez-la dans Odoo.
Si votre réseau est particulier, ajoutez-le dans `destinations_autorisees`
(voir les réglages).

**Le résultat du paiement est inconnu**

Regardez toujours le ticket du TPE **avant** de recommencer : le client a
peut-être été débité. Voir `doc/GUIDE_UTILISATION.md`, section 5.

## 7. Pour l'informaticien

**Installer sans question** (plusieurs caisses), en administrateur :

    RelaisCaisseAP-Setup.exe /S /ORIGINES=https://sicalait.odoo.com

Code retour : 0 réussi, 2 adresse absente ou incorrecte, 3 échec
d'installation. Pour désinstaller : `Desinstaller.exe /S`. Dans un script,
attendez la fin avec `start /wait`.

**Ce qui est installé** dans `C:\Program Files\RelaisCaisseAP` :

| Élément | Rôle |
|---|---|
| `relais_caisse_ap.py` | Le relais |
| `python\` | Python officiel de python.org, réservé au relais |
| `relais_caisse_ap.ini` | Les réglages |
| `relais_caisse_ap.log` | Le journal (3 anciens fichiers au plus) |
| `Desinstaller.exe` | La désinstallation |

Le relais est lancé par la tâche planifiée « Relais Caisse-AP » (compte
système). Seuls les administrateurs peuvent modifier ce dossier.

**Réglages** (`relais_caisse_ap.ini`, avec le Bloc-notes lancé en
administrateur) :

| Réglage | Rôle | Défaut |
|---|---|---|
| `port` | Port du relais sur la caisse (à reporter dans « URL du relais ») | `8099` |
| `origines_autorisees` | Adresses Odoo autorisées ; vide = tout refuser | |
| `destinations_autorisees` | Réseaux où se trouvent les TPE | réseaux privés |
| `delai_max_tpe` | Attente maximale de la réponse du TPE, en secondes | `180` |

Le joker `*` est accepté (`https://*.odoo.com`), mais il autorise alors
**tous** les sites Odoo hébergés : préférez l'adresse exacte.

Après une modification, redémarrez l'ordinateur ou, en administrateur :

    schtasks /End /TN "Relais Caisse-AP"
    schtasks /Run /TN "Relais Caisse-AP"

**Refabriquer l'installeur** (sous Linux, avec les paquets `nsis`, `curl` et
`unzip`) :

    python3 -m unittest discover -s tests
    construction/construire.sh
