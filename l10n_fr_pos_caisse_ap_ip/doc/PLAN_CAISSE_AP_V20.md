# Caisse-AP v20 (chemin serveur + relais Windows) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Porter `l10n_fr_pos_caisse_ap_ip` (OCA 19.0) en Odoo 20, avec deux chemins vers le TPE par moyen de paiement (serveur Odoo / relais local Windows), un bouton « Tester la connexion » et des aides pour débutant.

**Architecture:** Le protocole Caisse-AP (construction du message TLV, analyse de la réponse) reste en Python dans le module. En mode « relais », le POS demande le message au serveur, l'envoie au relais `127.0.0.1:8099` par `fetch` + LNA, puis renvoie la réponse brute au serveur pour analyse. Le relais (Python stdlib) ne fait que transporter les octets en TCP vers le TPE.

**Tech Stack:** Odoo 20 (saas-19.5), Owl 3, hoot, Python 3.10+ stdlib (relais), Windows Task Scheduler.

**Spec:** `pos_payment/l10n_fr_pos_caisse_ap_ip/doc/DESIGN_CAISSE_AP_V20.md`

## Global Constraints

- Module : `/home/odoo-dev/git/psbe-sicalait/pos_payment/l10n_fr_pos_caisse_ap_ip/`, version `20.0.1.0.0`, licence AGPL-3, `depends: ["point_of_sale"]`. Tout le travail dans ce dossier (relais dans `relais_windows/`), sauf la Tâche 6 qui touche aussi `pos_payment/pos_payment_terminal/`.
- Source de départ : OCA 19.0 téléchargé dans `/tmp/claude-0/s/248934630804/scratchpad/oca19_caisse_ap/src/l10n_fr_pos_caisse_ap_ip/` (copie de référence ; ne pas l'exécuter).
- Sources Odoo (`/home/odoo-dev/git/odoo20`, `/home/odoo-dev/git/enterprise20`) : **jamais modifiées**.
- Owl 3 : préfixe `this.` dans les templates ; pas de `useState`, `useRef`, `reactive` ; composants via `useProps(standardWidgetProps)` comme `point_of_sale/static/src/backend/test_epos/test_epos.js`.
- v20 : fournisseur = champ `payment_provider` (étendre `_get_terminal_provider_selection`), valeur **`fr-caisse_ap_ip`**, libellé `Caisse AP over IP (France only)`. Registre JS : `registry.category("pos_payment_providers").add("fr-caisse_ap_ip", …)`. `sendPaymentRequest(line)` / `sendPaymentCancel(line)` reçoivent la ligne.
- Noms de champs v17 conservés : `fr_caisse_ap_ip_address` (Char), `fr_caisse_ap_ip_port` (Integer, défaut 8888), `fr_caisse_ap_ip_mode` (card/check, défaut card).
- Nouveaux champs : `fr_caisse_ap_ip_transport` Selection `[("server", "Odoo server"), ("relay", "Local relay on the POS computer")]` défaut `server` ; `fr_caisse_ap_ip_relay_url` Char défaut `http://localhost:8099`.
- Message Caisse-AP : `CZ=0300` en premier, `CJ=012345678901`, `CA=01`, `CE` (EUR→978, XPF→953, USD→840, sinon `pycountry` si présent), **`BF=0`** (comme la v17 en service), `CD` 0 débit / 1 remboursement, `CB` montant en unités mineures sans zéros de tête (zfill(2) si < 2 caractères, > 12 chiffres → issue), `CC=00C` en mode chèque. Montant 0 → issue.
- Délai TPE : 180 000 ms côté POS ; socket = délai/1000 − 3 s. Connexion TCP : 10 s max pour la phase connexion.
- **Règle « inconnu »** : erreur **avant** l'envoi des octets (connexion refusée, DNS, délai de connexion) → `payment_status: "issue"` (réessai sûr). Erreur **après** l'envoi (délai de lecture, coupure, réponse vide ou illisible) → `payment_status: "unknown"`. Au POS, `unknown` (et tout résultat inattendu, RPC en échec) → `line.setPaymentStatus("force_done")` + dialogue « Vérifiez le ticket du TPE : si ACCEPTÉ, appuyez sur Forcer ; sinon Annuler puis réessayer » + **promesse laissée en attente** (`return new Promise(() => {})`). Ne **jamais** rejeter la promesse : en v20 `pos_payment.pay()` repasserait la ligne en `retry`.
- **Fin de réponse TLV** (serveur et relais, même règle) : lire en boucle ; la réponse est complète quand le tampon se découpe exactement en TLV (2 car. balise + 3 chiffres longueur + valeur) **et** contient la balise `AE` ; après cela, lire encore 300 ms au plus pour des octets en plus ; arrêter aussi à la fermeture de la connexion par le TPE ou au délai.
- Journaux : jamais les valeurs des balises `AA`, `AB`, `AI` (remplacées par `***`).
- Test de connexion : ouvre puis ferme une connexion TCP, **n'envoie aucun octet**.
- Relais : Python ≥ 3.10, stdlib uniquement, écoute `127.0.0.1` seulement, port 8099 par défaut.
- Aucun paiement réel lancé vers un TPE ; seuls des tests de connexion sans envoi sur `172.17.240.136:8888` et `51.210.183.121:12701`.
- Textes de code en anglais ; traduction française dans `i18n/fr.po` ; `.pot` régénéré.
- Commits : `git add` limité au(x) dossier(s) de la tâche, `git commit --no-verify`, message en français préfixé `[MIG]` ou `[ADD]`, dernière ligne `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Pas de push. Branche courante `staging-sicalait-v20`.
- Commande de test Python (CMD_TEST) :
  `cd /home/odoo-dev/git/odoo20 && PATH=/tmp/claude-0/s/248934630804/scratchpad/chrome-bin:$PATH PYTHONPATH=/tmp/claude-0/s/248934630804/scratchpad/pylib /home/odoo-dev/venv/env20/bin/python odoo-bin -c /home/odoo-dev/git/psbe-sicalait/odoo20_sicalait.conf --addons-path=/home/odoo-dev/git/enterprise20,/home/odoo-dev/git/odoo20/addons,/home/odoo-dev/git/odoo20/odoo/addons,/home/odoo-dev/git/psbe-sicalait,/home/odoo-dev/git/psbe-sicalait/pos_payment -d v20_test_caisse_ap -i l10n_fr_pos_caisse_ap_ip -u l10n_fr_pos_caisse_ap_ip --test-tags /l10n_fr_pos_caisse_ap_ip --stop-after-init`
  Succès = aucune ligne `ERROR`/`FAIL` du module dans la sortie et `0 failed, 0 error(s)`.

## Review Focus

1. **Réponse TPE en deux morceaux TCP** (ex. 40 octets puis le reste 50 ms après) : le résultat doit être identique à une réponse en un seul morceau — test « réponse fractionnée » en Tâches 2 et 3.
2. **Le TPE ne répond jamais après l'envoi** (client qui ne présente pas sa carte, câble arraché) : `unknown` → ligne `force_done`, jamais `retry` — tests en Tâches 2 (serveur) et 4 (POS).
3. **Relais arrêté ou permission LNA refusée** au moment du paiement : erreur simple, la ligne reste réessayable, aucune requête n'atteint le TPE — test hoot en Tâche 4.
4. **Deux clics « Envoyer » rapides / deux caisses vers le même TPE via le relais** : le second envoi est refusé par le verrou, le premier continue — test en Tâche 3.
5. **Origine Odoo non listée dans l'ini** (ex. nouvelle URL Odoo.sh) : 403 clair, et le bouton de test l'explique — tests en Tâches 3 et 5.

---

### Task 1: Port du module en v20 (modèle, vue, migration v17, aides)

**Files:**
- Create: `__init__.py`, `__manifest__.py`, `models/__init__.py`, `models/pos_payment_method.py`, `views/pos_payment_method.xml`, `migrations/20.0.1.0.0/post-migrate.py`, `readme/*.md` (depuis OCA 19.0), `README.rst`, `pyproject.toml`, `static/description/icon.png` (copier celui de `staging-sicalait/ODOO17-DEV/extra_addons/OCA/l10n_france/l10n_fr_pos_caisse_ap_ip/static/description/icon.png`)
- Test: `tests/__init__.py`, `tests/test_backend.py`, `tests/test_migration.py`

**Interfaces:**
- Produces : champs de §Global Constraints ; `_load_pos_data_fields(self, config)` ajoute `fr_caisse_ap_ip_mode`, `fr_caisse_ap_ip_transport`, `fr_caisse_ap_ip_relay_url`, `fr_caisse_ap_ip_address`, `fr_caisse_ap_ip_port` ; `_map_v17_provider(cr) -> int` dans le script de migration ; le code protocole OCA 19.0 (`_fr_caisse_ap_ip_prepare_msg`, `_fr_caisse_ap_ip_prepare_message`, `fr_caisse_ap_ip_send_payment`, `_fr_caisse_ap_ip_answer`, `_check_answer`, `_prepare_success`, `_prepare_failure`, `_parse_answer`) porté tel quel **plus `BF=0`** (la Tâche 2 le restructure).
- Manifest assets : `point_of_sale._assets_pos` → `l10n_fr_pos_caisse_ap_ip/static/src/app/**/*` ; `web.assets_backend` → `l10n_fr_pos_caisse_ap_ip/static/src/backend/**/*` ; `web.assets_unit_tests` → `l10n_fr_pos_caisse_ap_ip/static/tests/unit/**/*` (dossiers créés vides ou avec `.gitkeep` si besoin, remplis aux Tâches 4-5).

- [ ] **Step 1: Écrire les tests qui échouent** (`tests/test_backend.py`, classe `TestCaisseApBackend(CommonPosTest)`, `@tagged("post_install", "-at_install")`, moyen créé avec `journal_id=self.company_data["default_journal_bank"].id`, `type="bank"`, `payment_method_type="terminal"`, `payment_provider="fr-caisse_ap_ip"`) :
  - `test_provider_selection` : la sélection `payment_provider` contient `("fr-caisse_ap_ip", "Caisse AP over IP (France only)")`.
  - `test_defaults_and_load_fields` : défauts `port == 8888`, `mode == "card"`, `transport == "server"`, `relay_url == "http://localhost:8099"` ; `_load_pos_data_fields(self.pos_config_eur)` contient les 5 champs.
  - `test_constraint_address_required` : provider `fr-caisse_ap_ip` sans adresse → `ValidationError` ; port 70000 → `ValidationError`. (La contrainte OCA teste `use_payment_terminal` : la réécrire sur `payment_provider`.)
  - `test_relay_url_format` : `fr_caisse_ap_ip_relay_url = "localhost:8099"` en mode relais → `ValidationError` (doit commencer par `http://` ou `https://`).
  - `test_message_bf` : `_fr_caisse_ap_ip_prepare_message({"amount": 112.45, "currency_id": eur.id})` → `CB == "11245"`, `CD == "0"`, `CE == "978"`, `BF == "0"`.
  - `tests/test_migration.py` : crée une colonne temporaire `use_payment_terminal` si absente, met `'fr-caisse_ap_ip'` sur un moyen, appelle `_map_v17_provider(cr)` → retourne 1, le moyen a `payment_provider == "fr-caisse_ap_ip"` et `payment_method_type == "terminal"` (importer le script via `importlib` comme dans `pos_payment/pos_payment_terminal/tests/test_migration.py`).
- [ ] **Step 2: Lancer CMD_TEST** — attendu : échec (module absent / champs inconnus).
- [ ] **Step 3: Écrire le module** : modèle porté (contraintes sur `payment_provider`), vue = page « Caisse-AP » dans un `notebook` sous `//sheet`, `invisible="payment_provider != 'fr-caisse_ap_ip'"`, champs adresse/port/mode requis pour ce provider, transport, `relay_url` visible si `transport == 'relay'` (même structure que `pos_payment/pos_payment_terminal/views/pos_payment_method.xml`). Script `post-migrate.py` sur le modèle de `pos_payment/pos_payment_terminal/migrations/20.0.1.0.0/post-migrate.py` (`use_payment_terminal = 'fr-caisse_ap_ip'` → `payment_provider='fr-caisse_ap_ip', payment_method_type='terminal'` ; avertissement si version renseignée et colonne absente).
  **Aides débutant** (`help=` de chaque champ, anglais) — contenu imposé :
  - adresse : « IP address or DNS name used to reach the payment terminal. With the "Odoo server" transport, it is the address seen from the Odoo server, usually the port-forwarding server (e.g. 51.210.183.121). With the "Local relay" transport, it is the address of the terminal on the shop network (e.g. 172.17.240.136), shown in the network menu of the terminal (Ingenico: F > Telium Manager > Initialisation > Réseau). »
  - port : « TCP port of the Caisse-AP service. 8888 when connecting directly to the terminal; with a port-forwarding server, the port dedicated to this terminal (e.g. 12701). »
  - mode : « Card for card payments. Check only for a "Check" payment method when a check printer (e.g. Ingenico i2200) is plugged into the terminal. »
  - transport : « How Odoo reaches the terminal. Odoo server: the Odoo server opens the connection (needs a route from the server to the terminal, e.g. port forwarding). Local relay: the POS browser sends the request to the "Relais Caisse-AP" program installed on the POS computer, which reaches the terminal on the shop network. »
  - relay_url : « Address of the Relais Caisse-AP program on the POS computer. Keep http://localhost:8099 unless the port was changed in relais_caisse_ap.ini. »
- [ ] **Step 4: Lancer CMD_TEST** — attendu : tous les tests du module passent.
- [ ] **Step 5: Commit** `[MIG] l10n_fr_pos_caisse_ap_ip : portage v20 (modèle, vue, migration v17)`.

### Task 2: Protocole côté serveur — lecture robuste, « inconnu », mode relais, test de connexion

**Files:**
- Modify: `models/pos_payment_method.py`
- Create: `tests/fake_tpe.py` (faux TPE TCP réutilisé par les tests)
- Test: `tests/test_protocol.py`

**Interfaces:**
- Consumes : Tâche 1.
- Produces (méthodes `@api.model` publiques appelées par le POS) :
  - `fr_caisse_ap_ip_send_payment(data: dict) -> dict` (`data` = `{"amount", "currency_id", "payment_method_id", "payment_id", "timeout"}`) → `{"payment_status": "success"|"failure"|"issue"|"unknown", "error_message"?, "transaction_id"?, "card_type"?, "ticket"?}`.
  - `fr_caisse_ap_ip_prepare_request(data: dict) -> dict` → `{"message": str, "host": str, "port": int, "timeout": int (ms)}` ou `{"payment_status": "issue", "error_message": str}`.
  - `fr_caisse_ap_ip_process_answer(data: dict, answer: str) -> dict` → même forme que `send_payment` ; `answer` vide → `unknown`.
  - méthode d'enregistrement `fr_caisse_ap_ip_test_connection(self) -> dict` (sur un enregistrement, `ensure_one`) → `{"ok": bool, "message": str}` (texte lisible, traduit).
  - Fonctions module (niveau fichier, sans `self`) réutilisables : `tlv_is_complete(buffer: str) -> bool`, `read_tlv_answer(sock, timeout: float) -> str`.
- `tests/fake_tpe.py` : `class FakeTpe` (contexte `with`), démarre un `socketserver.ThreadingTCPServer` sur `127.0.0.1:0` ; attributs `port`, `received: list[bytes]` ; paramètre `behavior` ∈ `"success"` (répond `AE=10` + CA/CB/CD/CE en écho + `AC=123456`, `AA=497010######1234`), `"refused"` (`AE=01`, `AF=04`), `"split"` (réponse success en 2 envois espacés de 50 ms), `"silent"` (lit puis ne répond jamais), `"close"` (lit puis ferme sans répondre), `"garbage"` (`XX9abc`).

- [ ] **Step 1: Écrire les tests qui échouent** (`tests/test_protocol.py`, mêmes fixtures que Tâche 1 ; timeout réduit à `data["timeout"] = 6000` → socket 3 s) :
  - `test_success` / `test_split_answer` : `send_payment` → `payment_status == "success"`, `transaction_id` contient `AC-123456` ; résultat identique pour `split`.
  - `test_refused` : `failure`, message contient « Refusée ».
  - `test_silent_is_unknown`, `test_close_is_unknown`, `test_garbage_is_unknown` : `payment_status == "unknown"`.
  - `test_connection_refused_is_issue` : port fermé (port d'un socket lié puis fermé) → `issue`.
  - `test_prepare_then_process_equals_send` : `prepare_request` → envoyer `message` au faux TPE via un socket de test, puis `process_answer(data, réponse)` → même dict que `send_payment` avec le même faux TPE.
  - `test_process_answer_empty_is_unknown`.
  - `test_test_connection_sends_nothing` : `ok is True` et `fake.received == []` ; port fermé → `ok is False`.
  - `test_logs_mask_card_data` : avec `self.assertLogs("odoo.addons.l10n_fr_pos_caisse_ap_ip.models.pos_payment_method", "DEBUG")`, aucun message ne contient `497010`.
- [ ] **Step 2: Lancer CMD_TEST** — attendu : échecs sur les nouveaux tests.
- [ ] **Step 3: Implémenter** : extraire la construction du message dans une méthode partagée par `send_payment` et `prepare_request` ; `process_answer` reconstruit `msg_dict` depuis `data` pour `_check_answer` ; `send_payment` = connexion (10 s) → `issue` si échec ; `sendall` ; `read_tlv_answer` (règle de fin TLV des Global Constraints) → `unknown` si exception/vide/illisible après envoi ; `_parse_answer` ne lève plus d'exception (renvoie `None` si illisible). Journaux : fonction de masquage `AA`/`AB`/`AI`.
- [ ] **Step 4: Lancer CMD_TEST** — attendu : tout passe.
- [ ] **Step 5: Commit** `[MIG] l10n_fr_pos_caisse_ap_ip : lecture TLV robuste, statut inconnu, mode relais, test de connexion`.

### Task 3: Relais Windows `relais_windows/`

**Files:**
- Create: `relais_windows/relais_caisse_ap.py`, `relais_windows/relais_caisse_ap.ini.exemple`, `relais_windows/installer.bat`, `relais_windows/desinstaller.bat`, `relais_windows/LISEZMOI.md`
- Test: `relais_windows/tests/test_relais.py` (`unittest`, faux TPE recopié localement en stdlib — le relais ne doit dépendre d'aucun fichier Odoo)

**Interfaces:**
- Produces (HTTP, JSON, `Content-Type: application/json`) :
  - `GET /hello` → `200 {"ok": true, "version": "1.0"}`.
  - `POST /caisse_ap/send` corps `{"host": str, "port": int, "message": str, "timeout": int (ms)}` → `200 {"ok": true, "answer": str}` ou `200 {"ok": false, "stage": "connect"|"exchange", "error": str}`. `stage="connect"` = rien n'a été envoyé au TPE.
  - `POST /caisse_ap/test` corps `{"host", "port"}` → `200 {"ok": bool, "message": str}` (aucun octet envoyé).
  - Origine absente/non autorisée → `403 {"ok": false, "error": "origin not allowed: <origine>"}` ; destination hors `destinations_autorisees` → `200 {"ok": false, "stage": "connect", "error": "destination not allowed"}` ; JSON invalide → 400.
  - `OPTIONS` (pré-vol) : `204` + `Access-Control-Allow-Origin: <origine>`, `Access-Control-Allow-Methods: GET, POST, OPTIONS`, `Access-Control-Allow-Headers: Content-Type`, `Access-Control-Allow-Private-Network: true`, `Vary: Origin`.
  - Entrée `python relais_caisse_ap.py [--config chemin.ini]` ; fonctions testables `load_config(path) -> Config`, `make_server(config) -> ThreadingHTTPServer`, `origin_allowed(origin, patterns) -> bool`, `destination_allowed(host, networks) -> bool` (résolution DNS puis test d'appartenance réseau), `tlv_is_complete(buffer) -> bool`.
- ini (section `[relais]`) : `port = 8099`, `origines_autorisees =` (vide = tout refuser), `destinations_autorisees = 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16`, `delai_max_tpe = 180`. Joker : `https://*.odoo.com` accepte `https://sicalait.odoo.com`, refuse `https://odoo.com.evil.fr`.
- Verrou par `host:port` : second `send` pendant un échange → `{"ok": false, "stage": "connect", "error": "a payment is already running on this terminal"}`.
- Journal `relais_caisse_ap.log` à côté du script, `RotatingFileHandler(1_000_000, 3)`, masquage `AA`/`AB`/`AI`.

- [ ] **Step 1: Écrire les tests qui échouent** (serveur lancé sur port 0 dans un thread ; `destinations_autorisees = 127.0.0.0/8` pour les tests) : `test_hello`, `test_preflight_allowed` (en-têtes exacts ci-dessus), `test_origin_refused_403`, `test_origin_wildcard`, `test_destination_refused`, `test_send_success`, `test_send_split`, `test_send_silent_timeout` (timeout 2000 ms → `ok false`, `stage "exchange"`), `test_send_connect_refused` (`stage "connect"`), `test_lock_second_send_refused`, `test_test_sends_nothing`, `test_log_masks_card_data`.
- [ ] **Step 2: Lancer** `cd /home/odoo-dev/git/psbe-sicalait/pos_payment/l10n_fr_pos_caisse_ap_ip/relais_windows && python3 -m unittest discover -s tests -v` — attendu : échec (module absent).
- [ ] **Step 3: Implémenter** `relais_caisse_ap.py` (stdlib : `http.server`, `socketserver`, `socket`, `json`, `configparser`, `ipaddress`, `logging.handlers`, `threading`). `installer.bat` (à lancer en administrateur) : vérifie `py -3 --version` ≥ 3.10 sinon message ; copie l'ini exemple si `relais_caisse_ap.ini` absent ; `schtasks /Create /TN "Relais Caisse-AP" /SC ONSTART /RU SYSTEM /RL HIGHEST /TR "\"<pythonw>\" \"%~dp0relais_caisse_ap.py\"" /F` (chemin de `pythonw.exe` obtenu par `py -3 -c "import sys,os;print(os.path.join(os.path.dirname(sys.executable),'pythonw.exe'))"`) ; `schtasks /Run`. `desinstaller.bat` : `schtasks /End` + `/Delete /F`. `LISEZMOI.md` (français, débutant) : installer Python (python.org, cocher « Add python.exe to PATH »), copier le dossier dans `C:\RelaisCaisseAP`, remplir `origines_autorisees` avec l'URL Odoo, lancer `installer.bat` en administrateur, vérifier `http://localhost:8099/hello` dans Chrome, accorder « Accès au réseau local », mise à jour (remplacer le `.py`, `schtasks /End` puis `/Run`), désinstallation, dépannage (port occupé, 403 origine).
- [ ] **Step 4: Lancer la commande du Step 2** — attendu : `OK`.
- [ ] **Step 5: Commit** `[ADD] l10n_fr_pos_caisse_ap_ip : relais Caisse-AP local pour Windows`.

### Task 4: POS — interface de paiement v20 (serveur + relais)

**Files:**
- Create: `static/src/app/payment_caisse_ap_ip.js`, `static/src/app/caisse_ap_relay.js`
- Test: `static/tests/unit/payment_caisse_ap_ip.test.js`, `static/tests/unit/data/pos_payment_method.data.js`, `tests/test_hoot.py`

**Interfaces:**
- Consumes : méthodes serveur de la Tâche 2 ; HTTP du relais (Tâche 3).
- Produces :
  - `caisse_ap_relay.js` : `export class CaisseApRelay { constructor(baseUrl); async hello(); async send({host, port, message, timeout}); async test({host, port}) }` — `browser.fetch` (`@web/core/browser/browser`), `POST` JSON, option `targetAddressSpace: getLNATargetAddressSpace(url)` (`@point_of_sale/app/utils/init_lna`), `AbortSignal.timeout` (`hello`/`test` 5 000 ms, `send` = `timeout + 5000`). Erreur réseau → lève `CaisseApRelayError` avec `stage = "unreachable"` ; HTTP 403 → `stage = "origin"` ; sinon renvoie le JSON.
  - `payment_caisse_ap_ip.js` : `export class PaymentCaisseAPIP extends PaymentInterface` enregistré sous `fr-caisse_ap_ip` ; `sendPaymentRequest(line)`, `sendPaymentCancel(line)` (dialogue « Press the red button on the payment terminal… », renvoie `true`) ; `_handleUnknown(line, message)` ; `_showError(msg)` (AlertDialog, patchable dans les tests).
- Comportement `sendPaymentRequest(line)` : `line.setPaymentStatus("waitingCard")` ; `data = {amount: line.amount, currency_id: this.pos.currency.id, payment_method_id: this.payment_method_id.id, payment_id: line.uuid, timeout: 180000}` ;
  - transport `server` : `this.pos.data.silentCall("pos.payment.method", "fr_caisse_ap_ip_send_payment", [data])` ;
  - transport `relay` : `this.pos.data.call(..."fr_caisse_ap_ip_prepare_request", [data])` → si `payment_status` → traiter ; sinon `relay.send(...)` : `CaisseApRelayError` ou `ok false` avec `stage` `connect`/`origin`/`unreachable` → `_showError` + `return false` ; `ok false` `stage "exchange"` → `_handleUnknown` ; `ok true` → `this.pos.data.silentCall(..."fr_caisse_ap_ip_process_answer", [data, answer])` ;
  - traitement du résultat : `success` → `line.card_type`, `line.transaction_id`, `line.setReceiptInfo(ticket)` si présent, `return true` ; `failure`/`issue` → `_showError(error_message)`, `return false` ; `unknown`, `false` (silentCall en échec) ou réponse sans `payment_status` → `_handleUnknown` (Global Constraints : `force_done` + dialogue + promesse en attente).
  - `setup()` : si `transport === "relay"`, `initLNA(this.env.services.notification)` une seule fois par session POS.
- `tests/test_hoot.py` : copie de `pos_payment/pos_payment_terminal/tests/test_hoot.py` avec `_hoot_hash("@l10n_fr_pos_caisse_ap_ip")` et nom de classe adapté.
- Données hoot : moyens id 91 (`server`) et 92 (`relay`, `fr_caisse_ap_ip_address: "172.17.240.136"`, port 8888), patch de `_load_pos_data_fields` comme `pos_payment/pos_payment_terminal/static/tests/unit/data/pos_payment_method.data.js`.

- [ ] **Step 1: Écrire les tests hoot qui échouent** (`setupPosEnv`, `getFilledOrder`, `patchWithCleanup` sur `this.pos.data.call/silentCall` et `browser.fetch`) :
  - `server success` → `true`, `transaction_id` posé.
  - `server unknown` → la promesse ne se résout pas dans `advanceTime(1000)`, ligne `force_done`, dialogue affiché.
  - `server silentCall false` → `force_done`.
  - `relay success` → appels dans l'ordre `prepare_request`, `fetch …/caisse_ap/send` (corps contenant `host: "172.17.240.136"`, `port: 8888`), `process_answer` ; résultat `true`.
  - `relay unreachable` (`fetch` rejette `TypeError`) → `false`, `_showError` appelé, `process_answer` jamais appelé.
  - `relay exchange error` (`{"ok": false, "stage": "exchange"}`) → `force_done`.
  - `relay busy` (`stage "connect"`) → `false`.
  - `prepare_request issue` → `false`, aucun `fetch`.
- [ ] **Step 2: Lancer CMD_TEST** — attendu : échec de `TestCaisseApHoot`.
- [ ] **Step 3: Implémenter** les deux fichiers.
- [ ] **Step 4: Lancer CMD_TEST** — attendu : tout passe (vérifier dans la sortie que `test_hoot_suite` a bien tourné, pas « skipped »).
- [ ] **Step 5: Commit** `[MIG] l10n_fr_pos_caisse_ap_ip : interface de paiement POS v20 (serveur et relais)`.

### Task 5: Bouton « Tester la connexion » (fiche moyen de paiement)

**Files:**
- Create: `static/src/backend/test_connection/test_connection.js`, `static/src/backend/test_connection/test_connection.xml`
- Modify: `views/pos_payment_method.xml` (ajouter `<widget name="caisse_ap_test_connection"/>` dans la page Caisse-AP)
- Test: `static/tests/unit/test_connection.test.js`

**Interfaces:**
- Consumes : `CaisseApRelay` (Tâche 4 ; le fichier `caisse_ap_relay.js` doit donc aussi être chargé dans `web.assets_backend` — l'ajouter au manifeste, il n'importe que `@web/...` et `@point_of_sale/app/utils/init_lna`, déjà présent dans ce bundle) ; `fr_caisse_ap_ip_test_connection` (Tâche 2).
- Produces : widget `registry.category("view_widgets").add("caisse_ap_test_connection", { component: CaisseApTestConnection })`, bouton « Test connection ».
- Comportement : lit `this.props.record.data` (transport, adresse, port, relay_url). Adresse ou port vides → notification avertissement « Enter the address and the port first ». **Serveur** : `await this.props.record.save()` puis `orm.call("pos.payment.method", "fr_caisse_ap_ip_test_connection", [[resId]])` → notification `success` si `ok`, sinon `warning`, avec `message`. **Relais** : `initLNA(notification)` ; `relay.hello()` puis `relay.test({host, port})` ; messages (anglais, traduits) :
  - `unreachable` → « The Relais Caisse-AP does not answer on this computer (<url>). Check it is installed and running, and that Chrome allows "Local network access" for this site. The test runs from the computer where this browser is open. » ;
  - `origin` → « The relay refuses this Odoo address. Add <window.location.origin> to origines_autorisees in relais_caisse_ap.ini, then restart the relay. » ;
  - `test ok false` → « Relay OK, but the payment terminal <host>:<port> does not answer: <message> » ;
  - `ok` → « Relay OK and payment terminal <host>:<port> reachable. ».

- [ ] **Step 1: Écrire les tests hoot qui échouent** (monter le widget dans un formulaire `pos.payment.method` avec `mountView` et des données serveur simulées ; `patchWithCleanup(browser, { fetch })` et `onRpc`) : `server ok` (notification succès), `server ko`, `relay unreachable`, `relay origin 403`, `relay tpe ko`, `relay ok`, `missing address` (aucun appel réseau).
- [ ] **Step 2: Lancer CMD_TEST** — attendu : échec.
- [ ] **Step 3: Implémenter** widget + template (`t-name="l10n_fr_pos_caisse_ap_ip.CaisseApTestConnection"`, bouton `btn btn-secondary`, préfixe `this.`).
- [ ] **Step 4: Lancer CMD_TEST** — attendu : tout passe.
- [ ] **Step 5: Commit** `[ADD] l10n_fr_pos_caisse_ap_ip : bouton Tester la connexion`.

### Task 6: Aides pos_payment_terminal, traductions, docs, installation et essais réels

**Files:**
- Modify: `pos_payment/pos_payment_terminal/models/pos_payment_method.py`, `pos_payment/pos_payment_terminal/models/pos_config.py`, `pos_payment/pos_payment_terminal/models/res_config_settings.py` (aides), `pos_payment/pos_payment_terminal/i18n/fr.po` + `.pot`
- Create: `pos_payment/l10n_fr_pos_caisse_ap_ip/i18n/fr.po`, `pos_payment/l10n_fr_pos_caisse_ap_ip/i18n/l10n_fr_pos_caisse_ap_ip.pot`, `pos_payment/l10n_fr_pos_caisse_ap_ip/doc/RESUME_CAISSE_AP_V20.md`
- Modify: `pos_payment/l10n_fr_pos_caisse_ap_ip/readme/CONFIGURE.md`, `readme/DESCRIPTION.md`, `README.rst`

**Interfaces:** consomme tout ce qui précède.

- [ ] **Step 1: Aides `pos_payment_terminal`** (anglais, contenu imposé) :
  - `oca_payment_terminal_id` : « Leave empty in most cases. Only needed when several payment terminals are connected to the same pywebdriver: enter the name given to this terminal in the pywebdriver configuration file (config.ini). When empty, the terminal "0" (the default one) is used. »
  - `oca_payment_terminal_mode` : même texte que le mode Caisse-AP (Tâche 1) adapté à pywebdriver.
  - `iface_payment_terminal`, `oca_payment_terminal_proxy_url`, `oca_payment_terminal_use_lna`, `payment_terminal_hide_back_btn` : à quoi ça sert, quoi saisir, exemple, où le trouver (URL de pywebdriver `http://<IP du PC pywebdriver>:8069` ; LNA = Chrome/Edge 142+, permission « Accès au réseau local » ; bouton Retour).
- [ ] **Step 2: Traductions** : régénérer les `.pot` (`odoo-bin … --i18n-export` sur la base de test, ou `--i18n-export=… --modules=<module>`), compléter `fr.po` des deux modules ; **toutes** les chaînes nouvelles ou modifiées traduites. Vérifier : `msgfmt --statistics -o /dev/null i18n/fr.po` → 0 non traduite pour les chaînes du module.
- [ ] **Step 3: Lancer CMD_TEST** pour `l10n_fr_pos_caisse_ap_ip` puis pour `pos_payment_terminal` (même commande en remplaçant le nom du module et la base `v20_test_pos_payment_terminal`) — attendu : tout passe.
- [ ] **Step 4: Installer sur `mydb20`** : `cd /home/odoo-dev/git/odoo20 && /home/odoo-dev/venv/env20/bin/python odoo-bin -c /etc/odoo/odoo20.conf -d mydb20 -i l10n_fr_pos_caisse_ap_ip -u pos_payment_terminal --stop-after-init --no-http`, puis `systemctl restart odoo20.service` ; vérifier `state = installed` et l'absence d'`ERROR` dans `journalctl -u odoo20.service` depuis le redémarrage. Créer par `odoo-bin shell` un moyen « CB M16 Caisse-AP (relais) » : `payment_method_type="terminal"`, `payment_provider="fr-caisse_ap_ip"`, `fr_caisse_ap_ip_transport="relay"`, adresse `172.17.240.136`, port 8888, journal banque de la société de la caisse id 5 — **ne pas** l'ajouter à la caisse (l'utilisateur le fera).
- [ ] **Step 5: Essais réels sans paiement** :
  - Serveur : `fr_caisse_ap_ip_test_connection()` sur un moyen temporaire non enregistré en base (`new()`) ou sur le moyen créé avec adresse `51.210.183.121` port `12701` puis remise à `172.17.240.136:8888` → noter `ok`.
  - Relais : lancer `python3 relais_windows/relais_caisse_ap.py --config <ini de test avec origines_autorisees = http://localhost:8069>` en arrière-plan, `curl -s -X POST -H 'Origin: http://localhost:8069' -H 'Content-Type: application/json' -d '{"host":"172.17.240.136","port":8888}' http://127.0.0.1:8099/caisse_ap/test` → `ok true` ; même chose port 8889 → `ok false` lisible ; `Origin: https://evil.example` → 403. Arrêter le relais.
  - **Aucun appel à `/caisse_ap/send` ni à `fr_caisse_ap_ip_send_payment` vers un vrai TPE.**
- [ ] **Step 6: Documentation** : `readme/CONFIGURE.md` (les deux transports, pas à pas), `README.rst` régénéré à la main depuis les `readme/*.md` (format OCA), `doc/RESUME_CAISSE_AP_V20.md` (français, débutant) : ce qui a été fait, architecture (schéma du design), résultats des tests et des essais réels, configuration pas à pas d'une caisse (serveur et relais), installation du relais (renvoi vers `relais_windows/LISEZMOI.md`), recette à faire par l'utilisateur (liste numérotée : petit paiement réel accepté, refus carte, annulation au TPE, débranchement réseau pendant paiement → « Forcer »/« Annuler », caisse en mode serveur via 51.210.183.121), points ouverts (Fast Payment ; `BF=0` ; IP de sortie Odoo.sh à autoriser sur 51.210.183.121 si filtrage ; `limit_time_real` ≥ 200 s si workers multiples, car un paiement en mode serveur occupe une requête jusqu'à 180 s).
- [ ] **Step 7: Commit** `[ADD] l10n_fr_pos_caisse_ap_ip : traductions, documentation ; [IMP] pos_payment_terminal : aides des champs` (un commit par module).
