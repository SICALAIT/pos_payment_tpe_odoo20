# Conception — Caisse-AP sur IP pour Odoo 20 : chemin serveur + relais Windows

> **Mise à jour du 15/12/2026 :** l'installation du relais par `installer.bat` décrite
> ici est remplacée par `RelaisCaisseAP-Setup.exe`. Voir `RESUME_CAISSE_AP_V20.md`, section 9.

Date : 14/12/2026 — Statut : **à valider** avant le plan d'implémentation.

## 1. Pourquoi

En v17, SICALAIT encaisse la carte avec le module OCA **`l10n_fr_pos_caisse_ap_ip`**
(17.0.1.4.0, base `sicalait_staging`). C'est le **serveur Odoo** qui parle Caisse-AP
(protocole bancaire français, TCP brut) au TPE, à travers des redirections de ports sur
**51.210.183.121**, avec un port par TPE (ex. « CB SAINT JOSEPH » → `:12701` et `:12702`, JD-24 →
`:12499`). Il y a 28 moyens de paiement réglés ainsi. `pos_payment_terminal` n'était pas utilisé.

En v20, Odoo sera hébergé chez Odoo. Décision de l'utilisateur : **migrer ce module en v20
ET ajouter un relais Windows**, pour avoir deux chemins vers chaque TPE :

```
 Chemin « Serveur » (v17, par défaut)
   POS ──RPC──▶ serveur Odoo ──TCP──▶ 51.210.183.121:<port> ──▶ TPE

 Chemin « Relais local » (nouveau)
   POS ──RPC──▶ serveur Odoo : construit le message Caisse-AP
   POS ──HTTP+LNA──▶ relais 127.0.0.1:8099 (PC Windows) ──TCP──▶ TPE (réseau magasin)
   POS ──RPC──▶ serveur Odoo : lit la réponse du TPE
```

Le relais sert quand le chemin serveur est indisponible ou non voulu (redirection absente,
pare-feu, test en magasin). Le choix se fait **par moyen de paiement**, donc par TPE.

## 2. Objectifs, non-objectifs, anti-objectifs

**Objectifs**
1. `l10n_fr_pos_caisse_ap_ip` fonctionne en Odoo 20, avec le même comportement que la v17
   sur le chemin serveur.
2. Les réglages v17 (adresse, port, mode des 28 moyens) passent tels quels lors de la
   migration de la base. Les noms de champs restent identiques.
3. Le chemin « Relais local » fonctionne depuis un POS hébergé hors magasin.
4. Un bouton **« Tester la connexion »** sur la fiche du moyen de paiement dit si le TPE
   est joignable par le chemin choisi, **sans paiement**.
5. Des aides de champs complètes pour un débutant (à quoi ça sert, quoi saisir, où trouver
   la valeur, exemple), en anglais dans le code et traduites en français.
6. Le relais s'installe sur un PC Windows de caisse par une procédure pas à pas et démarre
   seul avec Windows.

**Non-objectifs**
- La logique Caisse-AP dans le navigateur ou dans le relais : elle reste **uniquement en
  Python côté serveur**. Le relais ne fait que transporter les octets.
- La refonte des remboursements, chèques et partiels : on garde le comportement OCA
  (`CD=1` si montant négatif, `CC=00C` en mode chèque).
- La génération d'un `.exe` ou d'un service Windows natif : documentée comme option, pas livrée.
- `pos_payment_terminal` (pywebdriver) : il reste tel que migré. Seules ses aides de
  champs sont réécrites pour un débutant, dont « Identifiant du terminal », comme demandé.
  Son bouton de test n'est pas fait, car SICALAIT n'utilise pas pywebdriver pour joindre
  ses TPE.
- La décision Fast Payment : reportée après la recette.

