# Adaptateurs et remplacement intégral de la devbox (05/12/2026)

**Décision propriétaire :** la devbox OpenClaw peut être abandonnée, sans
transition progressive obligatoire. Le propriétaire valide OpenHands Community
sur Talos (chart communautaire), privé et mono-utilisateur. TrueNAS garde
la passerelle OpenClaw ; la Workstation fournit des workers isolés et le
futur nœud GPU. Fabro reste une contre-épreuve, sans deuxième ordonnanceur.
L'évaluation précédente est conservée et corrigée dans [le comparatif](factory-evaluation.md).

## Contrat et séparation des responsabilités

```mermaid
flowchart TD
  T[Telegram / OpenClaw : demande authentifiée] --> A[Contrôleur admission + adaptateur]
  A --> F[Un seul moteur natif : OpenHands Automation ou Fabro]
  F --> R[(État durable natif)]
  F --> W[Agent server / worker isolé : Talos CPU ou Workstation]
  W --> V[Vérification indépendante : pass-triage]
  V --> P[Publication Draft : identité GitHub dédiée]
  P --> T
```

OpenClaw n'appelle plus directement le SSH devbox dans la cible ; il admet les
objectifs, transmet une tâche bornée, reçoit l'identifiant natif et affiche
les preuves. Le même contrat vaut pour les cinq dépôts historiques sans
ajouter de droit sur HOME, Job, secrets, matériel ou dépôts supplémentaires.
La factory possède la planification, l'état, les reprises et les runners ;
le contrôleur pose les bornes et vérifie. Il n'y a pas de nouvelle file, base,
processus de polling, ou moteur pass-triage propre à chaque framework.

**Implémenté ici :** bibliothèque/CLI Python stdlib `scripts/factory/adapters.py`,
politique `policies/factory/execution.v1.json`, quatre commandes en lecture,
validation stricte de tâche, requête native de création non démarrée, corrélation
et réconciliation d'observations expurgées, garde anti-reprovisionnement et
contrat de bascule. **SF-04 tranche 1 (11/12) :** transport OpenHands en
lecture seule, `scripts/factory/openhands_observe.py` (`just
factory-observe-openhands`). Il fait un seul `GET /api/conversations/{uuid}` via
un port-forward local (`http://127.0.0.1:<port>`), avec la clé
`OPENHANDS_SESSION_API_KEY` du shell privé. Il produit l'observation de
`reconcile` : 200 et 404 sont des lectures complètes ; 401/403, timeout, 5xx et
tags étrangers restent `complete=false`. Relevé de l'agent-server 1.67.0 déployé :
les clés de `tags` doivent être en minuscules alphanumériques. Les labels
deviennent `nablataskid` et `nablatasksha256`. **Non implémenté :** démarrage
(le POST vide existe, non raccordé, voir tranche 2), transport Fabro,
raccordement de l'admission Telegram (primitive en tranche 2), provisionnement des clones, bundles Automation/Fabro, verrou natif,
raccordement du vérificateur et du publieur (primitives en tranche 2).
Ces composants sont requis avant activation ; un JSON ne confère aucun droit.

### Préparer une requête (sans réseau)

Le contrôleur de confiance crée une entrée expurgée après admission réelle.
`source_id` est opaque, stable et délivré par l'admission (jamais le texte,
identifiant Telegram privé ou commentaire non authentifié) ; `pr` désigne la
Draft existante si connue ; sinon `null` et branche factory/ ou openclaw/.
L'identité est dérivée du dépôt et de la source, indépendamment de la PR ;
l'empreinte porte sur l'ensemble des champs. Enregistrer les deux dans l'état
natif ; ne pas recalculer la source au retry. Une évolution du même objectif nécessite réconciliation ou
nouvelle autorisation, pas une deuxième tâche. `base_sha` et `head_sha` sont
relevés à la source, pas inventés par un LLM.

Exemple **synthétique**, à ne jamais envoyer à un moteur réel :

