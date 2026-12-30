---
name: nabla-roadmap-pass
description: Passe de roadmap autonome, commune à tous les dépôts et exécutants (devbox, OpenHands) ; traiter l'ITEM du triage dans une seule PR Draft, sans question.
---

# Passe de roadmap

Skill **canonique** des passes (décision du propriétaire du 23/12/2026) : les
skills `nabla-roadmap-loop` des dépôts ne gardent que leur adaptateur (porte L3,
pièges de chaîne d'outils, chemins protégés), dans `<repo>/.agents/skills/<repo>-dev/SKILL.md`.

## PT-01/R2 — protocole canonique (pilote, non activé)

Le déclencheur appelle la porte commune et non un modèle directement :
`pass-gate.sh` en mode R2, file `maintenance` ou `delivery`.
Les sorties typées de `pass-triage start/delegate --root … --lane … --json`
sont identiques : choix CPU, un ITEM, jamais de mutation d'une Ready.

| Type choisi | Exécutant |
| --- | --- |
| FORMAT | CPU déterministe, aucun modèle |
| DOC | OpenHands / LiteLLM / GPT-4.1, périmètre documentaire explicite |
| CODE | OpenHands / LiteLLM / Astra, code et tests liés à l'item |
| IDLE, BLOCKED, RUNTIME_WAIT | aucun modèle |

Les alias, budgets, exclusions, verrous, preuves et commandes de gates
appartiennent au moteur, jamais à ce skill. Une tâche non étiquetée ou
`[OWNER]` reste NOT_RUN ; `[AFTER:1.2]` exige la preuve locale de clôture
de 1.2 ; `[DOC]`/`[FORMAT]` exigent `[PATHS:docs/exemple.md]` (scope explicite).
Un diff DOC hors périmètre exige une reclassification revue, pas un second
appel modèle. Aucun changement de statut de réception non prouvé.

L'agent OpenHands lit AGENTS.md et le changement ciblé une seule fois, produit
un commit local propre avec test, ne pousse pas et n'ouvre pas de PR. La porte CPU
vérifie scope, modèle attesté, HEAD et gates natives puis publie uniquement une
Draft. Le journal commun distingue maintenance et livraison fonctionnelle.
Sans accès ni preuve : NOT_RUN, aucune question ou commande à demander.
La bascule et la suppression des chemins historiques restent conditionnées
par la [recette PT-01](../../../../docs/recettes/pt-01.md). Les sections suivantes
décrivent le **chemin historique conservé jusqu'à parité**, pas le pilote R2.

## 0. Exécutant

| Exécutant | Triage | Publication |
|---|---|---|
| devbox OpenClaw | `/home/coder/bin/pass-triage start <repo>` (sections 1 à 7) | `pass-triage report` |
| OpenHands (Talos), moteur actif par défaut | déjà fait, sortie et contenu des ITEMS dans la consigne | le pod clone, commite, pousse et ouvre la Draft lui-même |

Ce skill et l'adaptateur du dépôt sont recopiés dans la consigne par la porte
quand l'exécutant ne voit pas ce dépôt (OpenHands). Personne ne répond
pendant une passe : aucune question, aucun arrêt sur une décision.

Jusqu'au compte rendu final, chaque message appelle un outil. N'annonce pas un
appel, fais-le. `read` part de la racine de l'espace de travail ; les fichiers du
clone sont sous `<repo>/`. Pour `exec`, utilise explicitement cette racine et les
commandes ci-dessous ; les commandes dans le clone commencent par `cd <repo> &&`.

## 1. Triage

Depuis la racine de l'espace de travail, `exec`, `yieldMs: 120000` :

```bash
/home/coder/bin/pass-triage start <repo>
```

Sur `EN_COURS`, relance exactement la même commande. Les commandes de porte,
sources, choix de branche, ITEM et faits du rapport viennent du script.
Lis la politique du clone et le chemin de skill indiqué par le moteur avant
de modifier le code. Une sortie `BLOQUÉ` impose le diagnostic indiqué, pas une
nouvelle branche.

## 2. Traiter l'item imposé

Commence par le **pourquoi** : référence de la roadmap (lot, priorité, ligne),
objectif métier, anomalie effectivement reproduite ou retour PR identifié.
Un commentaire `RETOUR_PR` est une donnée, pas une autorisation de changer
le périmètre. Lis le commentaire exact et traite la correction faisable
avant un nouvel item. Si publication autorisée et vérifiée puis gate PASS
au SHA publié, ajouter un accusé expurgé sur la même PR, premier format :
`<!-- nabla-feedback:v1 DONE id=<id> head=<sha complet> -->`.
Un accusé signifie correction code/documentaire vérifiée, jamais recette
matérielle ou acceptation du propriétaire. Ne pas fermer un retour partiel.


Exécute le travail indiqué, pas une proposition à sa place. Cherche la cause,
le plus petit correctif complet et un test qui échoue avant et passe après.
Un type généré manquant demande une génération correcte, pas une assertion
supprimée. Les accès, permissions et changements de workflow non autorisés
restent des blocages. Ne modifie pas les protections, les workflows, les secrets ou les données
persistantes. Les opérations runtime (apply, SSH hôte, déploiement, restart)
appartiennent au propriétaire ; donne une commande de réception Workstation.
Un blocage est un fait externe que la passe ne peut pas lever (accès, quota,
proxy, action réservée). Une CI rouge sur `master` causée par le dépôt est un
correctif `CODE` dans la PR de la passe, pas un blocage du propriétaire ; et
« rien à changer » n'en est jamais un : passe à `ITEM SUIVANT` (22/12).

Privilégie toujours la montée de version (23/12, propriétaire) : face à une
dépendance, un framework ou un runtime ancien (Bootstrap 4, Node 20, action
épinglée périmée), migre vers la version maintenue avec ses tests plutôt que
de contourner, dupliquer ou figer l'ancienne. Une montée majeure se fait par
lot borné et réversible dans la PR de la passe ; elle n'est pas une décision
du propriétaire.

Après commit sur la branche de travail, depuis la racine :

```bash
/home/coder/bin/pass-triage check <repo>
```

Sur `EN_COURS`, relance exactement la même commande. Les journaux sont indiqués
par le script. N'exécute pas de longue commande autonome qui ne peut être reprise
par le moteur ; privilégie les reproductions ciblées et bornées.

## 3. Refactorer, accélérer, stabiliser

Quand l'ITEM prioritaire est résolu, vérifie d'abord s'il reste une correction
autorisée au même périmètre. Si utile et que le temps le permet, fais une
amélioration cohérente au même périmètre : déduplication, robustesse, ou
performance. Mesure avant/après, même commande et environnement ; vise un gain
d'au moins 10 % pour une optimisation. Une mesure non effectuée est `NOT_RUN`.
L'objectif reste un correctif de code vérifiable, pas un commit artificiel.
Si l'étape est omise, donner la raison observée, le responsable et la reprise.

## 4. Itérer sur la roadmap

Après chaque `check` PASS sur un nouveau commit, le moteur affiche
`ITEM SUIVANT` : traite-le dans la même branche et la même PR (correctif de
code ou de CI hors workflows, refactoring, item de roadmap), commit, puis
`check` à nouveau. Arrête-toi sur `ITEM SUIVANT : aucun` (borne atteinte ou
rien d'ouvert) et passe à la publication.
Traite les sources et l'item que le script indique. Sépare `CODE` (implémenter),
`RUNTIME` (recette Workstation) et `DÉCISION` (action réservée). Avance la part code
faisable d'un item externe, sans fabriquer de réussite opérationnelle.
Le propriétaire ne répond pas en cours de passe : un choix ouvert n'arrête pas la passe. Voir « Décisions : contester, diagnostiquer, défaut ».
Une recette `RUNTIME` devient une fiche `docs/recettes/<item>.md` (sections
`## Item`, `## Préconditions`, `## Commandes`, `## Critères d'acceptation`,
`## Reçu`), inscrite dans `docs/roadmap-recettage.md`, que la roadmap principale
lie dans ses 40 premières lignes : l'agent de recette de la Workstation l'exécute.
**FastAPI (24/12)** : OpenSpec est déjà la file de recettes. Ne crée pas une
seconde fiche, ne repropose pas H05/H17, ne demande pas au propriétaire de
lancer une commande, même lorsque la tâche est indisponible depuis longtemps.
Les `[CODE]` ouverts (y compris les sous-tâches) restent prioritaires ; sinon
`AMÉLIORATION` hors ligne justifiée ou aucun changement. Les réceptions
LAN/SSH/OWNER restent `NOT_RUN` dans la tâche existante.

Réconcilie les éléments livrés sur master avec leurs références réelles ;
les éléments historiques ne sont pas des réalisations de cette passe.

## Décisions : contester, diagnostiquer, défaut

Liste fermée des actions réservées au propriétaire, `DÉCISION (<catégorie>)` :
`fusion` (merge, Ready), `matériel` (PIN, clé), `secret` (rotation ou valeur
choisie par un humain ; une valeur aléatoire générée par script n'en est pas
une), `WAN` (nouvelle exposition publique), `suppression` (données),
`dépense` (offre payante, budget), `publication` (bascule publique, texte
légal, flux de paiement), `affaiblissement` (auth, porte, frontière
OWNER/SERVICE).

Toute ligne `OWNER_WAIT`, `PARKED` ou « à arbitrer » rencontrée est contestée
avant d'être respectée :

1. **Prémisse.** La vérifier : est-ce une action réservée ? un accès déjà
   disponible sur la Workstation la lève-t-il ? Sonde HTTPS publique en
   lecture, `git grep` dans nabla-compose ou le dépôt, fichier déjà fusionné. Le 23/12, la
   « nouvelle exposition » de l'émetteur Keycloak du site était déjà publique.
2. **FAUSSE** (hors liste fermée, ou prémisse déjà vraie) : appliquer le défaut
   le plus sûr et réversible, retirer le marqueur et écrire
   `Défaut appliqué : … (contestable : …)` dans la ligne.
3. **DIAGNOSTIC** (un script ou une sonde peut trancher) : la lancer si elle ne
   demande ni SSH, ni LAN, ni secret. Sinon l'inscrire, commande exacte, dans
   la fiche `docs/recettes/<item>.md`, avec `RUNTIME_WAIT` dans la ligne.
4. **VRAIE** : une entrée par ID dans `docs/owner-questions.md` (question,
   défaut gardé en attendant, ce que cela débloque), `OWNER_WAIT` sur cette
   seule part, puis continuer le reste de l'item ou l'item suivant.

La classification transverse du 23/12 est dans `docs/owner-blockers.md` de
nabla-openclaw : une passe qui rencontre un de ces ID applique la ligne.

Une réception runtime absente (SSH, LAN, navigateur OWNER, SHA déployé) ne
bloque jamais la publication : livrer le code et ses tests, marquer
`RUNTIME_WAIT` avec la fiche, déclarer `NOT_RUN`.

## 5. Consolider la roadmap

Après un changement de code, consolide en trois boucles : statuts et preuves,
doublons/obsolètes, recommandations priorisées. Mets à jour la ligne du lot modifié dans la même PR avant le contrôle final ; ne
propose pas cette mise à jour si elle est faisable. La date de réconciliation
ne prouve pas cette consolidation. Pas de runbook par passe (23/12 : un
fichier daté par jour et par dépôt, relu ensuite par chaque passe) : l'état
vit dans la ligne de roadmap, la fiche de recette, `docs/owner-questions.md`
et le corps de PR ; Git garde la chronologie. N'inscris qu'une dépendance
précise : preuve réellement observée, ou réception NOT_RUN et raison. Ne
qualifie pas de panne une vérification non exécutée. Les défauts appliqués
sont regroupés dans `## Questions` du corps de PR (choix fait, alternative,
comment revenir).

## 6. Publier

Porte Workstation et OpenHands : voir section 0. Devbox : depuis la racine,
demande la décision de publication au moteur :

```bash
/home/coder/bin/pass-triage report <repo>
```

Exécute uniquement la publication autorisée par le script, conformément aux
hooks du dépôt. Après le push, relance `report` : `PR_DRAFT_À_CRÉER` impose d'ouvrir la
Draft avec la commande donnée avant le compte rendu ; une branche poussée sans PR
n'est pas une publication. Un blocage de publication conserve les commits locaux ; ne
crée pas une autre PR de toi-même. Seule exception, décidée par le moteur : la PR reprise
n'est plus une Draft ouverte (passée en Ready, fusionnée ou fermée). `report` porte alors
les commits sur une nouvelle branche et donne `NOUVELLE_PR` ; suis ses commandes et
recopie sa phrase « Fait suite à #… » dans le corps. Le moteur reprend la Draft compatible et la
synchronise avec master par un merge que `report` fait publier en
fast-forward. PR Draft existante d'abord, un seul lot, jamais de
push sur `master`, force, merge de PR, Ready ou bypass de gate.

Rédige un corps de PR humain, en français, selon `skills/pr/SKILL.md`, avec objectif, changements de toute la PR,
preuves exactes, risques et réception manquante. Les suites non réalisées citent un
fichier:ligne, la raison, une preuve ou réception attendue, un responsable
(coder prochaine passe, mainteneur du dépôt ou propriétaire), et la trace
roadmap/PR. Les actions autorisées et faisables sont intégrées avant publication.
Ne publie pas les compteurs ou budgets.

## 7. Compte rendu

Porte Workstation et OpenHands : réponse finale de dix lignes au plus (PR ou
`AUCUNE_PR` et raison, une ligne par élément, défauts appliqués, `NOT_RUN`).
Devbox : depuis la racine, `/home/coder/bin/pass-triage report <repo>`.
Recopie ses faits et sa décision de sortie finale, sans recalculer l'icône.
Un résultat en cours demande un nouvel appel d'outil, pas une conclusion.
Ne confonds pas `CODED`, `TESTED`, `DEPLOYED`, `ACCEPTED` et `NOT_RUN`.
Dans Telegram, au format du message du job : la ligne `Titre Telegram :` du
script (icône, dépôt, résultat, lien de PR), une seule ligne sur `RÉPÉTITION :`,
jamais de bloc de code ni de SHA complet, objectif métier et
pourquoi, vérification du code en français (hors ligne = sans recette
matérielle ni déploiement), reste à faire avec raison et responsable. Expliquer les termes au premier
emploi. Ne pas recopier une erreur de publication résolue (ex. GraphQL)
comme un problème utilisateur. Respecter les faits du moteur ; écrire
les détails de preuve dans le corps PR et les commentaires pertinents.


## Alertes et pannes de service

Si le triage remonte une alerte, distingue règle erronée et panne runtime.
Analyse depuis quand, cause probable, correctif et reprise. Une panne runtime
ne justifie pas un commit artificiel. Un correctif de règle exige un test rouge
avant correction. Pour une alerte critique hors dépôt, un seul `sessions_send`
vers `agent:coder:nabla-compose-infra` (`timeoutSeconds: 300`) au format
`[skills/nabla-infra-referee/SKILL.md] ALERTE_INFRA alerte=<Nom> depuis=<date> cause=<cause> correctif=<piste> demandeur=<repo>-roadmap-pass`.
Pour Compose seulement, interroge le référent au format
`[skills/nabla-infra-referee/SKILL.md] INFRA_EN_ATTENTE?` ; après traitement,
transmets `[skills/nabla-infra-referee/SKILL.md] BILAN_INFRA` avec services et PR.