**Anti-objectifs (c'est un échec même si « ça marche »)**
- **Un client débité deux fois.** Si la réponse du TPE n'arrive pas après l'envoi du montant
  (délai dépassé, connexion coupée, relais arrêté), le résultat est **« inconnu »**, et non
  « échec ». La ligne passe en état « à forcer » (`force_done`), avec un message demandant de
  regarder le ticket du TPE : ACCEPTÉ → « Forcer », sinon « Réessayer ». Seule une erreur
  **avant** l'envoi (connexion refusée, adresse fausse) est un échec simple.
- **Deux transactions envoyées en même temps au même TPE** par le relais.
- **Le relais joignable depuis le réseau, ou utilisable par un site web quelconque.**
- **Des données de carte dans les journaux** (balises `AA`, `AB`, `AI`).
- **Un test de connexion qui envoie un message au TPE.**

## 3. Contraintes

- Odoo 20 (sources saas-19.5), Owl 3 (préfixe `this.` dans les templates, pas de
  `useState`/`useRef`/`reactive`). Les sources Odoo ne sont pas modifiées.
- Base de départ : **OCA `l10n-france` 19.0** `l10n_fr_pos_caisse_ap_ip` 19.0.1.0.0.
  Différence notée avec la v17 en service : la 19.0 n'envoie plus `BF=0` (paiement partiel
  refusé). À trancher au constructeur, après lecture de l'historique OCA. Par défaut, on garde
  `BF=0`, comme la v17 qui fonctionne avec ces TPE.
- v20 : le fournisseur de terminal est `payment_provider` (sélection
  `_get_terminal_provider_selection`), et non plus `use_payment_terminal`. La valeur reste
  `fr-caisse_ap_ip`. Un script de migration recopie l'ancienne valeur si la colonne v17
  existe encore. Le registre JS est `pos_payment_providers`.
- Emplacement : `psbe-sicalait/pos_payment/l10n_fr_pos_caisse_ap_ip/`. Tout le travail est
  dans ce dossier, avec le relais dans son sous-dossier `relais_windows/`. Licence AGPL-3.
- LNA (Chrome/Edge ≥ 142) : `fetch` avec `targetAddressSpace` (`http://localhost` →
  « loopback »), via `getLNATargetAddressSpace` / `initLNA` de
  `@point_of_sale/app/utils/init_lna`. Ce fichier est déjà chargé dans `web.assets_backend`
  par le cœur. `rpc()`/XHR ne convient pas.
- Relais : **Python 3.10+, bibliothèque standard uniquement**, un seul fichier de code,
  testable sous Linux.
- Aucun paiement réel sur un TPE sans accord explicite de l'utilisateur.

## 4. Approches envisagées

| # | Approche | Retenue |
|---|---|---|
| A | Chemin serveur seul (v17 migrée) | Non. L'utilisateur veut aussi le relais. |
| B | Relais seul, protocole Caisse-AP dans le relais | Non. Cela dupliquerait le protocole hors d'Odoo et perdrait le chemin v17 qui marche. |
| C | **Module v20 avec deux chemins au choix par moyen de paiement ; le protocole reste en Python serveur ; le relais transporte seulement les octets** | **Oui** |

Avec C, il n'existe qu'une seule implémentation du protocole, déjà éprouvée en production
v17. Le relais est réduit au strict minimum et facile à relire. Les deux chemins donnent le
même résultat au POS.

## 5. Ce qui est décidé

### 5.1 Champs (`pos.payment.method`)

Champs conservés, mêmes noms que la v17 :
- `fr_caisse_ap_ip_mode` (card/check) ;
- `fr_caisse_ap_ip_address` : IP ou nom DNS ;
- `fr_caisse_ap_ip_port` : défaut 8888.

Nouveaux champs :
- `fr_caisse_ap_ip_transport` : Selection `server` (« Serveur Odoo », par défaut) /
  `relay` (« Relais local du PC de caisse »).
- `fr_caisse_ap_ip_relay_url` : Char, défaut `http://localhost:8099`, visible seulement en
  mode relais.

Les trois champs utiles au POS sont chargés dans le POS par `_load_pos_data_fields` :
`fr_caisse_ap_ip_transport`, `fr_caisse_ap_ip_relay_url`, `fr_caisse_ap_ip_address`/`port`
(pour le relais).

En mode relais, l'adresse est celle **vue depuis le magasin** (ex. `172.17.240.136`, port
8888). En mode serveur, c'est celle vue depuis le serveur (ex. `51.210.183.121`, port 12701).

### 5.2 Serveur — méthodes publiques (appelées par le POS)

- `fr_caisse_ap_ip_send_payment(data)` : comportement OCA, avec la règle « inconnu » de
  l'anti-objectif. Le résultat est `{"payment_status": "success"|"failure"|"issue"|"unknown", ...}`.
