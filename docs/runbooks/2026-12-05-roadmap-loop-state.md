# État de la boucle de roadmap — 05/12/2026

Mode sprint (`nabla-roadmap-loop`), demandé par le propriétaire le 05/12 vers
23:20. Premier lot : `chore/roadmap-20261205` depuis `be233ce` (#58), PR #60,
fusionnée le 05/12 à 23:48 au SHA `ec406f4`. Suite (correctif de recette de
l'audit) : `fix/coder-audit-content-reason-20261206` depuis `1b83dec`.

## Périmètre de cette session

| Dépôt | Écrivain | Raison |
|---|---|---|
| `nabla-openclaw` | cette session | aucune autre session n'y écrit |
| `nabla-compose` | session IAM (PR #530, `chore/roadmap-20261205`) | un seul auteur pour le portfolio : la preuve H12 de cette session lui est transmise |
| `fastapi-sample` | session « Sample status services » (PR #506 à #508) | rien ici |
| `nabla-yubikey`, `nabla-compose` H11 | sessions factory (PR #10, #529) | rien ici |

## Passe 1 (05/12, 23:20-)

| Item | Statut | Preuve ou blocage |
|---|---|---|
| Tests du master `be233ce` | `TESTED` | `just test` : 244 tests Python OK (8 skipped), node OK |
| PT-01, #56 à #58 sur la devbox | `DEPLOYED` `ec406f4` (23:54) | d'abord refusé (`DEVBOX_REPROVISIONNEMENT_INTERDIT`, `legacy_provisioning=false`, SF-04), puis déployé sur autorisation du propriétaire (voir plus bas). Avant : pass-triage de #55 (`d0b8038c…`, 15:21). Recette : passes de 08:00 |
| Passes roadmap sur Claude (#55, nabla-compose#515) | `ACCEPTED` sur le coût | `LiteLLM_SpendLogs`, clé `openclaw-coder` : créneau 17:00 à 0,84 USD (58 appels, 90 % en cache), 20:00 à 0,86 USD (65, 91 %), 23:00 partiel à 0,55 USD (87 %). Environ 0,15 USD par passe, 31 USD sur 7 jours pour un plafond de 50 USD |
| Passe fastapi-sample de 23:12 | échec runtime, pas de code | `ECONNREFUSED` vers LiteLLM de 23:15 à 23:16 : conteneur `litellm` redémarré à 23:14 par une autre session (#520/#533) |
| P0 audit sécurité | `DEPLOYED` `080a61d` (23:53) | runs du 03/12 et du 05/12 réservés par `prepare`, jamais remplis : l'outil `write` est limité à l'espace de session. `finish --from audit` déplace les fichiers écrits dans l'espace ; 10 tests OK. Recette du 06/12 00:00 (nabla-compose, gpt-4.1, 159 s) : les six fichiers arrivent dans le run, une première, puis la validation refuse une unité `planned` ; l'agent ne voit que `AUDIT_STATE_OR_VALIDATION_FAILED` et ses fichiers sont déjà hors de son espace. `e99c838` (raison fixe `AUDIT_CONTENT_INVALID`, recopie à chaque finish, `audit/` vidé après scellement, 246 tests OK) **DEPLOYED** à 00:05 (runner `6579c9997a992411`). Recette : run du 07/12 00:00 |
| Amélioration quotidienne fastapi-sample | 3 échecs consécutifs | 05/12 00:45 : gpt-4.1 cherche un outil `skills_read` inexistant. Le message de #56 (lecture par `read`) est `DEPLOYED` à 23:55. Run du 06/12 00:45 **ACCEPTED** : `ok` en 194 s, PR fastapi-sample#509 publiée |
| Heartbeat `main` de 22:32 | erreur isolée | `worker task timed out` à 60 s (gpt-4.1-mini), `consecutiveErrors` 1 ; celui de 23:32 est `skipped` (heures calmes après 23:00), contrôle au premier de 07:00 |
| H12 nabla-compose (#520) | `DEPLOYED`, refus de périmètre `ACCEPTED` pour la clé coder | `/key/info` : 90 USD / 7 j, groupe `code` ; `legal` et `uncensored` en 403, `coder-small` en 200. Transmis à la session IAM pour #530 |

## Passe 2 (06/12, 00:52-)

Branche `chore/roadmap-pass2-20261206` depuis `6b7589e` (#61 fusionnée), PR #62.

| Item | Statut | Preuve ou blocage |
|---|---|---|
| GOOGLE-01, lecteur et skill `main` de #59 | `DEPLOYED` `6b7589e` (06/12 00:55) | `NABLA_RUNTIME_CHANGE_APPROVED=yes just truenas-apply-google-workspace` : `GOOGLE_WORKSPACE_INSTALLED`, sans redémarrage ni modification de config ou de crons |
| GOOGLE-01, sonde Gmail | `ACCEPTED` | `just workstation-google-check` : `gmail=verified` |
| GOOGLE-01, sonde Calendar | `ACCEPTED` (06/12 01:02) : #62 fusionnée (`eedf134`), lecteur remplacé à 01:01 (`8d4c36a4…`), sonde `PASS` | `google_unverified` : gog v0.33.0 répond `unknown flag --timezone` (stderr expurgé, aucun contenu d'agenda). Sans l'option, JSON conforme (`events`, `nextPageToken`). L'apply refusait aussi de remplacer le lecteur installé : remplacement limité à la version revue `67a7cb42…` |
| GOOGLE-01, UI depuis la Workstation | `ACCEPTED` (06/12 vers 01:10) | tunnel actif, `/healthz` 200 ; le propriétaire se connecte avec le jeton copié de `gateway.env` sans l'afficher. Le jeton de `openclaw gateway auth-token --show` (profil local de l'ancien Gateway) était refusé : piège documenté dans `docs/google-workspace.md` |
| Canal WhatsApp, `/readyz` en 503 | bloqué, nouvel appairage à faire par le propriétaire | constaté par le tunnel de la recette UI (06/12 01:04) : `/readyz` `{"ready":false,"failing":["whatsapp"]}`, Telegram prêt. Le 01/12 à 01:14, WhatsApp coupe (503) puis refuse 12 reprises en 405 : arrêt terminal, plus de relance automatique depuis 5 jours. Relance du seul canal par rechargement à chaud (`channels.whatsapp.enabled` false puis true, valeur finale inchangée, sans redémarrage) à 01:06 : toujours 405. Le réappairage du propriétaire (01:13) échoue avant le QR (« Connection Failure ») : ce n'est pas la session. **Cause trouvée** : depuis le 01/12 vers 01:12 UTC, WhatsApp refuse en 405 la révision WhatsApp Web que renvoie `fetchLatestBaileysVersion()` de Baileys 7.0.0-rc14 (`2.3000.1043857760`), appelée par le plugin `@openclaw/whatsapp` 2026.10.7 (`dist/.setup/session.runtime-*.mjs`). Baileys #2943, OpenClaw #209690 ; correctif OpenClaw #209693 (`fetchLatestWaWebVersion()`), présent à partir de 2026.12.1, pas en 2026.10.7. Toutes les versions d'OpenClaw restent sur Baileys rc14 (avis de sécurité Baileys 7.0.2 non couvert) |
| SF-03 benchmark | laissé aux sessions factory | il faut un moteur candidat exécuté (OpenHands ou Fabro) et un vérificateur indépendant (nabla-yubikey#10, nabla-compose#529) |
| Vercel P0-7 à P0-9, jeton Slack | bloqués, inchangés | export manuel du tableau de bord Usage (Hobby) ; jeton à régénérer par le propriétaire |
| PT-01, audit, amélioration quotidienne | recettes à venir | passes de 08:00, audit du 07/12 00:00 ; amélioration quotidienne déjà `ACCEPTED` (06/12 00:45) |

Signal du hook `betterleaks` à 00:57 sur `sed -n 1,70p scripts/heartbeat/google-workspace.mjs` : la sortie était du code source (nom de variable lisant le fichier du trousseau), aucune valeur de secret affichée ; rotation laissée à la décision du propriétaire.

## Déploiement de maintenance (05/12, 23:53-23:56)

Le propriétaire autorise le déploiement de maintenance de la devbox le 05/12
vers 23:50, en réponse à la question parquée de cette passe. La garde reste
dans Git (`legacy_provisioning=false` sur `master` et sur cette branche) :

1. clone `--shared` du SHA exact `ec406f4` dans le scratchpad, sous `umask 022` ;
2. drapeau levé dans ce clone seulement, jamais commité ;
3. aucun job en cours (`running=[]`, la passe nabla-yubikey de 23:48 était finie) ;
4. `apply-cron-truenas.sh security-audit-daily` à 23:53, `apply-truenas.sh`
   à 23:54, `apply-cron-truenas.sh all` à 23:55, sans redémarrage du Gateway ;
5. clone supprimé à 23:57. Même procédure le 06/12 à 00:05 pour le seul job d'audit, depuis `e99c838`.

| Contrôle | Résultat |
|---|---|
| `pass-triage` de la devbox | `6d7557f236047580`, identique au dépôt (#58) |
| skill `nabla-roadmap-pass`, `AGENTS.md` du coder | `54b684aa45b96d1e`, `04fb6d6d50be3fee`, identiques |
| runner d'audit | `7ab1c040212de54f`, identique (`finish --from`) |
| config Gateway | dry run validé (7 mises à jour, « No change »), `config validate` et `secrets reload` OK, sandbox `all/ssh/session`, `elevated=false` |
| jobs | 8 jobs coder, aucun doublon, chaque message identique à sa source, modèles inchangés |

Rollback : redéployer `be233ce` de la même façon (le pass-triage de #55 n'est
plus la référence) ou, pour l'audit seul, revenir au runner de `be233ce`.

## Montée du Gateway en 2026.12.3 (06/12, 01:20-)

Demandée par le propriétaire (« Gateway en 2026.12.3 ») pour le 405 WhatsApp :
le correctif #209693 (`fetchLatestWaWebVersion()`) est livré à partir de 2026.12.1.

| Élément | Valeur ou preuve |
|---|---|
| Image | `ghcr.io/openclaw/openclaw:2026.12.3@sha256:616206e4…b45c`, provenance SLSA BuildKit : run Actions `47449300188` d'openclaw/openclaw, commit `c690870` = tag `v2026.12.3` |
| Test sur clone | snapshot `cpool/openclaw@pre-openclaw-2026.12.3` (01:29) cloné en `cpool/openclaw-upgrade-test`, `doctor --fix --non-interactive` sans réseau : bases migrées (état partagé schéma 41), heartbeat converti en job `heartbeat-main` (toutes les heures, 07:00-23:00 Europe/Paris, `litellm-main/gpt-4.1-mini`, session isolée, contexte léger, livraison `owner`, `NO_REPLY`, scratch de `policies/HEARTBEAT.md` conservé) ; config : `agents.defaults.heartbeat` retiré, `skill_library` ajouté au `deny` du coder. Sans réseau, le doctor attend ensuite à « plugin metadata completion » (arrêté) : les plugins convergent après la readiness, avec le réseau de production |
| Livraison du heartbeat | la déduplication propre au heartbeat disparaît ; sans effet ici : le collecteur ne signale que les anomalies nouvelles ou résolues et la réponse `NO_REPLY` reste silencieuse |
| `/tmp` | la capture des sources de plugin exige 512 Mio libres : le tmpfs du compose fait 1 Gio (le test à 512 Mio échouait pour WhatsApp) |

Dépôt : image et digest (compose, contrat), seed sans `agents.defaults.heartbeat`
(2026.12 refuse de démarrer avec ce réglage retiré), `skill_library` interdit au coder
(sinon `scripts/coder/apply-truenas.sh` le retirerait), `just truenas-apply-heartbeat`
contrôle le job `heartbeat-main` contre `required_settings` au lieu de `config set`.
Le client CLI de la Workstation et l'ancien Gateway (rollback) restent en 2026.10.7.

Plan de bascule :

1. `just truenas-restart-gateway` (lecture seule) : `free`, aucun job dans les 5 min ;
2. snapshot frais `cpool/openclaw@pre-2026.12.3-cutover` ;
3. sous-module TrueNAS `apps/openclaw` détaché sur le SHA de la PR, en `albandrieu`
   (`cron.sh` ignore les sous-modules : le checkout continue de se mettre à jour) ;
4. App arrêtée, `openclaw doctor --fix --non-interactive` de l'image 2026.12.3 sur l'état,
   **avec réseau** et les deux fichiers d'environnement (35 min le 06/12), puis démarrage de l'App ;
5. contrôles : `/readyz`, Telegram, WhatsApp (convergence du plugin, reconnexion ou
   nouvel appairage par le propriétaire), jobs (`cron list`), `sandbox explain --agent coder`,
   sonde Google, `just truenas-apply-heartbeat`.

Rollback : arrêter l'App, `zfs rollback -r cpool/openclaw@pre-2026.12.3-cutover`
(un Gateway 2026.10.7 ne lit pas l'état migré), sous-module sur `ee31ccbb`, redéployer.

### Bascule (06/12, 01:55-02:55)

| Étape | Résultat |
|---|---|
| Fenêtre | `free`, prochain job `heartbeat-main` dans 37 min (heures calmes) |
| Snapshots | `cpool/openclaw@pre-2026.12.3-cutover` (01:55, à chaud) et `@pre-2026.12.3-stopped` (01:56, App arrêtée) |
| Sous-module TrueNAS | `apps/openclaw` détaché sur `d0707aa` (PR #64), en `albandrieu` |
| Premier démarrage | **échec** : le boot ne migre pas. Sortie 78 en boucle (6 redémarrages en 15 min), « agent database … requires writable startup admission … run openclaw doctor --fix ». App arrêtée à 02:12 |
| `doctor --fix` en production | 02:12-02:47, réseau et fichiers d'environnement de l'App, `/tmp` 1 Gio : sauvegardes `*.pre-startup-migration-7eef85ff….bak` des quatre bases, heartbeat retiré vers `heartbeat-main`, plugin `whatsapp` mis à jour de 2026.10.7 à 2026.12.3, « Doctor complete » |
| Démarrage | `healthy` en 70 s (02:50) ; `/readyz` 200, `failing: []` à 02:52 |
| WhatsApp | **reconnecté sans nouvel appairage** : un 405 au premier essai (02:51:37), reprise 1/12 réussie, écoute à 02:51:41, messages entrants filtrés par l'allowlist comme prévu. `connected`, `linked`, `healthy` |
| Telegram | `connected`, aucune erreur |
| Jobs | 12 jobs présents, aucun en cours ; `heartbeat-main` accepté par `heartbeat-job.mjs` sur le JSON réel |
| Heartbeat | sans plafond d'outils, le job restait sous l'ancienne politique d'expéditeur (avertissement du doctor) : `just truenas-apply-heartbeat` le passe à `exec,process`, `scheduledToolPolicy` `trusted` |
| Coder | `config validate` OK ; `sandbox explain` : `all/ssh/session`, `elevated=false` ; 2026.12 ajoute `view_image` aux outils du sandbox |
| Google | `just workstation-google-check` : `PASS` (Gmail et Calendar `verified`) |

Constats du doctor, sans action à cette bascule :

- `security-audit-daily` : 6 erreurs consécutives, déjà connues (recette du correctif le 07/12 à 00:00) ;
- `nabla-compose-infra-referee` perd `sessions_yield` en run planifié : aucun message de job ne l'utilise ;
- `channels.slack.appToken`/`botToken` en clair dans `openclaw.json` : migration en SecretRef à décider par le propriétaire ;
- bind `lan` dans le conteneur : publication limitée à `127.0.0.1:18789` par le compose.

Statut : `DEPLOYED` (`d0707aa`, 02:50). `ACCEPTED` WhatsApp (connexion et réception).

Observé le 07/12 à 19:05 (`cron list`, champs d'état seulement) : `heartbeat-main`
`ok`, 0 erreur, dernier run 18:53 (non délivré : rien à signaler) ;
`morning-briefing` 08:00 `ok` délivré ; les cinq passes roadmap 17:00-17:48 et
`daily-tech-news-digest` `ok`. **`security-audit-daily` reste en échec** au run de
recette du 07/12 00:00 (7 erreurs consécutives) : « worker task timed out » après
623 s, sous le plafond du job (1 500 s). Ce n'est pas un réglage : à 00:07-00:10
les journaux montrent des transactions SQLite tenues 17,8 s, des blocages du
thread principal et l'archivage des transcripts en échec, pic de contention
de 00-01 h (snapshots récursifs de cpool). Le job passe à 21:30 (07/12 20:00,
`openclaw cron edit`, horaire seul ; rollback `--cron "0 0 * * *"`) ; recette au
run de 21:30, le 07/12 n'étant pas encore réservé (fastapi-sample). Observé à 21:30:48 :
statut `ok`, 22 s, livré, mais aucune écriture sous `/home/coder/security-audit-skill`
depuis 21:00 : gpt-4.1 n'a pas exécuté le runner et a rendu un résumé inventé (dépôt
nabla-compose, six unités, `summary.json` scellé). Faux positif, item toujours ouvert.
Les snapshots `pre-*2026.12.3*` sont conservés jusqu'à cette recette ; le clone de test est supprimé.

## Pilote OpenHands sur Talos (SF-05, 06-07/12)

Demande du propriétaire : continuer la roadmap et migrer vers OpenHands sur le
Kubernetes Talos du TrueNAS, en y connectant les workers TrueNAS et Workstation.
Réalisé dans nabla-compose (H11), branche `feat/openhands-talos-20261206` :

- workers TrueNAS `taloswk01`/`taloswk02` démarrés et Ready (Talos 1.13.9) ;
- canvas OpenHands sur `taloswk01` (volume Talos dédié, PV local Retain), worker
  agent-server sur `taloswk02`, deny-all vérifié, clés générées sans affichage ;
- worker Workstation `taloswkws` : nocloud + macvtap `CODED`, apply bloqué par
  l'état OpenTofu (Garage, session Vaultwarden verrouillée).

Statut : `DEPLOYED` (pilote sans LLM ni GitHub), `ACCEPTED` `NOT_RUN`. Le Gateway
OpenClaw et ses jobs restent la seule factory active : aucun job déplacé.

## Passe locale du 11/12

| item | classe | blocage | réception |
|---|---|---|---|
| 10 | DÉCISION | étape 10 vit dans nabla-compose (autre rédacteur) : 2e lot de retrait des scripts `scripts/workstation/` après audit des consommateurs ([runbook opérateur](../operator-pending.md#5-étape-10--retirer-les-scripts-workstation-de-compose)) | lot de retrait choisi par le propriétaire dans nabla-compose |
