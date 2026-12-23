---
name: nabla-roadmap-pass
description: Passe de roadmap autonome ; exécuter pass-triage et traiter son ITEM dans une seule PR Draft.
---

# Passe de roadmap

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
Le propriétaire ne répond pas en cours de passe : challenge chaque « décision
propriétaire » héritée de la roadmap (est-elle une action réservée ? un accès
déjà disponible sur la Workstation la lève-t-il ?) avant de la sauter.
Un choix ouvert n'arrête pas la passe : prends l'option par défaut la plus
réversible, code-la et pose la question dans `## Questions` de la PR. Seule une
action réservée au propriétaire se parque `DÉCISION (<catégorie>)`, catégorie
parmi `fusion`, `matériel` (PIN, clé), `secret` (rotation), `WAN` (nouvelle
exposition), `suppression` (données), `dépense`, `publication` (bascule publique).
Une recette `RUNTIME` devient une fiche `docs/recettes/<item>.md` (sections
`## Item`, `## Préconditions`, `## Commandes`, `## Critères d'acceptation`,
`## Reçu`), inscrite dans `docs/roadmap-recettage.md`, que la roadmap principale
lie dans ses 40 premières lignes : l'agent de recette de la Workstation l'exécute.
Réconcilie les éléments livrés sur master avec leurs références réelles ;
les éléments historiques ne sont pas des réalisations de cette passe.

## 5. Consolider la roadmap

Après un changement de code, consolide en trois boucles : statuts et preuves,
doublons/obsolètes, recommandations priorisées. Mets à jour la ligne du lot modifié dans la même PR avant le contrôle final ; ne
propose pas cette mise à jour si elle est faisable. La date de réconciliation
ne prouve pas cette consolidation. Les blocages vont dans
`<repo>/docs/runbooks/<date>-openclaw-roadmap-pass.md` :
`item | classe | blocage | fiche de recette ou question` ; une ligne `RUNTIME`
cite sa fiche `docs/recettes/<item>.md`.
N'inscris dans ce tableau qu'une dépendance précise : preuve réellement
observée, ou réception NOT_RUN et raison. Ne qualifie pas de panne une
vérification non exécutée. Les questions de décision sont regroupées à la
fin, dans `## Questions` du corps de PR (choix fait, alternative, comment
revenir), pas en cours de passe.

## 6. Publier

Depuis la racine, demande la décision de publication au moteur :

```bash
/home/coder/bin/pass-triage report <repo>
```

Exécute uniquement la publication autorisée par le script, conformément aux
hooks du dépôt. Après le push, relance `report` : `PR_DRAFT_À_CRÉER` impose d'ouvrir la
Draft avec la commande donnée avant le compte rendu ; une branche poussée sans PR
n'est pas une publication. Un blocage de publication conserve les commits locaux ; ne
crée pas une autre PR. Le moteur reprend la Draft compatible et la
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

Depuis la racine : `/home/coder/bin/pass-triage report <repo>`.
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