- `fr_caisse_ap_ip_prepare_request(data)` (mode relais) : vérifie les données et construit
  le message, puis renvoie `{"message": "<TLV ASCII>", "host", "port", "timeout"}` ou
  `{"payment_status": "issue", "error_message"}`.
- `fr_caisse_ap_ip_process_answer(data, answer)` (mode relais) : reconstruit le message
  attendu à partir des mêmes `data` et applique les mêmes contrôles et la même analyse
  qu'en mode serveur. Il renvoie le même dictionnaire de résultat.
- `fr_caisse_ap_ip_test_connection()` (bouton, mode serveur) : ouvre puis ferme une connexion
  TCP vers adresse:port (5 s), **sans rien envoyer**. Il renvoie `{"ok", "message"}` lisible.

La lecture de la réponse TCP se fait **en boucle**, jusqu'à ce que le TLV soit complet ou que
la connexion soit fermée. Il n'y a plus de `recv(1024)` unique. Une réponse illisible n'arrête
pas le programme.

### 5.3 POS (JS)

`PaymentCaisseAPIP`, enregistré dans `pos_payment_providers` sous `fr-caisse_ap_ip` :
- **Mode serveur** : comme OCA 19.0, avec la règle « inconnu » appliquée à `unknown` et aux
  délais dépassés côté RPC.
- **Mode relais** : on appelle d'abord `prepare_request`, puis `fetch` vers
  `<relay_url>/caisse_ap/send`. Le délai côté navigateur est égal au délai TPE plus 5 s, avec
  LNA. On termine par `process_answer`. Selon l'étape qui échoue :
  - relais injoignable (erreur réseau ou `connect_failed` renvoyé par le relais) : erreur
    simple, on peut réessayer ;
  - erreur après l'envoi : « inconnu ».
- `initLNA` est appelé une fois au démarrage si un moyen de paiement en mode relais existe.
- Annulation : comme OCA (« appuyez sur le bouton rouge du TPE »).

### 5.4 Relais `relais_windows/relais_caisse_ap.py`

Le relais écoute **uniquement sur `127.0.0.1`**, port 8099 par défaut.

Configuration dans `relais_caisse_ap.ini`, posé à côté du script :
- `port` ;
- `origines_autorisees` : origines Odoo exactes, séparées par des virgules ; le joker `*`
  est accepté seulement en début de nom d'hôte, ex. `https://*.odoo.com` ;
- `destinations_autorisees` : par défaut, les réseaux privés `10.0.0.0/8, 172.16.0.0/12,
  192.168.0.0/16` ;
- `delai_max_tpe` : 180 s.

Chaque point d'accès (HTTP/JSON simple) :
- `GET /hello` : renvoie `{"ok": true, "version": "<x.y>"}`.
- `POST /caisse_ap/send` : reçoit `{"host", "port", "message", "timeout"}`. Le relais se
  connecte (10 s), envoie le message, lit en boucle jusqu'à ce que le TLV soit complet, la
  connexion fermée ou le délai écoulé, puis ferme la connexion. Il renvoie
  `{"ok": true, "answer": "<TLV>"}` ou `{"ok": false, "stage": "connect"|"exchange", "error": "<texte>"}`.
  Le champ `stage` permet au POS de distinguer une erreur simple d'un résultat inconnu.
- `POST /caisse_ap/test` : reçoit `{"host", "port"}`. Le relais ouvre puis ferme la
  connexion, **sans rien envoyer**, et renvoie `{"ok", "message"}`.

Garde-fous :
- Une demande dont l'origine n'est pas autorisée est refusée (403) et rien n'est fait.
- Une destination hors liste est refusée.
- Un **verrou par `host:port`** : si un envoi est déjà en cours vers ce TPE, le relais
  renvoie `{"ok": false, "stage": "connect", "error": "paiement déjà en cours sur ce TPE"}`.
  Le verrou est libéré à la fin de l'échange. Le bouton rouge du TPE termine l'échange, ce
  qui le libère aussi.

CORS : la réponse au pré-vol `OPTIONS` renvoie l'origine autorisée,
`Access-Control-Allow-Methods: GET, POST, OPTIONS`, `Access-Control-Allow-Headers: Content-Type`
et `Access-Control-Allow-Private-Network: true`.

Journal : `relais_caisse_ap.log` à côté du script, en rotation (1 Mo × 3). Les valeurs des
balises `AA`, `AB` et `AI` sont masquées.

