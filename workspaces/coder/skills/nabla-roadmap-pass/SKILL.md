---
name: nabla-roadmap-pass
description: Passe horaire (24 min max) sur un dépôt de l'agent (nabla-compose, fastapi-sample, nabla-site-alban, nabla-site-bababou, nabla-yubikey) depuis la devbox. Vérifier l'état des services, réparer d'abord les PR ouvertes (retard sur master, conflits, CI rouge) et la CI de master, puis refactorer, améliorer la performance et stabiliser le code avec une mesure, puis réconcilier la roadmap avec master (une fois par jour) et implémenter un par un les items de roadmap faisables hors ligne ; consolider la roadmap en trois boucles seulement après un commit de code, et regrouper les blocages et les questions à la fin. Lancée par les jobs planifiés `<repo>-roadmap-pass`.
---

# Passe de roadmap d'un dépôt

Le message du job nomme le dépôt `<repo>`. Ce tableau donne sa skill de
préparation, ses sources de roadmap (par priorité) et sa porte hors ligne :

| Dépôt | Skill | Sources de roadmap | Porte hors ligne |
|---|---|---|---|
| `nabla-compose` | `nabla-compose-dev` | `docs/roadmap-portfolio.md`, `docs/roadmap.md` | `export AGENT_EXECUTION_MODE=offline && uv sync --frozen && just offline` |
| `fastapi-sample` | `fastapi-sample-dev` | `docs/engineering-roadmap.md`, `docs/homelab-security-roadmap.md` | `uv sync --frozen && just test-local-first` |
| `nabla-site-alban` | `nabla-site-dev` | `docs/quality-roadmap.md`, `docs/homelab-roadmap.md`, `docs/stripe-hardening-roadmap.md` | `npm ci --no-fund && npm run lint && npm run typecheck && npm run test:unit` |
| `nabla-site-bababou` | `nabla-site-dev` | `docs/roadmap.md`, `docs/engineering-roadmap.md` | `npm ci --no-fund && npx next typegen && npm run lint && npm run typecheck && npm run test:unit` |
| `nabla-yubikey` | `nabla-yubikey-dev` | `docs/roadmap.md`, `docs/roadmap-workstation-yubikey.md`, `docs/roadmap-vault-pki.md`, `docs/workstation-yubikey-gpg-vault-roadmap.md` | `export AGENT_EXECUTION_MODE=offline && just test` |

L'outil `read` part de la racine de l'espace de travail, pas du clone : lis
`<repo>/docs/roadmap.md`, et `gate.log`, jamais `../gate.log` (01/12 :
nabla-site-bababou a lu `docs/roadmap.md`, fastapi-sample `../gate.log`, et
les deux passes ont fini sur « Read failed »). Un `read` en échec n'arrête
jamais la passe : corrige le chemin et continue.

Une source absente n'est pas une erreur : passe à la suivante. Le dernier
`docs/runbooks/*roadmap*.md` du dépôt, s'il existe, est l'état de la passe
précédente.

## Directive du propriétaire (texte d'origine)

> Une fois les services tous fonctionnel, reprendre la roadmap et implemente
> la et iter sur chaque item jusqu'à avoir fait l'ensemble. Si tu es bloqué
> pose tes questions une fois la roadmap entière faite. A la fin de la roadmap
> consolide la et recommandations la boucle trois fois puis pose moi les
> questions qu'il reste.

Ordre fixé par le propriétaire (23/11) : **corriger les PR** (retard sur
`master`, conflits) **et la CI**, **puis refactorer, améliorer la
performance et stabiliser** le comportement, **puis itérer sur la roadmap**
et en implémenter les items. Une passe qui ne fait que consolider la roadmap
est une passe ratée.

Sur la devbox, cela devient les étapes 1 à 7 ci-dessous. La devbox est hors
ligne (`AGENT_EXECUTION_MODE=offline`, proxy limité à GitHub, PyPI, npm,
FastAPI Cloud, aux sites publics et, en lecture seule, à Prometheus et FastAPI
Sample sur TrueNAS) : elle ne voit ni le reste du LAN, ni pfSense, ni Talos,
ni Vaultwarden, ni Cloudflare. Toutes les règles de ton `AGENTS.md` et de la
skill du dépôt (tableau ci-dessus) restent applicables, y compris ses
interdits propres.

### Réservé à la Workstation : ne le demande jamais

