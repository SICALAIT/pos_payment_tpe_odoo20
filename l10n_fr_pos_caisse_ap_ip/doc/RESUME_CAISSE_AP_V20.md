# Caisse-AP v20 : résumé de la migration et du relais Windows

Module `l10n_fr_pos_caisse_ap_ip`, porté d'OCA 19.0 (et du module v17 en
service chez SICALAIT) vers **Odoo 20 (20.0.1.0.0)**, avec un second chemin
vers le terminal : un relais local installé sur le PC de caisse Windows.
Ce document résume tout le travail des Tâches 1 à 6 du plan
`PLAN_CAISSE_AP_V20.md` (bouton « Tester la connexion » et documentation
compris). Il est écrit pour être lu sans connaissance technique.

## 1. En clair : ce qui change

**À quoi sert le module.** Il encaisse les paiements par carte (et par
chèque) sur un terminal de paiement (TPE) français qui parle le protocole
**Caisse-AP**, en TCP brut. La caisse envoie le montant, attend le ticket
du client, puis lit la réponse du TPE : accepté, refusé, ou résultat
inconnu. La ligne de paiement est validée ou non en conséquence.

**Pourquoi une migration.** En v17, c'était le serveur Odoo qui ouvrait la
connexion TCP vers le TPE, à travers des redirections de ports sur
`51.210.183.121` (un port par TPE). En v20, Odoo est hébergé chez Odoo :
le serveur ne peut pas toujours joindre l'adresse privée du TPE dans le
magasin. Le module porte donc le protocole en v20 **et** ajoute un relais
local, tout en gardant le chemin serveur qui fonctionne déjà.

**Deux chemins, choisis par moyen de paiement :**

```
 Chemin « Serveur Odoo » (comportement v17)
   Caisse ──RPC──▶ serveur Odoo ──TCP──▶ 51.210.183.121:<port> ──▶ TPE

 Chemin « Relais local » (nouveau)
   Caisse ──RPC──▶ serveur Odoo : construit et analyse le message Caisse-AP
   Caisse ──HTTP+LNA──▶ relais 127.0.0.1:8099 (PC de caisse) ──TCP──▶ TPE
```

Le protocole reste **uniquement en Python côté serveur**. Le relais ne
fait que transporter des octets, ce qui évite d'avoir deux
implémentations à maintenir et à tester.

## 2. Ce qui a été livré

### 2.1 Module `l10n_fr_pos_caisse_ap_ip` (Tâches 1 à 6)

- **Portage v20** : champs v17 conservés (`fr_caisse_ap_ip_address`,
  `fr_caisse_ap_ip_port` défaut 8888, `fr_caisse_ap_ip_mode`), nouveaux
  champs `fr_caisse_ap_ip_transport` (`server` par défaut / `relay`) et
  `fr_caisse_ap_ip_relay_url` (défaut `http://localhost:8099`). Le
  fournisseur s'enregistre dans la nouvelle API v20 (`payment_provider`,
  valeur `fr-caisse_ap_ip`).
- **Migration des données v17** : script `post-migrate.py` qui recopie
  `use_payment_terminal = 'fr-caisse_ap_ip'` vers
  `payment_provider` + `payment_method_type = 'terminal'` si l'ancienne
  colonne existe encore. Les réglages des 28 moyens v17 (adresse, port,
  mode) sont conservés tels quels.
- **Protocole serveur** : lecture de la réponse en boucle jusqu'au TLV
  complet (ou fermeture / délai), règle **« inconnu »** (une erreur après
  l'envoi n'est jamais un simple échec, pour éviter un double débit),
  masquage des données de carte (`AA`, `AB`, `AI`) dans les journaux,
  `prepare_request` / `process_answer` pour le mode relais, et
  `fr_caisse_ap_ip_test_connection` qui ouvre puis ferme une connexion
  **sans rien envoyer**.
- **Interface POS v20** (`payment_caisse_ap_ip.js`, `caisse_ap_relay.js`) :
  chemin serveur, chemin relais (`fetch` + LNA), statut inconnu →
  ligne « à forcer » + dialogue invitant à vérifier le ticket du TPE,
  annulation avec rappel du bouton rouge, remboursements (montants
  négatifs) envoyés en crédit (`CD=1`), refus du montant nul.
