# Guide d'utilisation — encaisser avec Caisse-AP

Ce guide est fait pour les personnes qui tiennent la caisse. Aucune
connaissance technique n'est nécessaire. Il explique comment encaisser
une carte avec le terminal de paiement (TPE), quoi faire quand ça se
passe mal, et à qui téléphoner.

> En cas de doute pendant un paiement : **ne forcez jamais tant que vous
> n'avez pas regardé le ticket du TPE**. Un client débité deux fois est
> plus grave qu'un paiement à refaire.

## 1. Les mots employés dans ce guide

| Mot | Ce que c'est |
|---|---|
| **Caisse (POS)** | L'écran Odoo où vous encaissez les articles. |
| **TPE** | Le terminal de carte bancaire (la machine où le client tape son code). |
| **Moyen de paiement Caisse-AP** | Le bouton de paiement dans Odoo qui parle au TPE. Son nom est défini par votre administrateur (par exemple « CB M16 Caisse-AP »). |
| **Relais** | Un petit programme sur le PC de la caisse. Il permet à Odoo d'atteindre le TPE. Vous n'avez rien à faire avec, sauf vérifier qu'il tourne. |
| **Ticket TPE** | Le papier imprimé par le terminal (ou l'écran du TPE). C'est la preuve du paiement. |

## 2. Avant le premier paiement de la journée (10 secondes)

1. Vérifiez que le TPE est allumé et qu'il affiche son écran d'attente.
2. **Si votre caisse utilise le relais** (votre administrateur vous l'a
   dit) : ouvrez Chrome et tapez `http://localhost:8099/hello`.
   - Si la page affiche `{"ok": true, ...}` : le relais tourne, tout va
     bien.
   - Si la page ne s'ouvre pas : le relais est arrêté. Attendez 5 minutes
     (Windows le relance), redémarrez le PC de la caisse, ou appelez votre administrateur. **Sans relais, les
     paiements par carte ne partiront pas.**
3. **Si votre caisse utilise le chemin « serveur Odoo »** : il n'y a rien
   à vérifier sur le PC ; le serveur Odoo joint le TPE directement.

## 3. Encaisser un paiement par carte

1. Dans Odoo, sélectionnez les articles, puis allez à l'écran de
   **paiement**.
2. Choisissez le moyen de paiement **Caisse-AP** (celui configuré pour
   votre caisse), puis cliquez sur **Envoyer**.
3. La caisse affiche que le paiement est en attente. Le TPE affiche le
   montant et demande au client d'insérer ou d'approcher sa carte.
4. Le client paie sur le TPE : carte, code, validation.
5. Attendez la réponse du TPE. **Ne cliquez pas plusieurs fois sur
   Envoyer.**
6. Quand le TPE a répondu :
   - **Paiement accepté** : la ligne de paiement est validée, la
     commande peut être validée. Le paiement apparaît dans Odoo.
   - **Paiement refusé** : la ligne revient en « Réessayer ». Demandez
     une autre carte, ou cliquez de nouveau sur Envoyer.
   - **Résultat inconnu** : voir la section 5, c'est le cas le plus
     important.

> Le mode « Chèque » fonctionne de la même façon : la caisse envoie le
> montant, l'imprimante du TPE imprime le chèque.

## 4. Les trois boutons à connaître

### « Réessayer » (ou renvoyer)

À utiliser quand le TPE a clairement refusé (carte refusée, mauvaise
saisie du code). Vérifiez que le TPE est revenu à son écran d'attente
avant de renvoyer.

### « Annuler »

Annule **l'attente dans Odoo**, pas la transaction sur le TPE. Le
protocole ne permet pas à Odoo d'annuler le TPE.

- Après avoir cliqué sur Annuler, **appuyez sur le bouton rouge du TPE**
  pour annuler aussi la transaction sur le terminal.
- Si vous renvoyez le paiement sans avoir annulé sur le TPE, le client
  risque d'être débité deux fois.

### « Forcer » (Force Done)

Marque la ligne comme payée **sans attendre le TPE**. À n'utiliser que
dans un seul cas : **vous avez regardé le ticket du TPE et il indique
que le paiement est ACCEPTÉ**. Sinon, le client peut être débité sans
que la caisse ne le sache, ou l'inverse.

## 5. « Résultat inconnu » : que faire ?

Ce message apparaît quand la caisse a envoyé le montant au TPE mais n'a
pas reçu de réponse claire (réseau coupé, TPE éteint, câble débranché).
**Le client a peut-être été débité.**

1. **Regardez le TPE et son ticket** (ou demandez au client).
2. **Si le ticket indique ACCEPTÉ** (ou si le TPE affiche que le paiement
   est validé) : cliquez sur **Forcer**.
3. **Si le ticket indique REFUSÉ, ou s'il n'y a pas de ticket** :
   appuyez sur le **bouton rouge du TPE**, cliquez sur **Annuler** dans
   Odoo, puis refaites le paiement.
4. En cas de doute, appelez votre administrateur **avant** de renvoyer le
   paiement. Notez l'heure et le nom du TPE.

## 6. Le bouton « Tester la connexion »

Sur la fiche du moyen de paiement (menu *Point de vente >
Configuration > Moyens de paiement*), le bouton **Test connection**
vérifie que le TPE est joignable. **Il n'envoie aucun paiement et ne
débite personne.** Utilisez-le quand vous voulez savoir si le problème
vient de la connexion, avant d'appeler.

Ce que les messages veulent dire :

| Message (en français) | Signification | Ce que vous faites |
|---|---|---|
| « Connexion à … réussie » | Le TPE est joignable depuis le serveur Odoo. | Tout va bien. |
| « Impossible de joindre … depuis le serveur Odoo » | Le serveur Odoo ne joint pas le TPE. | Vérifiez que le TPE est allumé ; sinon appelez l'administrateur. |
| « Relais OK et terminal … joignable » | Le relais du PC et le TPE répondent. | Tout va bien. |
| « Le Relais Caisse-AP ne répond pas sur cet ordinateur » | Le relais est arrêté ou Chrome n'a pas la permission « Accès au réseau local ». | Redémarrez le PC de la caisse ; autorisez l'accès au réseau local dans Chrome ; sinon appelez l'administrateur. |
| « Le relais refuse cette adresse Odoo » | L'adresse Odoo n'est pas autorisée dans le relais. | Appelez l'administrateur (il relance `RelaisCaisseAP-Setup.exe` et saisit l'adresse affichée dans le message). |
| « Relais OK, mais le terminal … ne répond pas » | Le relais fonctionne, mais le TPE est injoignable. | Vérifiez le TPE (allumé, câble réseau). |
| « Saisissez d'abord l'adresse et le port » | La fiche du moyen de paiement est incomplète. | Appelez l'administrateur. |

