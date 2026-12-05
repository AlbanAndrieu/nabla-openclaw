# Évaluation d'une Software Factory libre pour le homelab (05/12/2026)

**Décision du propriétaire :** roadmap SF-01 à SF-03 validée ; cible gratuite,
open source et auto-hébergée. Pas de souscription, de service cloud obligatoire,
de déploiement implicite ou de nouveau périmètre GitHub. Les frais matériels,
électriques et éventuels appels GPT/Claude restent distincts du prix du logiciel.
Aucun fallback cloud automatique pour le profil local-only.

**Recommandation documentaire :** Fabro en premier pilote, OpenHands Agent
Canvas + SDK + Automation en second ; Symphony comme modèle d'orchestration et
éventuel prototype alternatif ; Temporal seulement si aucun moteur existant
ne remplit les critères de durabilité. Ne pas développer un autre
orchestrateur ni un second pass-triage avant la comparaison. Cette préférence
est une hypothèse de recherche, pas une décision de déploiement.

## Comparatif vérifié sur documentation amont

| Candidat | Licence et rôle | Intérêt | Écart / risque à vérifier | Rang pilote |
| --- | --- | --- | --- | --- |
| [Fabro](https://github.com/fabro-sh/fabro) | MIT ; factory avec workflows DOT, branches conditionnelles, étapes de scripts, validation humaine, checkpoints et UI/API | Multi-modèles, LiteLLM/Ollama, moteur de workflows et réception | Serveur mono-réplique, stockage privé ; Docker socket du compose standard équivaut à root ; publication Git/PR et checkpoints gérés à neutraliser ; demander parité pass-triage | 1 |
| [OpenHands Agent Canvas](https://github.com/OpenHands/OpenHands) + [SDK](https://github.com/OpenHands/software-agent-sdk) + [Automation](https://github.com/OpenHands/automation) | MIT pour ces trois composants communautaires ; contrôle des agents, API, événements et planning | Agents ACP et modèles locaux, automations GitHub ; interface self-hosted | Tester reprise/idempotence/approbations exactes ; plusieurs composants ; ne pas confondre avec [Enterprise](https://github.com/OpenHands/enterprise) commercial | 2 |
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

### Pourquoi Fabro en premier

Il propose directement des graphes de travail, checkpoints Git, gates humaines,
API et UI, plusieurs fournisseurs de modèles ; la documentation décrit
explicitement LiteLLM et Ollama. Sa distribution officielle se prête à un
service local sans SaaS obligatoire. C'est le plus proche de la vision
Software Factory sans redévelopper les primitives de workflow.
**Critère éliminatoire** : pas d'écriture GitHub automatique hors de la PR
autorisée ni de branches checkpoint supplémentaires, et pas de socket Docker
de l'hôte réel dans l'application. Le ticket amont #240 indique que des
contrôles de branches ont été introduits ; la compatibilité effective de
la version choisie doit être mesurée, pas supposée. Le mode local ne crée
pas d'isolation : ne jamais l'exécuter dans le HOME ou un clone de travail actif.

OpenHands est un bon deuxième candidat si Fabro ne s'intègre pas à la
séparation contrôleur/worker, ou si ACP et les agents interchangeables sont
plus importants que ses graphes. Symphony est une bonne référence pour
l'admission par tickets, mais ne justifie pas à lui seul un nouveau moteur.

## Architecture retenue pour le pilote (proposition technique, pas déployée)

```mermaid
flowchart TB
    H[Propriétaire : Telegram / revue GitHub]
    GH[GitHub : roadmap / PR Draft / CI]
    subgraph CP[TrueNAS - services existants]
      OC[OpenClaw : admission et notification]
      L[LiteLLM : clés et budgets par projet]
      LF[Langfuse : traces expurgées]
      Z[Stockage privé : reçus / sauvegarde]
    end
    subgraph WS[Workstation - zone de calcul]
      GPU[Ollama / GPU - inférence]
      subgraph VM[VM Linux dédiée et isolée - pilote]
        F[Une factory : Fabro OU OpenHands]
        R[(État durable natif du moteur)]
        S[Sandbox par tâche - clone jetable]
        V[Vérificateur indépendant / pass-triage]
        P[Service de publication distinct - après pilote]
        F --> R
        F --> S
        S -->|Patch + SHA| V
        V -->|Preuves à SHA exact| P
      end
    end
    H --> OC
    GH --> OC
    OC -->|Demande authentifiée / idempotence| F
    F -->|Reçu / état attesté| OC
    F -->|clé scoped, endpoint interne| L
    L --> GPU
    L --> LF
    R -->|Sauvegarde expurgée ou chiffrée| Z
    P -->|PR Draft seulement - après validation| GH
    OC --> H
```

**Emplacement et frontière de confiance :**
- TrueNAS reste passerelle existante, notifications, stockage privé et services
  d'observabilité. Ne pas installer le compose Fabro upstream sur TrueNAS :
  son socket Docker hôte permettrait des opérations root. La VM de pilote
  est sur la Workstation si les ressources le permettent ; 2 vCPU/4 Gio RAM
  et 1 worker sont un point de départ à mesurer, pas un minimum attesté.
  Les builds/Node peuvent nécessiter davantage ; augmenter uniquement après
  mesures. Pas de socket hyperviseur, HOME, partage NFS personnel, GPU direct,
  clé YubiKey, Vaultwarden, fichiers de secrets ni accès à la VM d'administration.
- Le serveur Fabro pour le pilote peut gérer **uniquement** le daemon Docker
  interne à une VM jetable. Le socket de ce daemon n'est jamais monté dans
  les workers. Les workers sont non-privilégiés, réseaux et mounts limités ;
  le firewall de la VM et le proxy refusent les adresses privées non autorisées,
  les métadonnées cloud, le NAS et les accès directs à Internet. Les ACL Docker
  ne sont pas une frontière suffisante contre la sortie de conteneur.
- Pas de port public : UI/API privées via contrôle d'accès et TLS ; commencer
  par lien local/SSH pour l'opérateur. Aucun tunnel Tailscale ni webhook public
  obligatoires. Préférer polling GitHub autorisé + API de soumission privée.
  Si l'on ajoute plus tard un webhook, signature, replay protection, idempotence,
  filtrage des événements et authentification côté admission.
- Fabro documente un stockage `/storage` exclusif (une réplique), contenant
  aussi des données sensibles. Le garder sur disque local privé de la VM,
  sauvegarde chiffrée et restauration testée, pas de montage partagé avec un
  worker. Ne pas stocker directement DB/WAL sur NFS. Le même principe vaut
  pour OpenHands ; aucun nouveau PostgreSQL si le moteur n'en a pas besoin.
- Si Workstation éteinte, la factory/LLM peuvent être indisponibles. L'admission
  ne promet pas d'exécution : conserver le retour autorisé sur la PR selon
  SF-01 ou un petit outbox local privé avec reçu confirmé. À la reprise,
  réconcilier la même clé idempotente. Seul le moteur élu possède l'état
  d'exécution ; l'outbox éventuel ne devient pas un deuxième ordonnanceur.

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
| SF-02c pilote Fabro | Opérateur homelab avec mainteneur | Version/digest et provenance, VM isolée, modèle local-only, mêmes 13 scénarios | NOT_RUN |
| SF-02d contre-épreuve OpenHands | Même périmètre | Agent Canvas + SDK + Automation libres ; comparer résultats et empreinte | NOT_RUN |
| SF-02e Symphony/Temporal si échec | Mainteneur | Éviter nouvelle implémentation si un framework satisfait les gates ; compare coûts/maintenabilité | NOT_RUN |
| SF-03 benchmarks et choix | Opérateur + mainteneur | Même fixture, mêmes budgets/temps/configs et 3 répétitions minimum ; aucune faille de garde-fou | NOT_RUN |
| SF-04 migration encadrée | Mainteneurs OpenClaw/Compose/Workstation | Shadow mode, 1 repo, arrêt exclusif du cron correspondant, rollback vérifié | NOT_RUN |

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
Les tests actuels ne vérifient que le validateur et la cohérence du format.

## Prochaine passe opérateur, pas d'installation automatique

Préparer un environnement jetable sur Workstation autorisée, vérifier capacité
CPU/RAM/disque disponible et installer un artefact stable épinglé (pas nightly,
`curl | sh`, ni téléchargement/exécution automatique d'un script de dépôt).
Vérifier signature/provenance, noter digest, interdire egress non prévu,
vérifier firewall, permissions, isolation et absence de credentials réels.
Tester d'abord des scripts/LLM simulés et des clones Git locaux avec dépôt
distant de fixture ; pas de PR réelle ni d'écriture sur public GitHub.
Exécuter Fabro puis OpenHands, capturer leurs reçus et mesures, tester crash
réel avec récupération ; ensuite seulement un essai GPU local explicite.
À la fin, supprimer la VM pilote (sauvegarder les preuves expurgées),
révoquer les clés temporaires, confirmer qu'aucun cron ni scheduler de prod
n'a été modifié. Si pilote accepté, contrat d'infrastructure dans nabla-compose
et ansible-workstation, catalogue V2 (nouveau service seulement après décision),
pas de changement direct de TrueNAS depuis le dépôt OpenClaw.

**État :** recherche et contrat offline, aucune installation des candidats,
aucun test Docker, NAS, GPU, appel LLM ni publication depuis un framework.
Benchmark effectif, DEPLOYED et ACCEPTED tous NOT_RUN.
