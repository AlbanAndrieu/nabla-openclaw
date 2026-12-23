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

- **Passe planifiée = porte shell, puis OpenHands** (décision du 23/12 : OpenHands est le moteur
  par défaut, jamais de modèle Claude). Sur la workstation, `scripts/coder/pass-gate.sh <clone>`
  (une ligne de crontab par dépôt) appelle `pass-triage delegate`, sans modèle ; OpenHands ne
  reçoit une consigne que s'il y a un item neuf. Les devbox gardent leur équivalent
  (`policies/cron/roadmap-pass.trigger.js`), inchangé. Pas de `/loop` dans une session longue.
- **`pass-triage delegate --root <clone>`** choisit un seul item sur `origin/<base>`, en lecture
  seule : la branche et l'arbre du clone ne comptent pas. Ordre : PR `openhands/*` en conflit ou
  rouge, `master` rouge par le code, première tâche OpenSpec ouverte étiquetée `[hors-ligne]` ou
  `[CODE]` (ordre de `openspec/README.md`), puis ligne de roadmap non parquée. Un item dont la branche
  `openhands/<clé>` a une PR ouverte est sauté, comme une tâche dont une PR ouverte modifie la ligne
  dans `tasks.md` (devbox) ; `start` applique la même règle ; un item inchangé n'est pas reconfié avant 24 h
  (7 jours pour une ligne de roadmap). PR illisibles : `BLOQUÉ`. La porte mémorise l'item
  (`--ack`) seulement si la conversation existe et n'a pas échoué.
- **La passe livre sans réception runtime** : PR Draft, `DEPLOYED`/`ACCEPTED` en `NOT_RUN` avec la
  commande de réception. Une décision est d'abord contestée ; un choix réversible, gratuit et sûr
  est appliqué, le reste va dans « Décisions différées » de la PR.
- **Lanceur** : `scripts/talos/start-openhands-task.sh` de nabla-compose (`NABLA_COMPOSE_DIR` ou
  `~/w/nabla-compose`, sinon `PASS_GATE_LAUNCHER`), qui possède le profil LiteLLM et l'accès Talos.
  La porte refuse un lanceur sans garde anti-Claude (code 3). Une seule conversation à la fois,
  tous dépôts confondus. Le `.log` reçoit modèle, statut, `OPENHANDS_COST_USD` et
  `LIVRAISON=<PR>` (`AUCUN_COMMIT` si une PR à réparer n'a pas reçu de commit) ; la consigne est dans le `.txt` voisin. `PASS_GATE_DRY_RUN=1` n'écrit qu'elle.
- Budget : sous 2 USD de solde sur la clé LiteLLM `openhands` (`PASS_GATE_MIN_USD`, lu dans Prometheus), la porte
  n'appelle pas OpenHands et garde l'item. Un essai par 24 h reste permis, car LiteLLM ne rafraîchit parfois le
  solde d'une clé remise à zéro qu'à son premier appel. Solde illisible : la passe a lieu, `NOT_RUN` au journal.
- **Mode local manuel** (`start`/`check`/`report`) : `PASS_TRIAGE_PUSH=1` autorise la publication de la
  branche dès la porte L3 verte (#125). `pass-cost.py` résume un journal JSON de Codex ou de Claude.
- **Bascule de nabla-compose** : remplacer dans la crontab
  `…/nabla-compose/scripts/agent-pass-gate.sh <clone>` par
  `…/nabla-openclaw/scripts/coder/pass-gate.sh <clone>`, jamais les deux à la fois. Critères et
  retour arrière : [recette PT-01](recettes/pt-01.md).
- **Réserver avant de modifier une PR** : `pass-triage claim <dépôt> <PR>` pose le label
  `claim:<propriétaire>` (session Claude Code, `PASS_TRIAGE_OWNER` ou nom d'hôte) ; code 3 =
  réservée ailleurs, la sauter. `start` classe une PR réservée par un autre `RÉSERVÉE` et ne
  la traite pas tant qu'elle a bougé depuis moins de 6 h (`PASS_TRIAGE_CLAIM_HOURS`).
  `pass-triage release <dépôt> <PR>` après publication. Visible des devbox comme de la
  workstation : c'est GitHub qui porte la réservation.
- **Sorties bornées** : journaux complets dans `~/w/nabla-ops/logs/`, seule la fin est lue
  (`> "$log" 2>&1; tail -n 15 "$log"`), `gh` avec `--json … --jq`, `shellcheck -f gcc`.