> En mode relais, le test part **du PC où le navigateur est ouvert**.
> Faites-le donc depuis un PC de caisse, pas depuis un autre poste.

## 7. Les erreurs fréquentes et les bons réflexes

| Situation | Bon réflexe |
|---|---|
| Le TPE ne réagit pas après Envoyer | Vérifiez qu'il est allumé et sur son écran d'attente. Ne cliquez pas plusieurs fois sur Envoyer. |
| La caisse dit « connexion refusée » ou « impossible de joindre » | Le TPE est éteint, débranché, ou l'adresse/port a changé. Testez la connexion (section 6). |
| Le test de connexion réussit, mais chaque paiement est refusé aussitôt (« type d'action demandé inconnu ») | La marque du TPE est mal réglée dans Odoo. Appelez l'administrateur (champ « Marque du terminal »). |
| Le relais ne répond pas | Redémarrez le PC de la caisse. Vérifiez `http://localhost:8099/hello` dans Chrome. |
| Le client dit avoir été débité mais Odoo n'a rien | Regardez le ticket. S'il est ACCEPTÉ, cliquez sur Forcer. Sinon, appelez l'administrateur avant tout renvoi. |
| Vous avez cliqué sur Annuler | Appuyez aussi sur le bouton rouge du TPE avant de renvoyer. |
| Double clic sur Envoyer | Le module refuse normalement le second envoi tant que le premier est en cours. Si un doute reste, vérifiez le ticket. |

## 8. Ce qu'il ne faut pas faire

- Ne cliquez **jamais sur Forcer** sans avoir vérifié le ticket du TPE.
- Ne renvoyez pas un paiement après « Annuler » sans avoir appuyé sur le
  bouton rouge du TPE.
- Ne débranchez pas le TPE ni le PC de caisse pendant un paiement.
- Ne cliquez pas plusieurs fois sur Envoyer.
- Ne changez pas l'adresse, le port ou le mode du moyen de paiement :
  c'est le rôle de l'administrateur.

## 9. Quand appeler l'administrateur

Appelez si :

- le bouton **Test connection** échoue deux fois de suite ;
- le message parle du relais, d'une adresse Odoo refusée, ou d'un port ;
- un client conteste un débit ;
- un paiement est resté « inconnu » et vous hésitez entre Forcer et
  Annuler.

Donnez-lui : **l'heure exacte**, **le nom du TPE** (par exemple CB M16),
**le message affiché** (recopiez-le ou faites une photo), et **ce que le
ticket TPE indique**.

## 10. Pour aller plus loin

- Configuration complète (serveur Odoo et relais), installation du
  relais sur Windows, recette matérielle et points ouverts :
  `doc/RESUME_CAISSE_AP_V20.md`.
- Installation et dépannage du relais sur le PC de caisse :
  `relais_windows/LISEZMOI.md`.
- Documentation technique de conception :
  `doc/DESIGN_CAISSE_AP_V20.md`.
