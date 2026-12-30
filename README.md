# Nabla OpenClaw

> **Développement agentique :** OpenHands est le premier candidat pour la
> Software Factory auto-hébergée. [Adaptateurs et remplacement de devbox](docs/factory-adapters.md) ;
> les recettes de provisioning historiques sont verrouillées, la bascule runtime
> n'est pas déclenchée par ce dépôt.


**Statut : source de vérité de la configuration déclarative non secrète
du Gateway OpenClaw, qui tourne sur TrueNAS depuis le 3 novembre 2026
(contrat `active_truenas`, `just plan`).**

Ce dépôt est la source de vérité du **service OpenClaw** : configuration
déclarative non secrète, politiques d'automations, heartbeat, contrat
runtime, sandbox Docker, tests et runbooks, ainsi que du **Gateway
TrueNAS** (image, dataset, contrat runtime).

- **Actuel** : App TrueNAS SCALE `openclaw-gateway`, avec ce dépôt monté
  en **submodule** `apps/openclaw` de `nabla-compose` (pin avancé par PR).
- **Ancien** : le Gateway Workstation est arrêté et désactivé depuis le
  3/11 ; `just workstation-*` garde sa configuration déclarative.
- `ansible-workstation` gère l'OS de développement et l'audit local, et
  **ne déploie pas le Gateway cible**.
- `nabla-compose` garde les dépendances réseau, volumes, NFS,
  LiteLLM TrueNAS, politiques d'exposition et le catalogue des services.

Le `compose.yml` (avec `Dockerfile`, `catalog-info.yaml`,
`test-docker.sh`) à la racine est le **sandbox** importé de
`nabla-compose/apps/openclaw/`, avec des volumes Workstation ; ce n'est
**pas** un Gateway TrueNAS prêt au déploiement. Ne pas le remplacer,
le lancer en production ni le pointer vers des répertoires de
`/home/albandrieu` sur TrueNAS sans migration de données approuvée.
Placé à la racine, il garde le chemin `apps/openclaw/compose.yml`
une fois ce dépôt monté en submodule `apps/openclaw`.

## TrueNAS : heartbeat de santé et briefing du matin

Le heartbeat `main` tourne toutes les heures, de 7 h à 23 h, avec
`gpt-4.1-mini`, sans historique ni fichiers de bootstrap. Il exécute
`scripts/heartbeat/homelab-health.mjs`, qui interroge en lecture seule
plusieurs sources :

- Prometheus TrueNAS : alertes, cibles, CPU, RAM, disques, pools ZFS et
  unités systemd de TrueNAS et de la Workstation ;
- Gatus, Docker (via le socket proxy) et Scrutiny ;
- la readiness des deux LiteLLM, base PostgreSQL comprise ;
- la santé de postgres et redis sur la Workstation
  (`workstation_container_healthy`, textfile écrit chaque minute par
  ansible-workstation) ;
- **le budget Vercel Fluid Active CPU**, via un instantané privé généré
  sur la Workstation (seuils 50/75/90 %, déduplication, absence de faux OK
  lorsque la preuve est manquante ou périmée). Le Gateway ne contacte pas Vercel.

Le heartbeat n'envoie un message Telegram que lorsqu'une anomalie
apparaît ou disparaît. L'état de déduplication est dans
`state/nabla-heartbeat/`.

Le job `morning-briefing` (8 h, clé cron, `gpt-4.1-mini`) exécute
`scripts/heartbeat/morning-briefing.mjs`, puis livre sur Telegram :

- la synthèse des emails reçus en 24 h dans la boîte Gmail `openclaw`, via
  `gog --readonly` (binaire dans `state/tools/`, trousseau fichier dans
  `state/gogcli/`) ; depuis le 23/12, rédigée par bonsai, le modèle local gratuit
  (`scripts/heartbeat/local-llm.mjs`, alias LiteLLM `bonsai`, think: false), que le job
  reprend ; sans réponse de bonsai, le job la rédige comme avant ;
- les messages Slack des canaux où le bot est membre, seulement si
  `channels.slack` est actif ;
- les anomalies en cours, Workstation puis TrueNAS, sans les hôtes sains : une
  ligne par nom d'alerte, l'exporter désigné par son `job` Prometheus.

Emails et messages sont encadrés comme données non fiables : le modèle les
résume sans suivre leurs instructions.

| Source (ce dépôt) | Cible runtime |
| --- | --- |
| `scripts/heartbeat/homelab-health.mjs` | `state/workspace/scripts/homelab-health.mjs` |
| `scripts/heartbeat/morning-briefing.mjs` | `state/workspace/scripts/morning-briefing.mjs` |
| `policies/HEARTBEAT.md` | monitor scratch du job `heartbeat:main` |
| `policies/cron/morning-briefing.message.md` | message du job `morning-briefing` |
| `deploy/truenas/openclaw.json` (`agents.defaults.heartbeat`) | `openclaw config set`, sans redémarrage |

