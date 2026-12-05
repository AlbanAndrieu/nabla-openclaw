# Adaptateurs et remplacement intégral de la devbox (05/12/2026)

**Décision propriétaire :** la devbox OpenClaw peut être abandonnée, sans
transition progressive obligatoire. Le plan de contrôle peut rester sur
TrueNAS ; la Workstation est une ressource de calcul (et GPU), pas une
condition permanente de fonctionnement. OpenHands communautaire devient
le candidat prioritaire, Fabro le challenger pour les graphes de workflow.
L'évaluation précédente est conservée et corrigée dans [le comparatif](factory-evaluation.md).

## Contrat et séparation des responsabilités

```mermaid
flowchart TD
  T[Telegram / OpenClaw : demande authentifiée] --> A[Contrôleur admission + adaptateur]
  A --> F[Un seul moteur natif : OpenHands Automation ou Fabro]
  F --> R[(État durable natif)]
  F --> W[Agent server / worker isolé : TrueNAS ou Workstation]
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
contrat de bascule. **Non implémenté :** transport HTTP authentifié, admission
Telegram, provisionnement des clones, bundles Automation/Fabro, verrou natif,
publication GitHub, intégration effective de pass-triage au vérificateur.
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

## Placement TrueNAS / Workstation

- TrueNAS : idéalement control plane permanent dans une VM dédiée, UI/API
  privées avec authentification, stockage local à l'instance + sauvegarde
  chiffrée, ressources limitées et une seule instance. Pas de socket Docker
  TrueNAS ni de montage des datasets personnels. La pression mémoire (5,5 Gio
  disponibles au relevé du 27/11) impose de mesurer avant installation.
- Workstation : agent server/runner isolé pour builds, caches et Ollama ;
  TrueNAS peut accueillir un worker léger isolé si le budget le permet.
  Pas de HOME, GPU direct (accès par LiteLLM), secrets, réseau admin ni
  sudo dans le worker. Pas de direct LAN hors besoins précisément autorisés.
- OpenHands documente des backends indépendants ; **leur fédération réelle**
  avec un seul Automation Server doit être prouvée avant choix final. Pas
  deux planificateurs autonomes, pas d'acceptation par présomption.
- Talos/Kubara : le [chart Helm](https://github.com/OpenHands/OpenHands/tree/main/helm/agent-canvas)
  est expérimental, single-tenant sans authentification ni isolation par run.
  Le frontal privé n'est pas une barrière d'isolation des workers ; refuser
  RBAC admin/cluster-admin, montage hôte et UID root. Préférer VM de pilote.
- Si Workstation éteinte, garder admission/état/suivi sur TrueNAS. Les travaux
  demandant ses ressources attendent ; ne pas basculer vers le cloud. Si
  TrueNAS n'a pas de mémoire, préférer VM Workstation ou noeud Talos isolé
  en documentant le compromis de disponibilité, pas le NAS hôte sans isolation.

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

La configuration d'infra est du ressort de `nabla-compose` et
`ansible-workstation`, y compris arrêt définitif, profils et placement.
Cette PR n'en modifie ni le runtime ni les credentials. Code/fixtures :
CODED/TESTED ; intégration HTTP/live/cutover : NOT_RUN.