- **Garde-fou forçage / annulation** : si le caissier force, annule ou
  supprime la ligne pendant que la requête est en cours, sa décision est
  conservée (plus de retour en « Réessayer » sur une commande validée).
  Une réponse « acceptée » arrivée après une annulation affiche un
  avertissement explicite au lieu d'écrire silencieusement sur la ligne.
- **Relais Windows** (`relais_windows/`) : un seul fichier Python,
  bibliothèque standard uniquement, écoute `127.0.0.1:8099`, origines Odoo
  autorisées par liste (`origines_autorisees`), destinations limitées aux
  réseaux privés, verrou par TPE (un seul paiement à la fois), CORS et
  pré-vol, journal avec masquage des données de carte. Installation par
  **`RelaisCaisseAP-Setup.exe`** (Python officiel inclus, rien d'autre à
  installer ; voir section 9) et mode d'emploi complet dans
  `relais_windows/LISEZMOI.md`.
- **Bouton « Tester la connexion »** (Tâche 5) : sur la fiche du moyen de
  paiement, il vérifie la joignabilité du TPE **sans paiement**. En mode
  serveur, le serveur Odoo ouvre et ferme la connexion ; en mode relais,
  le test part du PC où le navigateur est ouvert (`/hello` puis
  `/caisse_ap/test`) et distingue relais injoignable, origine Odoo
  refusée (`origines_autorisees`) et TPE injoignable.
- **Aides de champs** : chaque champ explique à quoi il sert, quoi
  saisir, où trouver la valeur et donne un exemple (adresse, port, mode,
  transport, URL du relais). En anglais dans le code, traduites en
  français.
- **Traductions** : `i18n/l10n_fr_pos_caisse_ap_ip.pot` et `i18n/fr.po`
  créés. Toutes les chaînes d'interface sont traduites ; seule la
  description README générée par l'OCA reste en anglais (1 entrée sur 59).
- **Documentation** : `readme/DESCRIPTION.md` et `readme/CONFIGURE.md`
  réécrits (deux transports, pas à pas), `README.rst` mis à jour, et ce
  résumé.

### 2.2 Module `pos_payment_terminal` (aides de la Tâche 6)

- Aides réécrites pour un débutant : « Identifiant du terminal »
  (laisser vide sauf plusieurs TPE sur le même pywebdriver ; nom donné
  dans `config.ini`), mode Carte/Chèque, URL du proxy pywebdriver
  (`http://<IP du PC pywebdriver>:8069`), case « Use Local Network
  Access » (Chrome/Edge/Brave 142+, permission navigateur) et bouton
  Retour masqué.
- Les mêmes aides ont été ajoutées sur les champs des réglages POS
  (`res.config.settings`), qui ne reprennent pas automatiquement l'aide
  du champ source.
- `fr.po` complété : 32 entrées sur 33 traduites (seule la description
  README OCA reste en anglais) ; `.pot` régénéré.

## 3. Tests automatisés

Commande utilisée pour chaque module (avec Chrome headless et
`websocket-client` fournis dans le dossier temporaire de session) :

```
odoo-bin -c odoo20_sicalait.conf --addons-path=<enterprise20,odoo20/addons,odoo20/odoo/addons,psbe-sicalait,psbe-sicalait/pos_payment> \
  -d <base_de_test> -i <module> -u <module> --test-tags /<module> --stop-after-init
```

Résultats du 14/12/2026 :

| Module | Tests Python | Suite hoot | Résultat |
|---|---|---|---|
| `l10n_fr_pos_caisse_ap_ip` | 32 | 26 tests / 85 assertions | `0 failed, 0 error(s)`, suite hoot réussie |
| `pos_payment_terminal` | 9 | 22 tests / 85 assertions | `0 failed, 0 error(s)`, suite hoot réussie |

Couverture Caisse-AP : construction du message (EUR, `BF=0`, montant
négatif → crédit `CD=1`, montant nul, montant au-delà du maximum, devise
non supportée, CB sans zéros de tête, mode chèque `CC=00C`), analyse de
la réponse (acceptée, refusée, réponse fractionnée, illisible), statut
« inconnu » sur délai ou coupure après envoi, mode relais (préparation,
envoi, analyse), test de connexion sans envoi, masquage des données de
carte, relais (CORS, origine, destination, verrou, réponse fractionnée,
délai), POS (serveur, relais, relais injoignable, erreur après envoi, TPE
occupé, forçage et annulation pendant l'attente), bouton de test (serveur
OK/KO, relais injoignable, origine refusée, TPE injoignable, succès,
adresse manquante).

