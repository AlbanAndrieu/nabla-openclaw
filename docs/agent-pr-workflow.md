# Agent PR workflow — OpenClaw

**Authority:** [AGENTS.md](../AGENTS.md). Load only for a Git/quality/agent
coordination task; not in every prompt. The coder devbox uses its stricter
[own AGENTS](../workspaces/coder/AGENTS.md).

## PR ownership and conflict repair

- First list open PRs and compare their file sets. Use the current PR if scope
  matches; do not create parallel edits of a skill, Gateway policy or roadmap.
  If none matches, retain small cleanups until a cohesive tested change exists.
- Workstation: `git fetch origin master`, check `git status --short`,
  `git log --left-right --oneline HEAD...origin/master`. If behind, resolve a
  reviewed `git rebase origin/master` **before** new edits. If history
  rewriting is forbidden, use a reviewed non-force merge. Recheck the exact
  HEAD, conflicts and test fixtures. Never blindly use `--ours` or discard
  concurrent commits.
- API-only: bind every read to exact HEAD; batch source edits in a single
  Git-tree update with an expected-SHA fast-forward. If the branch changed,
  stop and re-read. Do not treat the GitHub API as a substitute for local tests.
- Publish only a logical batch with its tests, notes and runtime criteria.
  Production-stability fixes and completed multi-service migrations are
  legitimate exceptions to batching; coordinate dependent repositories.
  No automatic CI rerun/merge.

## Evidence and scope

| Mode | Can validate | Not validated |
| --- | --- | --- |
| Workstation with authorized tools | `just test`, selected read-only Gateway and FinOps checks | deployment not run, secret values not observed |
| Remote Codex/source only | syntax, unit fixtures, source policies | private Gateway, TrueNAS, network, YubiKey, production metrics |

Use existing `just test`, `just workstation-plan` and applicable
`just devbox-plan` rather than running mutating `*-apply*` recipes
for validation. Do not run `just check` if it includes hardware/network
probes without checking its definition. Preserve secrets, rate budgets
and user approvals.

## CI de publication — contrôles non contournables

- Aucune directive globale de skip GitHub Actions dans les commits de branches de PR (y compris les messages de synchronisation hérités des releases) : `[skip ci]`, `[ci skip]`, `[no ci]`, `[skip actions]`, `[actions skip]`, `skip-checks: true`. Utiliser un message de merge explicite et neutre lors d'une synchronisation revue.
- Les contrôles requis s'exécutent en Draft et Ready ; seuls les jobs facultatifs peuvent être différés par des conditions de workflow. Ne pas changer les rulesets ni utiliser `pull_request_target` pour exécuter le code de la PR. Vérifier les checks du HEAD exact ; pas de faux PASS. Les commits du bot release sur la branche principale sont une exception distincte.

## Réparation de CI — une PR, tous les échecs

Règle commune à tous les dépôts ; chaque dépôt nomme ses propres commandes dans
son `AGENTS.md` (exemple Bababou : `just quality-fix`, `npm run check:prebuild`,
`just p0`).

- Un job CI s'arrête à la première étape en échec : une cause peut en masquer une
  autre. Corriger dans la **même PR** chaque échec successif jusqu'à un HEAD
  entièrement vert ; pas une PR par cause.
- Avant tout push, exécuter localement l'équivalent du job de qualité du dépôt
  (formatage, lint, types, tests, confidentialité), pas seulement le hook
  pre-commit : un pre-commit vert ne prouve pas un job Quality vert, et une PR
  Draft peut ignorer le job complet.
- Un patch de formateur lu dans un journal CI est souvent tronqué (« diff lines
  omitted »). Ne pas l'appliquer à moitié : relancer le formateur local ou
  obtenir le patch complet, puis comparer `git hash-object <fichier>` à la ligne
  `index ..xxxxxxx` du patch.
- Une suppression de règle (`biome-ignore`, `eslint-disable`) ne couvre qu'un
  seul linter : corriger le code plutôt que supprimer la règle, et ne jamais
  désactiver un gate.
- Sans runtime ou sans dépendances installées : `NOT_RUN`, jamais de vert
  implicite.

## Hooks communs des deux sites

`policies/sites/common.json` est la source unique des hooks, de la liste Betterleaks
et des fichiers partagés par nabla-site-alban et nabla-site-bababou. Libellés,
exclusions et hooks propres à un site restent libres.

- Contrôler : `just site-parity <clone Alban> <clone Bababou>` ; sortie 1 en cas d'écart.
- Monter une version : la changer dans les deux clones, puis
  `/usr/bin/python3 scripts/sites/check_common.py --export <clone> <clone>`. Relire le
  diff : un hook qui diffère entre les deux clones sort de la référence.
- Fichier partagé : même contenu dans les deux sites. Ce qui change (dépôt, domaine)
  se lit dans `GITHUB_REPOSITORY` ou `package.json`, avec une liste fermée. Ajouter
  son chemin à `files`, puis `--export`.
- Pourquoi des copies contrôlées plutôt qu'un workflow réutilisable : les scans d'un
  site ne dépendent d'aucun autre dépôt au moment où ils tournent.
- Le workflow `site-parity.yml` contrôle les deux `master` chaque lundi.
