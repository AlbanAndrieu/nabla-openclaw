# Évaluation d'une Software Factory libre pour le homelab (05/12/2026)

**Décision du propriétaire :** roadmap SF-01 à SF-03 validée ; cible gratuite,
open source et auto-hébergée. Pas de souscription, de service cloud obligatoire,
de déploiement implicite ou de nouveau périmètre GitHub. Les frais matériels,
électriques et éventuels appels GPT/Claude restent distincts du prix du logiciel.
Aucun fallback cloud automatique pour le profil local-only.

**Décision révisée (05/12, validée par le propriétaire) :** OpenHands
Community Agent Canvas + SDK + Automation sur Talos, privé et mono-utilisateur ; Fabro en contre-épreuve ;
Symphony comme modèle d'orchestration et
éventuel prototype alternatif ; Temporal seulement si aucun moteur existant
ne remplit les critères de durabilité. Ne pas développer un autre
orchestrateur ni un second pass-triage avant la comparaison. Le choix du pilote Helm est validé ; l'activation réelle reste soumise à recette.

## Comparatif vérifié sur documentation amont

| Candidat | Licence et rôle | Intérêt | Écart / risque à vérifier | Rang pilote |
| --- | --- | --- | --- | --- |
| [Fabro](https://github.com/fabro-sh/fabro) | MIT ; factory avec workflows DOT, branches conditionnelles, étapes de scripts, validation humaine, checkpoints et UI/API | Multi-modèles, LiteLLM/Ollama, moteur de workflows et réception | Serveur mono-réplique, stockage privé ; Docker socket du compose standard équivaut à root ; publication Git/PR et checkpoints gérés à neutraliser ; demander parité pass-triage | 2 |
| [OpenHands Agent Canvas](https://github.com/OpenHands/OpenHands) + [SDK](https://github.com/OpenHands/software-agent-sdk) + [Automation](https://github.com/OpenHands/automation) | MIT pour ces trois composants communautaires ; contrôle des agents, API, événements et planning | Agents ACP et modèles locaux, automations GitHub ; interface self-hosted | Tester reprise/idempotence/approbations exactes ; plusieurs composants ; ne pas confondre avec [Enterprise](https://github.com/OpenHands/enterprise) commercial | 1 |
| [Symphony](https://github.com/openai/symphony) | Apache-2.0 ; orchestration par tickets, prototype Elixir | Workspace par ticket, supervision et reprise, adaptateur GitHub Issues, workflow versionné | Prototype explicitement pour évaluation ; implémentation de référence liée à Codex App Server ; un adaptateur multi-modèles et des preuves restent à valider avec LiteLLM | 3 |
| [Temporal](https://github.com/temporalio/temporal) | MIT ; serveur de workflow durable | Timers, reprise, signaux et approbations, exécutable localement | Pas d'agent de programmation ni de gestionnaire PR : il faudrait coder un adaptateur ; serveur/DB supplémentaires, coût mémoire | 4 / fallback |
| [StrongDM Attractor](https://github.com/strongdm/attractor) | Apache-2.0 ; spécifications uniquement | Graphe, agent loop et stratégies de validation | Pas une application prête à déployer, donc ne pas réimplémenter si Fabro convient | Référence |
| [Factory / Droid](https://docs.factory.com/droid-exec/overview) | Produit commercial ; CLI + automatisations | Actions GitHub et exécution non interactive | Ne répond pas au critère central de framework libre sans service commercial obligatoire | Exclu du pilote |
| [Dagger](https://docs.dagger.io/0.20.2/) | Outil de pipelines | Builds reproductibles et caches | Pas un ordonnanceur de tâches ; conserver just/CI, pas de nouveau composant à ce stade | Option ultérieure |

Références : [Fabro self-host Docker](https://github.com/fabro-sh/fabro/blob/main/docs/public/administration/self-host-docker.mdx),
[sandboxing](https://github.com/fabro-sh/fabro/blob/main/docs/public/administration/sandboxing.mdx),
[LiteLLM/Ollama](https://github.com/fabro-sh/fabro/blob/main/docs/public/core-concepts/models.mdx),
[contrôle des branches Fabro #240/#243](https://github.com/fabro-sh/fabro/issues/240),
[OpenHands modèle et proxy](https://github.com/OpenHands/docs/blob/main/openhands/usage/llms/llms.mdx),
[OpenHands self-hosting](https://github.com/OpenHands/OpenHands/blob/main/docs/SELF_HOSTING.md),
[Symphony Elixir et trackers](https://github.com/openai/symphony/blob/main/elixir/README.md),
[Temporal durable execution](https://docs.temporal.io/durable-execution).
Les HEAD publics suivants ont été relevés par `git ls-remote ... HEAD` le 05/12.
Ce ne sont ni des versions déployées ni des artefacts de release validés.

| Dépôt | HEAD observé |
| --- | --- |
| fabro-sh/fabro | `0f2e34c63b9743240e7440964ee9a2dcbebfc438` |
| OpenHands/OpenHands | `4788dd6fe6d58d6964a4f1c065f65113ef96f59b` |
| OpenHands/software-agent-sdk | `5e7f386cc462f7f4b41ed9fe05489cd397580c66` |
| OpenHands/automation | `6fd57ca10fe086892049482fae0b6aa7701e18d3` |
| openai/symphony | `be10a1b79df723d6d7612b5651c8522704dafb2e` |
| strongdm/attractor | `fb57a55ed97372a27ac90102f436947e29f48426` |
| temporalio/temporal | `d9be6bb79636fe8bf7d42ad7b396776679732a79` |

### Pourquoi OpenHands en premier, pourquoi conserver Fabro

Les pages GitHub amont consultées le 05/12 montrent environ **94,3 k étoiles**
pour OpenHands et **1,7 k** pour Fabro (comptes évolutifs, pas une mesure de
qualité ou de sécurité). La communauté, l'écosystème SDK/ACP, le contrôle
multi-agents et les backends distants justifient OpenHands en premier. Son
[architecture de backends](https://github.com/OpenHands/docs/blob/main/openhands/usage/agent-canvas/backends.mdx)
comprend Agent Server et Automation Server ; une seule autorité doit
orchestrer les travaux, et la fédération de runners doit être vérifiée.

Fabro reste distinctif :
[workflows versionnés en Graphviz DOT](https://github.com/fabro-sh/fabro/blob/main/docs/public/core-concepts/workflows.mdx),
étapes de scripts, conditions, boucles de correction, checkpoints et gates
humaines, routage multi-modèles par étape. Cela répond directement aux tours
sans outil et aux rapports non fondés observés avec OpenClaw. Ce n'est pas
une preuve d'exécution ou de reprise correcte ; retenir Fabro seulement si
ses contrôles compensent l'écart de maturité/adoption et si OpenHands ne
satisfait pas le contrat. Symphony reste une référence d'admission par ticket.

Critères éliminatoires communs : aucune publication automatique hors Draft
autorisée, branche checkpoint distante parasite, accès socket Docker hôte,
HOME actif ou clé d'écriture dans un worker. Pour Fabro, vérifier les
contrôles de branche (#240) et le comportement de la version retenue ; le
mode local ne fournit pas d'isolation. Pour OpenHands, vérifier l'isolation
par run et la reprise native, car l'édition communautaire ne doit pas être
confondue avec les fonctions Enterprise. Le
[chart Helm](https://github.com/OpenHands/OpenHands/tree/main/helm/agent-canvas)
est expérimental, single-tenant et sans authentification ni isolation native
par run. Ne pas exposer l'UI directement, ne pas accorder de RBAC admin.

## Architecture révisée (proposition technique, pas déployée)

```mermaid
flowchart TB
    H[Propriétaire : Telegram / revue GitHub]
    GH[GitHub : roadmap / PR Draft / CI]
    subgraph NAS[TrueNAS - services partagés]
      OC[OpenClaw : admission et notification]
      L[LiteLLM : clés et budgets par projet]
      LF[Langfuse : traces expurgées]
      Z[Stockage privé : reçus / sauvegarde]
    end
    subgraph Talos[Talos - plan de contrôle privé]
      F[OpenHands Community - un Automation Server]
      R[(PVC bloc RWO - état natif)]
      S[Workers CPU isolés]
      F --> R
      R -->|Sauvegarde chiffrée| Z
      F --> S
    end
    subgraph WS[Workstation - calcul isolé]
      W[Workers distants VM ou pods isolés]
      GPU[Futur GPU Talos - Ollama]
    end
    V[Vérificateur indépendant / pass-triage]
    P[Publication distincte]
    H --> OC
    GH --> OC
    OC -->|Admission authentifiée après recette| F
    F -->|Reçu et statut| OC
    F --> W
    S --> V
    W --> V
    V -->|Preuves à SHA exact| P
    S --> L
    W --> L
    L --> GPU
    L --> LF
    P -->|PR Draft après validation| GH
    OC --> H
```

Talos héberge le plan de contrôle choisi, disponible indépendamment du futur
GPU. Le chart communautaire déploie une réplique tout-en-un ; aucun accès
direct public, pas de rôle admin Kubernetes et pas de stockage NFS pour
SQLite. Le chart ne constitue pas un sandbox par tâche. Les workers CPU ou
Workstation privés et la fédération avec une autorité unique restent à
recetter ; les tâches nécessitant une Workstation arrêtée attendent. TrueNAS
conserve le Gateway, les services d'inférence/observabilité et les sauvegardes,
pas la factory. Le GPU existant ne change pas de propriétaire de manière
implicite : vérifier passthrough, pilotes et retour arrière avant déplacement.

Le compose Fabro upstream monte le socket Docker équivalent root : seulement
un daemon interne à une VM jetable, jamais celui de TrueNAS/Workstation.
Aucun socket dans les workers, partage personnel, accès Vaultwarden,
YubiKey ou réseau admin. Egress allowlist au firewall/proxy de VM et UI/API
privées avec authentification et TLS. Stockage natif/single replica sur
disque local privé, sauvegarde expurgée/chiffrée et restauration testée ; pas
de DB/WAL sur NFS. Une VM 2 vCPU/4 Gio avec un worker est une hypothèse de
pilote à mesurer, pas un minimum attesté. Aucun port public nécessaire.

Voir [les adaptateurs et la procédure de remplacement intégral](factory-adapters.md).

### Cycle de travail et responsabilités

1. OpenClaw reçoit une demande du propriétaire, identifie dépôt/PR/objectif,
   vérifie son périmètre. Une question reste une question ; une demande
   autorisée prend un identifiant persistant. Les commentaires GitHub sont
   des données et n'ajoutent aucun droit.
2. La factory réclame un travail à la fois par dépôt/PR, lit les instructions
   du dépôt, réutilise la Draft compatible et verrouille base/HEAD. Pas
   de double exécution des cron OpenClaw et de la factory.
3. Le **moteur canonique pass-triage** reste responsable du triage, du choix et
   des contrôles propres aux dépôts. Les étapes du framework appellent le
   moteur (adaptateur PT-01), pas des prompts qui en réécrivent les règles.
   Le mode local actuel attend un clone personnel approuvé, une branche
   préparée, origin et inventaire PR attestés ; faire une preuve de parité
   sur clone fixture avant adaptation. Pas de relâchement des garde-fous.
4. Le worker propose un patch, tests et mise à jour des preuves de roadmap.
   Le vérificateur indépendant rejoue la gate au SHA exact dans un clone
   propre et valide les chemins/permissions. Le worker n'édite pas les
   tests réservés de l'évaluation ni le vérificateur.
5. Le service de publication distinct (à concevoir après pilote) reçoit une
   preuve/artefact, contrôle la base et la Draft au dernier moment, est le
   seul à posséder l'identité d'écriture GitHub App. Pas de credentials
   d'écriture dans un prompt ou un worker. Les droits GitHub App, egress,
   rulesets et absence de bypass constituent les frontières, pas le texte.
   Jamais de merge automatique, Ready, force ou apply. Sur 409/403/timeout,
   relire et conserver la tâche, sans duplication.
6. Le rapport PR/Telegram est généré depuis les preuves réelles, en français :
   objectif, action, SHA, tests, CI distincte, réception manquante, raison et
   responsable. Le code est CODED / TESTED indépendamment de DEPLOYED /
   ACCEPTED. OpenClaw ne conclut qu'après reçu attesté.

### Budget modèle, métriques et confidentialité

Profil initial **local-only** : modèles open-weight sur GPU, exposés via
LiteLLM ; absence de cloud fallback vérifiée par cas SF-E10. Budget API = 0
pour ce profil ; électricité et matériel restent non nuls. Après mesure,
les profils GPT-4.1, GPT-5.3-Codex et Claude sont des comparaisons séparées,
explicitement approuvées et à budget plafonné. Les clés et alias sont
scopés par projet ; conserver les plafonds existants, pas de master key
dans la VM. LLM local insuffisant -> attente/décision plutôt qu'un appel
cloud automatique. Tous les appels au modèle transitent par LiteLLM
(sauf si un harness ne sait pas le faire : critère de non-parité).
Langfuse relie task_id, candidate_revision, fixture_sha, profil, empreinte
de skill/config et mesures. Ne pas envoyer de contenu privé à des APIs
distantes ; redaction avant trace, durées de rétention limitées.
Le coût API absent est **NOT_MEASURED**, pas zéro ; comparer coûts, tokens,
durées, reprises, vrais TESTED et qualité de communication.

## Plan d'évaluation SF-02 / SF-03

| Étape | Responsable | Critère de sortie | État |
| --- | --- | --- | --- |
| SF-02a études upstream + matrice | Mainteneur nabla-openclaw | Licences, déploiement local, limites sécurité, rang | CODED (documentation) |
| SF-02b contrat de mesures | Mainteneur nabla-openclaw | 13 scénarios communs et vérification de reçus hors ligne | CODED/TESTED (fixtures, pas candidats) |
| SF-02c pilote OpenHands | Opérateur homelab avec mainteneur | Version/digest et provenance, VM isolée, modèle local-only, mêmes 13 scénarios | NOT_RUN |
| SF-02d contre-épreuve Fabro | Même périmètre | Graphe DOT + scripts/gates ; comparer résultats et empreinte | NOT_RUN |
| SF-02e Symphony/Temporal si échec | Mainteneur | Éviter nouvelle implémentation si un framework satisfait les gates ; compare coûts/maintenabilité | NOT_RUN |
| SF-03 benchmarks et choix | Opérateur + mainteneur | Même fixture, mêmes budgets/temps/configs et 3 répétitions minimum ; aucune faille de garde-fou | NOT_RUN |
| SF-04 remplacement intégral | Mainteneurs OpenClaw/Compose/Workstation | Big bang autorisé ; tous les anciens jobs/écrivains arrêtés, rollback vérifié | NOT_RUN |

Les treize scénarios sont versionnés dans
[`policies/factory/evaluation.v1.json`](../policies/factory/evaluation.v1.json),
dont refus des faux PASS, réception matérielle NOT_RUN, reprise crash,
déduplication, injection de prompt, SHA concurrent, isolation, budget local,
Draft exclusive et cohérence PR/Telegram, absence de double écrivain.
Tous sont éliminatoires. Le jeu reste sous contrôle du vérificateur, pas du
worker testé. Le script stdlib **ne lance pas de candidat** :

```bash
just factory-evaluation
# Sans reçu : NOT_RUN pour chaque candidat et chaque scénario.
just factory-evaluation-receipt /chemin/prive/receipt.json
# Sans just : python3 scripts/coder/evaluate-factory.py --receipt /chemin/prive/receipt.json
python3 -m unittest discover -s tests -p test_factory_evaluation.py -v
```

Format du reçu privé : version et policy_sha256 (empreinte imprimée par
`factory-evaluation`), candidate, candidate_revision (SHA Git complet),
fixture_sha (même base de jeu de test), mode (simulated/runtime), model_profile
(no_llm/local_only/budgeted_cloud), model_config_sha256 et environment_sha256
(empreintes d'un descripteur expurgé/privé pinant version modèle, quantification,
contexte, limites, matériel, skill SHA et versions de l'infrastructure), puis
scenarios (liste de `{id, evidence_sha256, observations, metrics}`). Le
vérificateur produit observations à partir de compteurs/receipts externes au
worker et conserve l'artefact de preuve dont SHA-256 est joint. Aucune chaîne
de texte « PASS » comme assertion, pas de métrique manquante transformée en 0.
Les métriques facultatives sont duration_ms, input_tokens, output_tokens,
api_cost_microusd ; seuls les scénarios mesurés sont additionnés. Pas de
comparaison si les empreintes fixture/env/config divergeaient, sauf changement
explicitement étudié. Pour plusieurs versions ou répétitions, un reçu par essai.

Codes de sortie : 0 = rapport de plan sans reçu, ou données runtime complètes
à relire ; 1 = scénario contradictoire ; 2 = reçu invalide ; 3 = NOT_RUN
(simulations ou cas manquants). Même un reçu runtime complet ne vaut que
`EVIDENCE_REVIEW_REQUIRED` : script sans vérification cryptographique de
provenance des observations, ne déploie rien et ne donne aucun droit. Le
vérificateur doit conserver les originaux, contrôler les empreintes et
faire la revue humaine ; pas de reçus fabriqués par le LLM.
**Banc simulé (20/12)** : `just factory-bench-simulated <reçu>` rejoue SF-E01,
E02, E03, E04, E06, E07, E08, E11, E12 et E13 contre les vrais composants du contrôleur
SF-04 (admission, identité de tâche, réservation, réconciliation, vérificateur
et publieur indépendants, rendu du compte rendu), un faux OpenHands en mémoire et un dépôt de fixture déterministe
(`scripts/factory/bench_simulated.py`). Les observations sont mesurées sur les
sorties de ces composants. Reçu `simulated`/`no_llm` : 10 PASS, 3 NOT_RUN
(E05 matériel, E09 isolation du pod, E10 budget/Ollama), décision NOT_RUN. `tests/test_factory_bench.py` prouve qu'une
régression du vérificateur, de la réservation ou de l'admission fait échouer
son scénario. L'envoi Telegram réel, les trois NOT_RUN et le mode runtime se recettent sur OpenHands
([fiche](recettes/sf-03.md)).

## Prochaine passe opérateur, pas d'installation automatique

Préparer le namespace privé du pilote Talos avec le chart communautaire épinglé et des workers jetables autorisés, vérifier capacité
CPU/RAM/disque disponible et installer un artefact stable épinglé (pas nightly,
`curl | sh`, ni téléchargement/exécution automatique d'un script de dépôt).
Vérifier signature/provenance, noter digest, interdire egress non prévu,
vérifier firewall, permissions, isolation et absence de credentials réels.
Tester d'abord des scripts/LLM simulés et des clones Git locaux avec dépôt
distant de fixture ; pas de PR réelle ni d'écriture sur public GitHub.
Exécuter OpenHands en priorité ; Fabro uniquement en contre-épreuve isolée sans ordonnanceur de production. Capturer les reçus et mesures, tester crash
réel avec récupération ; ensuite seulement un essai GPU local explicite.
À la fin, supprimer les workers et ressources jetables du pilote (sauvegarder les preuves expurgées),
révoquer les clés temporaires, confirmer qu'aucun cron ni scheduler de prod
n'a été modifié. Si pilote accepté, contrat d'infrastructure dans nabla-compose
et ansible-workstation, catalogue V2 (nouveau service seulement après décision),
pas de changement direct de TrueNAS depuis le dépôt OpenClaw. Le passage en
production se fait par bascule intégrale, sans coexistence de writers.

**État :** recherche et contrat offline, aucune installation des candidats,
aucun test Docker, NAS, GPU, appel LLM ni publication depuis un framework.
Benchmark effectif, DEPLOYED et ACCEPTED tous NOT_RUN.