## 4. Installation sur `mydb20`

- L'`addons_path` de `/etc/odoo/odoo20.conf` contenait déjà
  `/home/odoo-dev/git/psbe-sicalait/pos_payment` : aucune modification de
  configuration n'a été nécessaire.
- `l10n_fr_pos_caisse_ap_ip` a été **installé** (`-i`) et
  `pos_payment_terminal` **mis à jour** (`-u`) sur `mydb20`, sans erreur.
  Les deux modules sont à l'état `installed` en version `20.0.1.0.0`.
- `odoo20.service` a été redémarré pour régénérer les bundles du POS.
  Les erreurs présentes dans `journalctl` après le redémarrage viennent
  d'autres modules (`reflex_connector`, `mail_presence`,
  `usb_protocole`) ; **aucune** ne concerne `l10n_fr_pos_caisse_ap_ip`
  ni `pos_payment_terminal`.
- Un moyen de paiement de recette a été créé : **« CB M16 Caisse-AP
  (relais) »** (id 39), journal banque 46 de la société SICALAIT,
  transport `relay`, adresse `172.17.240.136`, port 8888. Il n'a **pas**
  été ajouté à la caisse M16 : c'est à vous de l'ajouter si vous voulez
  le tester en caisse.

## 5. Essais réels faits le 14/12/2026 (aucun paiement)

### Chemin serveur

`fr_caisse_ap_ip_test_connection()` depuis `mydb20`, sans envoi d'octet :

| Cible | Résultat |
|---|---|
| `51.210.183.121:12701` | `ok: true` — « Connexion réussie (rien n'a été envoyé au terminal) » |
| `172.17.240.136:8888` | `ok: true` — idem |

### Chemin relais

Relais lancé localement avec une configuration de test
(`origines_autorisees = http://localhost:8069`), puis requêtes HTTP :

| Essai | Résultat |
|---|---|
| `GET /hello` avec origine autorisée | `{"ok": true, "version": "1.0", "origin_allowed": true}` |
| `POST /caisse_ap/test` vers `172.17.240.136:8888` | `{"ok": true, "message": "connection ... successful"}` |
| `POST /caisse_ap/test` vers le port 8889 | `{"ok": false, "message": "connection failed: [Errno 111] Connection refused"}` |
| Origine `https://evil.example` | HTTP 403, `origin not allowed` |
| Pré-vol `OPTIONS` | 204 + `Access-Control-Allow-Origin`, `-Methods`, `-Headers`, `-Private-Network: true` |

**Aucun appel à `/caisse_ap/send` ni à `fr_caisse_ap_ip_send_payment` n'a
été fait vers un vrai TPE.** Aucun paiement n'a été lancé.

## 6. Configurer une caisse, pas à pas

### 6.1 Le moyen de paiement

Menu *Point de vente > Configuration > Moyens de paiement*, sur le moyen
« carte » :

1. Journal : un journal **banque** (pas caisse, sinon le champ
   « Intégrer avec » est invisible).
2. *Intégration* = **Terminal**.
3. *Intégrer avec* = **Caisse AP over IP (France only)**.
4. *Mode de paiement* = **Carte** (ou **Chèque** pour un moyen chèque
   avec imprimante de chèques).
5. *Marque du terminal* : **PAX** ou **Ingenico ou autre marque**
   (section 10).
6. *Transport* : **Serveur Odoo** ou **Relais local** (voir ci-dessous).
7. Cliquer sur **Tester la connexion** : le message doit indiquer que le
   TPE est joignable.

### 6.2 Transport « Serveur Odoo »

- *Adresse IP du terminal* : l'adresse **vue depuis le serveur Odoo**.
  En direct : l'IP du TPE. À travers les redirections : `51.210.183.121`.
- *Port* : `8888` en direct ; sinon le port dédié au TPE (par exemple
  `12701` pour « CB SAINT JOSEPH »).
- Rien à installer sur le PC de caisse. Vérifier que le serveur Odoo peut
  sortir vers le TPE ou vers `51.210.183.121`, et que la redirection de
  ports existe.

### 6.3 Transport « Relais local »

1. Installer le relais sur le PC de caisse : voir
   `relais_windows/LISEZMOI.md` (lancer `RelaisCaisseAP-Setup.exe`, rien
   d'autre à installer). Vérifier `http://localhost:8099/hello` dans
   Chrome.
2. L'installeur demande l'adresse d'Odoo (par exemple
   `https://sicalait.odoo.com` ; plusieurs adresses séparées par des
   virgules). Pour la changer, relancer l'installeur.
3. Sur le moyen de paiement : *Transport* = **Relais local**,
   *URL du relais* = `http://localhost:8099` (sauf port modifié),
   *Adresse IP du terminal* = l'adresse du TPE **sur le réseau du
   magasin** (`172.17.240.136`), *Port* = `8888`.
4. Sur chaque caisse : Chrome, Edge ou Brave **142+**, et autoriser
   l'« Accès au réseau local » pour le site Odoo (icône à gauche de
   l'adresse > Paramètres du site > Accès au réseau local > Autoriser).
   Firefox et Safari ne fonctionnent pas.
5. Cliquer sur **Tester la connexion** : le message distingue relais
   injoignable, origine refusée, TPE injoignable, ou succès.

### 6.4 Migration réelle de la base v17

Les noms de champs v17 sont conservés : les 28 moyens de paiement, leurs
adresses, ports et modes passent tels quels. Le nouveau champ
*Transport* vaut **Serveur Odoo** par défaut, ce qui reproduit le
comportement v17. Pour un TPE en relais, il suffit de changer le
transport et, si besoin, l'adresse (adresse magasin au lieu de l'adresse
vue du serveur).

