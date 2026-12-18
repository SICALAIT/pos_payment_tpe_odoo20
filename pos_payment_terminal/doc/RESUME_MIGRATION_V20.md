# pos_payment_terminal : résumé de la migration v18 vers Odoo 20

Module OCA `pos_payment_terminal`, passé de 18.0.1.0.0 à **20.0.1.0.0** pour le POS Odoo 20 SICALAIT.
Branche `staging-sicalait-v20`, commits `79d98de1` à `e231a307`, puis les correctifs de la revue finale (section 7).
Plan détaillé : `PLAN_MIGRATION_V20.md` (déplacé en `doc/` après la revue finale).

## 1. En clair : ce qui change

**À quoi sert le module.** Il envoie le montant d'une vente au terminal de carte bancaire (TPE) depuis la caisse, attend la réponse du TPE (accepté ou refusé), puis valide ou non la ligne de paiement. Il gère aussi le mode « chèque ».

**Pourquoi une migration était nécessaire.** Odoo 20 a supprimé le service qui parlait à la POSBox (`hardwareProxy`) et a changé l'interface de paiement du POS. Le module v18 ne pouvait donc plus fonctionner. Le protocole vers le TPE n'a pas changé : on appelle toujours `payment_terminal_transaction_start` puis `status_json` sur pywebdriver (ou la POSBox).

