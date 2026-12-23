# Pass-triage commun — déploiement local contrôlé (protocole 3)

**Propriétaire du code** : nabla-openclaw. Un seul fichier Python stdlib
(`scripts/coder/devbox-pass-triage.py`), un registre de profils ; pas de
copie du moteur dans les dotfiles, pas de fork par agent. Le mode historique
devbox reste `pass-triage start <repo>`, limité aux cinq dépôts historiques.

Le mode local est **opt-in** et ne suppose aucun accès au LAN. Les commandes
sont déterministes, mais la **politique du dépôt reste prioritaire**.
FastAPI Sample, Compose et Bababou disposent d'outils de triage spécialisés :
les conserver pour leurs critères propres ; ne pas supprimer ces implémentations
ou réinterpréter leurs preuves. Le profil commun offre le triage transversal,
les gates existantes et le compte rendu strict, pas leur remplacement exhaustif.
Les priorités de roadmap restent à la charge de leurs documents canoniques.
La cible approuvée le 05/12 est un seul moteur avec des extensions contrôlées :
voir le [contrat](pass-triage-plugins.md) : interface v1 CODED en pilote FastAPI
opt-in, sans bascule des moteurs historiques ni activation des jobs.

| Dépôt | Modes |
| --- | --- |
| fastapi-sample | devbox et local ; gate existante |
| nabla-compose | devbox et local ; gate existante |
| nabla-site-alban | devbox et local ; gate L3 existante |
| nabla-site-bababou | devbox et local ; gate P0/L3 existante |
| nabla-yubikey | devbox et local ; tests hermétiques, aucun accès matériel |
| nabla-openclaw | local, sans Gateway |
| ansible-workstation | local, sans privilège ni playbook apply |
| dotfiles | local, clone isolé, sans lecture du HOME actif |

Les commandes et sources exactes sont dans `REPOS` / `LOCAL_REPOS`.
Les profils locaux ne sont **pas** ajoutés au token, aux cron jobs ni au
contrat du sandbox devbox. Vérifier Python, Git et les outils déjà installés.
La configuration professionnelle (GitHub Enterprise, Mac pro) n'est pas
autorisée par le registre ; ne jamais exporter ses identifiants, fichiers
ou logs dans le homelab.

## Installation user uniquement, après revue/merge par le propriétaire

Depuis **la racine d'un clone propre de nabla-openclaw**, synchronisé sur la
version approuvée. Remplacer le SHA par le commit exact revu (40 caractères).

```bash
git status --short
git rev-parse HEAD
APPROVED_SHA='remplacer-par-le-SHA-approuvé'
python3 scripts/workstation/install-pass-triage.py --expected-sha "$APPROVED_SHA"
python3 scripts/workstation/install-pass-triage.py --expected-sha "$APPROVED_SHA" --apply
"$HOME/.local/bin/pass-triage" --version
"$HOME/.local/bin/pass-triage" profiles
```