`tofu`/`terragrunt` `apply`, Cloudflare, secrets et Vaultwarden, déploiement
ou redémarrage d'une App, `just *-apply`, `truenas-*`, SSH vers un hôte : seul
le propriétaire les lance, depuis sa Workstation. Un item qui en dépend est
`RUNTIME` : parque-le avec la commande exacte, **sans** question. Ne pose pas
non plus de question sur le déroulé de cette skill : elle y répond.

## 0. Reprendre là où la passe précédente s'est arrêtée

Prépare le clone avec la skill du dépôt (section 1), puis :

```bash
cd <repo> && gh pr list --state open --json number,headRefName,url --jq '.[] | select(.headRefName | startswith("openclaw/roadmap-pass")) | [.number, .headRefName, .url] | @tsv'
```

- Une PR sort : `git fetch origin <branche> master && git switch <branche>`,
  puis `git merge origin/master` (conflits résolus, porte hors ligne) et
  continue dessus (nouveaux commits, jamais de `--force`).
- Sinon : `git switch -c openclaw/roadmap-pass-<AAAAMMJJ> origin/master`.

Lis le dernier `docs/runbooks/*roadmap*.md` : ses items parqués ne se
retentent pas sans fait nouveau.

## 1. Porte « services fonctionnels »

**Services TrueNAS** : le heartbeat du Gateway (toutes les 30 min) dépose
dans ton espace de travail `status/homelab-health.json` : sondes Gatus en
échec, alertes Prometheus, conteneurs en panne, LiteLLM, et le budget de ta
clé LiteLLM (`coder_budget` : dépense, plafond, remise à zéro). Lis-le à la
racine de l'espace de travail (pas dans le clone) :

```bash
python3 -c 'import json;d=json.load(open("status/homelab-health.json"));print(d["generated_at"],d["counts"],d.get("coder_budget"));[print(a["sev"],a["text"]) for a in d["anomalies"][:15]]'
```

Fichier absent, ou `generated_at` vieux de plus de 2 h : état `STALE`, jamais
`PASS`, et **jamais bloquant**. Note-le en une ligne, appuie-toi sur les
sondes en direct ci-dessous et continue la passe : les étapes 2 à 7 portent
sur le code (28/11 : les passes de 08:00 se sont arrêtées à l'étape 1 sur un
fichier vieux de 10 h, le heartbeat ayant échoué).

