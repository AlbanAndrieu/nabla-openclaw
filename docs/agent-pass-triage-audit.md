# Audit pass-triage — lot intégré à la PR #56 (05/12/2026)

Référence de départ : OpenClaw `692458be5f069d342023b780e2ce954f93e13c3e` (master `7fa31dc4bdee9b83054f51c97afbefd64fe533c9`, PR #55 fusionnée par le propriétaire). La PR #56 conserve son choix du GPT-4.1 pour le job fastapi-sample quotidien et Claude pour les cinq passes. Site Alban #367 n'est plus ouverte ; ses scripts de qualité restent la source de vérité, aucune modification de son dépôt dans ce lot.

## Inventaire statique OpenClaw — octets UTF-8

Les lecteurs sont les routes configurées, non une observation live. Les textes injectés par le Gateway, les messages d'autres sessions et les fichiers privés ne sont pas inventoriés sans accès runtime. Les modèles des jobs restent déclarés dans `scripts/coder/apply-cron-truenas.sh`.

| Fichier | Avant | Après | Consommateur |
|---|---:|---:|---|
| `AGENTS.md` | 2879 | 3032 | 3 familles, chargement conditionnel |
| `CLAUDE.md` | 409 | 409 | Claude / alias |
| `docs/agent-pr-workflow.md` | 2041 | 2041 | 3 familles, chargement conditionnel |
| `docs/coder-agent.md` | 38869 | 38352 | 3 familles, chargement conditionnel |
| `deploy/truenas/openclaw.json` | 5808 | 5808 | Gateway : configuration et éventuels prompts injectés |
| `workspaces/coder/AGENTS.md` | 7436 | 7726 | 3 familles, chargement conditionnel |
| `workspaces/coder/skills/fastapi-sample-dev/SKILL.md` | 3050 | 3328 | 3 familles, chargement conditionnel |
| `workspaces/coder/skills/nabla-compose-dev/SKILL.md` | 2559 | 2837 | 3 familles, chargement conditionnel |
| `workspaces/coder/skills/nabla-infra-referee/SKILL.md` | 5991 | 5991 | GPT-4.1 (job spécifique) |
| `workspaces/coder/skills/nabla-roadmap-pass/SKILL.md` | 18398 | 4910 | 3 familles, chargement conditionnel |
| `workspaces/coder/skills/nabla-site-dev/SKILL.md` | 2393 | 2671 | 3 familles, chargement conditionnel |
| `workspaces/coder/skills/nabla-yubikey-dev/SKILL.md` | 1878 | 2156 | 3 familles, chargement conditionnel |
| `policies/HEARTBEAT-SCRATCH.template.md` | 180 | 180 | Gateway / job dédié ; modèle selon configuration |
| `policies/HEARTBEAT.md` | 1933 | 1933 | Gateway / job dédié ; modèle selon configuration |
| `policies/LEGACY_HEARTBEAT_RECOVERY.md` | 6303 | 6303 | Gateway / job dédié ; modèle selon configuration |
| `policies/MORNING_BRIEFING.md` | 6242 | 6242 | Gateway / job dédié ; modèle selon configuration |
| `policies/cron/daily-tech-news-digest.message.md` | 4541 | 4541 | Gateway / job dédié ; modèle selon configuration |
| `policies/cron/daily-tech-news-digest.policy.json` | 2077 | 2077 | Gateway / job dédié ; modèle selon configuration |
| `policies/cron/fastapi-sample-daily-improvement.message.md` | 7133 | 7393 | GPT-4.1 (job quotidien) |
| `policies/cron/morning-briefing.message.md` | 2439 | 2439 | Gateway / job dédié ; modèle selon configuration |
| `policies/cron/nabla-compose-infra-referee.message.md` | 860 | 860 | GPT-4.1 (job spécifique) |
| `policies/cron/roadmap-pass.message.md` | 5143 | 1056 | 5 jobs Claude ; compatible Codex / GPT-4.1 |
| `policies/cron/security-audit-daily.message.md` | 4509 | 4509 | GPT-4.1 (job spécifique) |
| `policies/heartbeat-restoration.policy.json` | 3043 | 3043 | Gateway / job dédié ; modèle selon configuration |

Gabarits de rapport de roadmap : remplacés par la sortie du moteur. Gabarit de PR : rédaction humaine dans la skill. Les autres gabarits de rapport restent inclus dans les messages de leurs jobs.

## Architecture mutualisée

Un seul registre `REPOS` (porte, sources par priorité, skill, porte de publication optionnelle). Aucun fork du moteur par dépôt ou modèle. Le scheduler injecte uniquement le nom du dépôt ; `apply-truenas.sh` installe le même fichier Python. `start` fait le choix fail-closed, `check` cache la preuve par SHA et base, `report` relit les faits distants, distingue la permission de publier d'un feu vert CI. Le verrou flock sérialise chaque job ; la reprise attend jusqu'à 110 s. La sélection ambiguë, une Draft derrière master ou un arbre sale ne déclenchent aucun écrasement. Une porte rouge doit être réparée, un test ignoré n'est pas vert. La protection de publication bloque aussi les chemins sensibles connus ; ce n'est pas un scanner de secrets ni une sandbox anti-contournement.

Les docs historiques ci-dessous sont un classement de la référence #55 et de Site #367 ; elles ne sont plus injectées dans le prompt. La résolution actuelle est plus stricte : aucun merge local d'une branche de passe en retard ; escalade au propriétaire. Les autres jobs (justesse des sondes, sécurité, digest) ont des objets distincts ; ils ne sont pas routés artificiellement vers le moteur roadmap.

## Classification des règles — références avant modification

D = DÉTERMINISTE ; J = JUGEMENT ; G = GARDE-FOU ; A = ANECDOTE ; C = CONTRADICTION. Les plages regroupent les lignes d'une même règle ; cette table couvre les entrées principales de la passe roadmap, pas chaque skill secondaire non chargée. Les hooks existants restent la source de contrôle de leurs invariants.

| Fichier:ligne | Règle | Classe / décision |
|---|---|---|
| Site AGENTS.md:7–9 | Profil, toolchain, accès et contexte | D : preflight/context ; accès absent NOT_RUN |
| Site AGENTS.md:13 | Inventaire PR, HEAD/base, garde | D : agent-pr-guard + pass-triage |
| Site AGENTS.md:14 | Charger une skill pertinente | J |
| Site AGENTS.md:15 | Synchroniser PR | D : preuve base, branche ; J : résoudre conflits réels |
| Site AGENTS.md:16–18 | Fix, revue, preuve post-commit | D : gates existantes ; J : revue diff, privacy, sécurité |
| Site AGENTS.md:19 | Draft et statut exact SHA | G/D : garde publication |
| Site AGENTS.md:23 | master, force, no-verify, skip-ci, gates, secrets, stale writer | G : hooks/guard existants, script fail closed |
| Site AGENTS.md:25–28 | Lot groupé ; exception d'urgence | J : scope et urgence ; G : aucun bypass |
| Site AGENTS.md:30 | Pas de substitution post-merge, pas de secrets, accès refusé ≠ sain | G : contrôles existants |
| Site AGENTS.md:34 | FR/EN, SEO, WCAG, OWNER/SERVICE, révision catalogue | G : contrats applicatifs ; J : conception |
| Site AGENTS.md:36 | Taille modules, 404 protégé | G : check_code_size et contrats 404 |
| Site AGENTS.md:40–45 | Choix skill/doc | J : sélection conditionnelle |
| Site AGENTS.md:49 | Alias Claude, worktree isolé | G : contrat alias + garde HEAD |
| Site AGENTS.md:51 | Rapport preuves, risques et suites | D : faits report ; J : risques |
| Site roadmap-loop:10–13 | Historique de décision 21/27 nov. | A : Git et documentation |
| Site roadmap-loop:17–26 | Autorisation code, interdit secrets/CI/404/exposition | G : AGENTS/hooks, propriétaire runtime |
| Site roadmap-loop:30–34 | PR compatible, branche, batch | D/G : script et guard, pas de branche fusionnée |
| Site roadmap-loop:38–45 | Sources, ordre, sync, chemins | D : moteur central ; garde locale |
| Site roadmap-loop:46–49 | Correctif minimal + test, preuve et statut | J/D : test et preuve script |
| Site roadmap-loop:50–55 | Blocage propriétaire, A4 différé | J : réception/arbitrage ; A : décision datée |
| Site roadmap-loop:57–60 | Consolidation tous les trois passages | J : conserver consolidation ; fréquence non automatisée |
| Site roadmap-loop:64–66 | Gate exacte, statuts | D : L3 centralisée via gate Site |
| Site roadmap-loop:70–77 | Toolchain, fallback, generated files, worktree | D/G : preflight/clean ; J : diagnostic |
| Site roadmap-loop:78–89 | Contrats sources et retours Playwright | J/G : tests existants ; A : historique Git |
| Site roadmap-loop:91–95 | État hors contexte | D : cache script ; J : runbook blocages |
| OpenClaw cron message:6–12 | read skill puis exec start | G : marqueurs normalisés et ordre |
| OpenClaw cron message:13–19 | Espace vide, étapes de skill | D : clone et protocole |
| OpenClaw cron message:19–23 | Un appel par message | G : contrat de prompt ; trace modèle à réceptionner |
| OpenClaw cron message:24–26 | Exactitude PASS/SHA/PR | D : rapport script |
| OpenClaw cron message:27–29 | workdir et cd ambigu | C : chemins explicites ; ne jamais déduire cwd d'une erreur |
| OpenClaw cron message:30–39 | Attendre gate et poll/kill autres commandes | C : start/check idempotents, pas de poll/kill par agent ; autres mesures bornées et non obligatoires |
| OpenClaw cron message:40–41 | Ne pas s'arrêter pendant traitement | G : protocole outil et trace |
| OpenClaw cron message:43–51 | Porte rouge, priorité, 15 min, PageProps | D : ITEM ; J : correctif ; A : incident génération types |
| OpenClaw cron message:53–56 | Test rouge, pas proposition | D : rejeu et verdict ; J : réparation |
| OpenClaw cron message:58–60 | Part code des blocages | J : preuve pertinente, pas commit artificiel |
| OpenClaw cron message:62–71 | Silence et rapport, blocage | D : report calcule FINAL ; A : incidents |
| OpenClaw cron message:73–80 | Branches, autorisation, no merge | G : branche, garde et Draft ; C : une seule PR existante |
| OpenClaw skill:10–23 | Engine et table de skills | D : moteur ; J : choix skill ; table de routage seulement |
| OpenClaw skill:25–41 | Directive, ordre, commit code, offline | D : ITEM et preuve code ; J : périmètre ; A : citation historique |
| OpenClaw skill:43–48 | Réservé Workstation | G : accès et politiques de dépôt |
| OpenClaw skill:50–96 | Triage, cache/attente, états, logs, priorité, tests | D : moteur ; A : anecdotes déplacées |
| OpenClaw skill:100–132 | Analyse/relai alertes | J : cause/correctif/reprise ; G : référent et protocole |
| OpenClaw skill, section 2 | Corriger PR, CI, permissions, workflow, runtime | D/G : classification, publication ; J : correction |
| OpenClaw skill, section 3 | Refactor, performance, stabilité et mesures | J : choix et mesure ; D : délai de la gate ; autres mesures non intégrées au moteur |
| OpenClaw skill, section 4 | Réconcilier, choisir item, CODE/RUNTIME/DÉCISION, budget | D : choix ; J : qualification, code et réconciliation ; G : interdits |
| OpenClaw skill, section 5 | Trois boucles de consolidation, runbook | J : rédaction et nettoyage |
| OpenClaw skill, section 6 | PR, branche, push, gabarit | D/G : publication et preuves ; J : rédaction PR |
| OpenClaw skill, section 7 | Icône, silence, compte rendu, questions | D : report ; J : risques et questions |
| Site policy-details:83–89,115–123,156–170 | Context, gates, cache, preuve, publication | D/G : conserve les scripts existants, ne les duplique pas |
| Site policy-details:218–229 | 404 statique et noindex | G : contrats existants, hors modification |
| Site frontend-standards:12–99 | a11y, responsive, i18n, SEO, code, perf, validation | J : conception ; G : tests existants ; hors réécriture |
| Site copilot-instructions:17–24 | Branche, qualité, contrat CI | G/D : gate Site ; J : patch ciblé |
| Site developer-guide:28–45 | Architecture, tests, Vercel | J/G : conventions et contrat, hors réécriture |

### Contradictions tranchées

- Site `AGENTS.md:23` autorise un merge explicite ; `roadmap-loop:22` interdit le merge agent. La passe demandée ne merge jamais une PR. L'intégration locale de la base non forcée reste autorisée pour résoudre un conflit, sans fusion GitHub.
- Site `roadmap-loop:30–34` prévoit `codex/roadmap-*` en l'absence de PR ; OpenClaw cron message:73–80 n'autorise que `openclaw/*`. Le moteur choisit le namespace du job planifié ; les passes interactives gardent AGENTS et le PR guard.
- OpenClaw skill section 2 : « au plus 2 PR » et correction de PR par PR imbriquée ; Site AGENTS:19,25–28 : un seul lot Draft existant. Une PR ambiguë ou étrangère bloque la création d'une micro-PR.
- OpenClaw cron message:30–39 impose d'une part de relancer la même commande et d'autre part poll/kill avec compteur. Les gates passent par le moteur à attente bornée 110 s ; les mesures non intégrées ne doivent pas être lancées de façon non reprenable.
- OpenClaw skill section 7 autorise une icône verte quand un test rouge de master est vert sur la branche. La demande actuelle exige aucun succès trompeur sur CI rouge : icône warning jusqu'à CI master réellement verte. Une réparation prouvée peut néanmoins être publiée sur Draft, sans merge.
- OpenClaw cron message:62–71 et tests historiques: silence après absence de commit/échec même si backlog ouvert ; directive de la passe: traiter ITEM. La candidate interdit le silence si ITEM ouvert ou preuves incomplètes.


## Réception

Exécuter depuis la racine du clone OpenClaw : `just test` (les trois commandes de la recette peuvent être lancées directement). Les tests hermétiques emploient un vrai origin Git local, des doubles gh/uv/just/npm/node, un GIT_CONFIG_GLOBAL vide et une vraie exécution Node pour les tests rouge/vert/ignoré. Le benchmark hors ligne ne consomme aucun crédit :

```bash
python3 scripts/coder/benchmark-pass-triage.py --fixture-only
```

Fixture arithmétique déterministe : `3143aa318a8cd2e96de31e443240a5d7d6e3b559`. La comparaison réelle des fournisseurs reste NOT_RUN, à lancer uniquement sur un endpoint de test autorisé, avec une clé limitée et des plafonds vérifiés dans LiteLLM. Injecter LITELLM_API_BASE et LITELLM_API_KEY via l'environnement/gestionnaire de secrets, sans les afficher :

```bash
python3 scripts/coder/benchmark-pass-triage.py --confirm-test-budget --output /tmp/pass-triage-models.json
```

| Modèle | Fixture | Durée | Coût mesuré | Résultat |
|---|---|---|---|---|
| GPT-4.1 | même SHA | — | — | NOT_RUN |
| GPT-5.3-Codex | même SHA | — | — | NOT_RUN |
| Claude Sonnet 5.5 | même SHA | — | — | NOT_RUN |

Le benchmark isole la tâche et les outils ; une trace du scheduler réel est aussi requise pour ACCEPTED. Le fallback effectif et le coût doivent être rapprochés des identifiants de requête ; un appel de repli ne valide pas le fournisseur demandé. DEPLOYED et ACCEPTED : NOT_RUN.

### Passerelle

La configuration LiteLLM appartient à `nabla-compose`, pas à OpenClaw. La lecture précédente de la configuration a constaté le fallback Codex FREE → Codex PLUS → Claude → GPT-4.1 et drop_params, avec plafonds 20 USD/7 j sur PLUS et 50 USD/7 j sur Claude. Les plafonds proposés (10 USD/7 j par route FREE / GPT-4.1 code dédié) restent à arbitrer et vérifier dans le dépôt propriétaire ; ne pas limiter le chat partagé sans migration. Aucun budget ni secret n'est modifié dans ce lot. Le test cron vérifie reasoning:true pour Codex et Claude y compris lorsque Codex n'est pas le modèle actif.
