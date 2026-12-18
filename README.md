# Paiement par carte dans le Point de Vente Odoo 20 (`pos_payment`)

Ce dossier regroupe les modules qui permettent à la caisse Odoo 20 d'envoyer
le montant d'une vente au **terminal de carte bancaire (TPE)**, d'attendre la
réponse du client, puis de valider (ou non) le paiement automatiquement.

Ce guide est écrit pour quelqu'un qui découvre le sujet : il explique quoi
installer, comment le configurer, comment installer le relais Windows sur les
PC de caisse, et comment encaisser au quotidien.

---

## Sommaire

1. [Les mots à connaître](#1-les-mots-à-connaître)
2. [Ce que contient ce dossier](#2-ce-que-contient-ce-dossier)
3. [Quel module, quel chemin choisir ?](#3-quel-module-quel-chemin-choisir-)
4. [Prérequis](#4-prérequis)
5. [Installer les modules dans Odoo](#5-installer-les-modules-dans-odoo)
6. [Configurer `l10n_fr_pos_caisse_ap_ip` (Caisse-AP)](#6-configurer-l10n_fr_pos_caisse_ap_ip-caisse-ap)
7. [Installer le relais Windows (Relais Caisse-AP)](#7-installer-le-relais-windows-relais-caisse-ap)
8. [Configurer `pos_payment_terminal` (pywebdriver / POSBox)](#8-configurer-pos_payment_terminal-pywebdriver--posbox)
9. [Ajouter le moyen de paiement à la caisse](#9-ajouter-le-moyen-de-paiement-à-la-caisse)
10. [Encaisser au quotidien](#10-encaisser-au-quotidien)
11. [Dépannage](#11-dépannage)
12. [Migration depuis une ancienne version (v17 / v18)](#12-migration-depuis-une-ancienne-version-v17--v18)
13. [Pour les développeurs : tests et fabrication de l'installeur](#13-pour-les-développeurs--tests-et-fabrication-de-linstalleur)
14. [Documentation détaillée des modules](#14-documentation-détaillée-des-modules)

---

## 1. Les mots à connaître

| Mot | Ce que c'est |
|---|---|
| **POS / caisse** | L'écran *Point de Vente* d'Odoo où l'on encaisse, ouvert dans Chrome ou Edge. |
| **TPE** | Le terminal de carte bancaire (Ingenico, PAX…), où le client tape son code. |
| **Caisse-AP** | Protocole français standard pour faire parler une caisse et un TPE, ici sur le réseau (TCP/IP). |
| **Moyen de paiement** | Le bouton « Carte », « Chèque »… du POS. C'est sur lui qu'on règle le lien avec le TPE. |
| **Relais (Relais Caisse-AP)** | Petit programme Windows installé sur le PC de caisse. Il transmet les messages du navigateur au TPE. |
| **pywebdriver / POSBox** | Petit serveur, sur le réseau du magasin, qui pilote un TPE branché en USB/série (utilisé par `pos_payment_terminal`). |
| **LNA (Local Network Access)** | Permission de Chrome/Edge (version 142+) qui autorise un site Odoo en `https://` à appeler un appareil du réseau local en `http://`. |
| **Ticket TPE** | Le papier (ou l'écran) du TPE. C'est **la** preuve qu'un paiement est accepté ou refusé. |

---

## 2. Ce que contient ce dossier

| Élément | Rôle |
|---|---|
| [`l10n_fr_pos_caisse_ap_ip/`](l10n_fr_pos_caisse_ap_ip/) | Module **« POS: Caisse-AP payment protocol for France »** (v20.0.1.1.0). Parle directement au TPE en protocole Caisse-AP sur IP. **C'est le module principal.** |
| [`l10n_fr_pos_caisse_ap_ip/relais_windows/`](l10n_fr_pos_caisse_ap_ip/relais_windows/) | Le **Relais Caisse-AP** pour Windows : code, installeur prêt à l'emploi [`RelaisCaisseAP-Setup.exe`](l10n_fr_pos_caisse_ap_ip/relais_windows/RelaisCaisseAP-Setup.exe), mode d'emploi, tests. |
| [`pos_payment_terminal/`](pos_payment_terminal/) | Module OCA **« POS Payment Terminal »** (v20.0.1.0.0). Passe par un pywebdriver ou une POSBox (protocole Telium, TPE en USB/série). |
| `relais_windows.zip` | **Ancienne** version du relais (avec `installer.bat`). Obsolète : ne pas l'utiliser, prendre `RelaisCaisseAP-Setup.exe`. |

Les deux modules dépendent uniquement de `point_of_sale` et sont
indépendants : on peut installer l'un, l'autre, ou les deux.

---

## 3. Quel module, quel chemin choisir ?

```
Votre TPE est-il branché au réseau du magasin (câble Ethernet / Wi-Fi)
et parle-t-il Caisse-AP (cas des TPE Ingenico, PAX… déployés en France) ?
│
├── OUI ──► module l10n_fr_pos_caisse_ap_ip
│           │
│           ├── Le serveur Odoo peut joindre le TPE
│           │   (Odoo installé dans le magasin, VPN, ou redirection de port)
│           │      ──► Transport « Serveur Odoo »  : rien à installer sur le PC de caisse
│           │
│           └── Odoo est hébergé ailleurs (Odoo.sh, odoo.com, datacenter)
│               et ne peut pas joindre l'adresse privée du TPE
│                  ──► Transport « Relais local »  : installer le relais Windows
│                      sur chaque PC de caisse (section 7)
│
└── NON, le TPE est en USB / série, piloté par pywebdriver ou une POSBox
            ──► module pos_payment_terminal (section 8)
```

Schéma des deux transports Caisse-AP :

```
 Transport « Serveur Odoo »
   Caisse (navigateur) ──► serveur Odoo ──TCP──► TPE (ou redirection de port ──► TPE)

 Transport « Relais local »
   Caisse (navigateur) ──► serveur Odoo : fabrique et analyse le message Caisse-AP
   Caisse (navigateur) ──HTTP──► relais 127.0.0.1:8099 (PC de caisse) ──TCP──► TPE
```

Dans les deux cas, le protocole Caisse-AP est géré **uniquement par le serveur
Odoo** (en Python). Le relais ne fait que transporter les octets.

---

## 4. Prérequis

**Côté serveur Odoo**

- Odoo **20** avec le module `point_of_sale`.
- Ce dossier (`pos_payment`) présent dans l'`addons_path` d'Odoo.
- Optionnel : la bibliothèque Python `pycountry`, seulement si la devise
  n'est ni EUR, ni XPF, ni USD.
- Transport « Serveur Odoo » : le serveur doit pouvoir **sortir** en TCP vers
  le TPE (ou vers le serveur de redirection de ports). Avec plusieurs workers,
  prévoir `limit_time_real` ≥ 200 s : un paiement peut occuper une requête
  jusqu'à 180 s.

**Côté PC de caisse**

- Windows 10 ou 11 (pour le relais).
- **Chrome, Edge ou Brave version 142 ou plus récente.** Firefox et Safari ne
  fonctionnent pas (pas de LNA).
- Un compte administrateur Windows, uniquement pour installer le relais.

**Côté TPE**

- TPE allumé, branché au réseau du magasin, avec le service Caisse-AP IP
  activé (port **8888** en général). Son adresse IP se lit dans le menu réseau
  (Ingenico : `F > Telium Manager > Initialisation > Réseau`) ou se demande à
  l'installateur du TPE.

---

## 5. Installer les modules dans Odoo

> Odoo hébergé (Odoo.sh) : le dossier doit être dans le dépôt de l'instance ;
> l'installation se fait ensuite depuis le menu *Applications*.

1. **Ajouter le dossier à l'`addons_path`** du fichier de configuration d'Odoo
   (par exemple `/etc/odoo/odoo20.conf`), séparé par une virgule :

   ```ini
   addons_path = ...,/chemin/vers/psbe-sicalait/pos_payment
   ```

2. **Installer** le ou les modules (première fois : `-i`, mise à jour : `-u`) :

   ```bash
   cd /chemin/vers/odoo20
   ./odoo-bin -c /etc/odoo/odoo20.conf -d <votre_base> \
       -i l10n_fr_pos_caisse_ap_ip --stop-after-init
   # et/ou
   ./odoo-bin -c /etc/odoo/odoo20.conf -d <votre_base> \
       -i pos_payment_terminal --stop-after-init
   ```

   Ou, depuis l'interface : *Applications* > *Mettre à jour la liste des
   applications* > chercher « Caisse-AP » ou « POS Payment Terminal » >
   *Activer*.

3. **Redémarrer le service Odoo** (par exemple `sudo systemctl restart
   odoo20`). Sans redémarrage, la caisse ne voit pas le nouveau code.

4. Sur chaque PC de caisse, **recharger la caisse** avec **Ctrl+F5**.

---

## 6. Configurer `l10n_fr_pos_caisse_ap_ip` (Caisse-AP)

### 6.1 Créer ou modifier le moyen de paiement

Menu **Point de vente > Configuration > Moyens de paiement**, ouvrir (ou créer)
le moyen « Carte » de la caisse concernée :

| Champ | Valeur |
|---|---|
| **Journal** | Un journal de type **Banque** (pas « Espèces », sinon le champ *Intégrer avec* reste invisible). |
| **Intégration** | **Terminal** |
| **Intégrer avec** | **Caisse AP over IP (France only)** |

Un onglet **Caisse-AP** apparaît alors :

| Champ | Quoi mettre |
|---|---|
| **Marque du terminal** | **PAX** si c'est écrit PAX sur le TPE, sinon **Ingenico ou autre marque**. ⚠️ Une mauvaise marque fait refuser tous les paiements par un Ingenico (« type d'action demandé inconnu ») alors que le test de connexion réussit. |
| **Transport** | **Serveur Odoo** ou **Relais local sur le PC de caisse** (voir 6.2 et 6.3). |
| **URL du relais** | (transport relais uniquement) `http://localhost:8099`. Ne pas changer, sauf si le port a été modifié dans le relais. |
| **Adresse IP du terminal** | Voir 6.2 / 6.3 selon le transport. |
| **Port du terminal** | `8888` en direct, ou le port de redirection dédié au TPE. |
| **Mode de paiement** | **Carte**. **Chèque** uniquement pour un moyen « Chèque » avec une imprimante de chèques branchée sur le TPE (ex. Ingenico i2200). |

> Un TPE = un moyen de paiement. Si le magasin a 3 caisses avec chacune son
> TPE, créez 3 moyens de paiement (par exemple « CB Caisse 1 », « CB Caisse 2 »…).

### 6.2 Transport « Serveur Odoo »

C'est le serveur Odoo qui ouvre la connexion vers le TPE.

- **Adresse IP du terminal** : l'adresse du TPE **vue depuis le serveur Odoo**.
  - Serveur dans le même réseau / VPN : l'IP du TPE, ex. `172.17.240.136`.
  - Serveur sur Internet avec redirection de ports : l'adresse du serveur de
    redirection, ex. `51.210.183.121`.
- **Port** : `8888` en direct ; avec redirection, le port dédié à ce TPE
  (ex. `12701`).
- **Rien à installer sur le PC de caisse.**
- Vérifier que le pare-feu du serveur autorise la sortie TCP vers le TPE (ou
  la redirection), et que la redirection de ports est en place.

### 6.3 Transport « Relais local »

C'est le navigateur de la caisse qui passe par le relais installé sur le PC.

1. Installer le relais sur **chaque PC de caisse** : voir la
   [section 7](#7-installer-le-relais-windows-relais-caisse-ap).
2. **Transport** = *Relais local sur le PC de caisse*.
3. **URL du relais** = `http://localhost:8099`.
   ⚠️ N'écrivez **pas** l'adresse du TPE ici : le relais est toujours sur le PC
   de la caisse, donc `localhost`.
4. **Adresse IP du terminal** = l'adresse du TPE **sur le réseau du magasin**,
   ex. `172.17.240.136`.
5. **Port** = `8888`.
6. Sur chaque PC de caisse, autoriser l'**accès au réseau local** dans le
   navigateur (voir [7.4](#74-autoriser-le-navigateur-accès-au-réseau-local)).

### 6.4 Tester la connexion

Sur la fiche du moyen de paiement, bouton **Tester la connexion**.
**Il n'envoie aucun paiement et ne débite personne** : il ouvre puis ferme une
connexion vers le TPE.

- Transport *Serveur Odoo* : le test part du serveur Odoo.
- Transport *Relais local* : le test part **du PC où le navigateur est
  ouvert**. Faites-le donc **depuis le PC de caisse**, pas depuis votre bureau.

| Message | Signification | Que faire |
|---|---|---|
| « Connexion à … réussie » | Le serveur Odoo joint le TPE. | Rien, c'est bon. |
| « Impossible de joindre … depuis le serveur Odoo » | Le serveur ne joint pas le TPE. | TPE allumé ? Adresse/port ? Redirection de ports ? Pare-feu ? |
| « Relais OK et terminal … joignable » | Relais et TPE répondent. | Rien, c'est bon. |
| « Relais OK, mais le terminal … ne répond pas » | Le relais marche, pas le TPE. | TPE allumé ? Câble réseau ? Bonne IP ? |
| « Le relais refuse cette adresse Odoo » | L'adresse d'Odoo n'est pas autorisée dans le relais. | Relancer l'installeur du relais avec la bonne adresse Odoo. |
| « Le Relais Caisse-AP ne répond pas sur cet ordinateur » | Relais arrêté, ou navigateur qui bloque. | Voir [Dépannage](#11-dépannage). |
| « Saisissez d'abord l'adresse et le port » | Fiche incomplète. | Remplir adresse et port, enregistrer. |

---

## 7. Installer le relais Windows (Relais Caisse-AP)

À faire **uniquement** si un moyen de paiement utilise le transport
*Relais local*, et **sur chaque PC de caisse** qui encaisse par carte.

Ce qu'il faut savoir sur le relais :

- il n'a **pas de fenêtre** : c'est normal ;
- il démarre **tout seul avec Windows** (tâche planifiée « Relais Caisse-AP »,
  compte système) et se relance tout seul en 5 minutes au plus s'il s'arrête ;
- il n'écoute que sur `127.0.0.1:8099` : **personne d'autre sur le réseau ne
  peut l'utiliser**, et il n'accepte que les adresses Odoo autorisées ;
- il n'envoie qu'aux adresses de réseau local (10.x, 172.16-31.x, 192.168.x) ;
- un seul paiement à la fois par TPE ;
- les numéros de carte ne sont **jamais** écrits dans son journal ;
- **rien d'autre à installer** : l'installeur contient son propre Python.

### 7.1 Récupérer l'installeur

Le fichier s'appelle **`RelaisCaisseAP-Setup.exe`** (environ 8 Mo). Il est
fourni dans le dépôt :
[`l10n_fr_pos_caisse_ap_ip/relais_windows/RelaisCaisseAP-Setup.exe`](l10n_fr_pos_caisse_ap_ip/relais_windows/RelaisCaisseAP-Setup.exe).
Après une modification du relais, refabriquez-le et recommitez-le (voir
[section 13](#13-pour-les-développeurs--tests-et-fabrication-de-linstalleur)).

Copiez-le sur le PC de caisse (clé USB, partage réseau…).

### 7.2 Installation pas à pas

1. **Aucun paiement ne doit être en cours.**
2. Double-cliquez sur `RelaisCaisseAP-Setup.exe`.
3. Si Windows affiche « **Windows a protégé votre ordinateur** » (programme
   non signé) : cliquez sur **Informations complémentaires**, puis **Exécuter
   quand même**.
4. Répondez **Oui** à la demande d'autorisation administrateur.
5. Page d'accueil : **Suivant**.
6. Page **« Adresse de votre Odoo »** : ouvrez la caisse Odoo dans le
   navigateur et copiez l'adresse affichée en haut. Exemples :
   - `https://votre-societe.odoo.com`
   - `http://172.17.240.172:8069`

   La fin de l'adresse (`/pos/ui…`) est retirée automatiquement. Plusieurs
   Odoo (test + production) : séparez les adresses par une virgule.
7. Cliquez sur **Installer**. L'installeur copie les fichiers, crée la tâche de
   démarrage automatique, lance le relais et **vérifie lui-même qu'il répond**
   (30 secondes au plus).
8. La page **« Le relais est installé et fonctionne »** confirme que tout est
   bon. Si l'installation échoue, un message donne la raison.

Si une ancienne version (installée avec `installer.bat`) existe, elle est
remplacée automatiquement.

### 7.3 Vérifier que le relais tourne

Dans le menu **Démarrer > Relais Caisse-AP** :

| Raccourci | Rôle |
|---|---|
| **Vérifier le relais** | Ouvre `http://localhost:8099/hello`. Une ligne avec `"ok": true` = le relais tourne. (`"origin_allowed": false` est normal sur cette page.) |
| **Journal du relais** | Ce que le relais a fait, avec les erreurs. |
| **Mode d'emploi** | Le mode d'emploi du relais (`LISEZMOI.txt`). |
| **Désinstaller** | Retire le relais. |

### 7.4 Autoriser le navigateur (accès au réseau local)

Sur **chaque** PC de caisse, une seule fois :

1. Ouvrez le site Odoo dans Chrome ou Edge.
2. Cliquez sur l'icône **à gauche de l'adresse** > **Paramètres du site**.
3. **Accès au réseau local** (ou « Applications sur l'appareil ») >
   **Autoriser**.
4. Rechargez la page avec **Ctrl+F5**.

Si vous ne le faites pas à l'avance, le navigateur pose la question au premier
paiement ou au premier test : cliquez sur **Autoriser**.

### 7.5 Dernière étape : tester depuis la caisse

Toujours **depuis le PC de caisse** : ouvrez la fiche du moyen de paiement
dans Odoo et cliquez sur **Tester la connexion** (voir [6.4](#64-tester-la-connexion)).
Le message attendu est **« Relais OK et terminal … joignable »**.

### 7.6 Installation sans question (plusieurs caisses)

Dans une invite de commandes **administrateur** :

```bat
start /wait RelaisCaisseAP-Setup.exe /S /ORIGINES=https://votre-societe.odoo.com
echo %ERRORLEVEL%
```

| Code retour | Signification |
|---|---|
| `0` | Installation réussie |
| `2` | Adresse Odoo absente ou incorrecte |
| `3` | Échec de l'installation |

Désinstallation silencieuse : `"C:\Program Files\RelaisCaisseAP\Desinstaller.exe" /S`.

### 7.7 Ce qui est installé

Dans `C:\Program Files\RelaisCaisseAP` :

| Élément | Rôle |
|---|---|
| `relais_caisse_ap.py` | Le relais |
| `outil_installation.py` | Outil utilisé par l'installeur (configuration, vérification) |
| `python\` | Python officiel de python.org, réservé au relais |
| `relais_caisse_ap.ini` | Les réglages |
| `relais_caisse_ap.log` | Le journal (3 anciens fichiers au plus) |
| `LISEZMOI.txt` | Le mode d'emploi |
| `Desinstaller.exe` | La désinstallation |

### 7.8 Réglages avancés (`relais_caisse_ap.ini`)

À ouvrir avec le **Bloc-notes lancé en administrateur** :

| Réglage | Rôle | Défaut |
|---|---|---|
| `port` | Port du relais sur le PC (à reporter dans « URL du relais » dans Odoo) | `8099` |
| `origines_autorisees` | Adresses Odoo autorisées, séparées par des virgules ; vide = tout refuser | (saisie à l'installation) |
| `destinations_autorisees` | Réseaux où se trouvent les TPE | `10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16` |
| `delai_max_tpe` | Attente maximale de la réponse du TPE, en secondes | `180` |

Le joker `*` est accepté (`https://*.odoo.com`) mais autorise alors **tous**
les sites Odoo hébergés : préférez l'adresse exacte.

Après une modification, redémarrez le PC, ou en administrateur :

```bat
schtasks /End /TN "Relais Caisse-AP"
schtasks /Run /TN "Relais Caisse-AP"
```

### 7.9 Changer l'adresse d'Odoo, mettre à jour, désinstaller

- **Changer l'adresse d'Odoo** : relancez `RelaisCaisseAP-Setup.exe`.
  L'adresse actuelle est déjà remplie, corrigez-la. Les autres réglages sont
  conservés.
- **Mettre à jour** : lancez le nouvel installeur par-dessus l'ancien, en
  dehors d'un paiement.
- **Désinstaller** : menu Démarrer > Relais Caisse-AP > Désinstaller, ou
  « Applications installées » de Windows.

> Le relais est un script Python standard (bibliothèque standard uniquement,
> Python 3.10+). Sur un PC Linux, il peut être lancé à la main :
> `python3 relais_caisse_ap.py --config relais_caisse_ap.ini` (copier
> `relais_caisse_ap.ini.exemple` et remplir `origines_autorisees`). Seule
> l'installation Windows est automatisée.

---

## 8. Configurer `pos_payment_terminal` (pywebdriver / POSBox)

À utiliser si le TPE est piloté par **pywebdriver** (recommandé) ou une
**POSBox/IoTBox** avec `hw_telium_payment_terminal` (TPE Ingenico Telium en
USB/série). Odoo 20 n'ayant plus le service `hw_proxy` de la POSBox, le module
embarque son propre client qui parle à pywebdriver depuis le navigateur.

### 8.1 Réglages du point de vente

**Point de vente > Configuration > Paramètres**, bloc **Payment Terminals** :

1. Cocher **OCA Payment Terminal**.
2. **Payment Terminal Proxy URL** : l'adresse de pywebdriver, avec une **IP
   privée écrite en chiffres**, ex. `http://192.168.1.50:8069`.
3. **Use Local Network Access** : laisser **coché** (cas normal : Odoo en
   `https://`, pywebdriver en `http://` sans certificat). Avec LNA coché, une
   URL `https://` est transformée en `http://`. Décocher seulement si
   pywebdriver est servi en HTTPS avec un certificat valide.
4. **Hide Back Button** (coché par défaut) : empêche de revenir au panier
   pendant qu'un paiement TPE est en cours.
5. Enregistrer.

### 8.2 Le moyen de paiement

**Point de vente > Configuration > Moyens de paiement**, moyen « Carte » :

| Champ | Valeur |
|---|---|
| Journal | Un journal **Banque** |
| Intégration | **Terminal** |
| Intégrer avec | **OCA Payment Terminal** |
| Onglet *OCA Payment Terminal* > Mode de paiement | **Carte** (ou **Chèque** pour l'imprimante de chèques) |
| Identifiant du terminal | **Laisser vide**, sauf si un même pywebdriver pilote plusieurs TPE (mettre alors le nom donné dans son `config.ini`) |

### 8.3 Sur chaque PC de caisse

- Autoriser l'**accès au réseau local** dans le navigateur (même procédure
  qu'en [7.4](#74-autoriser-le-navigateur-accès-au-réseau-local)). Sinon, le
  premier paiement peut échouer en « injoignable » pendant que la question
  s'affiche : renvoyez-le une fois la permission accordée. Le menu **LNA** du
  POS affiche l'état de la permission.
- Vérifier que pywebdriver répond en CORS :

  ```bash
  curl -i -X OPTIONS -H 'Origin: https://votre-odoo' \
       http://<IP-pywebdriver>:<port>/hw_proxy/status_json
  ```

  La réponse doit contenir l'en-tête `Access-Control-Allow-Origin`.

### 8.4 À savoir

- **Paiement rapide (Fast Payment)** : le réglage v18 par moyen de paiement
  n'existe plus. Utilisez le réglage natif **« Valider automatiquement la
  commande »** (*Point de vente > Configuration > Paramètres*).
- Les **remboursements** ne sont pas gérés : le moyen de paiement n'est pas
  proposé sur les commandes de remboursement, et les montants nuls ou négatifs
  sont refusés.

---

## 9. Ajouter le moyen de paiement à la caisse

Créer le moyen de paiement ne suffit pas : il faut l'**ajouter au point de
vente**.

1. **Point de vente > Configuration > Paramètres** (ou la fiche du point de
   vente), choisir le point de vente concerné en haut.
2. Section **Paiement** > **Moyens de paiement** : ajouter le moyen
   « CB … » créé plus haut.
3. Enregistrer, puis fermer et rouvrir la session de caisse (ou Ctrl+F5).

---

## 10. Encaisser au quotidien

Guide complet pour les caissiers :
[`l10n_fr_pos_caisse_ap_ip/doc/GUIDE_UTILISATION.md`](l10n_fr_pos_caisse_ap_ip/doc/GUIDE_UTILISATION.md).
L'essentiel :

> **Règle d'or : en cas de doute, regardez le ticket du TPE avant toute
> action.** Un client débité deux fois est plus grave qu'un paiement à refaire.

### 10.1 Avant le premier paiement de la journée

- Le TPE est allumé et sur son écran d'attente.
- Caisse en transport *Relais local* : ouvrir `http://localhost:8099/hello`
  (ou Démarrer > Relais Caisse-AP > Vérifier le relais) et voir `"ok": true`.

### 10.2 Encaisser une carte

1. Ajouter les articles, aller à l'écran **Paiement**.
2. Choisir le moyen de paiement carte (ex. « CB Caisse 1 »), puis **Envoyer**.
3. Le TPE affiche le montant ; le client présente sa carte et tape son code.
4. **Attendre la réponse, ne pas cliquer plusieurs fois sur Envoyer.**
5. Résultat :
   - **Accepté** : la ligne est validée, la commande peut être validée.
   - **Refusé** : la ligne passe en **Réessayer**. Autre carte, ou renvoyer.
   - **Résultat inconnu** : voir 10.4.

Le **remboursement** (montant négatif) est envoyé au TPE en crédit avec
Caisse-AP. Le mode **Chèque** fonctionne de la même façon (le TPE imprime le
chèque).

### 10.3 Les boutons Annuler et Forcer

- **Annuler** arrête l'attente **dans Odoo seulement**. Le protocole ne peut pas
  annuler le TPE : **appuyez aussi sur le bouton rouge du TPE** avant de
  renvoyer, sinon risque de double débit.
- **Forcer** marque la ligne payée **sans attendre le TPE**. À utiliser
  **uniquement** si le ticket du TPE indique **ACCEPTÉ**.

### 10.4 « Résultat inconnu »

Le montant est parti vers le TPE mais la réponse n'est pas revenue (réseau
coupé, TPE éteint…). **Le client a peut-être été débité.**

1. Regarder le TPE et son ticket.
2. Ticket **ACCEPTÉ** → cliquer sur **Forcer**.
3. Ticket **REFUSÉ** ou pas de ticket → **bouton rouge du TPE**, **Annuler**
   dans Odoo, puis refaire le paiement.
4. En cas de doute : appeler l'administrateur **avant** de renvoyer (noter
   l'heure, le nom du TPE, le message).

---

## 11. Dépannage

| Symptôme | Cause probable | Solution |
|---|---|---|
| Le champ **Intégrer avec** n'apparaît pas | Le journal du moyen de paiement est de type Espèces | Choisir un journal **Banque**. |
| Le choix « Caisse AP over IP » n'existe pas | Module non installé ou Odoo non redémarré | Installer le module, redémarrer Odoo (section 5). |
| La caisse ne voit pas les changements | Bundles du POS non régénérés | Redémarrer Odoo, puis **Ctrl+F5** sur la caisse. |
| Le test réussit, mais **chaque paiement est refusé aussitôt** (« type d'action demandé inconnu ») | Ingenico réglé en « PAX » | *Marque du terminal* = **Ingenico ou autre marque**. |
| « Le Relais Caisse-AP ne répond pas » et `localhost:8099/hello` **ne s'ouvre pas** | Relais arrêté | Attendre 5 min ou redémarrer le PC ; lire le **Journal du relais** (ligne `cannot start`) ; relancer l'installeur ; vérifier que l'antivirus n'a pas mis en quarantaine `C:\Program Files\RelaisCaisseAP`. |
| `localhost:8099/hello` **s'ouvre**, mais Odoo dit que le relais ne répond pas | Le navigateur bloque l'accès au réseau local | Autoriser l'**accès au réseau local** (7.4), puis Ctrl+F5. Vérifier la version de Chrome/Edge (142+). |
| « Le relais refuse cette adresse Odoo » | Adresse Odoo non autorisée | Relancer l'installeur avec l'adresse exacte affichée dans le navigateur. |
| « destination not allowed » | L'adresse du TPE n'est pas une adresse de réseau local | Corriger l'adresse dans Odoo, ou l'ajouter à `destinations_autorisees`. |
| « a payment is already running on this terminal » | Un paiement est déjà en cours sur ce TPE | Le terminer ou l'annuler sur le TPE (bouton rouge), puis recommencer. |
| « Impossible de joindre … depuis le serveur Odoo » | Route serveur → TPE absente | TPE allumé ? Redirection de ports ? Pare-feu ? IP de sortie d'Odoo autorisée sur le serveur de redirection ? |
| `pos_payment_terminal` : « proxy injoignable » | URL vide, LNA refusé, navigateur non Chromium, CORS absent, pywebdriver éteint | Vérifier chaque point de la section 8. |

Journaux utiles :

- **Serveur Odoo** : les messages du logger `odoo.addons.l10n_fr_pos_caisse_ap_ip`
  (données de carte masquées).
- **Relais** : Démarrer > Relais Caisse-AP > Journal du relais
  (`C:\Program Files\RelaisCaisseAP\relais_caisse_ap.log`).

---

## 12. Migration depuis une ancienne version (v17 / v18)

### `l10n_fr_pos_caisse_ap_ip` (depuis v17)

- Les noms de champs v17 sont conservés : adresses, ports et modes des moyens
  de paiement passent tels quels.
- Le script `migrations/20.0.1.0.0/post-migrate.py` convertit
  `use_payment_terminal = 'fr-caisse_ap_ip'` en *Intégration = Terminal* /
  *Intégrer avec = Caisse AP over IP*, **si l'ancienne colonne existe encore**.
  Sinon (base passée par la plateforme de migration Odoo), il écrit un
  avertissement : reconfigurer les moyens à la main (section 6).
- Le nouveau champ *Transport* vaut **Serveur Odoo** par défaut : même
  comportement qu'en v17.
- ⚠️ Le nouveau champ *Marque du terminal* vaut **Ingenico ou autre marque** :
  mettre **PAX** à la main sur les moyens de paiement des TPE PAX.

### `pos_payment_terminal` (depuis v18)

- La conversion automatique ne se fait que lors d'une **mise à jour (`-u`)**
  d'un module v18 encore installé, dont la colonne `use_payment_terminal`
  existe encore.
- Base migrée par la plateforme Odoo : installer le module (`-i`), puis
  reconfigurer chaque moyen carte : *Intégrer avec = OCA Payment Terminal*,
  *Mode de paiement*, *Identifiant du terminal* (section 8.2).
- Remplacer le « Fast Payment » par « Valider automatiquement la commande ».

---

## 13. Pour les développeurs : tests et fabrication de l'installeur

### Tests des modules Odoo

```bash
odoo-bin -c <config.conf> \
  --addons-path=<enterprise20>,<odoo20>/addons,<odoo20>/odoo/addons,<psbe-sicalait>,<psbe-sicalait>/pos_payment \
  -d <base_de_test> -i <module> -u <module> \
  --test-tags /<module> --stop-after-init
```

Avec `<module>` = `l10n_fr_pos_caisse_ap_ip` ou `pos_payment_terminal`. Les
tests JS (hoot) sont lancés par un test Python : un Chrome headless doit être
disponible.

### Tests du relais

```bash
cd l10n_fr_pos_caisse_ap_ip/relais_windows
python3 -m unittest discover -s tests
```

Un faux TPE est fourni pour les essais : `tests/fake_tpe.py`.

### Fabriquer `RelaisCaisseAP-Setup.exe` (sous Linux)

Paquets nécessaires : `nsis` (makensis), `curl`, `unzip`, `python3`.

```bash
cd l10n_fr_pos_caisse_ap_ip/relais_windows
python3 -m unittest discover -s tests
construction/construire.sh
```

Le script télécharge le Python officiel embarquable pour Windows (32 bits,
empreinte SHA-256 vérifiée), prépare les fichiers et produit
`relais_windows/RelaisCaisseAP-Setup.exe`, qui remplace celui du dépôt :
pensez à le commiter. La version de l'installeur est celle de `VERSION` dans
`relais_caisse_ap.py`.

---

## 14. Documentation détaillée des modules

### `l10n_fr_pos_caisse_ap_ip` (Caisse-AP)

| Document | Contenu |
|---|---|
| [`README.rst`](l10n_fr_pos_caisse_ap_ip/README.rst) | Fiche OCA du module (anglais) |
| [`readme/DESCRIPTION.md`](l10n_fr_pos_caisse_ap_ip/readme/DESCRIPTION.md) | Description du module et des deux transports (anglais) |
| [`readme/CONFIGURE.md`](l10n_fr_pos_caisse_ap_ip/readme/CONFIGURE.md) | Configuration pas à pas (anglais) |
| [`readme/CONTRIBUTORS.md`](l10n_fr_pos_caisse_ap_ip/readme/CONTRIBUTORS.md) · [`readme/CREDITS.md`](l10n_fr_pos_caisse_ap_ip/readme/CREDITS.md) | Contributeurs et financement |
| [`doc/GUIDE_UTILISATION.md`](l10n_fr_pos_caisse_ap_ip/doc/GUIDE_UTILISATION.md) | **Guide caissier** : encaisser, Annuler / Forcer, résultat inconnu, messages |
| [`doc/RESUME_CAISSE_AP_V20.md`](l10n_fr_pos_caisse_ap_ip/doc/RESUME_CAISSE_AP_V20.md) | Résumé de la migration v20 et du relais, recette, points ouverts, PAX / Ingenico |
| [`doc/DESIGN_CAISSE_AP_V20.md`](l10n_fr_pos_caisse_ap_ip/doc/DESIGN_CAISSE_AP_V20.md) | Conception technique |
| [`doc/PLAN_CAISSE_AP_V20.md`](l10n_fr_pos_caisse_ap_ip/doc/PLAN_CAISSE_AP_V20.md) | Plan d'implémentation |
| [`relais_windows/LISEZMOI.md`](l10n_fr_pos_caisse_ap_ip/relais_windows/LISEZMOI.md) | **Mode d'emploi du relais** : installation, réglages, dépannage |
| [`relais_windows/relais_caisse_ap.ini.exemple`](l10n_fr_pos_caisse_ap_ip/relais_windows/relais_caisse_ap.ini.exemple) | Exemple de réglages du relais |

### `pos_payment_terminal` (pywebdriver / POSBox)

| Document | Contenu |
|---|---|
| [`README.rst`](pos_payment_terminal/README.rst) | Fiche OCA du module (anglais) |
| [`readme/DESCRIPTION.md`](pos_payment_terminal/readme/DESCRIPTION.md) | Description (anglais) |
| [`readme/INSTALL.md`](pos_payment_terminal/readme/INSTALL.md) | Installation, LNA, migration depuis v18 (anglais) |
| [`readme/CONFIGURE.md`](pos_payment_terminal/readme/CONFIGURE.md) | Configuration (anglais) |
| [`readme/USAGE.md`](pos_payment_terminal/readme/USAGE.md) | Utilisation en caisse (anglais) |
| [`readme/CONTRIBUTORS.md`](pos_payment_terminal/readme/CONTRIBUTORS.md) | Contributeurs |
| [`doc/RESUME_MIGRATION_V20.md`](pos_payment_terminal/doc/RESUME_MIGRATION_V20.md) | Résumé de la migration v18 → v20, configuration, recette |
| [`doc/PLAN_MIGRATION_V20.md`](pos_payment_terminal/doc/PLAN_MIGRATION_V20.md) | Plan de migration |

### Liens externes

- Protocole Caisse-AP : <https://associationdupaiement.fr/protocoles/protocole-caisse/>
- pywebdriver : <https://github.com/akretion/pywebdriver>
- Dépôts OCA d'origine : <https://github.com/OCA/l10n-france> · <https://github.com/OCA/pos>
