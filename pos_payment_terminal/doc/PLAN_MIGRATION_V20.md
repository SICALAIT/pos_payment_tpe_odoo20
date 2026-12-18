# pos_payment_terminal : plan de migration v18 → v20

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal :** porter le module OCA `pos_payment_terminal` 18.0.1.0.0 en **20.0.1.0.0** pour le POS Odoo 20 SICALAIT, sans changer le protocole TPE (`/hw_proxy/payment_terminal_transaction_start` + `/hw_proxy/status_json`).

**Architecture :** Odoo 20 a supprimé le service `hardwareProxy` (POSBox/IoT `/hw_proxy/*`). Le module embarque donc son propre client JSON-RPC vers une URL de proxy configurée par caisse (pywebdriver, ou POSBox avec le driver `hw_telium`). Côté backend, le fournisseur s'enregistre dans la nouvelle API `payment_provider` / `payment_method_type = 'terminal'` ; côté POS, l'interface est réécrite sur la nouvelle API `PaymentInterface` (`sendPaymentRequest(line)`) et enregistrée dans le registre `pos_payment_providers`.

**Tech Stack :** Odoo 20 (sources locales saas-19.5, Owl 3), Python, tests hoot (`web.assets_unit_tests`), `rpc` de `@web/core/network/rpc`.

**Spec :** ce document (section « Analyse » + décisions validées le 14/12/2026). Pas de CDC séparé.

---

## 1. Analyse : inventaire v18 et écarts v20

Le module v18 compte environ 385 lignes utiles : 3 modèles Python, 2 vues, 3 JS et 1 template OWL.

| Élément v18 | Situation en v20 (vérifiée dans `odoo20/addons/point_of_sale`) | Action |
|---|---|---|
| `_get_payment_terminal_selection()` + champ `use_payment_terminal` | Supprimés. Remplacés par `payment_method_type` (`'terminal'`) + `payment_provider` alimenté par `_get_terminal_provider_selection()` | Surcharger `_get_terminal_provider_selection` |
| `_load_pos_data_fields(self, config_id)` | Signature `(self, config)` | Adapter le nom du paramètre |
| `pos.config.is_posbox`, `proxy_ip` | **Supprimés** (aucune occurrence en v20) | Nouveau champ `oca_payment_terminal_proxy_url` |
| `PosStore.hardwareProxy.message()` / `useProxy()` | **Supprimés** (`hardware_proxy_service.js` existe en v19, plus en v20) | Client `OcaTerminalProxy` embarqué, suppression du patch `pos_store.esm.js` |
| `@point_of_sale/app/payment/payment_interface` | Déplacé : `@point_of_sale/app/utils/payment/payment_interface` | Nouveau chemin |
| `register_payment_method("…", Cls)` | Remplacé : `registry.category("pos_payment_providers").add("…", Cls)` | Registre |
| `send_payment_request(uuid)` / `send_payment_cancel(order, uuid)` | `sendPaymentRequest(line)` / `sendPaymentCancel(line)` (async) | Réécriture |
| `get_order()`, `get_selected_paymentline()`, `set_payment_status()` | `getOrder()`, `getSelectedPaymentline()`, `setPaymentStatus()` (camelCase) | Renommages |
| Getter `fast_payments` + champ `oca_fast_payment` | Plus lu par le POS v20 ; remplacé par `pos.config.auto_validate_electronic_payment` (natif) | **Décision : le comportement natif remplace l'OCA**. La colonne est conservée en base mais n'est plus affichée ni chargée |
| Rejet de la promesse → statut `force_done` | En v20, `PosPayment.pay()` écrase le statut (`done`/`retry`) après le retour ; une exception devient `retry` | Nouvelle stratégie : voir « Polling » ci-dessous |
| Template `point_of_sale.PaymentScreenBack` (xpath `btn-switchpane` / `back`) | Toujours présent, mais avec deux branches `t-if="this.ui.isSmall"` / `t-else`, boutons `back-button`, préfixe `this.` obligatoire | Nouveaux xpath. Le `t-if` v18 était inversé (bug OCA), corrigé |
| Vue réglages : `//div[hasclass('pos_iot_config')]` | N'existe plus. Bloc `<block id="pos_payment_terminals_section">` | Ajouter un `<setting>` dans ce bloc |
| Vue moyen de paiement : `after use_payment_terminal` | Champ absent. Gabarit natif : `<notebook invisible="payment_provider != '…'">` dans `//sheet` (pos_mollie) | Gabarit Mollie |
| Données v18 en base (`use_payment_terminal = 'oca_payment_terminal'`) | Colonne orpheline après montée de version | Script `migrations/20.0.1.0.0/post-migrate.py` |