Installation Windows (`installer.bat`, à lancer **une fois en administrateur**) :
1. vérifie que Python 3.10+ est présent ;
2. copie le fichier ini exemple s'il est absent ;
3. crée une tâche planifiée « Relais Caisse-AP » **au démarrage de Windows, compte SYSTEM**
   (`pythonw relais_caisse_ap.py`), ce qui donne une seule instance par PC quel que soit
   l'utilisateur ;
4. la démarre.

`desinstaller.bat` supprime la tâche. `LISEZMOI.md` donne la procédure pas à pas, la
vérification par `http://localhost:8099/hello` et la mise à jour (remplacer le `.py`, puis
redémarrer la tâche).

### 5.5 Bouton « Tester la connexion » (fiche moyen de paiement)

C'est un widget dans l'onglet Caisse-AP, construit sur le même modèle que `test_epos` du
cœur. Il utilise les valeurs du formulaire, même non enregistrées. Selon le mode :
- **Serveur** : appel RPC `fr_caisse_ap_ip_test_connection`. Le moyen de paiement doit être
  enregistré, sinon le widget l'enregistre d'abord.
- **Relais** : `fetch` vers `/hello`, puis vers `/caisse_ap/test`, avec LNA. Le message
  précise que le test part **du PC où ce navigateur est ouvert**. Les cas distingués sont :
  - relais non lancé ou permission « réseau local » refusée ;
  - origine non autorisée dans le fichier ini ;
  - TPE injoignable ;
  - TPE joignable.

Chaque résultat s'affiche en notification (succès ou avertissement).

### 5.6 Aides des champs (débutant)

Chaque aide dit à quoi sert le champ, quoi saisir, où trouver la valeur, et donne un exemple :
- **Adresse et port** : où les trouver (menu réseau du TPE, ou fiche de la redirection
  51.210.183.121 ; le port vaut 8888 pour un TPE en direct, et le port dédié pour une
  redirection).
- **Mode, transport, URL du relais** : chacun reçoit sa propre aide.

Les aides de `pos_payment_terminal` sont réécrites de la même façon. Celle de
« Identifiant du terminal » dira : « laisser vide sauf si plusieurs TPE passent par le même
pywebdriver ; c'est alors le nom donné au TPE dans le `config.ini` de pywebdriver ».

`fr.po` et le `.pot` sont mis à jour dans les deux modules.

### 5.7 Tests

- **Python** (`tests/`) :
  - construction du message (EUR, `CB` sans zéros de tête, montant négatif → `CD=1`, montant
    0 → issue) ;
  - analyse de la réponse (`AE=10`, `AE=01` + `AF`, réponse en plusieurs morceaux, réponse
    illisible) ;
  - « inconnu » sur délai dépassé ou coupure après envoi, contre un **faux TPE** TCP local ;
  - `prepare_request` / `process_answer` cohérents avec `send_payment` ;
  - `test_connection` sans envoi ;
  - script de migration.
- **Relais** (`relais_windows/tests/`, `unittest`) :
  - CORS autorisé, refusé, avec joker ;
  - destination refusée ;
  - verrou ;
  - `send` contre le faux TPE (réponse complète, en morceaux, coupure, délai) ;
  - `test` sans envoi.
- **Hoot** : chemin relais (OK, relais injoignable → erreur simple, coupure après envoi →
  `force_done`) et widget de test.
- **Essais réels faits par Claude, sans paiement** :
  - relais lancé sur le serveur de test du magasin, test de connexion vers
    `172.17.240.136:8888` ;
  - chemin serveur testé vers `51.210.183.121:12701`.

### 5.8 Installation et documentation

- Installation sur `mydb20`, puis création d'un moyen « CB M16 » (relais,
  `172.17.240.136:8888`) pour la recette. `mydb20` ne contient pas les 28 réglages v17 : ils
  arriveront avec la vraie migration de la base.
- Documents dans `doc/` : ce document, le plan et le résumé final.

## 6. Laissé au constructeur

- Découpage interne du code, noms des tests, formulations finales des aides et des messages
  (dans l'esprit du §5.6).
- Mise en page du widget.
- `BF=0` (voir §3) : tranché le 16/12/2026, envoyé seulement aux PAX (RESUME, section 10).