```bash
just test
just truenas-apply-heartbeat
# Optionnel, sur une Workstation disposant de la CLI Vercel et de ssh truenas :
just vercel-finops-refresh
```

## 📅 Gmail et agenda depuis la Workstation

Le Gateway et le trousseau restent sur TrueNAS. Utiliser le [runbook Google
Workspace](docs/google-workspace.md) pour le tunnel privé, le profil CLI
distant et le contrôle indépendant Gmail/Calendar. Ne pas réactiver le
Gateway Workstation ni transférer les jetons Google.

## TrueNAS : agent `coder` pour ses dépôts GitHub

L'agent `coder` code sur `AlbanAndrieu/fastapi-sample`, `nabla-compose`,
`nabla-site-alban`, `nabla-site-bababou` et `nabla-yubikey` (clones GitHub,
liste dans `deploy/truenas/devbox/contract.json`) depuis un groupe
Telegram forum (un sujet = une session). Ses outils (`exec`, `read`, `write`,
`edit`, `apply_patch`) s'exécutent par la sandbox `ssh` d'OpenClaw dans la
devbox `openclaw-devbox` : conteneur non-root sur un réseau Docker interne,
dont la seule sortie est un proxy squid limité à GitHub, PyPI, npm, FastAPI Cloud et aux sites publics (lecture seule). Aucun code ne
tourne dans le Gateway ; l'agent ouvre des PR Draft et ne fusionne jamais.

| Source (ce dépôt) | Cible runtime |
| --- | --- |
| `deploy/truenas/devbox/` | App TrueNAS `openclaw-devbox` (devbox + egress) |
| `workspaces/coder/` | `state/workspace-coder/` (`AGENTS.md`, skills `fastapi-sample-dev`, `nabla-compose-dev`, `nabla-roadmap-pass`, `nabla-site-dev`, `nabla-yubikey-dev`) |
| `deploy/truenas/openclaw.json` (`agents.entries.coder`, `litellm-coder`, SecretRef `file`) | `openclaw config set --batch-json` + `secrets reload`, sans redémarrage |

```bash
just devbox-plan
just truenas-deploy-coder            # préflight en lecture seule
NABLA_RUNTIME_CHANGE_APPROVED=yes CODER_TELEGRAM_GROUP_ID=-100XXXXXXXXXX just truenas-deploy-coder --apply
```

Runbook complet, modèle de menace et rollback : [docs/coder-agent.md](docs/coder-agent.md).

## 📊 Vercel FinOps — contrôle optionnel

Un contrôle de quota **local et en lecture seule** est disponible dans
`scripts/finops/check-vercel-team.mjs` : il lit un export JSON ou exécute
explicitement `vercel usage` (20 s maximum) sur une workstation authentifiée,
puis produit uniquement un bilan CPU expurgé. `just vercel-finops-test` vérifie
le parseur hors réseau. Le briefing du matin peut inclure un instantané
`VERCEL_FINOPS_REPORT`, mais **aucune tâche CLI n'est activée automatiquement**.

Voir [le runbook FinOps Vercel](docs/vercel-finops.md) pour les seuils,
le transfert manuel d'un rapport sans secrets et les limites du compte Hobby.