**En direct sur TrueNAS** (HTTP en `GET`, lecture seule ; Gatus, POST et tout
autre chemin ou port du LAN sont refusés par le proxy, c'est voulu) :

```bash
curl -s 'http://172.17.0.24:9090/api/v1/query?query=up==0' | python3 -c 'import json,sys;[print("DOWN",r["metric"].get("job"),r["metric"].get("instance")) for r in json.load(sys.stdin)["data"]["result"]]'
curl -s http://172.17.0.24:9090/api/v1/alerts | python3 -c 'import json,sys;[print(a["labels"].get("severity"),a["labels"]["alertname"],a["labels"].get("job","")) for a in json.load(sys.stdin)["data"]["alerts"] if a["state"]=="firing"]'
curl -s http://172.17.0.24:8091/v2/version
curl -s http://172.17.0.24:8091/api/ui/services | python3 -c 'import json,sys,collections;d=json.load(sys.stdin);print(d.get("boardState"),collections.Counter(s.get("state") for s in d.get("services",[])))'
```

Prometheus n'accepte que `query`, `query_range`, `series`, `labels`,
`label/<nom>/values`, `alerts`, `rules`, `targets` et `metadata` ; les routes
de diagnostic de FastAPI (`/readyz`, `/api/health-board`…) répondent `401`
sans clé, c'est normal.

**FastAPI Sample sur FastAPI Cloud** (seule instance joignable) :

```bash
curl -s -o /dev/null -w '%{http_code}\n' https://fastapi-sample.fastapicloud.dev/livez
curl -s https://fastapi-sample.fastapicloud.dev/v2/version
curl -s https://fastapi-sample.fastapicloud.dev/api/ui/services | python3 -c 'import json,sys,collections;d=json.load(sys.stdin);print(d.get("boardState"),collections.Counter(s.get("state") for s in d.get("services",[])))'
```

`build_revision` à `null` sur Cloud est normal ; `boardState=stale` aussi
(lecture passive du cache). Cloud ne voit pas le LAN : la plupart des services
y sont `unknown`, la référence pour TrueNAS reste `status/homelab-health.json`.

**Pannes transmises par le référent infra** (`nabla-compose` seulement) :
un `sessions_send` à la session persistante `agent:coder:nabla-compose-infra`
(skill `nabla-infra-referee`, `timeoutSeconds: 300`) de
`[skills/nabla-infra-referee/SKILL.md] INFRA_EN_ATTENTE?` ; chaque ligne
`INFRA` est une anomalie de service confirmée par le job
`fastapi-sample-daily-improvement` ou une alerte transmise par une autre passe
avec son analyse (`analyse=`), traitée comme ci-dessous. Aucun autre
envoi : le référent ne répond qu'à ces formats. Pour `fastapi-sample`, la
justesse des sondes est le travail de ce job quotidien, pas de la passe :
la passe s'en tient à sa roadmap.

**Code** :

```bash
cd <repo> && gh run list --branch master --limit 30 --json workflowName,conclusion,databaseId,headSha | python3 -c 'import json,sys;r={};[r.setdefault(x["workflowName"],x) for x in json.load(sys.stdin)];[print("CI_ROUGE",k,v["databaseId"],v["headSha"][:7]) for k,v in r.items() if v["conclusion"] in ("failure","startup_failure","timed_out")]'
cd <repo> && for id in $(gh run list --branch master --limit 30 --json workflowName,conclusion,databaseId --jq 'group_by(.workflowName)[] | max_by(.databaseId) | select(.conclusion=="failure" or .conclusion=="timed_out" or .conclusion=="startup_failure") | .databaseId'); do gh run view "$id" --log-failed | cut -f3 | grep -m3 -E '^.{29}(FAILED |not ok )' | cut -c30-220 | sed "s/^/TEST_ROUGE $id /"; done
cd <repo> 2>/dev/null || test -d .git || exit 1; echo "gate_start=$(date +%T)" > ../gate.log && (<porte hors ligne du tableau>) >> ../gate.log 2>&1; echo "gate_exit=$?" >> ../gate.log; tail -n 3 ../gate.log
```

Garde les parenthèses autour de la porte : sans elles, seule sa dernière
commande écrit dans le log (28/11 : nabla-site-alban et fastapi-sample ont
abandonné sur un `gate.log` absent pendant `npm ci` et `uv sync`). Un log
réduit à `gate_start=` signifie que la porte tourne encore : continue
d'attendre. Le début `cd <repo> 2>/dev/null || test -d .git || exit 1;` marche
depuis la racine de l'espace de travail comme depuis le clone : `../gate.log`
reste le même fichier (29/11 17:25 : nabla-site-alban, `can't cd` sans
`workdir`, passe abandonnée).

Une ligne `TEST_ROUGE` est un test du dépôt en échec sur `master` (première
ligne du tableau de l'étape 2) : c'est l'item de la passe, **même si ta
porte hors ligne est verte**, car elle ne lance qu'une partie des tests
(05/12 11:53 : fastapi-sample, `master` rouge sur
`test_active_roadmap_is_short_acceptance_backlog_not_legacy_history`,
`docs/engineering-roadmap.md` à 17 569 octets pour 16 000 permis ; porte
verte, passe conclue `NO_REPLY`). Reproduis-le avec
`timeout 110 uv run pytest -q <fichier>::<test>` (ou son équivalent `node
--test`), corrige-le par un commit sur ta branche de passe, puis la porte.

Chaque porte hors ligne de cette skill se lance ainsi, avec `exec` et
`yieldMs: 120000`, son maximum. Elle dure souvent plus (`uv sync`, `npm ci`) :
si `exec` rend un identifiant de session, elle continue en arrière-plan.
Attends-la avec cette commande, elle aussi en `yieldMs: 120000`, relancée tant
que `gate_exit=` n'apparaît pas, 6 fois au plus (27/11 : fastapi-sample
rendait la main sur « je poursuivrai » pendant `uv sync`) :

```bash
cd <repo> 2>/dev/null || test -d .git || exit 1; timeout 110 sh -c 'until grep -q "^gate_exit=" ../gate.log; do sleep 5; done'; if grep -q "^gate_exit=" ../gate.log; then tail -n 3 ../gate.log; else echo gate_wait >> ../gate.log; echo "GATE_EN_COURS attente $(grep -c "^gate_wait$" ../gate.log)/6 : la porte tourne encore, relance cette même commande"; fi
```

`gate_exit=0` vaut `PASS` ; un autre code vaut `FAIL`, avec la ligne d'erreur
de `../gate.log`. `GATE_EN_COURS` n'est ni un échec ni un résultat : relance
la même commande. `NOT_RUN` (délai) seulement après
`attente 6/6` (05/12 11:17 : fastapi-sample a conclu `NOT_RUN` après une
seule attente, sa porte a fini 22 s plus tard avec `gate_exit=0` ; elle dure
environ 4 min 15 sur la devbox).

Une porte qui échoue avant tout test sur un outil introuvable (`Failed to
spawn`, `No such file or directory`, `command not found`) vient de
l'environnement, pas du code : lance `cd <repo> && test -L .venv && rm .venv`
(retire le lien vers l'environnement persistant, pas l'environnement), relance
la porte une fois et continue la passe sur ce résultat ; note `ENV_CASSÉ` et
la ligne d'erreur dans les blocages (05/12 12:34 : fastapi-sample, `Failed to
spawn: pytest`, passe arrêtée sans commit ni correction du `TEST_ROUGE`).

Avant ton premier changement, `just offline` affiche `files=0` sur
nabla-compose : c'est `NOT_RUN`, pas `PASS`.

Une anomalie de service que le code de `<repo>` explique devient l'item
`CODE` prioritaire de la passe. Chaque alerte `firing` (`Alerte <Nom>` du
fichier de santé ou de `/api/v1/alerts`) reçoit une analyse avant toute
conclusion (29/11 : `SentryTaskbrokerConsumerMissing` critique toute la
journée, aucune passe ne l'a traitée) :

```bash
curl -s http://172.17.0.24:9090/api/v1/rules | python3 -c 'import json,sys;[print(r["name"],r.get("duration"),r["query"]) for g in json.load(sys.stdin)["data"]["groups"] for r in g["rules"] if r["name"]=="<Nom>"]'
s=$(date -d '-24 hours' +%s); curl -s "http://172.17.0.24:9090/api/v1/query_range?query=ALERTS%7Balertname%3D%22<Nom>%22%7D&start=$s&end=$(date +%s)&step=300" | python3 -c 'import json,sys,time;v=[float(p[0]) for r in json.load(sys.stdin)["data"]["result"] for p in r["values"]];print("depuis",time.strftime("%F %R",time.localtime(min(v))) if v and min(v)>'$s'+300 else "plus de 24 h")'
cd <repo> && git grep -n 'alert: <Nom>'
```

Interroge aussi la métrique de la règle (`query`) pour sa valeur actuelle.
L'analyse tient en quatre points : **depuis** (premier point de `ALERTS`),
**cause probable** (expression, valeur, configuration du service),
**correctif** (fichier qui le porte), **reprise** (commande runtime,
`RUNTIME`).

- Règle juste, cause runtime (App `STOPPED`, conteneur absent ou unhealthy,
  `midclt call app.query` ou `ALERTS` le montrent) : **aucun commit**, l'alerte
  est `RUNTIME` avec sa commande de reprise. Un test de contrat ajouté doit
  échouer sur `master` sans ton correctif (30/11 : nabla-compose#484 a ajouté
  `assertIn('for: 2m')`, déjà vrai, pendant que Sentry était arrêté).
- Règle trouvée dans ton clone : prépare le correctif en PR Draft
  (healthcheck, configuration, limite mémoire, seuil, runbook de reprise)
  avec son test de contrat ; la reprise sur TrueNAS reste `RUNTIME`, avec sa
  commande.
- Introuvable, sur un autre dépôt que nabla-compose : la règle et le service
  relèvent de nabla-compose. Transmets ton analyse au référent infra, pour
  une alerte `critical` par passe au plus : un `sessions_send` à
  `agent:coder:nabla-compose-infra` (`timeoutSeconds: 300`) de
  `[skills/nabla-infra-referee/SKILL.md] ALERTE_INFRA alerte=<Nom> depuis=<AAAA-MM-JJ HH:MM> cause=<une phrase> correctif=<fichier ou piste> demandeur=<repo>-roadmap-pass`.
  Une réponse `NOTÉ` ou `DÉJÀ` veut dire que la passe nabla-compose suivante
  la recevra par `INFRA_EN_ATTENTE?` ; toute autre réponse (`UNKNOWN`,
  `REFUS`, délai) se note telle quelle, sans nouvel envoi. Note l'alerte
  `RUNTIME` au compte rendu et reprends ta roadmap, sans question.

**Objectif de chaque passe : au moins un commit de code** aux étapes 2 à 4
(script, test, correctif ; une modification de roadmap ou de runbook seule ne
compte pas).

## 2. Corriger les PR ouvertes, puis la CI de `master` (≤ 6 min)

```bash
cd <repo> && gh pr list --state open --limit 20 --json number,title,author,headRefName,isCrossRepository,mergeable,mergeStateStatus,statusCheckRollup
```

Pour chaque PR (hors fork : `isCrossRepository` faux), classe-la, dans cet
ordre de priorité :

| État | Action |
|---|---|
| `mergeable: CONFLICTING` | réparer les conflits (ci-dessous) |
| un check `FAILURE`/`ERROR` | lire `gh run view <run-id> --log-failed`, reproduire avec la porte hors ligne, corriger (ci-dessous) |
| `mergeStateStatus: BEHIND`, sans conflit ni échec | la mettre à jour avec `master` (ci-dessous), porte hors ligne verte |
| verte et à jour | rien |

Réparer, au plus **2 PR par passe**, sans jamais pousser sur la branche de la
PR elle-même (ta propre branche `openclaw/roadmap-pass-*` est déjà à jour
depuis l'étape 0) :

```bash
cd <repo> && git fetch origin <headRefName> master
cd <repo> && git switch -c openclaw/fix-pr-<numéro>-<AAAAMMJJ> origin/<headRefName>
cd <repo> && git merge origin/master   # conflits : résous-les, puis la porte hors ligne
```

Commit (« fix: ... » en anglais), `git push -u origin HEAD`, puis
`gh pr create --draft --base <headRefName> --title "fix(pr-<numéro>): ..."` :
le propriétaire fusionne la correction dans sa branche s'il l'accepte. Une
PR `openclaw/fix-pr-<numéro>-*` déjà ouverte : continue dessus. Un échec
de CI qui demande un secret, un workflow ou un service : note-le, ne le
contourne pas (jamais de test désactivé ni de `skip`).

Puis la CI de `master` : pour chaque ligne `CI_ROUGE` de l'étape 1, lis
la cause avant de conclure :

```bash
cd <repo> && gh run view <databaseId> --log-failed | grep -E '##\[error\]|[Ee]rror:|command not found|not accessible|SC[0-9]{4}' | grep -v 'echo "' | cut -f3 | head -n 20
```

| Cause dans le journal | Action |
|---|---|
| test, lint, typage ou script du dépôt, y compris propre à un OS (macOS : bash 3.2, sans `mapfile`) | corrige-la par un commit sur ta branche de passe, avec un test qui l'empêche de revenir |
| un fichier de `.github/workflows/` (actionlint, zizmor) | tu ne l'édites pas : `DÉCISION` dans 🚧 Blocages, avec `fichier:ligne` et le diff proposé (10 lignes au plus) |
| permission ou secret (`Resource not accessible by integration`, HTTP 401/403, secret absent) | `DÉCISION` : nomme la permission ou le secret manquant et l'action du propriétaire ; jamais de relance |
| service externe ou déploiement (`Dependabot Updates`, `Production Smoke`, scan d'exposition) | `RUNTIME`, avec la ligne d'erreur |

(29/11 : trois CI de `master` rouges depuis la veille, qu'aucune passe n'a
lues : `mapfile` sous bash 3.2 sur fastapi-sample, SC2129 dans
`security-deep.yml` sur nabla-site-bababou, `Resource not accessible by
integration` dans `Semantic Release` sur nabla-site-alban.)

Une porte hors ligne en échec se répare de même, par un commit sur ta
branche de passe, avant toute autre chose. C'est l'item de la passe : tant
que la porte, ou une CI de la première ligne du tableau, est rouge, ni `✅`,
ni `NO_REPLY`, ni « aucun item traitable » (28/11 : nabla-site-bababou,
trois passes conclues sans commit sur une porte en échec `TS2304`).

## 3. Refactorer, accélérer, stabiliser (≤ 6 min)

Au plus un commit par axe, chacun **mesuré** avant et après dans cette passe
(sinon pas de commit) ; comportement inchangé, porte hors ligne verte :

| Axe | Cible | Mesure à citer |
|---|---|---|
| Refactor | duplication, fonction trop longue, code mort, dans le module que la roadmap ou les derniers commits touchent | lignes ou branches retirées, tests verts avant et après |
| Performance | test, script ou fonction lent du dépôt (`uv run pytest -q --durations=10`, `node --test` et ses durées) | durée avant et après (`/usr/bin/time -f %e`, `python3 -m timeit`) : gain d'au moins 10 % |
| Stabilité | test instable (3 exécutions), erreur non gérée, délai ou nouvelle tentative absents, `TODO`/`FIXME` de robustesse | test qui reproduit le défaut, en échec avant et vert après |

Sources de cibles, dans cet ordre : un test ou une gate en échec ; le module le
moins couvert (`timeout 110 uv run pytest -q --cov --cov-report=term-missing:skip-covered` ;
pour `fastapi-sample`, `--cov=nabla --cov-config=pyproject.toml`, son
`.coveragerc` ne rapporte que `hooks/` ; sites : `timeout 110 node --test
--experimental-test-coverage` ; `nabla-yubikey`, sans pytest : `cd <repo> && timeout 110 python3 -m
trace --count --summary --missing -C ../cover --module unittest discover -s
tests -p 'test_*.py' -q 2>&1 | grep -F "($PWD/" | grep -v /tests/ | sort -k2 -n | head`) ; `git grep -nE 'TODO|FIXME' -- '*.py' '*.ts' '*.sh'` ;
un avertissement de lint ou de dépréciation. Un axe sans commit cite la
commande lancée et pourquoi elle n'a rien donné. Les mesures de couverture
restent bornées par `timeout 110` et se lancent avec `exec` et
`yieldMs: 120000`, pour rendre la main avant ce délai :
une sortie 124 vaut `NOT_RUN` (délai), passe à la source suivante (30/11 :
nabla-site-alban à 22:26 et fastapi-sample à 23:13 ont fini leur tour pendant une couverture
lancée sans borne ; 01/12 23:36 : nabla-site-bababou, sans `yieldMs`, a
fini sur « je poursuivrai » au bout d'une minute).

## 4. Itérer sur la roadmap

Sources : celles du tableau, dans leur ordre, lues **dans le clone** (27/11 :
nabla-yubikey annonçait « aucun fichier roadmap trouvé » alors que ses quatre
sources existent) :

```bash
cd <repo> && ls -1 docs/*roadmap*.md
```

Liste vide dans le clone : l'étape est en `FAIL`, jamais « aucun item ».

**Réconcilier d'abord**, une fois par jour : sautée seulement si l'en-tête de
réconciliation de la première source porte déjà la date du jour. La roadmap
doit refléter `master` avant que tu choisisses un item (27/11 : fastapi-sample
restait réconciliée au 22/11 après 5 jours de PR fusionnées) :

```bash
cd <repo> && grep -n -m3 -i 'réconcili' <première source du tableau>
cd <repo> && gh pr list --state merged --search "merged:>=<AAAA-MM-JJ de cet en-tête>" --limit 50 --json number,title,mergedAt --jq '.[] | [.number, .mergedAt[:10], .title] | @tsv'
cd <repo> && git grep -n -i 'réconciliation mise à jour' -- tests/
```

Chaque PR fusionnée qui livre un item ouvert le fait passer à `CODED` avec
`#<numéro>` (jamais `DEPLOYED` ni `ACCEPTED`) ; un item livré qui n'est plus
ouvert nulle part rejoint « Travaux terminés ». Mets à jour la date (même
format) et le SHA de `master` de l'en-tête, ou ajoute en tête de la première
source `> Réconciliation mise à jour le <date> (master <sha>)` s'il n'y en a
pas. Un test qui fige cet en-tête (troisième commande) change dans le même
commit ; lance-le. Commit `docs(roadmap): reconcile with master <sha court>`.
Ce commit justifie la PR, mais ne remplace pas le commit de code de la passe.

Puis **liste** les
items ouverts (ni `DONE` ni `ACCEPTED`) : identifiant et titre des 10
premiers. « Aucun item traitable » sans cette liste est une passe ratée.
Pour chaque item, par priorité, classe-le :

| Classe | Critère | Action |
|---|---|---|
| `CODE` | faisable et testable hors ligne : script, test, doc, catalogue, Compose non déployé | l'implémenter |
| `RUNTIME` | exige un hôte, Docker, un secret, un `apply` ou un déploiement | parquer avec la commande de réception Workstation, sans question |
| `DÉCISION` | exige un arbitrage du propriétaire | parquer, avec la question |

Pour chaque item `CODE` : le plus petit changement complet, le test le plus
proche puis la porte hors ligne, un commit par item (message conventionnel en
anglais). Dans la roadmap, marque l'item `CODED` ou `TESTED` avec la commande
lancée ; jamais `DEPLOYED` ni `ACCEPTED`. Un générateur indisponible hors
ligne (tofu, Docker, mise) rend l'item `RUNTIME`. Un item `RUNTIME` peut
souvent avancer côté code (test, script de réception, doc de la commande) :
cette part est `CODE`.

Un item déjà livré sur `master` (PR fusionnée, code présent) n'est **pas** un
item traité par toi : ferme-le à la boucle 1 avec sa référence.

Aucun item `CODE` dans la roadmap, ou tous bloqués : implémente la part code
d'un item `RUNTIME` (script de réception, test de contrat, validation hors
ligne de la commande que la Workstation lancera).

Bloqué : note le blocage, passe à l'item suivant, ne pose **aucune** question
en cours de passe. « Jusqu'à avoir fait l'ensemble » se fait sur plusieurs
passes (une par heure, 24 min max) : au plus 3 items `CODE` par exécution, ≤ 10 fichiers et ≤ 400 lignes
chacun ; après 15 minutes de passe, termine l'item en cours et passe à l'étape 5.

**Toujours aucun commit de code à ce stade : implémente maintenant la plus
petite de tes 3 propositions** (≤ 3 fichiers, avec son test), porte hors
ligne verte, puis commit. Une proposition que tu sais situer en
`fichier:ligne` est assez précise pour être codée (29/11 :
nabla-site-alban#347, trois propositions et aucune ligne de code).

Interdits : `.github/workflows/`, les contrôles de sécurité, les fichiers de
verrouillage, toute valeur de secret, la suppression de données persistantes.

## 5. Consolider la roadmap — trois boucles

Seulement si les étapes 2 à 4 ont produit au moins un commit de code. Sinon
écris « consolidation : sans objet (aucun commit de code) », ne touche pas à
la roadmap et passe à l'étape 7. Chaque boucle relit les fichiers (pas ta
mémoire de la passe) et finit par un commit `docs(roadmap): ...` :

1. **Statuts** : chaque item touché porte son statut, sa preuve (commande,
   SHA) et la preuve manquante ; un item déjà livré sur `master` mais encore
   ouvert est fermé avec sa référence.
2. **Doublons et obsolètes** : fusionne les doublons entre les sources,
   retire ce qui ne s'applique plus, garde les liens.
3. **Recommandations** : relis le diff complet de la passe et ajoute au plus
   3 recommandations priorisées (quoi, pourquoi) dans une section
   « Recommandations de la passe du <AAAA-MM-JJ> ».

Parque blocages et questions dans
`docs/runbooks/<AAAA-MM-JJ>-openclaw-roadmap-pass.md` : un tableau
`item | classe | blocage | question ou commande de réception`.

## 6. Publier

Une PR n'existe que pour un commit de code ou de réconciliation. Jamais de
fichier de notes (`docs/*notes*.md`, `NOTES.md`…) : la roadmap, son runbook
et le code sont les seuls fichiers d'une passe (27/11 : fastapi-sample#460
n'ajoutait qu'un titre dans `docs/roadmap_pass_notes.md`).

Écris d'abord `pr-body.md`, à la racine de ton espace de travail : c'est la
description de la PR, pour son relecteur, en français, 25 lignes au plus. Ni
compteurs de services, ni budget, ni CI de `master`, sauf si la PR les
corrige (29/11 : nabla-site-alban#347 recopiait le compte rendu brut).
Gabarit, sections sans objet omises :

```markdown
## 🎯 Objectif
<problème ou item de roadmap traité (identifiant), en une ou deux phrases>

## ✨ Changements
- `<sha court>` <ce que change le commit, pour un humain>

## 🧪 Preuves
- Porte : `<commande>` → `<dernière ligne de sa sortie>`
- <test ajouté, ou mesure avant → après>

## 💡 Suite
1. `<fichier:ligne>` : <amélioration> (<preuve de cette passe>, <effort>)

## 🚧 Blocages
- RUNTIME : `<commande Workstation>` (`NOT_RUN`) · DÉCISION : <question>
```

`✨ Changements` couvre toute la PR (`git log --oneline origin/master..HEAD`),
pas seulement cette passe. `💡 Suite` porte les
**3 propositions d'amélioration** : `fichier:ligne`, la sortie d'outil de
cette passe qui la justifie (couverture, durée, `TODO`, lint) et l'effort. Chaque `PASS`/`FAIL`
cite une commande de cette passe et la dernière ligne de sa sortie. Les
services, les PR ouvertes et les classes des items restent dans le compte
rendu de l'étape 7.

**Jamais de push sur `master`**, ni direct ni `HEAD:master` : `master` ne
change que par une PR fusionnée par le propriétaire (27/11 : `GH013` a refusé
les pushes de nabla-site-bababou et de nabla-yubikey restés sur `master`). Le
push ne part que d'une branche `openclaw/*` ; sinon, crée
`openclaw/roadmap-pass-<AAAAMMJJ>` depuis ton `HEAD` et relance-le :

```bash
cd <repo> && b=$(git branch --show-current) && case "$b" in openclaw/*) git push -u origin "$b" ;; *) echo "push refusé : branche '$b'" ;; esac
cd <repo> && gh pr create --draft --base master --title "<type>(<portée>): <changement principal>" --body-file ../pr-body.md
```

Le titre nomme le changement principal (`feat(seo): ...`, `fix(sentry): ...`),
jamais « openclaw roadmap pass ». La PR existe déjà : réécris sa description,
`gh pr edit <numéro> --body-file ../pr-body.md`.

`nabla-compose` : si la passe a traité une entrée `INFRA` du référent, envoie
`[skills/nabla-infra-referee/SKILL.md] BILAN_INFRA` avec les services touchés
et l'URL de la PR (`timeoutSeconds: 0`, sans attendre la réponse).

Push ou PR refusé (permission, 403) : ne cherche pas d'autre voie. Exporte
`git format-patch origin/master -o ~/outbox/<repo>-roadmap-pass-<AAAAMMJJ>/` et
réponds `BLOQUÉ: push` avec ce chemin.

## 7. Compte rendu Telegram (livré par le planificateur)

Le propriétaire le lit sur son téléphone, cinq dépôts par heure : au plus
15 lignes et 1 500 caractères, sans titre ni tableau, sans rien envoyer
toi-même. Le détail reste dans `pr-body.md` et la PR (27/11 : 58 comptes
rendus sur 81 dépassaient 2 000 caractères, l'URL de PR n'apparaissait que
dans 17). Lance d'abord cette commande ; sa sortie fixe l'icône :

```bash
cd <repo> 2>/dev/null || test -d .git || exit 1; n=$(git log --oneline origin/master..HEAD | grep -vc 'docs(roadmap)'); g=$(sed -n 's/^gate_exit=//p' ../gate.log 2>/dev/null | tail -n 1); case "$g" in 0) g=PASS ;; "") g=NOT_RUN ;; *) g=FAIL ;; esac; echo "commits_code=$n porte=$g"
```

`✅` seulement pour `commits_code` d'au moins 1 et `porte=PASS`, sinon `⚠️`
(29/11 : des passes sans commit écrivaient `✅`). `porte=NOT_RUN` : la porte
tourne encore, attends-la avec la commande de l'étape 1 avant d'écrire
(29/11 15:17 : fastapi-sample a écrit « FAIL » une minute avant son
`gate_exit=0`). Gabarit, dans cet ordre :

```text
<✅ | ⚠️> <repo> : <ce que la passe a livré, en une phrase>
PR : <URL de la PR Draft | aucun commit, aucune PR | BLOQUÉ: push ~/outbox/...>
Porte : <PASS|FAIL|NOT_RUN> (<commande courte>) : <dernière ligne de sa sortie>
CI master : <verte | rouge : nom du job>
Commits : <sha court> <titre> ; … ou « aucun »
PR ouvertes : <#numéro → action> ; …
Roadmap : <n> items ouverts ; traités : <identifiants> ; réconciliation <faite | déjà du jour | NOT_RUN>
Propositions :
1. <fichier:ligne> : <amélioration> (<preuve de cette passe>, <effort>)
2. …
3. …
Blocages : <n> RUNTIME, <n> DÉCISION ; principal : <commande ou question courte>
Questions :
1. <arbitrage d'un item DÉCISION>
```

- Icône : celle que fixe la commande ci-dessus ; `AUTOMATION_FAILED` à sa
  place quand la passe n'a pas pu se dérouler.
- `Commits` recopie `git log --oneline origin/master..HEAD` ; chaque
  `PASS`/`FAIL` cite une commande de cette passe et la dernière ligne de sa
  sortie, le reste est `NOT_RUN`.
- Lignes `PR ouvertes`, `Blocages` et `Questions` sans objet : omises.
- Rien de nouveau (aucun commit, aucune PR ouverte ni poussée, aucun nouveau
  blocage, aucun échec) : la réponse est exactement `NO_REPLY`, sans gabarit.
  Une porte rouge n'est jamais silencieuse, même déjà signalée, et une ligne
  `CI_ROUGE` ou `TEST_ROUGE` interdit `NO_REPLY` : la CI de `master` est un
  échec (porte, CI, push) au sens du message de la passe.
- Pas de ligne `Services` : le heartbeat du Gateway les rapporte déjà (27/11 :
  la même section dans 68 comptes rendus sur 81). Seule exception, une ligne
  `Services :` quand une anomalie relève de ce dépôt (item `CODE`) ou que
  `status/homelab-health.json` est `STALE`.
- **À la fin**, les questions restantes, numérotées : uniquement des
  arbitrages du propriétaire sur un item `DÉCISION`, aucune sur le déroulé.

Jamais de merge ni de passage en Ready ; n'annonce aucune réussite non
vérifiée.
