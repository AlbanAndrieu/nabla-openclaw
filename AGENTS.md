# Agent policy — nabla-openclaw

Read this file once; load only the skill and nearest tests for the current task.
Before the final report, every message calls a tool; execute, do not announce.
Resolve tool paths explicitly from the workspace root or the named clone.
For an isolated **personal** checkout, the optional user-installed `pass-triage`
local mode is described in [the local rollout](docs/pass-triage-local.md).
It grants no host, HOME, deployment or publication permission.
This repository owns the canonical [engine](scripts/coder/devbox-pass-triage.py)
and [extension migration contract](docs/pass-triage-plugins.md). Put
repository-specific facts in reviewed extensions, never in competing engines;
protocol 3 adds an opt-in local pilot; no scheduled activation. Preserve native gates until parity.
Detailed procedures belong in [the agent PR runbook](docs/agent-pr-workflow.md).
The owner authorizes a full replacement of the legacy coder devbox.
Use the [factory adapters and cutover contract](docs/factory-adapters.md);
no parallel scheduler/writer, legacy reprovisioning locked, no runtime
activation based on a prepared request or a declarative receipt. Preserve
non-coder Gateway jobs and the narrower permissions of specialized jobs.

## Ownership and safety

This repository owns the OpenClaw Gateway configuration, agents, heartbeat,
automations and sandbox. `nabla-compose` owns TrueNAS network/storage and
LiteLLM dependencies; `ansible-workstation` owns Ubuntu OS. The root policy
does not loosen [the isolated coder agent contract](workspaces/coder/AGENTS.md).
Never read or publish API tokens, Telegram/Gmail/Slack data, BW_SESSION,
private state, credentials or sessions. No runtime mutation without a
task-specific approved deployment plan and rollback. Restarts are
pre-approved (owner decision 29/11/2026, homelab): restart a homelab App that
is down, unhealthy or stuck, and the Gateway only between coder passes with
`just truenas-restart-gateway apply` (refused while a job runs or starts
within 5 min); check health afterwards and report each restart.

## Execution by actual capability

- **Claude Code on verified Workstation:** use local `mise`/`just`, Python/Node,
  scoped tests and read-only Gateway probes **only after** checking host/rights.
  `AGENT_EXECUTION_MODE=workstation` selects a mode, not permission to deploy.
- **Codex/API-only or detached checkout:** default `AGENT_EXECUTION_MODE=offline`;
  review GitHub code, docs, tests and workflows. Run hermetic checks in the
  agent's available checkout, never probe private LAN/Docker/TrueNAS or
  claim Gateway readiness. Mark live and missing quality checks `NOT_RUN`.
- Separate `CODED`, `TESTED`, `DEPLOYED` and `ACCEPTED`; a 401/403,
  timeout or missing host evidence means `UNVERIFIED`, not `DOWN`.

## Existing PR first, synchronize, batch

1. Inventory open PRs, exact base/HEAD and changed paths. **Reuse a compatible
   existing PR**; assign one writer/PR to each shared agent policy/skill/roadmap
   file to prevent conflicting PRs.
2. Update the branch against `master` **before editing**. In an isolated
   worktree rebase and resolve real conflicts, then rerun targeted tests.
   Never discard another agent's changes; use a verified lease for any
   specifically authorized history rewrite, otherwise a reviewed merge.
3. **Do not push isolated micro-fixes.** Accumulate a coherent tested batch
   on the current Draft PR and publish once after the local gate. Exceptions:
   urgent production/security stabilization requiring deployment, or a
   completed migration with coordinated downstream updates.
4. No direct `master` writes, no auto-merge, no unchecked Ready/CI rerun,
   no weakened security gates and no secrets in PR output. Report exact-SHA
   evidence and unresolved runtime gates.

The `workspaces/coder/AGENTS.md` scope still requires explicit per-task
authorization before that agent can commit or push.

## CI de publication — contrôles non contournables

- Aucune directive globale de skip GitHub Actions dans les commits de branches de PR (y compris les messages de synchronisation hérités des releases) : `[skip ci]`, `[ci skip]`, `[no ci]`, `[skip actions]`, `[actions skip]`, `skip-checks: true`. Utiliser un message de merge explicite et neutre lors d'une synchronisation revue.
- Les contrôles requis s'exécutent en Draft et Ready ; seuls les jobs facultatifs peuvent être différés par des conditions de workflow. Ne pas changer les rulesets ni utiliser `pull_request_target` pour exécuter le code de la PR. Vérifier les checks du HEAD exact ; pas de faux PASS. Les commits du bot release sur la branche principale sont une exception distincte.

## OpenSpec — chantiers actifs

Pour tout item migré concernant ce dépôt (voir l'index OpenSpec), la roadmap
reste l'index de sélection et des preuves ; les tâches détaillées et leur
critère de sortie sont dans le changement OpenSpec lié. Lire sa proposition,
sa conception, sa spec et ses tâches avant tout code ; traiter la première
tâche non cochée compatible avec la priorité et les dépendances. Ne pas
réimplémenter une tâche déjà reçue. Exécuter la validation OpenSpec locale
selon [le mode d'emploi](openspec/README.md), puis les gates natives ; si
le CLI ou un contrôle manque, noter NOT_RUN. Archiver uniquement après
réception revue et sans fusion automatique. Aucun skill externe ou apply
implicite. Les chantiers différés restent différés et les responsabilités inter-dépôts inchangées.