**Ce qui est nouveau pour l'utilisateur.**
- Chaque point de vente a maintenant son **URL du proxy** (réglage `Payment Terminal Proxy URL`), par exemple `http://192.168.1.50:8069`. Une URL en `https://` n'est utile que case LNA décochée : avec LNA, le schéma est forcé en `http://`.
- Une case **« Use Local Network Access »** (cochée par défaut) permet à la caisse, servie en HTTPS, d'appeler ce proxy en `http://` sur le réseau local, **sans certificat**. Conditions : Chrome, Edge ou Brave version 142 ou plus récente, permission « Réseau local » accordée au site une fois par navigateur, et pywebdriver qui répond en CORS. Ni Firefox ni Safari.
- Le moyen de paiement se configure par **Intégration = Terminal** et **Intégrer avec = OCA Payment Terminal** (plus l'ancien champ « Use a payment terminal »).
- **Paiement rapide (Fast Payment)** : le réglage par moyen de paiement disparaît ; c'est le réglage natif d'Odoo 20 **« Automatically validate order »** qui valide la commande une fois la carte acceptée. **Décision à revalider par vous après vos tests** : si vous voulez retrouver le comportement par moyen de paiement de la v18, il faudra le redévelopper (la colonne reste en base, masquée, donc rien n'est perdu).
- Le **bouton Retour** de l'écran de paiement est masqué dès qu'une ligne de paiement OCA existe, quand l'option « Hide Back Button » est active. Le code v18 avait la condition inversée ; c'est corrigé.
- **« Annuler » n'annule pas la transaction sur le TPE** : le protocole n'a pas de requête d'annulation. La caisse arrête d'attendre et affiche un avertissement persistant demandant d'annuler aussi sur le TPE (bouton rouge), sinon risque de double débit au renvoi.
- **« Forcer »** valide la ligne sans attendre le TPE ; la commande n'est validée qu'une fois et une réponse tardive du TPE est ignorée.
- Le moyen de paiement OCA n'est **pas proposé sur les commandes de remboursement** (le protocole ne gère pas les montants négatifs).
- Les moyens de paiement v18 ne sont convertis automatiquement que lors d'une **mise à jour (`-u`) d'un module v18 encore installé**, dont la colonne `use_payment_terminal` existe encore. **Ce n'est pas le cas de mydb20** : la plateforme de migration d'Odoo a supprimé cette colonne et le module n'est pas installé ; il sera donc installé (`-i`) et aucun script ne tournera. Le moyen « Carte bancaire » est à **reconfigurer à la main** (section 2, étape 5). Si une mise à jour se fait sans la colonne, le script écrit un avertissement dans le journal et ne convertit rien.

**Ce que LNA ne change pas.** Il faut toujours un intermédiaire HTTP (pywebdriver ou POSBox) entre Odoo et le TPE, car un TPE Telium se pilote en série ou USB et un navigateur ne sait pas le faire en HTTP. LNA supprime seulement le besoin de certificat HTTPS sur cet intermédiaire. Une option future serait de piloter le TPE directement en WebSerial/WebUSB (comme `usb_protocole` pour l'imprimante), mais c'est un autre projet.

## 2. Comment le configurer

1. *Point de vente > Configuration > Paramètres*, bloc « Payment Terminals » : activer **OCA Payment Terminal**, saisir l'URL du proxy en `http://<IP-LAN>:<port>` (IP privée écrite en chiffres), laisser LNA coché, option « Hide Back Button » au choix.
2. Sur chaque poste de caisse, **pré-autoriser** l'« Accès au réseau local » dans Chrome : ouvrir le site Odoo, cliquer sur l'icône à gauche de l'adresse, *Paramètres du site*, « Accès au réseau local » = *Autoriser*. Sans cela, Chrome pose la question au premier paiement et ce premier essai peut échouer en « unreachable » pendant l'invite : renvoyer le paiement une fois la permission accordée. Le bouton « LNA » du menu du POS affiche l'état de la permission.
3. Contrôler les en-têtes CORS de pywebdriver :
   `curl -i -X OPTIONS -H 'Origin: https://odoo20.groupe-sicalait.re' http://<IP>:<port>/hw_proxy/status_json`
   La réponse doit contenir `Access-Control-Allow-Origin`.
4. *Point de vente > Configuration > Moyens de paiement* : sur le moyen « carte », Intégration = Terminal, Intégrer avec = OCA Payment Terminal, onglet « OCA Payment Terminal » : mode Carte (ou Chèque pour l'imprimante de chèques), identifiant du terminal seulement si le proxy en gère plusieurs.
5. **Base mydb20 (moyen migré par la plateforme Odoo)** : sur le moyen **« Carte bancaire »** (id 1, déjà en Intégration = Terminal mais sans fournisseur), régler **Intégrer avec = OCA Payment Terminal**, puis ressaisir dans l'onglet « OCA Payment Terminal » le **mode** (Carte) et l'**identifiant du terminal** (seulement si le proxy en gère plusieurs) : les réglages v18 ne sont pas repris.
6. Activer, si souhaité, le réglage natif « Automatically validate order ».

## 3. Installation sur mydb20 (NON faite, en attente de votre accord)

Le service `odoo20.service` lit `/etc/odoo/odoo20.conf`, dont l'`addons_path` ne contient pas le dossier du module. Procédure :

1. Ajouter à la ligne `addons_path` de `/etc/odoo/odoo20.conf` le dossier `/home/odoo-dev/git/psbe-sicalait/pos_payment` (séparé par une virgule).
2. Installer ou mettre à jour le module (première installation : `-i`, sinon `-u`) :
   `cd /home/odoo-dev/git/odoo20 && /home/odoo-dev/venv/env20/bin/python odoo-bin -c /etc/odoo/odoo20.conf -d mydb20 -i pos_payment_terminal --stop-after-init`
   (le même `odoo-bin` et la même conf que ceux du service ; adapter si le service utilise un autre chemin).
3. **Redémarrer `odoo20.service`** : sans redémarrage, les bundles du POS de l'instance en cours ne sont pas régénérés et la caisse ne voit pas le nouveau code.
4. Reconfigurer le moyen « Carte bancaire » (section 2, étape 5) : l'installation (`-i`) ne lance aucun script de migration.
5. Recharger le POS (Ctrl+F5) sur chaque poste.

Rien n'a été installé sur `mydb20` ni redémarré dans le cadre de cette migration : toute la validation a eu lieu sur la base de test `v20_test_pos_payment_terminal`.

## 4. Tests

Commande de test (CMD_TEST) : `odoo-bin -c odoo20_sicalait.conf --addons-path=<enterprise20,odoo20/addons,odoo20/odoo/addons,psbe-sicalait,psbe-sicalait/pos_payment> -d v20_test_pos_payment_terminal -i pos_payment_terminal -u pos_payment_terminal --test-tags /pos_payment_terminal --stop-after-init`, préfixée de `PATH=<chrome-bin>:$PATH PYTHONPATH=<pylib>` (voir « Environnement de test » ci-dessous).

Résultat du 14/12/2026 (exécution finale, après les correctifs de la revue finale) :
- `[HOOT] Passed 22 tests (85 assertions)` puis `[HOOT] Test suite succeeded` ;
- `0 failed, 0 error(s) of 9 tests when loading database 'v20_test_pos_payment_terminal'` (4 tests backend, 4 tests de migration, 1 test qui lance la suite hoot) ;
- code de sortie 0.

Couverture : proxy injoignable, coupure réseau pendant l'interrogation, annulation (avec l'avertissement « annuler sur le TPE »), montant négatif ou nul, « Forcer » pendant l'appel de démarrage, après son échec, pendant l'interrogation et pendant une requête `status_json` en cours (promesse laissée en attente), `line.pay()` + « Forcer » sans deuxième validation de la commande, nouvelle tentative après Annuler non arrêtée par une réponse tardive, remboursements non proposés, état LNA du menu POS, conversion des données v18 (avec et sans colonne, avertissement en mise à jour sans colonne), contrainte sur l'URL, bouton Retour (logique).

**Environnement de test.** La suite hoot demande Chromium et le paquet Python `websocket-client`. Sans eux Odoo **saute le test sans erreur** (`websocket-client module is not installed`). Ils ne sont pas dans le venv `env20` : ils ont été placés dans le dossier temporaire de session (`chrome-bin`, `pylib`) sans rien installer sur le système. Il faut donc vérifier dans la sortie la présence de « Test suite succeeded » et du nombre de tests.

## 5. Recette sur matériel réel (à faire par l'utilisateur)

Aucun test avec le TPE réel n'a pu être fait par l'agent. Colonne « Résultat » à remplir.

| # | Point à vérifier | Résultat |
|---|---|---|
| 1 | URL du proxy en `http://<IP-LAN>:<port>`, case LNA cochée, « Accès au réseau local » pré-autorisé dans les paramètres du site Chrome ; état visible dans le bouton « LNA » du menu POS ; en-têtes CORS de pywebdriver contrôlés avec la commande `curl -i -X OPTIONS` ci-dessus | |
| 2 | Paiement carte accepté (commande validée automatiquement si « Automatically validate order » est actif) | |
| 3 | Paiement refusé (la ligne passe en « Retry ») | |
| 4 | Annulation pendant l'attente de la carte : l'attente s'arrête (pas d'appels `status_json` qui continuent) et un avertissement demande d'annuler sur le TPE ; **vérifier côté TPE** que la transaction est bien annulée après appui sur le bouton rouge, et qu'aucun débit n'a eu lieu | |
| 5 | Proxy éteint : message d'erreur clair, ligne en « Retry » | |
| 6 | Bouton Retour masqué (grisé sur grand écran, absent sur mobile) quand « Hide Back Button » est actif | |
| 7 | `transaction_id` visible sur le paiement en backend | |
| 8 | Mode chèque (moyen de paiement en mode « Check ») | |
| 9 | « Forcer » pendant l'attente de la carte : ligne payée, commande validée **une seule fois** (un seul ticket, une seule commande), plus d'appels `status_json` | |
| 10 | Coupure réseau pendant l'attente (proxy débranché) : une seule notification, l'attente continue ; au retour du réseau le résultat est pris en compte, sinon Forcer ou Annuler fonctionnent | |
| 11 | Réessayer après Annuler (après annulation sur le TPE) : nouvelle transaction envoyée, un seul débit au final | |
| 12 | Commande de remboursement : le moyen de paiement OCA n'est pas proposé | |
| 13 | Reconfiguration du moyen « Carte bancaire » migré (Intégrer avec = OCA Payment Terminal, mode, identifiant du terminal), puis paiement accepté | |

À vérifier aussi pendant la recette : le comportement de validation automatique remplaçant « Fast Payment » vous convient-il ?

## 6. Détails techniques

### Écarts v18 / v20 traités

| Élément v18 | Situation v20 | Traitement |
|---|---|---|
| `use_payment_terminal` + sélection | Remplacés par `payment_method_type = 'terminal'` et `payment_provider` | Surcharge de `_get_terminal_provider_selection` ; fournisseur `oca_payment_terminal` inchangé |
| `_load_pos_data_fields(config_id)` | Signature `(config)` | Adaptée ; `oca_fast_payment` n'est plus chargé |
| `pos.config.is_posbox`, `proxy_ip`, `hardwareProxy` | Supprimés | Champs `oca_payment_terminal_proxy_url` (contrainte `http(s)://`) et `oca_payment_terminal_use_lna` (défaut vrai) ; client `OcaTerminalProxy` embarqué ; patch `pos_store` supprimé |
| `PaymentInterface` ancien chemin, `register_payment_method`, `send_payment_request(uuid)` | Nouveau chemin, registre `pos_payment_providers`, `sendPaymentRequest(line)` / `sendPaymentCancel(line)` | Classe `OCAPaymentTerminal` réécrite |
| Rejet de promesse = `force_done` | `PosPayment.pay()` écrase le statut après le retour ; `sendForceDone` valide déjà la commande | Nouvelle stratégie de polling (ci-dessous) : sur « Forcer », la promesse reste en attente, comme `pos_mollie` |
| Fast Payment | Plus lu par le POS v20 | Remplacé par `auto_validate_electronic_payment` ; colonne conservée, masquée |
| Template `PaymentScreenBack` | Deux branches, préfixe `this.` obligatoire, `t-if` v18 inversé | Nouveaux xpath, condition corrigée, `pos_order.js` lit `payment_provider` |
| Vues (réglages, moyen de paiement) | Anciens points d'ancrage disparus | Bloc `pos_payment_terminals_section`, gabarit Mollie (notebook) |
| Données v18 | Colonne `use_payment_terminal` orpheline, ou supprimée par la plateforme de migration | `migrations/20.0.1.0.0/post-migrate.py` (sans effet si la colonne est absente ; avertissement dans le journal si c'est une mise à jour) ; sinon reconfiguration manuelle |

### Transport

`rpc()` d'Odoo repose sur XMLHttpRequest, qui ne sait pas faire LNA. `OcaTerminalProxy` (`static/src/app/oca_terminal_proxy.js`) utilise donc `fetch` en JSON-RPC, avec `targetAddressSpace` quand la case LNA est cochée (HTTP forcé, comme `pos_cashmatic`) et un délai de 5 s. `initLNA` vérifie la permission, prévient si le navigateur n'est pas Chromium (une seule fois par POS) et alimente l'état du bouton « LNA » du menu POS (`pos.lnaState`), que le cœur ne remplit que pour une imprimante en LNA. Clés envoyées : `amount`, `currency_iso`, `currency_decimals`, `payment_mode`, `payment_id` (= `line.uuid`), `order_id` (référence de commande sans espaces ni tirets, en majuscules), `terminal_id` si renseigné.

### Stratégie de polling

`sendPaymentRequest` renvoie une promesse en attente, le temps d'interroger `status_json` toutes les secondes. Elle se résout sur résultat du terminal (`success`), sur annulation, sur ligne en « retry » ou sur ligne supprimée (`false`). Sur « Forcer » (ligne `done`), que ce soit pendant l'appel de démarrage, après un échec de cet appel ou pendant l'interrogation, l'interrogation s'arrête et la promesse **reste en attente** (comportement des terminaux natifs, ex. `pos_mollie`) : `PaymentScreen.sendForceDone` a déjà validé la commande, et une résolution `true` la ferait revalider par `PaymentScreen.sendPaymentRequest`. Une réponse `status_json` qui arrive après un Forcer ou une annulation est ignorée ; la garde compare l'identité du timer, de sorte qu'une nouvelle tentative après Annuler n'est pas arrêtée par la réponse tardive de l'ancienne. Une erreur réseau n'arrête pas la boucle et n'affiche qu'une notification par transaction ; la ligne reste en attente avec les boutons natifs Forcer / Annuler. Pas d'appels qui se chevauchent si le proxy met 5 s à répondre. « Annuler » ne peut rien envoyer au TPE : un avertissement persistant demande d'annuler sur le TPE (bouton rouge). `supports_refunds = false` : le moyen n'est pas proposé sur les commandes de remboursement.

### Fichiers principaux

`models/` (3 modèles), `views/` (2 vues), `migrations/20.0.1.0.0/post-migrate.py`, `static/src/app/oca_terminal_proxy.js`, `static/src/app/payment_oca_terminal.js`, `static/src/overrides/` (bouton Retour), `static/tests/unit/` (hoot), `tests/` (Python), `i18n/fr.po` et `.pot` régénéré, `readme/` et `README.rst` mis à jour.

## 7. Anomalies et points ouverts

Anomalies bloquantes connues : aucune après la revue finale. Points relevés par la revue finale et **corrigés** :

- « Forcer » déclenchait une **deuxième validation automatique** de la commande (la promesse se résolvait `true`) : elle reste désormais en attente ;
- l'**état LNA** n'était jamais affiché dans le menu du POS : `initLNA` reçoit maintenant le rappel qui remplit `pos.lnaState` ;
- « Annuler » laissait croire que la transaction était annulée sur le TPE (**risque de double débit**) : avertissement persistant + documentation ;
- le moyen OCA était proposé sur les **commandes de remboursement**, vouées à l'échec : `supports_refunds = false` ;
- la documentation promettait une **conversion automatique** des moyens de paiement, impossible sur mydb20 (colonne supprimée, module absent) : documentation corrigée, étape de reconfiguration manuelle ajoutée, avertissement dans le journal du script de migration ;
- aide du champ URL (exemple `http://`, `https://` seulement LNA décoché), libellé du bouton Retour (« dès qu'une ligne de paiement OCA existe »), pré-autorisation LNA documentée, garde de relance du polling sur l'identité du timer, recette complétée (items 4 et 9 à 13).

Points à connaître :

- **Non vérifié sur matériel** : tout le flux réel (HTTPS/CORS du proxy, permission LNA, TPE) est à valider en recette. Aucun contrôle visuel du POS n'a été fait (bouton Retour, notifications).
- **Fast Payment** : décision à revalider (section 1).
- **Installation `mydb20`** : en attente de la modification de `/etc/odoo/odoo20.conf` et du redémarrage du service.
- **README.rst** : mis à jour à la main pour la version 20.0 ; l'empreinte « source digest » en en-tête n'est plus à jour. Régénérer avec `oca-gen-addon-readme` si le module est publié sur l'OCA.
- **i18n** : seul `fr.po` est mis à jour (29 libellés sur 31 traduits : la description du module et l'exemple d'URL restent tels quels). Les fichiers `es`, `hr`, `it`, `nl` sont ceux de la v18, non traités.

Mineurs reportés par les revues (sans impact fonctionnel connu), regroupés :
- **Backend** : la variable locale `fields` masque `odoo.fields` dans `_load_pos_data_fields` ; l'URL avec espaces en début ou fin est rejetée au lieu d'être nettoyée ; l'aide du champ identifiant du terminal garde un espace final hérité de la v18.
- **Tests à compléter** : stockage d'une URL `http://` ; filtre `WHERE` de la migration et invalidations redondantes dans son test ; branches d'erreur du client proxy (délai dépassé, HTTP non-ok, JSON invalide) ; chemins non couverts de l'interface (proxy non configuré, arrêt sur « retry » ou suppression, réponse de démarrage vide, `initLNA` unique) ; rendu du template du bouton Retour ; le test « sends payment data » ne vérifie ni `currency_decimals` ni la mise en majuscules de `order_id`.
- **Client proxy** : le délai dépassé et les autres échecs de `fetch` donnent le même message « unreachable » ; une URL sans schéma ferait un `fetch` relatif (déjà bloquée par la contrainte Python).
- **Interface de paiement** : le message « montant négatif » s'affiche aussi pour un montant nul ; double avertissement LNA possible si une imprimante utilise aussi LNA ; au chargement du POS, l'état LNA peut être écrasé par le message du cœur « LNA non configuré » si la connexion à une balance WebSerial répond après la vérification de la permission (il est remis à jour au prochain changement de permission) ; une ligne forcée laisse une promesse jamais résolue (sans timer, comme `pos_mollie`).
- **Stabilité des tests** : les timers de hoot ne sont pas gelés, l'assertion sur le nombre exact d'appels `status_json` pourrait être instable sur un poste très lent.
