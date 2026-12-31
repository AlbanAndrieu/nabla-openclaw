# Agent `coder` : coder sur les dépôts GitHub du propriétaire depuis TrueNAS

> **Décision 05/12/2026 :** remplacement intégral de la devbox autorisé.
> Les procédures ci-dessous documentent l'environnement historique (runtime
> actuel non attesté). Le reprovisionnement est verrouillé par
> `policies/factory/execution.v1.json` ; voir [adaptateurs et bascule](factory-adapters.md).
> Ne pas lancer une ancienne recette de déploiement en parallèle de la factory.


**Statut : actif**, déployé sur TrueNAS le 10/11
(`deploy/truenas/devbox/contract.json` en `active`, `just devbox-plan`).
L'image `0.2.0` (Node pour les sites, `nabla-yubikey`) est codée le 20/11, pas
encore déployée. Cycle du contrat : `prepared_not_deployed` →
`ready_to_deploy` (images épinglées par digest) → `active`. Ce document est le
runbook de déploiement, d'exploitation et de rollback.

## Objectif

Piloter depuis un groupe Telegram (puis Discord) un agent OpenClaw qui clone
l'un des dépôts de son contrat (`repositories` de `contract.json` :
[`fastapi-sample`](https://github.com/AlbanAndrieu/fastapi-sample),
[`nabla-compose`](https://github.com/AlbanAndrieu/nabla-compose), les deux
sites Next.js et `nabla-yubikey`)
(par GitHub, jamais le checkout de déploiement `/mnt/cpool/compose/nabla-compose`
et ses `.env`), modifie le code, lance les vérifications du dépôt et ouvre des PR **Draft**, sans
jamais exécuter de code dans le conteneur du Gateway.

```text
Telegram (groupe forum, 1 sujet = 1 session)
  └─> Gateway OpenClaw (App openclaw-gateway, agent `coder`, litellm-coder/gpt-6-astra ; passes : gpt-6-astra)
        │   clé LiteLLM : SecretRef `file` (credentials/litellm/coder.key), 90 USD / 7 jours
        └─ sandbox `ssh` (exec, read, write, edit, apply_patch ; ask_user et goals côté Gateway)
             └─> openclaw-devbox:2222 (réseau Docker interne `openclaw-devbox`)
                   └─ HTTPS CONNECT ─> openclaw-devbox-egress (squid) ─> GitHub, PyPI, npm, FastAPI Cloud
```

Ni le Gateway ni LiteLLM ne redémarrent : le réseau est rattaché à chaud
(`docker network connect`), la clé est lue par une SecretRef `file`
(`openclaw secrets reload`) et LiteLLM n'a pas besoin de la variable.

## Choix OpenClaw (2026.10.7)

| Fonctionnalité | Choix | Raison |
| --- | --- | --- |
| Agent dédié `coder` (`agents.entries.coder`) | **Retenu** | Espace de travail, modèle, outils, sandbox et sessions propres ; `main` et `cron` inchangés |
| Profil d'outils `coding` + sandbox `ssh` (`mode: all`, `scope: session`) | **Retenu** | Commandes et outils fichiers exécutés sur la devbox ; une session (sujet) = un espace de travail isolé |
| Sandbox Docker/Podman | Écarté | Exige le socket Docker dans le Gateway (équivalent root sur TrueNAS) |
| OpenTerminal (Open WebUI) | Écarté pour `coder` | Voir ci-dessous |
| Node host / hébergement de sessions | Écarté pour l'instant | Appairage et TLS à mettre en place ; c'est la brique de la phase « ops » |
| ACP (Claude Code, Codex) et skill `coding-agent` | Écarté | ACP tourne côté Gateway ; une session en sandbox ne peut pas le lancer |
| Tool Search | Inchangé | Pas désactivable par agent en 2026.10.7 ; la skill donne des commandes exactes |
| Telegram : `groups.<id>.topics."*".agentId = coder` | **Retenu** | Routage par sujet de forum, appliqué par CLI hors Git (identifiants personnels) |
| Discord `#fastapi-sample-dev` | Reporté | Discord reste désactivé sur TrueNAS tant que le `doctor` avec le vrai token n'est pas attesté (`docs/roadmap.md`) |

### Pourquoi pas OpenTerminal ?

[Open Terminal](https://github.com/open-webui/open-terminal) expose un terminal
par une API REST protégée par une clé statique, pensé d'abord pour Open WebUI.
Pour `coder`, le backend `ssh` natif reste préférable :

- **intégration** : OpenClaw ne connaît pas OpenTerminal comme backend de
  sandbox. Il faudrait passer par un outil MCP ou HTTP, refuser tous les outils
  natifs (`read`, `write`, `edit`, `apply_patch`, `exec`, `process`) et perdre le
  confinement `workspaceOnly`, l'espace par session, `sandbox explain` et les
  politiques d'outils ;
- **surface** : l'image embarque Docker CLI, Compose et Buildx, et installe des
  paquets à chaque démarrage (`OPEN_TERMINAL_PACKAGES`) : moins reproductible et
  plus large que la devbox ;
- **authentification** : une clé API statique sur HTTP, contre une clé SSH
  dédiée avec clé d'hôte épinglée et `restrict,pty`.

OpenTerminal garde un intérêt pour Open WebUI (navigateur de fichiers,
terminal dans le chat), sur un réseau isolé et sans socket Docker.

## Sécurité

| Menace (STRIDE) | Contrôle |
| --- | --- |
| Lecture des secrets du Gateway par `exec` (I) | `sandbox.mode: all` : aucun outil de code ne tourne dans le Gateway ; `elevated` désactivé pour `coder` |
| Sortie de l'espace de travail (E) | `tools.fs.workspaceOnly` ; `read /etc/passwd` refusé (test E2E) ; utilisateur `1001`, `cap_drop: ALL`, rootfs en lecture seule |
| Mouvement latéral vers le LAN, TrueNAS ou Docker (E) | Réseau `openclaw-devbox` interne ; aucun socket Docker, aucun accès hôte ; squid refuse les destinations privées et les IP littérales |
| Exfiltration, téléchargement arbitraire (I) | `egress/allowed-domains.txt` (`.github.com`, `.githubusercontent.com`, `pypi.org`, `files.pythonhosted.org`, `registry.npmjs.org`, `go.dev`, `dl.google.com`, `proxy.golang.org`, `sum.golang.org` (chaîne Go des hooks pre-commit golang comme checkmake, 11/12), `fastapi-sample.fastapicloud.dev` : santé publique en lecture, l'instance TrueNAS reste refusée ; noms exacts des sites publics `albandrieu.com`, `albanandrieu.com`, `bababou.com`, leurs `www.` et `bababou.albandrieu.com`, sans joker `.albandrieu.com` qui ouvrirait aussi les routes du tunnel homelab). Lecture seule de l'audit (15/12) : `api.cloudflare.com` avec le jeton `readonly_tokens.cloudflare` (permissions Read uniquement ; c'est le jeton, pas le proxy, qui limite aux lectures) et Gatus `GET /health`, `/api/v1/endpoints/statuses` sur le port 8085. Seule exception LAN (22/11, `egress.lan_readonly` du contrat) : HTTP `GET` vers `172.17.0.24`, ports 9090 (Prometheus : `query`, `query_range`, `series`, `labels`, `label/*/values`, `alerts`, `rules`, `targets`, `metadata`, `-/healthy`, `-/ready` ; pas `status/config` ni l'API admin) et 8091 (FastAPI Sample : santé, version, `openapi.json`, `/api/...` ; ses routes de diagnostic exigent toujours la clé). Les ACL squid dérivent du contrat et le checker refuse tout élargissement (hôte, méthode, port, chemin, ACL redéfinie), `dstdomain -n` (pas de DNS inverse), CONNECT 443 uniquement |
| Usurpation de la devbox ou du Gateway (S) | Clé d'hôte épinglée (`known_hosts`, `strictHostKeyChecking`, `updateHostKeys: false`) ; clé client dédiée, `restrict,pty` |
| Modification non revue de `master` (T) | Token fine-grained limité au dépôt (Contents, Pull requests ; ni Workflows ni Administration) ; protection de `master` ; PR Draft, jamais de merge |
| Prompt injection par le dépôt, les issues ou le web (T) | `workspaces/coder/AGENTS.md` : contenu = donnée ; outils web, messages, cron, gateway, nodes et sessions refusés |
| Dérive de coût (D) | Clé LiteLLM `openclaw-coder` : 90 USD par 7 jours depuis le 27/11 (11 USD avant les passes horaires) ; `maxConcurrent: 2` pour ne pas bloquer `main` et `cron` |
| Traçabilité (R) | Traces Langfuse par clé LiteLLM ; commits sous l'identité `openclaw-coder` ; journal squid horodaté (`docker logs openclaw-devbox-egress`) |

Risques résiduels :

- le token GitHub et la clé d'hôte de la devbox sont lisibles par l'agent (même
  UID) : le token est limité aux dépôts publics du contrat, et la clé ne sert
  qu'au réseau interne ;
- `npm ci` (sites) exécute du code de dépendances dans la devbox, là où le
  token est lisible : seules les versions du `package-lock.json` s'installent,
  et `strict-allow-scripts` (npm 12) bloque les scripts d'installation non
  autorisés par le dépôt. Node et npm eux-mêmes sont vérifiés par SHA-256 au
  build (règle `build_downloads_verified`) ;
- l'allowlist GitHub autorise la lecture de n'importe quel dépôt public
  (prompt injection par contenu tiers) ;
- le LiteLLM TrueNAS relaie `gpt-4.1` vers celui de la Workstation (clé IDE) :
  si elle est éteinte, `coder` (comme `main` et `cron`) n'a plus de modèle, et
  sa consommation compte aussi sur cette clé amont.

## Capacités « ops » : volontairement absentes

La devbox ne peut **pas** exécuter de scripts sur l'hôte TrueNAS, lire les logs
Docker ou Loki, redémarrer des Apps ni créer de datasets : chacune de ces
capacités donne un accès équivalent à root (socket Docker, middleware TrueNAS)
ou expose des secrets (`docker inspect` affiche l'environnement de toutes les
Apps). Les ajouter à un agent qui lit du code et des issues tiers ferait d'une
prompt injection une compromission du NAS.

Si ces capacités sont voulues, elles relèvent d'un agent distinct (phase 2) :

| Besoin | Mécanisme proposé | Garde-fou |
| --- | --- | --- |
| Diagnostic des Apps | Node host OpenClaw sur TrueNAS, `exec` limité à `scripts/truenas/app-ops.sh status\|diagnose <app>` (`nabla-compose`) | Allowlist de commandes exactes côté node |
| Redémarrage d'une App | `app-ops.sh restart <app> --apply` | Approbation humaine à chaque appel (exec approvals dans Telegram) + `NABLA_RUNTIME_CHANGE_APPROVED` |
| Logs | Requêtes Loki en lecture seule (`http://172.17.0.24:3100`), pas de socket Docker | Label et durée bornés ; secrets éventuels dans les logs à filtrer |
| Datasets | `bootstrap-repository-storage.sh --apply <app>` via `app-ops.sh storage` | Même approbation ; jamais de `zfs destroy` |

Aucun de ces éléments n'est inclus dans ce dépôt pour l'instant.

## Identité GitHub de la devbox : App dédiée (décision O2, 21/11/2026)

Le propriétaire a retenu une **App GitHub dédiée**, pas un compte machine :
permissions fine-grained par dépôt, révocable, jeton d'installation de 1 h.
La clé privée vit dans Vaultwarden et dans le chemin runtime protégé
`/mnt/cpool/secrets/runtime/openclaw-devbox/` (`1001:1001`, `0400`), jamais
dans ce dépôt. Statut : **CODED** (manifeste), App **non créée**, helpers
`git-credential-devbox` et `gh-wrapper.sh` encore sur le token fine-grained.
Depuis le 27/11, `gh-wrapper.sh` ajoute `--draft` à tout `gh pr create` et
refuse `gh pr ready` et `gh pr merge` : une passe avait ouvert
fastapi-sample#460 hors Draft. C'est un garde-fou contre les écarts du modèle,
pas une frontière (`gh api` passe) ; la frontière reste les permissions du
jeton.

Constat du 16/12 (fastapi-sample#559, fermée) : le commit venait
d'`openclaw-coder`, mais la PR a été ouverte sous `AlbanAndrieu` 41 s plus
tard, car `git` et `gh` utilisent le jeton fine-grained du propriétaire. Une
PR du coder ne se distingue donc pas d'une PR du propriétaire, et le
propriétaire ne peut pas l'approuver lui-même. Correctif proposé, non
exécuté : créer l'App ci-dessous (ou un compte bot dédié) et basculer les
deux helpers sur son jeton d'installation ; la création, l'installation et la
rotation reste au propriétaire. Depuis cette PR, le wrapper `gh` exige
`--body-file` et appelle `pass-triage pr-guard` (corps de PR, directives de
saut de CI, fichiers générés, syntaxe JSON/YAML), et le job quotidien ne
publie que par `pass-triage publish` (tests rouges puis verts, porte L1 du
dépôt cible).

Constat du 18/12 (fastapi-sample#576) : la passe a laissé la CI rouge sur
`end-of-file-fixer`, un hook qu'elle n'avait jamais lancé, et le corps citait
des PASS obtenus sur des commits antérieurs. `pr-guard` et `publish` lancent
maintenant `pre-commit run --files` sur les fichiers de la passe, puis
restaurent l'arbre (`PRE_COMMIT : NOT_RUN` bloque aussi). Ils refusent aussi
un `# ruff: noqa` (ou `flake8`) ajouté pour tout un fichier, et une section
`## Preuves` qui ne cite pas le HEAD ou cite un PASS sur un autre SHA.

Constat du 20/12 (scorecard, 32 PR sur 7 jours : efficacité 4,1/10) : les passes
publiaient surtout du parquage. Une passe sans code n'ouvre pas de Draft
(`DOC_SEULE`, #104). `report` refuse aussi plus de deux commits de documentation
seule dans une passe (`COMMITS_DOCUMENTAIRES`, nabla-yubikey#25 en avait 8 sur 10)
et plus de 120 lignes ajoutées sous `docs/runbooks/` (`RUNBOOK_VERBEUX`) : les
commits sont sauvegardés, pas publiés. `start` affiche la tendance du job lue
dans `~/.openclaw-scorecard.json`, écrit par `just pass-scorecard` sur la
Workstation. Un job d'au moins 3 PR et d'efficacité inférieure à 3 reçoit
`EFFICACITÉ_BASSE` : un item codable avec test, sinon un rapport sans commit.

Manifeste : [`deploy/truenas/devbox/github-app-manifest.json`](../deploy/truenas/devbox/github-app-manifest.json),
`public: false`, aucun webhook ni événement. Permissions, dérivées de ce que
fait la devbox (clone, push de `openclaw/*`, `gh pr create --draft`,
`gh pr list`, `gh run list`) :

| Permission | Niveau | Usage |
| --- | --- | --- |
| `contents` | write | clone et push des branches `openclaw/*` |
| `pull_requests` | write | `gh pr create --draft`, `gh pr list` |
| `actions` | read | `gh run list --branch master` (skill `nabla-roadmap-pass`) |
| `metadata` | read | obligatoire |

Refusées : `workflows` (la règle 4 interdit de toucher `.github/workflows/`),
`administration`, `checks`/`statuses` (aucune skill ne les lit), `issues`,
`secrets`, `environments`. L'App ne figure **pas** dans la liste de
contournement des rulesets : la PR de l'App exige l'approbation du
propriétaire, qui n'est plus l'auteur.

**Création (opérateur, une fois)** :

1. Ouvrir la page *Settings → Developer settings → GitHub Apps → New GitHub
   App* du compte `AlbanAndrieu` par le flux « manifest » : formulaire `POST`
   du contenu du manifeste (champ `manifest`) vers
   `https://github.com/settings/apps/new`. Après confirmation, GitHub
   redirige vers `redirect_url` avec `?code=…` (le port local n'a pas besoin
   d'écouter : lire le code dans la barre d'adresse, valable 1 h).
2. Échanger le code sans l'écrire dans un historique partagé :
   `gh api -X POST /app-manifests/<code>/conversions` renvoie l'`id`, le `slug`
   et le `pem` (clé privée). Ne rien afficher d'autre que l'`id`.
3. Ranger le `pem` dans Vaultwarden (entrée `nabla/prod/openclaw-devbox-github-app`,
   champ caché) et en `/mnt/cpool/secrets/runtime/openclaw-devbox/github_app.pem`
   (`1001:1001`, `0400`), puis supprimer toute copie locale.
4. *Install App* sur le compte, en **Only select repositories** : les cinq
   dépôts du contrat (`fastapi-sample`, `nabla-compose`, `nabla-site-alban`,
   `nabla-site-bababou`, `nabla-yubikey`), jamais `nabla-memo`. Noter
   l'`installation_id`.
5. Renseigner `GITHUB_APP_ID` et `GITHUB_APP_INSTALLATION_ID` dans
   [`github-app.env`](../deploy/truenas/devbox/github-app.env) (publics), PR,
   fusion, puis reconstruire l'image. `github-token-devbox` (appelé par
   `gh` et le helper Git) frappe à chaque appel un jeton d'installation
   (JWT RS256 signé par le `pem` via `openssl`, puis
   `POST /app/installations/<id>/access_tokens`, valide 1 h). Il revient à
   l'ancien `github_token` tant que les identifiants sont vides ou si la
   frappe échoue. Le préflight exige le `pem` en `1001:1001 0400`.
6. Une fois une PR de la devbox ouverte au nom de l'App : **révoquer** le
   token fine-grained (pas de rotation, il n'a plus d'usage), puis activer
   1 approbation requise sur les rulesets (entrée 7 du runbook opérateur).

## Prérequis opérateur

1. **Clé LiteLLM coder**, dans `nabla-compose` :
   `just openclaw-coder-key-plan`, puis
   `NABLA_RUNTIME_CHANGE_APPROVED=yes just openclaw-coder-key-apply`. La
   recette génère la valeur une seule fois dans
   `/mnt/cpool/secrets/runtime/litellm/.env.secrets`, écrit le fichier du
   Gateway `/mnt/cpool/openclaw/state/credentials/litellm/coder.key`
   (`1000:1000`, `0600`) et enregistre la clé (90 USD / 7 jours), sans aucun
   redémarrage. Importer ensuite la valeur dans Vaultwarden avec la commande
   affichée (`import_dotenv_to_bitwarden.py --app litellm`).
2. **Token GitHub** fine-grained, limité aux dépôts du contrat
   (`repositories`), *Contents* et *Pull requests* en lecture/écriture, expiration ≤ 90
   jours, dans `/mnt/cpool/secrets/runtime/openclaw-devbox/github_token`
   (`1001:1001`, `0400`). Protection de branche active sur `master` de
   **chaque** dépôt avant de l'ajouter au token.
3. **Groupe Telegram** de type forum (sujets activés), avec le bot et le
   propriétaire seulement ; noter son identifiant `-100…`.

Le dataset `cpool/openclaw-devbox` (en `noSnapshot` dans `nabla-compose`), les
clés SSH, les images et l'App sont créés par le déploiement.

## Déploiement

```bash
# 0. Workstation : épingler les images, passer le contrat en ready_to_deploy, fusionner
just test && just devbox-pin
#    résolveurs dans l'ordre (chaque échec est affiché) : API registry v2 (HEAD,
#    jeton anonyme, sans Docker), docker buildx, crane, docker pull ; sinon
#    `just devbox-pin --via truenas` (même résolution sur TrueNAS, puis sudo docker pull)
#    ou DEVBOX_PIN_PYTHON_IMAGE=sha256:... DEVBOX_PIN_DEBIAN_IMAGE=sha256:... just devbox-pin
#    contract.json : "status": "ready_to_deploy" ; just devbox-plan ; PR, merge,
#    puis mettre à jour le submodule apps/openclaw sur TrueNAS

# 1. Préflight en lecture seule (contrat, checkout TrueNAS, token, clé, dataset, App)
just truenas-deploy-coder

# 2. Production, en une commande (aucun redémarrage du Gateway ni de LiteLLM)
NABLA_RUNTIME_CHANGE_APPROVED=yes CODER_TELEGRAM_GROUP_ID=-100XXXXXXXXXX just truenas-deploy-coder --apply
```

`--apply` enchaîne : dataset (middleware TrueNAS) → clés SSH
(`truenas-bootstrap-coder`) → `docker compose build --pull` → création ou
redéploiement de l'App `openclaw-devbox` (`app.create` avec un `include`) →
attente `healthy` → preuve d'egress (`devbox-egress-check`) → agent, espace de
travail, SecretRef, `secrets reload` et groupe Telegram (`truenas-apply-coder`).
Chaque étape est idempotente : relancer la commande reprend où elle s'est
arrêtée.

## Vérifications

```bash
just devbox-egress-check     # route directe bloquée ; GitHub et PyPI tunnelés ; autres domaines, LAN, IP et HTTP refusés (403 squid)
ssh truenas sudo docker exec openclaw-gateway node openclaw.mjs sandbox explain --agent coder
```

Test de fumée, dans un nouveau sujet Telegram :

> Clone fastapi-sample, lance `just test-local-first`, ne commite rien et donne
> le compte rendu.

Résultat attendu : clone dans l'espace de la session, `uv sync --frozen` via le
proxy, puis `test-local-first` en `PASS`, sans commit ni push.

## Exploitation

- **Nouvelle tâche** : nouveau sujet du groupe (nouvelle session, nouvel espace
  de travail). Les espaces inactifs sont purgés après 3 jours
  (`sandbox.prune`) : pousser la branche avant.
- **Mise à jour de la skill ou de `AGENTS.md`** : modifier `workspaces/coder/`,
  puis `just truenas-apply-coder`. Les sessions existantes gardent l'ancienne
  copie ; ouvrir un nouveau sujet.
- **Refus du proxy** : `ssh truenas sudo docker logs --tail 50 openclaw-devbox-egress | grep TCP_DENIED`.
  Tout nouveau domaine passe par une PR qui modifie
  `egress/allowed-domains.txt` **et** `contract.json` (`just devbox-plan` le
  vérifie), puis `just truenas-deploy-coder --apply`.
- **Coût** : `just openclaw-truenas-virtual-keys-quota` (`nabla-compose`) ; le
  budget se réinitialise tous les 7 jours.
- **Justesse des sondes, chaque jour** (déclaré le 23/11) : le job `fastapi-sample-daily-improvement` (00:45
  Europe/Paris, session isolée, 30 min max) confronte les sondes de
  `fastapi-sample` (`/api/ui/services` TrueNAS) à l'état réel (Prometheus,
  alertes, `homelab-health.json`), calcule leur justesse
  (`JUSTE`/`FAUSSE_ALERTE`/`PANNE_RATÉE`/`INCONNU`), fait arbitrer les écarts
  par le référent infra et corrige au plus une sonde en PR Draft
  `openclaw/daily-*` ; il ne fait rien tant qu'une précédente est ouverte. La
  roadmap de fastapi-sample reste à `fastapi-sample-roadmap-pass`. Message :
  `policies/cron/fastapi-sample-daily-improvement.message.md`. Installation ou
  mise à jour (idempotente) :
  `just truenas-apply-coder-cron` (groupe Telegram du coder lu dans la
  configuration du Gateway, ou `CODER_TELEGRAM_GROUP_ID=-100...` ; un sujet de
  forum par dépôt avec `CODER_TELEGRAM_THREADS="<dépôt>=<id> …"`). Arrêt :
  `openclaw cron disable <id>` dans le Gateway, avant tout rollback de l'agent.
- **Passes de roadmap** : un job `<repo>-roadmap-pass` par dépôt de l'agent,
  **toutes les heures de 08:00 à 23:00** depuis le 27/11 (demande du
  propriétaire ; Europe/Paris, session isolée, 24 min max, 40 min depuis le 31/12), soit 16 passes par
  jour et par dépôt. Les cinq dépôts sont décalés de 12 min : au plus deux
  sandboxes à la fois sur la devbox (2 CPU, 3 Go). Aucun setup de 01:00 à
  08:00, dans la saturation IO de TrueNAS (voir l'échec du setup plus bas).
  Chaque passe reprend la branche de la précédente (étape 0 de la skill). La
  file `cron` d'OpenClaw admet 8 runs parallèles et n'occupe pas la file
  `main` (`maxConcurrent: 2`) : Telegram reste libre. Chaque passe annonce son
  compte rendu sur Telegram (30 messages par jour).

  | Heure | Job |
  |---|---|
  | 00:30 | `nabla-compose-infra-referee` (amorce, 15 min max) |
  | 00:45 | `fastapi-sample-daily-improvement` (30 min max) |
  | HH:00 (08, 11, 14, 17, 20, 23) | `nabla-compose-roadmap-pass` |
  | HH:12 | `fastapi-sample-roadmap-pass` |
  | HH:24 | `nabla-site-alban-roadmap-pass` |
  | HH:36 | `nabla-site-bababou-roadmap-pass` |
  | HH:48 | `nabla-yubikey-roadmap-pass` |

  **Budget** : la clé `coder` passe de 11 à **90 USD / 7 jours** le 27/11
  (nabla-compose, `provision-openclaw-litellm-keys.py`, décision du
  propriétaire). Relevé du 27/11 : 1,51 USD sur une dizaine de runs aboutis,
  soit environ 0,15 USD par run ; 80 passes par jour pendant 7 jours font
  84 USD. Des passes plus chères épuisent la clé avant la remise à zéro :
  l'anomalie `coder_budget` du heartbeat le signale à 80 % puis 100 %.

  Relevé du 28/11 au 03/12 : 22 à 28 USD par jour (environ 0,31 USD par run),
  clé épuisée le 03/12 vers 20 h, puis les cinq passes désactivées par
  OpenClaw après 10 erreurs consécutives. Depuis le 05/12 (décision du
  propriétaire), chaque passe roadmap tourne toutes les 3 h : 30 passes par
  jour, environ 9 USD. Depuis le 20/12 (décision du propriétaire, scorecard),
  les passes nabla-compose, fastapi-sample et nabla-site-bababou ne tournent
  plus qu'à 9 h et 18 h : 18 passes par jour. Depuis le 21/12 (décision du
  propriétaire, 50 USD par jour sur le repli Astra), la semaine est répartie :
  deux dépôts par jour, deux passes chacun à 10 h et 15 h, soit 28 passes par
  semaine (lun alban+compose, mar fastapi+yubikey, mer alban+bababou, jeu
  compose+yubikey, ven alban+fastapi, sam compose+yubikey, dim fastapi+bababou).

  **Modèle** : le daily (04/12) et les passes roadmap (05/12, décision du
  propriétaire) tournent sur `litellm-coder/gpt-5.3-codex` ; l'arbitre et
  l'audit nocturne gardent `gpt-4.1`, le modèle par défaut de `coder`. Le
  05/12, gpt-4.1 a ignoré une règle écrite dans trois passes fastapi-sample
  (`NOT_RUN` trop tôt, `NO_REPLY` sur CI rouge, test rouge de `master` rangé
  en proposition). LiteLLM (nabla-compose) enchaîne `gpt-5.3-codex` (clé
  NABLA_FREE), puis `gpt-5.3-codex-plus` (NABLA_PLUS), puis
  `claude-sonnet-5-5`, puis `gpt-4.1`, sur 429 ou erreur. Depuis le 05/12 à
  15:10 (décision du propriétaire), les passes roadmap tournent directement
  sur `litellm-coder/claude-sonnet-5-5` (`thinking medium`) : le quota
  NABLA_FREE était épuisé et `gpt-5.3-codex-plus` a atteint son plafond de
  20 USD/7 j à 14:49, en pleine passe nabla-yubikey. Le daily garde
  d'abord `gpt-5.3-codex`, puis passe sur `litellm-coder/gpt-4.1` le 05/12 (décision du propriétaire) : plus de crédit Codex, et c'est aussi un contrôle volontaire de compatibilité avec un modèle moins performant que le Claude des passes. Sans
  `cache_control`, Claude refacture tout le contexte à chaque tour (passe
  yubikey : 16 appels, 1,5 M jetons, 0 en cache, 3,07 USD) : l'injection de
  points de cache se fait dans la configuration LiteLLM de nabla-compose.

  **Environnement Python** (`CODER_ENV_MODE`, environnement du sandbox du
  coder) :
  - `persistent`, le mode par défaut depuis le 05/12 : `clone-repo` relie le
    `.venv` de chaque dépôt qui a un `uv.lock` à
    `/home/coder/envs/<repo>/.venv`. `uv sync --frozen` n'y applique que
    l'écart avec le lock, au lieu de relier 457 paquets depuis le cache uv
    (1 min 33 par porte fastapi-sample). L'environnement est créé avec
    `uv venv --relocatable` : ses scripts (`pytest`, `ruff`…) se lancent par
    `#!/bin/sh` et ne dépendent pas du chemin de la passe qui les a installés.
    Un environnement qui ne l'est pas est recréé au clone suivant ;
  - `fresh` : un `.venv` neuf par passe, construit depuis le cache uv
    partagé (l'ancien comportement).

  Pour changer de mode : modifier `CODER_ENV_MODE` dans
  `deploy/truenas/openclaw.json`, puis `just truenas-apply-coder` (sans
  redémarrage). Pour repartir d'un environnement neuf sur un seul dépôt :
  `rm -rf /home/coder/envs/<repo>` dans la devbox.

  Tous suivent la skill `nabla-roadmap-pass`. Un seul moteur stdlib,
  `scripts/coder/devbox-pass-triage.py`, installé en
  `/home/coder/bin/pass-triage` par `just truenas-apply-coder`, orchestre
  les cinq dépôts via le registre `REPOS`. Les gates restent implémentées
  dans les dépôts cibles. `start` impose le travail, `check` vérifie le
  HEAD commité, `report` recalcule les faits et les droits de sortie.
  Une Draft de passe existante est reprise seulement si elle est vérifiée
  et à jour ; sinon la synchronisation incombe au propriétaire (ni merge
  automatique, ni force-push). La skill n'enseigne plus les tables de gates,
  le calcul d'icône ou les critères de silence.
  Pour les agents locaux, [mode Workstation et HOME](pass-triage-local.md) : même
  moteur, sans élargir les permissions de la devbox.
  Voir [audit et recette](agent-pass-triage-audit.md) pour l'inventaire,
  les contradictions, les tests hermétiques et la validation trois modèles.
  Message commun : `policies/cron/roadmap-pass.message.md` (`<repo>`
  remplacé à l'installation). Installation après autorisation :
  `just truenas-apply-coder-cron <repo>-roadmap-pass`, ou tous les jobs :
  `just truenas-apply-coder-cron all`.
- **Alertes d'échec** : chaque job annonce sur le groupe Telegram du coder, donc
  OpenClaw y envoie déjà une alerte après 2 échecs consécutifs (puis au plus
  une par heure), par exemple quand le budget de la clé est épuisé
  (`docs/cli/cron.md` d'OpenClaw 2026.10.7). Rien à configurer ;
  `failureAlert: false` sur un job la couperait.
  « Cause: format » (25 au 28/12) désignait un budget vide : LiteLLM répondait 422, lu
  comme une requête mal formée. nabla-compose passe ce refus en 402, affiché « Cause:
  billing » ; le heartbeat le dit en français, en une ligne pour tous les jobs.
- **Run « ok » sans outil** (23/11) : le collecteur du heartbeat lit
  l'historique (`node /app/openclaw.mjs cron runs --all --status ok --json`,
  lecture seule) et signale 🟠 le dernier run « ok » d'un job du coder qui a
  duré moins de 60 s **ou** produit moins de 400 tokens de sortie. Seuils
  tirés des runs du 23/11 : `fastapi-sample-daily-improvement` affichait des
  `PASS` en 17 à 30 s avec ~180 tokens de sortie (le compte rendu seul), alors
  que `pytest --cov` dure à lui seul ~80 s ; la passe nabla-compose réelle
  dure 548 s. L'anomalie reste ouverte jusqu'au prochain run réel du même job
  et figure dans le briefing du matin ; aucun signal sans `workspace-coder`.
  Premières passes horaires (27/11) : nabla-site-alban et nabla-yubikey
  décrivent un clone « PASS » en 8 à 10 s sans appel d'outil, et
  fastapi-sample rend la main au bout de 49 s sur « je poursuivrai » pendant
  ses tests. OpenClaw 2026.10.7 n'a pas de `tool_choice` pour un job
  planifié : le message de passe reprend les rappels agentiques du guide
  GPT-4.1 (un seul tour, aucune valeur sans sortie d'outil, `NOT_RUN` plutôt
  que `PASS`, `process` `poll` pour une commande passée en arrière-plan).
  Relevé du soir (65 runs) : environ 40 passes restent creuses (7 à 15 s,
  ~500 tokens), le message renforcé n'étant pas encore appliqué ; la seule
  passe fastapi-sample réelle (711 s) a ouvert fastapi-sample#460, hors
  Draft, avec un fichier de notes d'une ligne et une roadmap toujours
  réconciliée au 22/11. La skill impose depuis une réconciliation quotidienne
  avec `master` (en-tête, PR fusionnées, test qui fige l'en-tête), 3
  propositions d'amélioration par passe et le compte rendu comme corps de PR,
  sans fichier de notes.
  Enquête du 27/11 au soir :
  - **Écartés** : GPT-4.1 appelle bien les outils. Un tour
    `openclaw agent --agent coder` doit renvoyer la sortie d'un `exec` avec un
    jeton aléatoire ; une vingtaine de premiers tours de passe rejoués, y
    compris avec le préambule d'un cron et une clé `agent:coder:cron:…`, ont
    tous appelé `read`, `exec` ou `ls`. Les 14 outils sont envoyés au modèle,
    sans fallback (journaux du LiteLLM de la Workstation : `azure/gpt-4.1`)
    ni cache (l'heure injectée à la minute rend chaque requête unique).
  - **Trouvés dans OpenClaw 2026.10.7** : une session de cron reçoit le
    prompt `minimal` (`resolvePromptModeForSession`), sans les sections
    « Execution Bias » et « Promised Work ». Le message du job est suivi du
    préambule « complete the task with what you have. Your final reply is the
    deliverable ». Toute réponse sans appel d'outil termine le tour.
  - **`workspaces/coder/AGENTS.md`** reprend ces consignes dans une section
    « Exécution ».
  - **Non prouvé** : les runs creux, environ 70 % jusqu'à 22:12, disparaissent
    après la réinstallation de l'espace de travail du coder à 22:20 (mise à
    jour de la skill et des droits des répertoires), alors qu'aucun conteneur
    n'a redémarré. Reste l'arrêt prématuré : la passe de 22:38 s'arrête sur
    « Étape suivante : … ». Le contrôle `coderruns` du heartbeat suit le taux.
  Comptes rendus Telegram du 27/11 (81 runs, lus dans `cron runs`) :
  - **Trop longs** : 58 dépassent 2 000 caractères. La même section services
    revient dans 68 d'entre eux, l'URL de PR dans 17 seulement. La skill
    impose désormais 15 lignes au plus, une première ligne avec le statut et
    la PR, sans section services ; le détail va dans le corps de la PR.
  - **Porte abandonnée** : `exec` rend la main après 2 min au plus
    (`yieldMs` borné à 120 000 ms) et `process poll` après 30 s ou à la
    première sortie. La porte écrit donc dans `gate.log` et la passe l'attend
    par une commande `until grep gate_exit=` relancée, 6 fois au plus
    (remplacée le 05/12 par `pass-triage`, relancé sur `EN_COURS`).
  - **Faux échecs de la devbox** : `jq: command not found` dans les tests de
    nabla-site-alban et de nabla-compose, et des bits `stat.S_IXGRP` perdus,
    car sshd tourne en `umask 077` et ses sessions en héritent. L'image
    installe `jq` ; l'entrypoint passe à `umask 022` avant sshd, `$home`
    restant en 0700.
  - **Sources introuvables** : nabla-yubikey annonçait « aucun fichier
    roadmap trouvé ». La skill liste désormais les sources depuis le clone.
  - **Synchro de la sandbox** (28/11, 00:45) : le daily-improvement rend
    `AUTOMATION_FAILED`, chaque sonde échouant sur `tar: … Cannot open: File
    exists` ou `rm: … sandbox-skills … Directory not empty`. Avant chaque
    `exec`, OpenClaw 2026.10.7 vide puis réextrait `.openclaw/sandbox-skills`
    sans verrou, et des `exec` parallèles d'une même session se marchent
    dessus. Le coder passe à `parallel_tool_calls: false`
    (`agents.entries.coder.params`). `AGENTS.md` fait relancer seul un appel
    touché, et le contrôle `coderruns` signale tout run de 24 h qui porte ces
    erreurs.
  Lot du 28/11 (250 runs du 23 au 27/11, liste validée par le propriétaire) :
  - **Passes silencieuses** : une passe sans commit, sans PR ouverte ou
    poussée, sans nouveau blocage ni échec répond `NO_REPLY`. Le briefing
    du matin résume les passes des dernières 24 h dans sa section « CODER » :
    leur nombre, celles en échec ou silencieuses, les PR citées. Les runs
    creux, désormais muets sur Telegram, restent signalés par `coderruns`,
    qui lit tous les statuts (`--limit 200`).
  - **Jamais de push sur `master`** : règle dans `AGENTS.md` et dans la
    skill, et push autorisé seulement depuis une branche `openclaw/*`.
    `coderruns` signale tout run des dernières 24 h dont le compte rendu
    montre un push refusé (`GH013`, comme le 27/11 à 09:37 et 14:49).
  - **Supprimer la livraison d'un run creux** : impossible dans OpenClaw
    2026.10.7. Seule une réponse `NO_REPLY` de l'agent coupe la livraison
    d'un cron (`docs/cli/cron.md`, « Silent token suppression ») ; aucune
    condition ne porte sur les outils appelés. Depuis le 05/12, la consigne
    réserve `NO_REPLY` aux passes qui ont au moins lu la skill et cloné le
    dépôt : gpt-5.3-codex prenait l'ancienne règle (« sans appel d'outil :
    `NO_REPLY` ») pour une sortie et concluait en 11 s sans rien lancer.
  - **Briefing** : anomalies du coder sous 🤖 Coder et non plus sous 🩺
    Homelab ; un dernier élément unique s'affiche à la place de « … et 1
    autres » ; cibles Prometheus `operational_state: planned` ignorées.
  - **Memory Dreaming** : à 03:00, 5 exécutions sur 7 échouaient sur le délai
    de setup, dans le creux d'IO de TrueNAS. Le balayage passe à 12:30
    (`plugins.entries.memory-core.config.dreaming`, via
    `just truenas-apply-heartbeat`).
- **Job en échec répété** (26/11) : le même collecteur lit
  `node /app/openclaw.mjs cron list --agent coder --json` (lecture seule) et
  signale 🟠 chaque job actif à au moins 2 échecs consécutifs, avec la
  première ligne de `lastError`. L'anomalie reste dans le briefing jusqu'au
  premier run réussi. Du 20 au 26/11, seules les alertes d'échec d'OpenClaw
  annonçaient les 5 à 6 nuits d'échec des passes.
- **Première tentative nocturne en échec** (`cron: isolated agent setup timed
  out before runner start`, puis relance réussie 1 à 9 min plus tard) :
  diagnostic par lecture du code d'OpenClaw 2026.10.7, **sans réglage à
  appliquer** :
  - les 60 s sont la constante `CRON_AGENT_SETUP_WATCHDOG_MS`
    (`src/cron/service/agent-watchdog.ts`) : ni `cron.*`, ni `sandbox.*`, ni
    `--timeout-seconds` (phase d'exécution seulement) ne la changent, donc
    rien à porter dans le seed ni dans `check-devbox-contract.py` ;
  - l'attente de file (`maxConcurrent`) suspend ce délai : la concurrence
    n'est pas en cause ;
  - la sandbox SSH n'est résolue et amorcée qu'après l'entrée du runner : un
    amorçage lent donnerait un délai `pre-execution` avec sa phase, pas cette
    erreur ;
  - le message sans phase place le blocage avant le runner : préparation de
    la session `cron:<jobId>`, `ensureAgentWorkspace` sur `workspace-coder`,
    choix du modèle, authentification ou préflight du fournisseur local
    (`litellm:4000`, réseau privé, sonde `/models`) ;
  - 02:00, 02:01, 02:03 puis succès : c'est le backoff documenté (30 s, 1 min,
    5 min). Étape bloquante à lire dans
    `sudo docker logs openclaw-gateway --since <heure-5min> --until <heure+5min>`
    (lignes `cron:` précédant `setup timed out`).
  - **cause trouvée le 26/11** : depuis le 17/11, la fenêtre de nuit de
    nabla-compose (`nabla-night-window-start`, 01:00 du lundi au samedi, 15
    Apps dont bitcoind, arrêt à 07:00) bloque l'IO de TrueNAS 40 à 64 % du
    temps de 01:15 à 07:30 (Prometheus,
    `rate(node_pressure_io_stalled_seconds_total[5m])`, contre 2 à 5 % avant),
    et le scrub du dimanche 00:00 fait de même. Le SQLite des sessions de la
    Gateway ralentit, et la préparation dépasse 60 s. Les jobs de 00:30 et
    01:00 passaient, tous ceux de 02:00 à 06:17 échouaient 5 à 6 nuits de
    suite : d'où, depuis, aucun setup entre 01:00 et 08:00.
- **Garde-fous de session** (22/11) : détection de boucles
  (`agents.entries.coder.tools.loopDetection.enabled`, imposée par
  `check-devbox-contract.py`), `ask_user` (boutons Telegram) et goals
  (`get_goal`, `create_goal`, `update_goal`, `/goal`, plafond `token_budget`).
  Après `just truenas-apply-coder`, la ligne `coder_sandbox=... tools=` doit
  les lister ; sinon `/tools` dans un sujet du coder.
- **Passe de roadmap enrichie** (22/11) : état des services TrueNAS par
  l'instantané `status/homelab-health.json`, que le collecteur du heartbeat
  (`scripts/heartbeat/homelab-health.mjs`) écrit dans `workspace-coder` toutes
  les 30 min et que chaque session reçoit à l'amorçage de sa sandbox (aucun
  accès LAN ni jeton dans la devbox) ; santé FastAPI Cloud par le proxy ; tri
  des PR ouvertes, avec au plus 2 corrections par passe sur des branches
  `openclaw/fix-pr-<n>-*` en PR Draft vers la branche de la PR ; actions
  réservées à la Workstation (`apply`, secrets, déploiements) parquées sans
  question.
- **Budget du coder** (22/11) : le collecteur du heartbeat lit, avec la clé du
  coder elle-même, `GET /key/info` de LiteLLM (sans paramètre : la clé
  appelante, vérifié dans le code de LiteLLM) et n'en garde que la dépense, le
  plafond et la date de remise à zéro. Section « CODER » du briefing du
  matin, anomalie à 80 % (🟠) et 100 % (🔴), champ `coder_budget` de
  `status/homelab-health.json`, repris par chaque passe de roadmap.
- **Messages entre sessions du coder** (22/11) : `sessions_list` et
  `sessions_send` autorisés au coder. `tools.sessions.visibility: "agent"`
  (pour tout le Gateway : chaque agent ne voit que ses sessions),
  `agents.defaults.sandbox.sessionToolsVisibility: "all"` (sinon une session
  sandboxée ne joint que les sessions qu'elle a créées) et
  `agents.entries.coder.tools.agentToAgent.send: []` (aucun envoi vers `main`
  ni un autre agent) ; `sessions_history`, `sessions_search`, `sessions_spawn`
  et `subagents` restent refusés. Le tout est imposé par
  `check-devbox-contract.py` et appliqué par `just truenas-apply-coder`.
  `openclaw security audit` ne signale plus l'accès inter-agents par défaut.
  Validation du propriétaire avant chaque envoi : règle de
  `workspaces/coder/AGENTS.md` (`ask_user`), **pas** un contrôle technique,
  car les approbations d'OpenClaw ne couvrent que `exec` sur l'hôte.
- **Référent infra entre fastapi-sample et nabla-compose** (23/11) : le job
  `nabla-compose-infra-referee` (00:30, 900 s) amorce chaque nuit la session
  **persistante** `agent:coder:nabla-compose-infra` (cible cron
  `session:nabla-compose-infra`, que OpenClaw 2026.10.7 range sous
  `agent:<agent>:<id>`) avec la skill `nabla-infra-referee`. Le job
  `fastapi-sample-daily-improvement` lui envoie les écarts entre ses sondes et
  l'état réel (`/api/ui/services` TrueNAS, `up==0`, alertes) par **un**
  `sessions_send` et reçoit un verdict par sonde : `PROBE` (la sonde contredit l'état
  déclaré dans nabla-compose → correction dans fastapi-sample), `INFRA`
  (service en panne → journal du référent), `EXPECTED` ou `UNKNOWN`, chacun
  avec une preuve (`fichier:ligne@sha` ou requête Prometheus). La passe
  nabla-compose reprend les `INFRA` ouverts (`INFRA_EN_ATTENTE?`) et signale
  ses corrections (`BILAN_INFRA`). Seule exception à la validation du
  propriétaire pour `sessions_send`, au plus 2 envois par exécution ; le
  référent ne commite et n'envoie jamais. Aucune config Gateway nouvelle
  (`sessions_send`, visibilité `agent` déjà en place) ; la devbox garde son
  proxy : le MCP TrueNAS reste réservé à l'App fastapi-sample, ses sondes
  se lisent par `/api/ui/services` et Prometheus. Réception Workstation :
  `just truenas-apply-coder` (skill), `just truenas-apply-coder-cron all`,
  puis `openclaw cron run <id du référent>` une fois pour créer la session
  et vérifier le message « Infra du homelab » sur Telegram.

### Budget, chaîne de nuit et travail préservé (21/12)

- **Cause du 20/12** : la clé `openclaw-coder` (90 USD / 7 j) a été épuisée par les
  passes de jour. `gpt-5.3-codex` (clé NABLA_FREE) n'a plus de crédit OpenAI : LiteLLM
  bascule sur `gpt-6-astra` payant (48,57 USD le 20/12, 40,91 USD le 21/12 à 18 h).
- **Chaîne de nuit séquentielle** : audit 21:30, OpenSpec 22:00, arbitre 22:30,
  amélioration 22:50, après la dernière passe roadmap (20:48-21:12).
- **Réserve budgétaire** : le heartbeat copie chaque heure le budget de la clé dans la
  devbox (`~/.pass-triage-budget.json`, montants seulement). `pass-triage precheck`
  saute une passe roadmap tant que le reste ne couvre pas 8 USD par nuit jusqu'à la
  remise à zéro (`PASS_TRIAGE_NIGHT_RESERVE_USD`). Les jobs de nuit n'ont pas de
  pré-triage.
- **Travail préservé** : `pass-triage start|precheck|salvage` pousse sur
  `origin/openclaw/backup/salvage/...` les commits et modifications non commitées des
  sandboxes inactives depuis 45 min, avec les refus de la publication (chemins
  sensibles, motifs de secret, plus de 300 fichiers). La purge passe à 3 jours
  (propriétaire, 21/12) pour reprendre un espace à la main ; jamais plus (219 Go
  avec 7 j, 30/11).
- **Mode amélioration** (porté de fastapi-sample#612, même comportement sur tous les
  dépôts) : un item roadmap déjà proposé par une passe précédente et inchangé depuis
  moins de 24 h (`PASS_TRIAGE_UNCHANGED_HOURS`, 0 désactive), ou des items tous parqués,
  donnent `ITEM : AMÉLIORATION` (refactoring, sécurité, accessibilité, performance ;
  un petit changement réversible avec test négatif dans la Draft de la passe). Registre :
  `~/.pass-triage/<dépôt>/roadmap-proposals.json`.
- **Rétrospective de fin de passe** (23/12) : `report` mesure par le CPU la durée de la passe,
  les portes lancées et les itérations, les compare aux 30 dernières passes du dépôt
  (`~/.pass-triage/<dépôt>/retro.jsonl`) et signale une passe longue, des portes répétées ou des
  réserves qui reviennent. Le modèle ajoute une seule ligne « Amélioration agent : … », sans nouvel
  appel d'outil ; rien n'est fait sur une passe silencieuse (`NO_REPLY`).
- **État de passe publié** (24/12) : `report` écrit aussi une ligne par passe, silencieuse comprise, dans
  `~/.pass-triage/<dépôt>/passes.jsonl` (200 au plus) : `PASS_ID`, dates, HEAD, PR, porte, préfixe et
  issue des items. Aucun texte d'item ni chemin ; la Workstation le lit pour l'export Langfuse.
- **Outils des hooks** : `just devbox-prewarm` remplit les caches mise et pre-commit
  persistants ; la liste blanche ouvre en plus `nodejs.org`, `gitlab.com`,
  `storage.googleapis.com`, `get.helm.sh`, `dl.k8s.io`, `cache.agilebits.com` et
  `awscli.amazonaws.com`, refusés le 21/12, et `releases.hashicorp.com` (Terraform de
  fastapi-sample) le 22/12. Jusqu'au 22/12, le préchauffage sautait `mise install`
  (`ls mise.toml .mise.toml` échoue dès qu'un des deux manque).
- **22/12 (propriétaire)** : les passes roadmap tournent sur `litellm-coder/gpt-6-astra`.
  `gpt-5.3-codex` et `gpt-5.3-codex-plus` n'avaient rien servi en 7 jours ; chaque requête
  échouait avant le repli Astra, avec la fenêtre de 272k de codex au lieu de 128k.
  La sauvegarde date son commit comme HEAD : même arbre, même SHA, une seule branche
  (30 branches pour 13 états le 22/12). Le heartbeat compte les tokens lus (entrée +
  cache) : le relais Astra ne rapporte plus de lecture de cache depuis le 22/12.
  Une PR de passe sortie de Draft met les passes du dépôt en attente (`PRECHECK : IDLE`)
  jusqu'à sa fusion : sinon chaque passe repartait de master et refaisait le même item.
- **PR sortie de Draft pendant une passe (28/12)** : fastapi-sample#668 est passée en Ready
  pendant la passe, et le correctif prouvé est resté sur une branche de sauvegarde. `report`
  porte maintenant les commits sur une nouvelle branche `openclaw/roadmap-pass-*` et demande
  une nouvelle Draft (`NOUVELLE_PR`). PR prête ou fusionnée : même SHA, la porte verte reste
  valable. PR fermée sans fusion : seuls les commits de la passe sont rejoués sur master.
  Limite : `agent-pr-guard.mjs` de nabla-site-alban refuse encore deux PR ouvertes sur les
  mêmes fichiers ; la passe y reste bloquée et sauvegardée tant que l'ancienne est ouverte.
- **Workstation éteinte (28/12)** : le LiteLLM de TrueNAS passe par celui de la Workstation.
  `precheck` lit la sonde Gatus de l'hôte et répond `PRECHECK : IDLE (Workstation éteinte…)` :
  plus d'alerte « Cause: server_error » en série. Gatus illisible : la passe part.
- **Reprise par Claude (22/12)** : reprendre 13 passes non publiées a coûté 364 appels
  d'outils. La plupart servaient à retrouver l'item, le motif du blocage et l'état de la porte.
  Désormais, chaque sauvegarde poussée par `report` porte une fiche de reprise : trailers
  `Openclaw-Item`, `-Base`, `-Gate`, `-PR` et `-Blocker`, dans un commit sans changement.
  Un arbre non commité est sauvegardé dès `report`. Un refus nomme le fichier en cause,
  jamais la ligne. `~/.pass-triage/<dépôt>/salvage.log` garde le résultat des sauvegardes
  détachées.
  Sur la Workstation, `just coder-backups [dépôt…]` (lecture seule) liste les sauvegardes
  avec une action pour chacune : `INTÉGRÉE`, `DOUBLON`, `CHEVAUCHE #n`, `REPRISE_PROBABLE`
  ou `À_REPRENDRE`. Commencer toute reprise par cette commande.
- **Route des passes épuisée** : le 22/12, Astra était à 121/120 USD sur 7 j. Les passes sont
  tombées, par replis successifs, sur `bonsai-2:9b` local : quatre passes « aucun
  changement » et des réponses tronquées. Le heartbeat copie désormais dans la devbox la
  dépense de la route (`litellm:route_spend_usd:7d`, route `CODER_PASS_ROUTE`, par défaut
  `gpt-6-astra`). `precheck` saute la passe tant que la route est épuisée, et le heartbeat
  le signale. C'est une estimation sur 7 jours glissants, alors que LiteLLM remet son
  compteur à zéro par tranche : une passe peut être sautée un peu trop longtemps, mais
  jamais servie en silence par le modèle local.
- **Rythme des passes (23/12)** : le 21/12, 17 passes à environ 3 USD chacune ont épuisé en
  un jour et demi le plafond Astra de la semaine. Le heartbeat copie aussi la dépense de la
  route sur 24 h. `precheck` saute une passe roadmap si cette dépense, plus le coût d'une passe
  (`PASS_TRIAGE_PASS_COST_USD`, 3 par défaut), dépasse `max_budget / 7`. Avec 120 USD, la
  limite est de 17,14 USD sur 24 h glissantes, soit cinq passes par jour au plus, jobs de nuit
  compris. La dépense ne dépasse donc jamais le plafond de la semaine.
- **Specs OpenSpec au format strict (23/12)** : `adcdfffe` et `325f37b9` avaient passé le
  contrôle du moteur, puis échoué à `openspec validate --strict`. Le moteur refuse désormais
  une exigence sans SHALL ni MUST, et un scénario sans nom ou sans **WHEN**/**THEN**.
- **Valeur d'une reprise (bilan du 23/12)** : 364 appels d'outils de Claude ont permis de
  reprendre 28 % des lignes à l'identique, dont 80 % de documentation. Deux états seulement
  portaient du code testé. Relancer une passe une fois son blocage levé coûte environ 3 USD.
  `just coder-backups` ne propose donc `À_REPRENDRE` que pour du code ou des tests uniques.
  Il classe `DOC_SEULE` la documentation seule et `RELANCER` une porte non verte d'après la
  fiche ; dans ces deux cas, on ne reprend pas.
- **Timeouts de `security-audit-daily` (19-22/12, « last phase: model-call-started »)** : un
  appel de modèle est parti sans qu'aucun jeton ne revienne. `just coder-timeout-diag "<début>"
  <minutes>` recoupe Prometheus TrueNAS, la dépense de la clé coder et les spend logs Workstation ;
  l'alerte du heartbeat donne la commande. Il a trouvé trois causes :
  - **22/12** : TrueNAS sans métrique de 21:06 à 21:29 (charge 784, 3 OOM kills), puis
    l'audit servi par `bonsai-2:9b`, car le plafond Astra de la Workstation (100) était
    épuisé ; il est relevé à 120 depuis le 23/12, et nabla-compose#732 coupe ce repli.
  - **20/12** : TrueNAS sans métrique de 20:50 à 21:42 (charge 259, 1 OOM kill) ; aucune
    requête de l'audit n'a atteint la Workstation, ni aucune dépense de la clé coder.
  - **19 et 21/12** : aucune saturation, mais un appel bloqué avant le relais : aucune
    requête à la Workstation le 19/12 (job encore déployé sur claude-sonnet-5-5, aucune
    dépense), 20 min de silence après 21:34 le 21/12 ; cause côté Gateway ou LiteLLM TrueNAS
    non vérifiée sans leurs journaux.
- **Pas de Claude pour la devbox (propriétaire, 23/12)** : aucun job ni l'allowlist
  `litellm-coder` ne proposent de modèle Claude (`test_devbox_never_runs_on_claude`) ;
  la porte workstation `pass-gate.sh` confie ses passes à OpenHands, sans Claude non plus.
- **`LiteLLMRouteBudgetExhausted` surévalué (22-23/12)** : LiteLLM TrueNAS compte au prix
  d'Astra les réponses que la Workstation a servies par `bonsai-2:9b`. Le 22/12, 6,55 USD
  d'« Astra » ont été comptés pour la seule fenêtre de l'audit, alors que la dépense réelle
  côté Workstation était de 100,10 sur 120. Avec `disable_fallbacks` (nabla-compose#732),
  le relais échoue au lieu de servir un modèle local : les deux comptes se rejoignent. La
  garde de route du pré-triage, qui lit ce compte, reste prudente jusqu'à la sortie des
  21-22/12 de la fenêtre de 7 jours, vers le 29/12.

## Rollback

```bash
CODER_TELEGRAM_GROUP_ID=-100XXXXXXXXXX just truenas-rollback-coder
```

Supprime l'agent `coder` (avec ses sessions et son espace local), son
fournisseur, sa SecretRef, son droit au modèle et le groupe Telegram, puis
arrête la devbox. Arrêter ensuite l'App `openclaw-devbox` dans l'UI. Les
datasets, les clés et les branches poussées sont conservés ; `main`, `cron`, le
heartbeat et les canaux ne changent pas.

## Preuves de cette préparation (10 novembre 2026)

- `openclaw config validate` (2026.10.7) : seed valide ;
  `sandbox explain --agent coder` : `all/ssh/session`, `elevated=false`.
- E2E local avec OpenClaw 2026.10.7, un sshd configuré comme la devbox et un
  modèle simulé : `exec` exécuté en UID 1001 avec le proxy, `write` puis
  relecture par SSH, `read /etc/passwd` refusé ; la clé LiteLLM est bien lue
  par la SecretRef `file` (aucune variable d'environnement). Le modèle ne
  reçoit en direct que `exec`, `process`, `read`, `ls`, `write`, `edit` et
  `apply_patch`, plus les contrôles Tool Search ; `sessions_send` et
  `view_image` restent introuvables même par `tool_call`.
- Squid 6 non-root avec `allowed-domains.txt` : GitHub et PyPI tunnelés ;
  `example.com`, `github.com.evil.example`, `140.82.112.3`, `[::1]`,
  `192.168.1.1`, `localhost`, HTTP en clair et port 8443 refusés.
- sshd non-root : PTY (devpts `gid=5` comme Docker), redirection de port
  refusée, mauvaise clé refusée.
- `truenas-deploy-coder` (plan, refus sans approbation, `--apply` complet puis
  relance), `truenas-bootstrap-coder`, `truenas-apply-coder` (idempotent) et
  `truenas-rollback-coder` exécutés contre un faux TrueNAS (CLI OpenClaw réel,
  squid réel).
- Non vérifié ici : build des images (registres inaccessibles depuis
  l'environnement de préparation), `secrets reload` sur un Gateway vivant,
  exécution réelle sur TrueNAS et appel réel à `gpt-4.1`.