**Polling (nouvelle stratégie validée dans ce plan).** `sendPaymentRequest` renvoie une promesse qui reste en attente pendant le polling de `status_json`, toutes les 1000 ms. La boucle s'arrête :
- quand la transaction a `success !== null` : la promesse se résout avec `success` ;
- quand la ligne passe à `done` (le caissier clique sur « Forcer ») : résolution avec `true` ;
- quand `sendPaymentCancel` est appelé : la ligne passe à `retry` et la promesse se résout avec `false`.

Une erreur réseau pendant le polling n'arrête plus la boucle. Le caissier voit une notification (une seule fois par transaction), et la ligne reste en `waitingCard`, ce qui lui laisse les boutons natifs « Forcer » et « Annuler ».

### 1.b Accès réseau local (LNA) d'Odoo 20 : étude et décision

**Ce que LNA résout.** Avant v19.1, une caisse servie en HTTPS (`https://odoo20.groupe-sicalait.re`, tunnel Cloudflare, donc origine publique) ne pouvait pas appeler `http://192.168.x.x` : le navigateur bloquait le contenu mixte. Il fallait donc un proxy ou un certificat HTTPS sur l'appareil local. Avec **Local Network Access** (Chromium ≥ 142), un `fetch()` portant l'option `targetAddressSpace: "local"` (ou `"loopback"` pour `localhost` ou `127.0.0.1`) peut viser une IP privée en **`http://`**. L'exemption de contenu mixte s'applique, à condition que l'utilisateur accorde la permission « Réseau local » au site, une seule fois par navigateur.

**Fonctionnement dans les sources locales (vérifié).**
- `point_of_sale/static/src/app/utils/init_lna.js` :
  - `initLNA(notification, cb)` interroge `navigator.permissions.query({name: "local-network-access"})` (`granted`/`prompt`/`denied`) et prévient si le navigateur n'est pas Chromium ou est trop ancien ;
  - `getLNATargetAddressSpace(url)` renvoie `"loopback"` pour `localhost`/`127.0.0.1`, et `"local"` sinon.
- Usage natif, toujours par appareil (case à cocher) puis forçage en `http:` :
  - imprimantes `pos.printer.use_lna` (`epson_printer.js`, `zebra_printer.js`) ;
  - `pos_cashmatic` (`cashmatic_use_lna`, `fetch(..., {targetAddressSpace: forceHttp ? "local" : undefined})`) ;
  - `pos_cashdro` (`cashdro_use_lna`) ;
  - enterprise `iot/static/src/network_utils/http.js` (`useLna` : HTTP forcé et `targetAddressSpace: "local"`).
- Le POS n'appelle `initLNA` au démarrage que si une imprimante a `use_lna` (`pos_store.js`, environ ligne 605). Ailleurs, chaque intégration l'appelle elle-même. Le bouton « Local Network Access » du menu POS affiche l'état.
- Le paramètre système `point_of_sale.use_lna` ne sert qu'**avant 19.1**. En v20, ce sont les cases par appareil qui comptent (`lna_checklist.xml`).

**Limites qui conditionnent la conception.**
1. LNA ne marche **qu'avec `fetch()`**. Or `rpc()` de `@web/core/network/rpc` repose sur `XMLHttpRequest`, qui ne prend pas `targetAddressSpace`. Le client proxy doit donc faire son propre `fetch` JSON-RPC.
2. L'exemption de contenu mixte exige que la cible soit une **IP privée littérale** (ou `localhost`, ou un nom `.local`), et non un nom DNS public.
3. LNA ne supprime pas **CORS** : l'appareil appelé doit répondre aux pré-requêtes `OPTIONS` (c'est le cas de pywebdriver, avec flask-cors).
4. LNA ne permet que du **HTTP**. Le navigateur ne peut pas parler Telium (série/USB) ni ouvrir une socket TCP brute vers un TPE IP (Caisse-AP/Concert). Il faut donc **toujours un intermédiaire HTTP** (pywebdriver ou POSBox `hw_telium`) entre Odoo et le TPE. En revanche, ce n'est plus un *proxy HTTPS* : pywebdriver reste en `http://IP-LAN:port`, **sans certificat ni reverse-proxy**.
5. Chromium uniquement (Chrome, Edge, Brave… ≥ 142). Pas Firefox, pas Safari, pas iOS.