```json
{
  "version": 1,
  "repository": "nabla-yubikey",
  "base_sha": "1111111111111111111111111111111111111111",
  "head_sha": "2222222222222222222222222222222222222222",
  "branch": "factory/fixture",
  "pr": 9,
  "source_id": "fixture-001",
  "objective": "Corriger le filtre des commentaires de la fixture",
  "max_seconds": 300,
  "max_iterations": 10
}
```

Bindings opérateur séparés de la tâche :

| Backend | Binding | Plan natif |
| --- | --- | --- |
| OpenHands | `agent_profile_id` UUID d'un profil revu, `api_revision` SHA du SDK | `GET /api/conversations/{uuid}`, `POST /api/conversations` avec `conversation_id` stable, `workspace` `/workspace`, `initial_message.run=false` |
| Fabro | `workflow_version_id` SHA256 du graphe immuable, `environment_id`, `api_revision` SHA Fabro | `GET /api/v1/runs` (toutes pages/archive incluses), `POST /api/v1/runs` crée un run `submitted` sans le démarrer, target Git SHA exact |

Le format suit les sources lues à ces révisions : [OpenHands SDK request](https://github.com/OpenHands/software-agent-sdk/blob/5e7f386cc462f7f4b41ed9fe05489cd397580c66/openhands-sdk/openhands/sdk/conversation/request.py),
[route conversation](https://github.com/OpenHands/software-agent-sdk/blob/5e7f386cc462f7f4b41ed9fe05489cd397580c66/openhands-agent-server/openhands/agent_server/conversation_router.py),
[OpenAPI Fabro](https://github.com/fabro-sh/fabro/blob/0f2e34c63b9743240e7440964ee9a2dcbebfc438/docs/public/api-reference/fabro-api.yaml).
Les champs de binding ne doivent pas provenir de la requête Telegram ou du
worker. Ils ne sont jamais des credentials, ni une URL arbitraire. Le SHA
amont ne prouve pas l'artefact déployé. Valider le schéma/runtime de la
version installée et les profils via le contrôleur avant tout transport.

```bash
# Entrées privées, expurgées, produites par le contrôleur ; aucune clé dans Git.
just factory-plan
just factory-prepare openhands /tmp/task.json /tmp/openhands-binding.json
just factory-prepare fabro /tmp/task.json /tmp/fabro-binding.json
just factory-reconcile openhands /tmp/task.json /tmp/openhands-binding.json /tmp/observations.json
just factory-cutover-check /tmp/cutover.json
```

Les observations du transport sont réduites à `backend`, `complete` (bool),
`matches` (liste de `id`, `task_id`, `task_sha256`, `native_status`). Le
transport doit attester lecture complète authentifiée, distinguer GET 404
confirmé de 401/403/timeout, et conserver les résultats ambigus. Une seule
correspondance exacte est reconnue. Une tâche absente appelle une revue ;
aucune réémission automatique, encore moins après timeout. Fabro n'a pas de
clé d'idempotence de création attestée par ce schéma : avant POST, exiger un
verrou natif ou un autre mécanisme prouvé d'exclusion dans l'instance. UUID
client OpenHands : même exigence de test de collision/fingerprint. Aucune
course n'est résolue par un simple label. `MATCHED_NATIVE_RUN` n'est pas
TESTED ; le statut natif `succeeded` ne prouve rien sur le code ou GitHub.

Les arguments `triage_argv` sont des commandes suggérées au **vérificateur**,
à utiliser sur clone propre préparé au SHA exact, pas une délégation de
publication. Les chemins de preuve et caches ne sont pas modifiables par le
worker ; ne pas simplement partager son .git. PT-01 dispose du protocole 3 et d'un pilote FastAPI opt-in dans cette PR ;
la parité complète et la séparation triage/vérification/publication restent
à prouver. Le profil FastAPI peut ajouter `--plugin fastapi-roadmap-v1`
uniquement après vérification de l'extension épinglée et du clone cible.

Le budget API du profil pilote est nul, temps maximal 1800 s, 100 itérations
par tâche. Les limites du JSON et `max_iterations` ne sont pas une barrière
runtime : le contrôleur impose timeout, quota LiteLLM et alias Ollama sans
fallback, vérifie les limites du sandbox et le profil avant démarrage. Aucun
appel cloud ou GPU n'a lieu dans ces outils. Aucun `curl`, `ssh`, secret,
service, subprocess worker ni écriture de tâche n'est déclenché par le CLI.
La sortie `PREPARED_NOT_RUN` et les vérifications de forme ne confèrent jamais
une autorisation de démarrage/publication.

## SF-04 — convergence des primitives (12/12)

Le transport lecture utilise désormais `http.client` de CPython (PSF,
[documentation](https://docs.python.org/3/library/http.client.html)).
Connexion directe à 127.0.0.1, aucune redirection, proxy d'environnement,
retry ni POST. La taille JSON est bornée, les clés dupliquées et constantes
non finies sont refusées. Le chemin GET, les tags et l'UUID du plan sont
rapprochés ; seul HTTP 200 exploitable ou 404 direct donne une lecture
complète. Les conflits valides restent des conflits ; une erreur de
transport ou une réponse non conforme reste incomplète. Le timeout socket
n'est pas une échéance globale : le contrôleur doit encore imposer un budget
de temps externe. Un 404 ne prouve ni l'autorisation de créer ni l'identité
du service derrière le port-forward.

### Réemploi avant développement

| But commun | Projet mature / standard | Décision |
| --- | --- | --- |
| HTTP borné, sans proxy implicite ni redirection | CPython http.client ; [Requests](https://github.com/psf/requests) (Apache-2.0) | Standard library pour le CLI offline sans dépendance ; évaluer Requests seulement si les clients convergent vers TLS/auth plus complexes. |
| Contrats JSON, validation SARIF | [python-jsonschema](https://github.com/python-jsonschema/jsonschema), JSON Schema et OASIS SARIF | Réutiliser le validateur et le schéma versionné ; conserver les contrôles métier de liaison et le refus de clés dupliquées avant validation. |
| Admission et séparation des droits | [OPA](https://github.com/open-policy-agent/opa) (Apache-2.0, CNCF graduated), RBAC/PSA/NetworkPolicy Kubernetes | Réemployer les contrôles Kubernetes existants ; OPA seulement si un besoin inter-services mesuré justifie la dépendance. |
| Exclusion de writers et reprise | [Kubernetes Lease](https://kubernetes.io/docs/concepts/architecture/leases/) et mécanismes natifs OpenHands | Évaluer Lease pour contrôleur unique avec RBAC minimal et fencing côté publication ; ne pas assimiler un lease expiré à une protection contre un ancien writer. |
| Exécution isolée | Kubernetes Jobs, OpenHands Agent Server, pass-triage existant | Pas de scheduler ou moteur de triage supplémentaire ; recette des workers avant activation. |

Le transport HTTP et la lecture JSON bornée ont le même objectif que les
primitives privées en cours de mutualisation dans
[Compose #581](https://github.com/AlbanAndrieu/nabla-compose/pull/581).
Ne pas créer de paquet inter-dépôts avant parité des contrats et analyse de
leur ownership. La PR SARIF #79 conserve la responsabilité des modifications
de `adapters.py` liées aux findings. Ni le POST ni les verrous runtime ne
sont implémentés ici. Pas de preuve d'adoption majoritaire chiffrée pour
chaque outil ; les standards et composants déjà présents ont priorité.

## SF-04 — tranche 2 : création vide, réservation et réconciliation

**Interdiction de transmettre directement le plan historique** : le
[bug amont OpenHands SDK #3940](https://github.com/OpenHands/software-agent-sdk/issues/3940)
documente un démarrage automatique malgré initial_message.run=false (1.29.0,
incident confirmé puis fermé sans correctif prévu). La révision installée
1.67.0 et le SHA SDK épinglé n'ont pas été vérifiés pour ce comportement.
Il faut dériver un POST sans objectif, avec initial_message=null, et
tester sur fixture réelle que rien ne démarre. Ne jamais se fier au flag
run seul. L'injection du message et le lancement restent deux opérations
distinctes à autoriser et recetter.

`scripts/factory/openhands_create.py` prépare l'enveloppe vide à partir du
plan canonique et fournit un contrôleur injectable non raccordé : admission
de confiance, réservation par dépôt, GET/reconcile, une tentative POST
vide au plus, puis GET/reconcile. Le marqueur local privé (0700/0600,
O_EXCL et fsync fichier/répertoire) persiste après refus de lecture,
timeout, crash ou réponse ambiguë. Aucun effacement ni retry automatique.
C'est une primitive de sécurité pour le pilote mono-contrôleur, pas une
file d'attente, un lease distribué ou un verrou de publication. Disque
local uniquement, jamais NFS. Une réservation nécessite revue et
réconciliation avant sa libération ; la procédure de libération n'est pas
implémentée, et l'activation n'est pas autorisée.

Les callbacks doivent être fournis exclusivement par le futur contrôleur
authentifié, qui régénère le plan depuis la tâche et le binding revus,
vérifie l'origine, les SHAs, le profil sans outil privilégié, le clone
isolé et le writer exclusif. Aucun booléen du demandeur ne vaut preuve.
Ni transport POST actif, ni admission Telegram, ni envoi de message, ni
déploiement. Aucun nouveau scheduler ni service. Les 8 tests unitaires
hermétiques (fixtures et mocks) couvrent les refus, l'enveloppe vide, le
marqueur durable et l'absence de retry. **Intégration (16/12) :** le plan
réel de `adapters.prepare` passe par `empty_request` sans objectif ni `run`,
et `attempt` avec le vrai `reconcile` ne poste jamais si la tâche existe,
si la lecture est incomplète ou si l'empreinte diffère ; absente après le
POST, elle reste ambiguë (4 tests hermétiques). Test de collision
concurrente réel, preuve d'absence de démarrage et
gates L2/L3 : NOT_RUN. **Transport POST (17/12) :** `submit_local` envoie
un seul POST de l'enveloppe vide vers `http://127.0.0.1:<port>` avec
`X-Session-API-Key`, sans proxy, redirection ni retry ; toute réponse
non 2xx ou erreur de transport devient ambiguë dans `attempt`. Il refuse
une URL non locale, une clé absente et toute requête autre que celle de
`empty_request` (4 tests contre un faux serveur local). Fonction non
raccordée : aucun CLI ni job ne l'appelle. **Admission Telegram (17/12) :**
`scripts/factory/admission.py` transforme un événement expurgé de la Gateway
(canal, expéditeur, type de conversation, message, dépôt, PR, objectif) en
tâche. Il exige une conversation privée Telegram, un expéditeur de la liste
du propriétaire fournie par l'opérateur, un dépôt de la politique et une PR
Draft ouverte sur `master`/`main`, relue par un callback GitHub du
contrôleur : SHA et branche viennent de GitHub, jamais de la demande.
`source_id` est un HMAC du message avec un sel privé (≥ 32 octets) : stable,
opaque, sans identifiant Telegram. Une nouvelle branche `factory/` (PR
absente) est refusée pour l'instant. Six tests hermétiques ; raccordement
Gateway et lecture GitHub réelle : NOT_RUN. **Vérificateur (17/12) :**
`scripts/factory/verifier.py` travaille dans son propre clone, jamais le
`.git` du worker : HEAD égal au candidat, arbre propre, candidat descendant
de la tête relue par l'admission, puis `triage_argv` (start, check, report)
avec `--root` sur ce clone. Seule une ligne `Porte : PASS` portant ce SHA
donne `VERIFIED_PUBLICATION_REVIEW_REQUIRED` ; rien n'est publié. Quatre
tests sur un dépôt Git local, pass-triage simulé ; préparation du clone
isolé et exécution réelle : NOT_RUN. **Publieur (24/12) :**
`scripts/factory/publisher.py` n'accepte qu'un reçu scellé (HMAC, clé privée
≥ 32 octets absente du worker) de la même tâche et du SHA exact, relit la
Draft (tête, base, état), pose un marqueur durable par candidat puis fait un
seul push en avance rapide. Il ne sait ni fusionner, ni passer en Ready, ni
créer de branche ; un push perdu est ambigu et jamais rejoué. Seule une Draft
existante est servie, comme à l'admission. Cinq tests hermétiques ; clé, App
GitHub et push réel : NOT_RUN. **Compte rendu (24/12) :**
`scripts/factory/report.py` rend le message Telegram à partir du reçu, du
statut du publieur, des contrôles et de la ligne de roadmap de l'item. FAIL
prime sur NOT_RUN, qui prime sur PASS ; un NOT_RUN sans motif, une suite sans
responsable ou un item hors roadmap sont refusés. Les formats de jeton connus
de pass-triage sont masqués (jeton de bot Telegram compris) ; un secret d'un
autre format ne l'est pas. Cinq tests hermétiques ; envoi réel : NOT_RUN. Le verrouillage multi-hôtes reste à résoudre avec
les primitives natives Kubernetes et fencing avant tout writer.

## Placement Talos / TrueNAS / Workstation

- Talos : chart communautaire Agent Canvas épinglé, une instance sur un nœud
  CPU permanent, namespace dédié, RBAC et jeton Kubernetes désactivés,
  accès ClusterIP, sans Ingress public, sans tunnel ni multi-utilisateur.
  Consultation via port-forward localhost et droits opérateur. L'état SQLite
  exige un PVC bloc/local RWO, pas NFS. Restauration privée vers/depuis TrueNAS
  à prouver, pas de données personnelles.
- TrueNAS : Gateway OpenClaw, LiteLLM, Langfuse, catalogue source et sauvegardes ;
  aucun worker directement sur l'hôte. Compose possède le contrat Helm,
  le réseau et les autorisations inter-services.
- Workstation : workers dans des VM ou pods isolés, clones éphémères, aucun
  HOME/Job, socket Docker hôte, matériel, sudo, secrets permanents ni accès
  réseau d'administration. GPU réservé à l'inférence locale via LiteLLM.
  La VM Talos existante n'est pas le laboratoire H04 ; pas de réutilisation
  de ce laboratoire pour la factory.
- Le chart tout-en-un est expérimental et ne fournit pas d'isolation par run
  ni d'authentification multi-utilisateur. Commencer sans exécution autonome
  de tâches ni secrets. Prouver la séparation control plane/runner, backends
  distants et admission unique ; un worker distant ne lance pas un autre
  Automation Server autonome ni un writer. Si la Workstation est éteinte,
  les travaux qui en dépendent attendent, sans fallback cloud.
- Recette GPU séparée par Compose/Workstation : compatibilité IOMMU/passthrough,
  extension et pilote Talos, device plugin et allocation, rollback du chemin
  Ollama hôte. Pas d'utilisation concurrente du même GPU par hôte et VM.
- Contrat inter-dépôts : H11 ([Compose #528](https://github.com/AlbanAndrieu/nabla-compose/pull/528)), W16/W12 ([Workstation #54](https://github.com/AlbanAndrieu/ansible-workstation/pull/54)), PT-01 pour les
  profils [FastAPI #505](https://github.com/AlbanAndrieu/fastapi-sample/pull/505), [Site Alban #374](https://github.com/AlbanAndrieu/nabla-site-alban/pull/374), [Bababou #302](https://github.com/AlbanAndrieu/nabla-site-bababou/pull/302), [YubiKey #10](https://github.com/AlbanAndrieu/nabla-yubikey/pull/10) et [dotfiles #12](https://github.com/AlbanAndrieu/dotfiles/pull/12). Les tâches ouvertes restent dans
  leurs roadmaps locales ; aucune activation d'un dépôt hors périmètre.

## Big bang : retirer tous les chemins historiques avant le nouveau writer

L'autorisation porte sur le remplacement, pas l'élargissement de privilèges.
Pas de shadow mode ni de coexistence de deux writers. Une interruption de la
fonction développement est acceptable pendant la bascule. Les notifications,
briefing, RSS, heartbeat et autres agents OpenClaw sont hors périmètre.

**Garde déjà codée :** `legacy_provisioning=false` bloque avant SSH les scripts
`apply-cron-truenas.sh`, `apply-truenas.sh`, `bootstrap-truenas.sh` et
`deploy-truenas.sh --apply`. Le préflight de déploiement reste en lecture.
Les jobs existants continuent tant qu'ils ne sont pas arrêtés sur l'hôte ;
le garde source ne neutralise ni un vieux checkout, ni Compose autostart, ni
un accès direct au CLI. Aucun script de suppression n'est lancé ici.

**21/12/2026 :** le propriétaire a levé le verrou (`legacy_provisioning=true`)
pour redéployer la devbox historique (budget, egress, salvage, PR #113). Le
remettre à `false` rétablit le garde.

Ordre opérateur (après recette fixture et validation du plan exact) :

1. Préparer l'instance inactive, profil local-only et identité de publication
   dédiée ; mesurer ressources ; valider 13 scénarios (SF-03) et sécurité.
2. Exporter inventaire **de tous les jobs associés à coder** et leurs états,
   sessions/identifiants de tâches et preuves privées, backup chiffré testé.
   Préserver les cinq passes roadmap, le comparateur FastAPI en lecture seule,
   le référent infra (sans écriture), l'audit source privé (sans écriture ni
   scan actif), ou recevoir une décision explicite de retrait pour chacun.
   Les trois jobs spécialisés nécessitent leur propre bundle reviewed ; ils
   ne sont pas substitués par un agent de code générique avec publication.
3. Couper les triggers historiques, attendre la fin ou annuler explicitement
   les passes restantes, confirmer aucun run. Retirer le routage Telegram
   vers coder (vers l'admission uniquement après validation), le PAT devbox
   et ses jetons d'écriture. Arrêter App devbox/egress, empêcher restart/auto
   start (nabla-compose/TrueNAS), retirer pin et dépendances de cycle de vie.
   Tout ceci est runtime, pas réalisé par la présente PR.
4. Fournir un reçu privé expurgé au `factory-cutover-check`. Le reçu doit
   contenir les huit noms historiques et **tout** job supplémentaire du
   runtime, tous `disabled` ou `removed`, zéro run actif, route coder absente,
   ancien writer révoqué, ancien autostart désactivé, sauvegarde vérifiée,
   disposition des huit jobs revue, recette runtime et publisher prêts.
   Schéma exact dans `CUTOVER_FIELDS` et test `receipt()`. Même toutes les
   valeurs vraies donnent `EVIDENCE_REVIEW_REQUIRED`, pas `ACCEPTED` :
   vérifier source/date/SHA des preuves indépendamment, puis décider activation.
5. Activer le seul moteur sélectionné ; vérifier nouvelles tâches, reprise,
   Draft à SHA exact et mêmes preuves Telegram. Si échec, suspendre le
   nouveau writer et ses triggers, révoquer ses droits et préserver les
   données. Restaurer l'ancien pin et accès dédiés seulement après décision
   explicite et vérification d'exclusivité ; ne pas réactiver en parallèle.
   La recette legacy `rollback-truenas.sh` est destructrice de sessions,
   ne pas l'utiliser comme premier arrêt ni perdre l'archive pour la migration.
6. Après recette, supprimer les artefacts de devbox inutiles dans les dépôts,
   retirer l'ancien jeton de publication et réconcilier catalogue V2.
   Préserver les gates, skills utiles, rapport français et pass-triage.
   Le bundle OpenHands copie les skills transverses versionnés ici (dont
   `workspaces/coder/skills/pr`, corps de PR en français) dans
   `~/.agents/skills/` du worker, au SHA du bundle ; les skills propres à un
   dépôt restent dans son `.agents/skills/`, prioritaires (projet > utilisateur).

La configuration d'infra est du ressort de `nabla-compose` et
`ansible-workstation`, y compris arrêt définitif, profils et placement.
Cette PR n'en modifie ni le runtime ni les credentials. Code/fixtures :
CODED/TESTED ; intégration HTTP/live/cutover : NOT_RUN.