## 7. Recette à faire par vous (matériel réel)

Aucun paiement réel n'a été lancé. À valider sur la caisse M16 :

1. **Petit paiement réel accepté** en mode relais : montant et ticket
   corrects, ligne validée, commande validée une seule fois, un seul
   débit sur le relevé.
2. **Carte refusée** : la ligne revient en « Réessayer », message clair,
   aucun débit.
3. **Annulation au TPE** (bouton rouge) pendant l'attente : l'attente
   s'arrête, un avertissement rappelle d'annuler sur le TPE, et un
   nouvel envoi ne provoque pas de double débit.
4. **Débranchement réseau pendant le paiement** : statut inconnu, ligne
   « à forcer », dialogue « Vérifiez le ticket du TPE : si ACCEPTÉ,
   appuyez sur Forcer ; sinon Annuler puis réessayer ». Vérifier qu'un
   seul débit a eu lieu.
5. **Caisse en mode serveur** via `51.210.183.121` (moyen de paiement
   dédié, adresse et port de redirection) : petit paiement accepté.
6. **Bouton « Tester la connexion »** dans les deux modes, y compris les
   cas d'erreur (relais arrêté, origine non autorisée, TPE injoignable).
7. **Ajout du moyen « CB M16 Caisse-AP (relais) » à la caisse** si vous
   voulez tester le relais, puis vérifier le bouton Retour et les
   notifications du POS.

Pour `pos_payment_terminal`, la checklist de recette reste celle de son
résumé `pos_payment_terminal/doc/RESUME_MIGRATION_V20.md` (section 5).

## 8. Points ouverts

- **Fast Payment** (`pos_payment_terminal`) : la décision de le
  remplacer par le réglage natif « Valider automatiquement la commande »
  reste à revalider après vos tests.
- **`BF=0`** : tranché le 16/12/2026, selon la marque du terminal (section 10).
- **IP de sortie d'Odoo.sh** : si `51.210.183.121` filtre les sources, il
  faudra autoriser l'IP de sortie du serveur Odoo hébergé.
- **`limit_time_real`** : avec plusieurs workers, prévoir au moins 200 s,
  car un paiement en mode serveur occupe une requête jusqu'à 180 s.
- **Traductions** : seule la description README générée par l'OCA reste
  en anglais dans les `fr.po` ; les libellés d'interface et les messages
  sont tous traduits.
- **Fichiers de traduction `es`, `hr`, `it`, `nl`** de
  `pos_payment_terminal` : ceux de la v18, non retraités.

## 9. Relais en `.exe` et contrôle des tâches 4 à 6 (15/12/2026)