Le mode sans `--apply` est une vérification en lecture seule. La copie
provient de l'objet Git du SHA revu ; installation atomique avec empreinte
SHA-256 et reçu, aucun curl, pip, sudo, Ansible apply ni modification
des profils shell. Un binaire préexistant non géré est refusé. Pour mettre
à jour ou revenir à une version précédente compatible, répéter sur le SHA
approuvé correspondant. Le PATH existant peut déjà contenir ~/.local/bin ;
sinon utiliser le chemin absolu (pas d'édition automatique). Aucun passage
en production par un agent.

## Exécution commune dans un worktree dédié

Après lecture d'AGENTS.md et contrôle de la PR existante, préparer la branche
de travail selon sa politique. Ne pas lancer dans HOME, dans un répertoire
professionnel ou sur la branche par défaut. Depuis la racine du clone :

```bash
pass-triage start --root "$(git rev-parse --show-toplevel)"
# Traiter l'ITEM ; committer uniquement les changements intentionnels.
pass-triage check --root "$(git rev-parse --show-toplevel)"
pass-triage report --root "$(git rev-parse --show-toplevel)"
```

Le mode local vérifie l'origin personnel exact, la racine réelle, l'arbre
propre, la branche non protégée, la base à jour et l'éventuelle Draft au SHA
exact. Aucun changement de branche ni flux réseau privé. Si une PR
incompatible est ouverte ou la base en retard, arrêter et réconcilier.
Une commande longue se reprend à l'identique sur EN_COURS. Les preuves et
logs privés sont dans le git-dir du worktree, par branche puis SHA ;
utiliser un nouveau worktree / branche pour une nouvelle passe, ne pas
supprimer un cache pendant son exécution. Le rapport local ne permet ni
silence ni push automatique ; suivre les hooks et la publication du dépôt.
Les tests de gate n'établissent ni DEPLOYED ni ACCEPTED.

**Recette** (depuis la racine OpenClaw) : `just test` ; tests hermétiques
`tests/test_pass_triage_local.py` et `tests/test_pass_triage_install.py`.
Ne pas lancer les gates du HOME de production pour cette recette : les
fixtures utilisent un origin Git local, des doubles gh/just/mise et un HOME
temporaire. Runtime Workstation/TrueNAS, trois modèles et installation réelle :
NOT_RUN tant que la réception n'a pas été constatée.

## Économie de tokens et réservations entre sessions (23/12/2026)

Mesure du 22/12 : une session `/loop` de plusieurs jours a relu 2,2 milliards de tokens de
cache ; une passe sans travail coûtait ~0,65M token. Règles communes workstation et devbox :

- **Passe planifiée = porte shell, puis session neuve.** Sur la workstation,
  `scripts/coder/pass-gate.sh <clone>` (une ligne de crontab par dépôt) fait `precheck` et
  `start` sans modèle ; il n'appelle `codex exec` (`gpt-5.6-terra` effort medium pour du code,
  `gpt-5.6-luna` effort low pour conflit, rebase ou retour de PR) que s'il y a un ITEM.
  Décision du 23/12 : ni Claude ni Sonnet pour les passes (la porte refuse ces modèles).
  Codex tourne sur l'abonnement ChatGPT (`codex login`), sans la config utilisateur (MCP, plugins :
  36 k au lieu de 48 k tokens d'entrée par appel), en bac à sable `workspace-write` avec `.git`
  inscriptible et le réseau ouvert (push HTTPS, `gh`). Les devbox ont l'équivalent
  (`policies/cron/roadmap-pass.trigger.js`). Pas de `/loop` dans une session longue.
- **La passe livre sans réception runtime.** La porte exporte `PASS_TRIAGE_PUSH=1` : sur porte L3
  verte au SHA commité, `report` donne `PUBLICATION_AUTORISÉE` (`git-agent-push`), puis
  `PR_DRAFT_À_CRÉER` ; SSH, LAN et TrueNAS restent `NOT_RUN` (fiche de recette) sans bloquer.
  Une décision non réservée se tranche par l'option par défaut, question dans `## Questions` de la PR.
  Chaque passe est journalisée en JSON (`pass-gate-<dépôt>-<horodatage>.jsonl`) ; le
  `.log` voisin reçoit la durée, le résumé de `scripts/coder/pass-cost.py` (appels, tokens,
  sorties d'outil les plus lourdes, commandes répétées) puis le compte rendu : c'est la mesure
  à lire avant d'optimiser une passe, sans relire la transcription.
- **Réserver avant de modifier une PR** : `pass-triage claim <dépôt> <PR>` pose le label
  `claim:<propriétaire>` (session Claude Code, `PASS_TRIAGE_OWNER` ou nom d'hôte) ; code 3 =
  réservée ailleurs, la sauter. `start` classe une PR réservée par un autre `RÉSERVÉE` et ne
  la traite pas tant qu'elle a bougé depuis moins de 6 h (`PASS_TRIAGE_CLAIM_HOURS`).
  `pass-triage release <dépôt> <PR>` après publication. Visible des devbox comme de la
  workstation : c'est GitHub qui porte la réservation.
- **Sorties bornées** : journaux complets dans `~/w/nabla-ops/logs/`, seule la fin est lue
  (`> "$log" 2>&1; tail -n 15 "$log"`), `gh` avec `--json … --jq`, `shellcheck -f gcc`.