**Décision intégrée au plan.** Le client `OcaTerminalProxy` (Task 3) utilise `fetch` et transmet `targetAddressSpace` quand la case **« Use Local Network Access »** de la caisse est cochée. Il force alors `http:`, comme Cashmatic. Le statut de la permission s'affiche via `initLNA`. C'est la configuration cible SICALAIT : `http://<IP-LAN-du-pywebdriver>:<port>`.

**Piste écartée pour cette migration, à noter pour la suite.** Supprimer *tout* intermédiaire impose de piloter le TPE directement depuis le navigateur en **WebSerial/WebUSB** (comme `usb_protocole` pour l'imprimante, ou `iot_webserial` pour les balances v20). Il faudrait réécrire en JS le protocole Telium/Caisse-AP. C'est un autre projet, hors périmètre.

## 2. Plan de charge

| # | Lot | Charge estimée |
|---|---|---|
| 1 | Backend : manifest, modèles, vues, tests Python | 0,5 j |
| 2 | Script de migration des données v18 | 0,25 j |
| 3 | Client proxy `OcaTerminalProxy` (fetch + LNA) + tests hoot | 0,5 j |
| 4 | Interface de paiement `OCAPaymentTerminal` + tests hoot | 0,75 j |
| 5 | Bouton Retour de l'écran de paiement + tests hoot | 0,25 j |
| 6 | Documentation, i18n fr, installation `mydb20`, recette matériel, compte rendu | 0,5 j |
| | **Total** | **2,75 j** (recette TPE réelle comprise, hors aléas réseau) |

Risque principal : la caisse est servie en **HTTPS** et le proxy en `http://`. Avec LNA (section 1.b), cela fonctionne sans certificat, à quatre conditions :
- un navigateur Chromium ≥ 142 sur chaque caisse ;
- la permission « Réseau local » accordée ;
- une IP privée littérale dans l'URL ;
- un pywebdriver qui répond en CORS.

Sans LNA, il faut un pywebdriver en HTTPS. Ces points se vérifient en recette (Task 6).

## Global Constraints

- Version module `20.0.1.0.0` ; dépendance unique `point_of_sale` ; licence AGPL-3 et auteurs OCA conservés (ajouter `GS Conseil` uniquement dans `readme/CONTRIBUTORS.md`).
- Nom technique du fournisseur **inchangé** : `oca_payment_terminal`, libellé `OCA Payment Terminal`.
- Protocole proxy inchangé : `POST {proxy_url}/hw_proxy/payment_terminal_transaction_start` avec `{payment_info: JSON.stringify(data)}`, puis `POST {proxy_url}/hw_proxy/status_json` avec `{terminal_id?}`. Clés de `data` : `amount`, `currency_iso`, `currency_decimals`, `payment_mode`, `payment_id` (= `line.uuid`), `order_id` (nom de commande sans espaces ni tirets, en majuscules), `terminal_id` (si renseigné).
- Aucune modification des sources Odoo (core/enterprise).
- Owl 3 : préfixe `this.` dans les templates ; pas de `useState`/`useRef`/`reactive` (voir mémoire projet front v20).
- Les assets POS vont uniquement dans `point_of_sale._assets_pos` ; **rien** dans `web.assets_backend`.
- Libellés UI en anglais (traduction fr dans `i18n/fr.po`).
- Tout le travail se fait dans `psbe-sicalait/pos_payment/pos_payment_terminal`.
- Le dossier `pos_payment` n'est **pas** dans l'`addons_path` de `odoo20_sicalait.conf`. Les tests l'ajoutent en ligne de commande, sans toucher au fichier de conf :
  `cd /home/odoo-dev/git/odoo20 && /home/odoo-dev/venv/env20/bin/python odoo-bin -c /home/odoo-dev/git/psbe-sicalait/odoo20_sicalait.conf --addons-path=/home/odoo-dev/git/enterprise20,/home/odoo-dev/git/odoo20/addons,/home/odoo-dev/git/odoo20/odoo/addons,/home/odoo-dev/git/psbe-sicalait,/home/odoo-dev/git/psbe-sicalait/pos_payment -d v20_test_pos_payment_terminal -i pos_payment_terminal -u pos_payment_terminal --test-tags /pos_payment_terminal --stop-after-init`
  (appelée **CMD_TEST** ci-dessous). Les tests hoot passent par `/web/tests?module=pos_payment_terminal`, ou par le test Python `HOOT` de la Task 3 si Chrome headless est disponible.
- Commits : message en français, préfixe `[MIG]`, `--no-verify` (hook pre-commit du dépôt cassé, préexistant). Le dossier `pos_payment/` n'est pas encore suivi par git : premier commit en Task 1.

## Review Focus

1. **Proxy injoignable** au premier envoi (URL vide, permission LNA refusée ou navigateur non Chromium, CORS absent, proxy éteint, timeout de 5 s) : notification explicite, retour `false`, ligne en `retry`, aucune exception non gérée. Test : hoot `proxy unreachable returns false` (Task 4).
2. **Coupure réseau pendant le polling** : la boucle continue, une seule notification, et le caissier peut forcer ou annuler. Test : hoot `polling survives a status error then resolves` (Task 4).
3. **Annulation pendant l'attente carte** : le polling s'arrête (pas de `setInterval` qui fuit), la promesse se résout avec `false`. Test : hoot `cancel stops polling` (Task 4).
4. **Montant négatif ou nul** (remboursement) : refus avant tout appel au proxy. Test : hoot `negative amount is refused without proxy call` (Task 4).
5. **Base migrée depuis v18** : les moyens `use_payment_terminal = 'oca_payment_terminal'` ressortent en `payment_provider = 'oca_payment_terminal'` et `payment_method_type = 'terminal'`. Le script ne doit pas planter si la colonne est absente (installation neuve). Test : py `test_post_migrate_maps_v18_column` et `test_post_migrate_without_column` (Task 2).

---

### Task 1 : Backend (manifest, modèles, vues)

**Files :**
- Modify : `__manifest__.py`
- Modify : `models/pos_payment_method.py`, `models/pos_config.py`, `models/res_config_settings.py`
- Modify : `views/pos_payment_method.xml`, `views/res_config_settings_views.xml`
- Delete : `static/src/app/pos_store.esm.js` (patch `useProxy`, sans objet en v20)
- Create : `tests/__init__.py`, `tests/test_backend.py`

**Interfaces :**
- Produit (Python) : `pos.payment.method._get_terminal_provider_selection() -> list[tuple]`, qui ajoute `('oca_payment_terminal', 'OCA Payment Terminal')`.
- Produit : champ `pos.config.oca_payment_terminal_proxy_url = fields.Char(string="Payment Terminal Proxy URL")`, aide « Base URL of pywebdriver / POSBox, e.g. https://localhost:8443 ». Le related `res.config.settings.pos_oca_payment_terminal_proxy_url` est en `readonly=False`.
- Produit : champ `pos.config.oca_payment_terminal_use_lna = fields.Boolean(string="Use Local Network Access", default=True)`, avec l'aide « Reach the proxy over plain http:// on the local network (Chromium 142+, browser permission required) ». Le related `res.config.settings.pos_oca_payment_terminal_use_lna` est en `readonly=False`.
- Produit : `@api.constrains('oca_payment_terminal_proxy_url')` lève une `ValidationError` si l'URL renseignée ne commence ni par `http://` ni par `https://`.
- Produit : `iface_payment_terminal` et `payment_terminal_hide_back_btn` sont conservés à l'identique.
- Produit (données POS) : `pos.payment.method` charge `oca_payment_terminal_mode` et `oca_payment_terminal_id`, mais **pas** `oca_fast_payment`. `pos.config` charge `oca_payment_terminal_proxy_url`, `iface_payment_terminal` et `payment_terminal_hide_back_btn` ; vérifier si `pos.config._load_pos_data_fields` renvoie `[]` (tous les champs). Si ce n'est pas le cas, surcharger.

- [ ] **Step 1 : écrire les tests qui échouent** (`tests/test_backend.py`, classe `TestOcaTerminalBackend(TestPointOfSaleCommon)`, `@tagged('post_install', '-at_install')`)

```python
def test_provider_selection(self):
    sel = dict(self.env['pos.payment.method']._fields['payment_provider']._description_selection(self.env))
    self.assertEqual(sel.get('oca_payment_terminal'), 'OCA Payment Terminal')

def test_payment_method_terminal_type(self):
    pm = self.env['pos.payment.method'].create({
        'name': 'TPE OCA', 'journal_id': self.bank_journal.id,   # journal banque de la classe commune
        'payment_method_type': 'terminal', 'payment_provider': 'oca_payment_terminal',
        'oca_payment_terminal_mode': 'card', 'oca_payment_terminal_id': 'T1'})
    fields = pm._load_pos_data_fields(self.pos_config)
    self.assertIn('oca_payment_terminal_mode', fields)
    self.assertIn('oca_payment_terminal_id', fields)
    self.assertNotIn('oca_fast_payment', fields)

def test_config_proxy_url_related(self):
    settings = self.env['res.config.settings'].create({'pos_config_id': self.pos_config.id})
    settings.pos_oca_payment_terminal_proxy_url = 'https://localhost:8443'
    settings.execute()
    self.assertEqual(self.pos_config.oca_payment_terminal_proxy_url, 'https://localhost:8443')

def test_proxy_url_scheme_constraint(self):
    with self.assertRaises(ValidationError):
        self.pos_config.oca_payment_terminal_proxy_url = '192.168.1.50:8069'
    self.pos_config.oca_payment_terminal_proxy_url = 'http://192.168.1.50:8069'  # LNA : http accepté
    self.assertTrue(self.pos_config.oca_payment_terminal_use_lna)
```

Adapter les noms d'attributs de la classe commune (`bank_journal`, `pos_config`) à ceux de `point_of_sale/tests/common.py` en v20.

- [ ] **Step 2 : lancer CMD_TEST.** Attendu : ÉCHEC, car le module v18 ne s'installe pas ou bien `_get_payment_terminal_selection` est introuvable.
- [ ] **Step 3 : implémenter.**
  - Manifest : `version` `20.0.1.0.0`, `category` `Sales/Point of Sale`. Assets : `'point_of_sale._assets_pos': ['pos_payment_terminal/static/src/**/*']`, `'web.assets_unit_tests': ['pos_payment_terminal/static/tests/unit/**/*']`.
  - `pos_payment_method.py` : remplacer `_get_payment_terminal_selection` par `_get_terminal_provider_selection` (`super() + [...]`). Signature `_load_pos_data_fields(self, config)`. Dans `oca_fast_payment`, ajouter un commentaire « conservé pour compatibilité de données v18, non utilisé en v20 ».
  - Vue moyen de paiement : gabarit Mollie, `xpath //sheet inside`, `<notebook invisible="payment_provider != 'oca_payment_terminal'">`, page `OCA Payment Terminal` avec `oca_payment_terminal_mode` (requis si provider OCA) et `oca_payment_terminal_id`. `oca_fast_payment` n'est pas affiché.
  - Vue réglages : `xpath //block[@id='pos_payment_terminals_section'] inside`, `<setting id="oca_payment_terminal_setting" string="OCA Payment Terminal" help="Card reader / check printer through pywebdriver or POSBox">` avec `pos_iface_payment_terminal`. En dessous, avec `invisible="not pos_iface_payment_terminal"` : `pos_oca_payment_terminal_proxy_url` (placeholder `http://192.168.1.50:8069`), `pos_oca_payment_terminal_use_lna` et `pos_payment_terminal_hide_back_btn`.
  - Supprimer `static/src/app/pos_store.esm.js`.
- [ ] **Step 4 : lancer CMD_TEST.** Attendu : `0 failed, 0 error(s)` et les 4 tests passent. Ouvrir la fiche moyen de paiement et les réglages POS dans `v20_test_pos_payment_terminal` (aucune erreur de vue).
- [ ] **Step 5 : commit.** `git add pos_payment/pos_payment_terminal && git commit --no-verify -m "[MIG] pos_payment_terminal 20.0.1.0.0 : backend v20 (payment_provider, URL proxy, vues)"`

### Task 2 : migration des données v18

**Files :**
- Create : `migrations/20.0.1.0.0/post-migrate.py`
- Create : `tests/test_migration.py`

**Interfaces :**
- Produit : `migrate(cr, version)` délègue à `_map_v18_provider(cr) -> int`, qui renvoie le nombre de lignes mises à jour. Si la colonne `pos_payment_method.use_payment_terminal` existe (`odoo.tools.sql.column_exists`), fait `UPDATE pos_payment_method SET payment_provider='oca_payment_terminal', payment_method_type='terminal' WHERE use_payment_terminal='oca_payment_terminal'`. Sinon renvoie `0`.

- [ ] **Step 1 : écrire les tests qui échouent.** Importer le script via `importlib` (le nom de fichier contient un tiret).
  - `test_post_migrate_maps_v18_column` : `ALTER TABLE pos_payment_method ADD COLUMN use_payment_terminal varchar`, créer un moyen bank `payment_method_type='none'`, le marquer `oca_payment_terminal` en SQL, appeler `_map_v18_provider(self.env.cr)`. Attendu : retour `1`, puis après `invalidate_model()`, `payment_provider == 'oca_payment_terminal'` et `payment_method_type == 'terminal'`.
  - `test_post_migrate_without_column` : sans la colonne, `_map_v18_provider(cr) == 0` et aucune exception.
- [ ] **Step 2 : lancer CMD_TEST.** Attendu : ÉCHEC (module introuvable).
- [ ] **Step 3 : implémenter `_map_v18_provider` et `migrate`.** Logger le nombre de lignes avec `_logger.info`.
- [ ] **Step 4 : lancer CMD_TEST.** Attendu : PASS (la transaction de test annule l'`ALTER TABLE`).
- [ ] **Step 5 : commit** `[MIG] pos_payment_terminal : migration des moyens de paiement v18`.

### Task 3 : client proxy `OcaTerminalProxy` (fetch + LNA)

**Files :**
- Create : `static/src/app/oca_terminal_proxy.js`
- Create : `static/tests/unit/oca_terminal_proxy.test.js`
- Create : `tests/test_hoot.py` (lance la suite hoot du module ; ignorée si Chrome est absent)

**Interfaces :**
- Produit : `export class OcaTerminalProxy { constructor(baseUrl: string, { useLna = false } = {}); get isConfigured(): boolean; get url(): string; async message(name: string, params: object): Promise<any> }`.
  - `url` correspond à `baseUrl` sans `/` final. Avec `useLna`, le schéma est forcé à `http:`, comme Cashmatic et Cashdro.
  - `message` fait `browser.fetch(\`${url}/hw_proxy/${name}\`, { method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({jsonrpc: "2.0", method: "call", params, id}), signal: AbortSignal.timeout(5000), targetAddressSpace })`. Ici `targetAddressSpace` vaut `useLna ? getLNATargetAddressSpace(url) : undefined`, importé de `@point_of_sale/app/utils/init_lna`.
  - `message` renvoie `json.result`. Il rejette une `Error` si la réponse HTTP n'est pas ok, si `json.error` est présent, ou en cas de timeout (message « Payment terminal proxy unreachable »).
  - **Pas de `rpc()`** : il repose sur XHR, qui ne prend pas `targetAddressSpace` (section 1.b).
  - Si l'URL n'est pas configurée, `message` rejette `new Error("OCA payment terminal proxy URL is not configured")` sans appel réseau.

- [ ] **Step 1 : écrire les tests qui échouent** (hoot, `mockFetch` ; capturer `init` pour vérifier les options) :
  - `builds hw_proxy url` : `new OcaTerminalProxy("https://px:8443/").message("status_json", {terminal_id: "T1"})` appelle `https://px:8443/hw_proxy/status_json`, le corps JSON-RPC contient `params.terminal_id === "T1"`, la promesse résout le `result` renvoyé, et `init.targetAddressSpace === undefined`.
  - `lna forces http and local address space` : `new OcaTerminalProxy("https://192.168.1.50:8069", {useLna: true})` appelle `http://192.168.1.50:8069/hw_proxy/status_json` avec `init.targetAddressSpace === "local"`.
  - `lna loopback` : avec `http://localhost:8069` et `useLna: true`, on obtient `targetAddressSpace === "loopback"`.
  - `json-rpc error rejects` : la réponse `{error: {message: "boom"}}` fait rejeter la promesse.
  - `rejects when not configured` : `new OcaTerminalProxy("")` donne `isConfigured === false` ; `message(...)` rejette, et `mockFetch` n'est jamais appelé.
- [ ] **Step 2 : lancer les tests.** `/web/tests?module=pos_payment_terminal` (ou CMD_TEST si `test_hoot.py` tourne). Attendu : ÉCHEC, import introuvable.
- [ ] **Step 3 : implémenter `OcaTerminalProxy`** et `tests/test_hoot.py` (`HttpCase`, `self.browser_js('/web/tests?headless&loglevel=2&timeout=15000&filter=pos_payment_terminal', '', '', login='admin', timeout=1800, success_signal='[HOOT] Test suite succeeded')`, aligné sur un `test_hoot`/`test_unit` existant du core v20).
- [ ] **Step 4 : relancer.** Attendu : 5 tests PASS.
- [ ] **Step 5 : commit** `[MIG] pos_payment_terminal : client proxy hw_proxy embarqué (fetch + LNA)`.

### Task 4 : interface de paiement `OCAPaymentTerminal`

**Files :**
- Delete : `static/src/app/payment_terminal.esm.js`
- Create : `static/src/app/payment_oca_terminal.js`
- Create : `static/tests/unit/data/pos_payment_method.data.js`, `static/tests/unit/data/pos_config.data.js` (gabarit `pos_mollie` : moyen `id: 90`, `payment_method_type: "terminal"`, `payment_provider: "oca_payment_terminal"`, `oca_payment_terminal_mode: "card"`, `oca_payment_terminal_id: "T1"` ; config avec `oca_payment_terminal_proxy_url: "https://px"` et `payment_method_ids` + `90`)
- Create : `static/tests/unit/payment_oca_terminal.test.js`

**Interfaces :**
- Consomme : `OcaTerminalProxy` (Task 3).
- Produit : `export class OCAPaymentTerminal extends PaymentInterface`, enregistrée par `registry.category("pos_payment_providers").add("oca_payment_terminal", OCAPaymentTerminal)`.
  - `setup(...)` crée `this.proxy = new OcaTerminalProxy(this.pos.config.oca_payment_terminal_proxy_url, { useLna: this.pos.config.oca_payment_terminal_use_lna })`. Si `useLna` est actif, appeler `initLNA(this.pos.notification)` une fois, pour prévenir le caissier si la permission manque ou si le navigateur n'est pas compatible.
  - `async sendPaymentRequest(line): Promise<boolean>`
  - `async sendPaymentCancel(line): Promise<boolean>` : arrête le polling, met `line` en `retry`, renvoie `true`.
  - `_buildPaymentData(line): object` : clés exactes de la section Global Constraints.
  - `_setTransactionStatus(line, transaction)` : renseigne `terminal_transaction_id`, `terminal_transaction_success`, `terminal_transaction_status`, `terminal_transaction_status_details` et `transaction_id`.
  - `_pollTransaction(line): Promise<boolean>` : intervalle de 1000 ms stocké dans `this._pollTimers[line.uuid]`, à nettoyer dans tous les cas de sortie.
  - `_showError(msg, title?)` : `AlertDialog`, titre par défaut `Payment Terminal Error`.

- [ ] **Step 1 : écrire les tests qui échouent.** Utiliser `setupPosEnv` + `getFilledOrder`, comme dans `pos_mollie/static/tests/unit/payment_mollie.test.js`. Le proxy est mocké avec `patchWithCleanup(OcaTerminalProxy.prototype, { message })`, et `_showError` est capturé dans `lastError`. Utiliser `advanceTime(1000)` de hoot pour le polling.
  - `sends payment data` : `message("payment_terminal_transaction_start", p)` avec `JSON.parse(p.payment_info)`, qui doit contenir `{amount: line.amount, currency_iso, payment_mode: "card", payment_id: line.uuid, terminal_id: "T1"}` et un `order_id` sans `-` ni espace. Le proxy renvoie `true`, le résultat est `true`.
  - `negative amount is refused without proxy call` : `line.setAmount(-5)`. Résultat `false`, `lastError` renseigné, `message` jamais appelé.
  - `proxy unreachable returns false` : `message` rejette. Résultat `false` et `lastError` renseigné.
  - `polling resolves with transaction success` : le start renvoie `{transaction_id: "TX1", success: null}`, et la ligne passe à `waitingCard`. Au premier `status_json`, la réponse est `{drv: {is_terminal: true, transactions: {a: {transaction_id: "TX1", success: true, status: "ok"}}}}`. Résultat `true`, et `line.transaction_id === "TX1"`.
  - `polling survives a status error then resolves` : le premier `status_json` rejette, le second répond avec succès. Résultat `true` et `lastError` défini une seule fois.
  - `cancel stops polling` : pendant l'attente, `await terminal.sendPaymentCancel(line)`. La promesse de requête donne `false`. Après `advanceTime(3000)`, plus aucun appel `status_json`.
  - `force done resolves true` : pendant l'attente, `line.setPaymentStatus("done")`. Au tick suivant, la promesse donne `true` et le polling s'arrête.
- [ ] **Step 2 : lancer les tests.** Attendu : ÉCHEC (module introuvable).
- [ ] **Step 3 : implémenter `OCAPaymentTerminal`** selon la stratégie « Polling » de la section 1. Si `!this.proxy.isConfigured`, afficher l'erreur « Payment terminal proxy URL is not configured on this Point of Sale » et renvoyer `false`. Repartir de la logique v18 (réponse `true` → `true` ; objet avec `transaction_id` → polling ; sinon `false`).
- [ ] **Step 4 : relancer.** Attendu : 7 tests PASS, et les tests Task 3 toujours verts.
- [ ] **Step 5 : commit** `[MIG] pos_payment_terminal : interface de paiement v20 (sendPaymentRequest, polling annulable)`.

### Task 5 : bouton Retour de l'écran de paiement

**Files :**
- Modify : `static/src/overrides/models/pos_order.esm.js` → renommer en `static/src/overrides/models/pos_order.js` (`@point_of_sale/app/models/pos_order`, inchangé en v20)
- Modify : `static/src/overrides/components/payment_screen/payment_screen.xml`
- Create : `static/tests/unit/pos_order.test.js`

**Interfaces :**
- Produit : `PosOrder.prototype.shouldHideReturnToBasketButton(): boolean`. Renvoie `true` si la commande a au moins une ligne de paiement dont `payment_method_id.payment_provider === "oca_payment_terminal"` et si `this.config.payment_terminal_hide_back_btn` est vrai. Appeler `super` en dernier, au cas où un autre module définit la méthode.

- [ ] **Step 1 : écrire les tests qui échouent.** Ils réutilisent les données de la Task 4.
  - `hides back button with OCA line` : config `payment_terminal_hide_back_btn = true` et une ligne OCA ajoutée. Attendu : `true`.
  - `shows back button when option off` : option à `false`. Attendu : `false`.
  - `shows back button with cash only` : ligne espèces seulement. Attendu : `false`.
- [ ] **Step 2 : lancer.** Attendu : ÉCHEC, parce que le module v18 lit `use_payment_terminal`.
- [ ] **Step 3 : implémenter le patch et le template.** Dans `t-inherit="point_of_sale.PaymentScreenBack"` :
  - xpath `//button[hasclass('btn-switchpane')]`, attribut `t-if="!this.currentOrder.shouldHideReturnToBasketButton()"` (corrige l'inversion v18) ;
  - xpath `//button[hasclass('back')]`, attribut `t-att-disabled="this.currentOrder.finalized or this.currentOrder.shouldHideReturnToBasketButton()"`.
- [ ] **Step 4 : relancer.** Attendu : 3 PASS. Contrôle manuel en POS sur grand écran (Retour grisé après ajout d'une ligne OCA) et sur mobile (bouton masqué).
- [ ] **Step 5 : commit** `[MIG] pos_payment_terminal : masquage du bouton Retour (template v20)`.

### Task 6 : documentation, traduction, installation et recette

**Files :**
- Modify : `readme/CONFIGURE.md`, `readme/USAGE.md`, `readme/INSTALL.md`, `readme/CONTRIBUTORS.md`, `README.rst` (version 20.0, URL du proxy, prérequis HTTPS et CORS, Fast Payment remplacé par le réglage natif « Automatically validate order »)
- Create : `i18n/fr.po` (régénérer le `.pot` via `--i18n-export`, puis traduire les nouveaux libellés)
- Create : `COMPTE_RENDU.md` (racine du module)

- [ ] **Step 1 : relancer CMD_TEST et la suite hoot complète.** Attendu : 0 échec.
- [ ] **Step 2 : installer sur `mydb20`** (`-u pos_payment_terminal` avec l'addons-path étendu), puis **redémarrer `odoo20.service`** : sans redémarrage, les bundles de l'instance vivante ne sont pas régénérés.
- [ ] **Step 3 : recette avec le TPE réel**, checklist reportée dans `COMPTE_RENDU.md` :
  1. réglage de l'URL du proxy en `http://<IP-LAN>:<port>`, case LNA cochée, permission « Réseau local » accordée dans Chrome. Contrôler l'état via le menu POS ▸ « Local Network Access ». Contrôler les en-têtes CORS de pywebdriver avec `curl -i -X OPTIONS -H 'Origin: https://odoo20.groupe-sicalait.re' http://<IP>:<port>/hw_proxy/status_json` ;
  2. paiement carte accepté (validation automatique si le réglage natif est actif) ;
  3. paiement refusé (ligne en `retry`) ;
  4. annulation pendant l'attente carte ;
  5. proxy éteint (message clair) ;
  6. bouton Retour masqué ;
  7. `transaction_id` visible sur le paiement en backend ;
  8. mode chèque.
- [ ] **Step 4 : rédiger `COMPTE_RENDU.md`** : écarts v18/v20 traités, décisions (transport, Fast Payment), résultats des tests, anomalies et points ouverts (HTTPS/CORS du proxy).
- [ ] **Step 5 : commit** `[MIG] pos_payment_terminal : documentation v20, traduction fr, compte rendu`.