**Pourquoi un `.exe`.** `installer.bat` échouait sur les PC de caisse même
avec Python installé « pour tous les utilisateurs ». Il dépendait du Python
trouvé par la commande `py`. Cause la plus probable (message exact non
relevé) : un Python « utilisateur » trouvé en premier, dans
`C:\Users\...`, que le script refusait. L'installeur contient maintenant
son propre Python (3.13.14 officiel, empreinte vérifiée) et n'utilise plus
ni `py`, ni PowerShell. Les trois anciens scripts sont supprimés.

**Défauts trouvés en contrôlant les tâches 4 à 6, et corrigés**

| Défaut | Effet | Correction |
|---|---|---|
| Le navigateur abandonnait le test à 5 s, le relais à 10 s | TPE éteint annoncé comme « le relais ne répond pas » | Relais et serveur 5 s, navigateur 15 s |
| Marge d'attente du paiement trop courte (5 s) | Résultat « inconnu » à tort si le TPE répond au dernier moment | Marge portée à 25 s |
| Délai aberrant accepté par le relais | Montant envoyé au TPE, puis plantage du relais | Refusé avant tout envoi |
| Redémarrage du relais juste après un paiement | Port encore occupé, le relais ne repartait pas | Nouvel essai pendant 90 s, puis relance par Windows toutes les 5 min |
| Alerte « accès réseau local refusé » sur un Odoo en `http://` | Fausse alerte, l'appel fonctionne | Alerte limitée aux sites en `https://` |

La protection contre le double débit (tâche 4) a été relue : aucun défaut
trouvé.

**Essais de l'installeur** (sous Wine, qui imite Windows 10 ; pas encore sur
un vrai PC de caisse)

- Installation par les fenêtres et en mode silencieux, adresse absente ou
  incorrecte, réinstallation avec réglages conservés, désinstallation sans
  reste.
- Les 41 tests du relais passent avec le Python Windows embarqué.
- Depuis la page d'Odoo dans Chrome 159, via le relais installé : TPE réel
  `172.17.240.136:8888` joignable (rien d'envoyé), TPE éteint, port fermé,
  adresse Internet refusée, autre site refusé ; paiement accepté, réponse en
  deux morceaux et TPE muet avec un **faux** TPE. Aucun paiement réel.
- **Non testable sous Wine** : le lancement et l'arrêt par la tâche
  planifiée (`schtasks /Run` et `/End`), l'avertissement SmartScreen et
  l'antivirus. La description de la tâche suit le schéma publié par
  Microsoft. L'installeur vérifie à la fin que le relais répond et affiche
  la cause sinon.

## 10. Marque du terminal : PAX ou Ingenico (16/12/2026)

**Symptôme.** Sur l'Ingenico de la caisse 24 (`172.17.240.138`), le test de
connexion réussissait mais chaque achat était refusé aussitôt, par le serveur
comme par le relais.

**Cause.** Le message contenait le champ `BF` (paiement partiel), que les
logiciels Ingenico récents refusent. L'OCA l'a retiré en avril 2025
(commit `22046970` de OCA/l10n-france).

| Essai de 0,01 € sur le vrai TPE Ingenico | Réponse |
|---|---|
| Avec `BF` | Refus en 0,3 s, `AF=12` « type d'action demandé inconnu » |
| Sans `BF` | Demande acceptée, attente de 62 s, puis `AF=11` (abandon, pas de débit) |

**Correction.** Nouveau champ **Marque du terminal** sur le moyen de paiement :

- **Ingenico ou autre marque** (par défaut) : `BF` n'est pas envoyé, comme dans
  la version OCA actuelle ;
- **PAX** : `BF=0` est envoyé, comme en v17.

**Vérification du filtre sur les vrais TPE** (module corrigé, 0,01 €, aucune
carte présentée, donc aucun débit) :

| TPE | Marque réglée | `BF` envoyé | Résultat |
|---|---|---|---|
| Ingenico `172.17.240.138` | Ingenico ou autre marque | non | Attend la carte 60 s, puis abandon |
| PAX `172.17.240.136` | PAX | oui | Attend la carte 60 s, puis abandon |

**À la migration de la v17**, les 28 moyens de paiement prendront la valeur par
défaut : il faudra mettre **PAX** à la main sur les TPE de cette marque. La v17
en service envoie `BF` à tous les TPE : un Ingenico dont le logiciel est mis à
jour y tombera dans la même panne.