**FinOps Vercel :** voir [l'installation du contrôle heartbeat](docs/vercel-finops.md) et du timer Workstation quotidien (facultatif). Le nouveau module est copié par `just truenas-apply-heartbeat`. Une fusion Git seule n'active pas la collecte sur TrueNAS.

## Workstation : appliquer la configuration de ce dépôt

Le Gateway ne lit pas Git au démarrage : un opérateur projette la
configuration validée, **une fois par changement**, depuis un checkout
`~/w/nabla-openclaw` **committé** (pas de symlink ni de checkout dans
`~/.openclaw`, pas d'édition SQLite).

| Source (ce dépôt) | Cible runtime | Outil |
| --- | --- | --- |
| `policies/HEARTBEAT.md` | `~/.openclaw/workspace/HEARTBEAT.md` | `openclaw-heartbeat-gitops.py` |
| `policies/MORNING_BRIEFING.md` | `~/.openclaw/workspace/MORNING_BRIEFING.md` | `openclaw-heartbeat-gitops.py` |
| `policies/cron/daily-tech-news-digest.message.md` | `payload.message` du job existant | `reconcile-openclaw-digest-cron.py` |
| `deploy/workstation/runtime-contract.json` | pin Node/OpenClaw, unité, port | `check-openclaw-runtime-alignment.py` |
| `deploy/workstation/systemd/30-nabla-runtime-alignment.conf.example` | drop-in `ExecStartPre` du Gateway | installation manuelle |

```bash
cd ~/w/nabla-openclaw
git pull --ff-only
just test
just workstation-plan            # lecture seule : hashes et états
just workstation-apply-heartbeat # sauvegarde 0600 puis remplacement atomique
just workstation-apply-digest <runtime_message_sha256>  # seulement si drift
just workstation-check           # non nul tant qu'un écart subsiste
```

Les recettes appellent `scripts/workstation/openclaw-workstation-gitops.py`
(`plan`, `check`, `apply-heartbeat`, `apply-digest`), qui refuse un hôte autre
que la Workstation et, pour les `apply`, une configuration non committée ou un
`HEAD` absent de `origin/master` local (faire `git pull --ff-only` après la
fusion ; `--allow-unmerged` seulement en connaissance de cause). Aucune ne
redémarre le Gateway, n'appelle un modèle ni ne crée de job. Codes retour :
`0` aligné/appliqué, `2` écart ou refus.

### Lire un blocage runtime

Le garde `ExecStartPre` contrôle aussi que `gateway --port 18789` utilise
un **jeton de port exact et unique** : `187890`, suffixe invalide ou plusieurs
`--port` sont refusés. Il n'exécute aucune modification ; ce test ne prouve
ni le bind loopback, ni l'absence d'exposition réseau (vérifier séparément).

`check-openclaw-runtime-alignment.py` publie, sans chemin ni secret, l'état
de chaque fichier (`files` : `absent`, `symlink`, `foreign_owner`,
`writable_by_group`, `writable_by_others`, `hardlinked`), la version Node de
l'unité systemd, les versions mise installées et un `hint` :

| `hint` | Action opérateur (jamais exécutée par le gate) |
| --- | --- |
| `systemd_uses_other_node_update_contract_by_pr` | aligner `deploy/workstation/runtime-contract.json` par PR |
| `pinned_node_not_installed` | installer la version Node épinglée (ansible-workstation) |
| `openclaw_not_installed_for_pinned_node` | installer OpenClaw pour la Node épinglée |
| `remove_group_and_other_write_on_install` | `chmod -R go-w` sur l'installation Node concernée |
| `install_not_owned_by_gateway_user` | réinstaller sous l'utilisateur du Gateway |
| `replace_links_with_regular_files` | réinstaller sans lien symbolique ni physique |

Le digest affiche la même cause (`cron_job_read`, `runtime_install`) quand il
ne peut pas lire le job.
Voir [docs/migration.md](docs/migration.md#workstation--bascule-de-la-source-de-configuration).

L'état du Gateway (sessions SQLite, identities, tokens, conversations,
credentials, backups) reste privé hors Git. Aucun déploiement automatique,
aucune mutation des agents, ni appel LLM pendant la préparation.

## Stratégie

1. Importer par lots des fichiers **publics et expurgés** depuis la
   PR Compose #295 (fusionnée), en conservant les tests et les chemins de provenance.
2. Définir un contrat `compose.yml` TrueNAS cible sans secrets ni
   chemins Workstation ; vérifier volumes, UID/GID, résolveur, sorties
   réseau et rollback.
3. Valider les modèles LiteLLM sur TrueNAS (actuellement `gpt-4.1`
   et `gpt-4.1-mini` absents), les clés virtuelles et les budgets
   **avant** d'activer un agent ou heartbeat.
4. Ajouter un submodule Git piné dans Compose seulement après une
   version testée. Migration de `~/.openclaw` par sauvegarde chiffrée
   opérateur, avec restauration testée et **cutover manuel**.
5. Maintenir la Workstation comme repli jusqu'au smoke end-to-end.

**Compatibilité :** les wrappers `just openclaw-*` dans Compose ne
seront retirés qu'après parité des contrôles et document de rollback.

Voir [roadmap priorisée](docs/roadmap.md) et [plan de migration](docs/migration.md).

### Mises à jour du Gateway par Renovate

Le runner Renovate sur `master` maintient le tag et le digest de l'image
officielle. Son `postUpgradeTasks` synchronise `target-contract.json` et
vérifie la parité avant le commit. Les images construites localement et les
versions des outils avec SHA-256 explicite ne sont pas modifiées à l'aveugle.
Les mises à jour du Gateway restent à revue manuelle : une date de release
n'est pas une garantie SemVer et aucun déploiement n'est déclenché ici.
Après fusion, le superprojet `nabla-compose` doit avancer son gitlink
`apps/openclaw` et régénérer les quatre projections du catalogue V2.
