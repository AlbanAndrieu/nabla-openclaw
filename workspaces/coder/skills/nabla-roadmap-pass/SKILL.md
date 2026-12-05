---
name: nabla-roadmap-pass
description: Passe planifiée (24 min max) sur un dépôt de l'agent (nabla-compose, fastapi-sample, nabla-site-alban, nabla-site-bababou, nabla-yubikey) depuis la devbox. `pass-triage` prépare la branche, contrôle PR, CI de master et porte hors ligne, puis impose l'item à traiter ; ensuite refactorer, accélérer, stabiliser avec mesure, réconcilier la roadmap avec master (une fois par jour) et en implémenter les items faisables hors ligne ; consolider en trois boucles après un commit de code ; blocages et questions à la fin. Lancée par les jobs `<repo>-roadmap-pass`.
---

# Passe de roadmap d'un dépôt

Le message du job nomme le dépôt `<repo>`. `/home/coder/bin/pass-triage` fait
la partie déterministe de la passe : clone, branche de passe, PR ouvertes, CI
de `master`, porte hors ligne, puis les faits du compte rendu. **Tu traites
l'item qu'il impose et tu recopies ses faits** ; il affiche aussi la porte et
les sources de roadmap du dépôt. Skill de préparation de chaque dépôt :

| Dépôt | Skill |
|---|---|
| `nabla-compose` | `nabla-compose-dev` |
| `fastapi-sample` | `fastapi-sample-dev` |
| `nabla-site-alban` | `nabla-site-dev` |
| `nabla-site-bababou` | `nabla-site-dev` |
| `nabla-yubikey` | `nabla-yubikey-dev` |

L'outil `read` part de la racine de l'espace de travail, pas du clone : lis
`<repo>/docs/roadmap.md`, et `gate.log`, jamais `../gate.log`. Un `read` en
échec n'arrête jamais la passe : corrige le chemin et continue.

## Directive du propriétaire (texte d'origine)

> Une fois les services tous fonctionnel, reprendre la roadmap et implemente
> la et iter sur chaque item jusqu'à avoir fait l'ensemble. Si tu es bloqué
> pose tes questions une fois la roadmap entière faite. A la fin de la roadmap
> consolide la et recommandations la boucle trois fois puis pose moi les
> questions qu'il reste.

Ordre fixé par le propriétaire (23/11) : **corriger les PR et la CI**, **puis
refactorer, améliorer la performance et stabiliser**, **puis itérer sur la
roadmap**. Une passe qui ne fait que consolider la roadmap est une passe
ratée. **Objectif de chaque passe : au moins un commit de code** (script,
test, correctif ; une modification de roadmap ou de runbook seule ne compte
pas).

La devbox est hors ligne (`AGENT_EXECUTION_MODE=offline`, proxy limité à
GitHub, PyPI, npm, FastAPI Cloud, aux sites publics et, en lecture seule, à
Prometheus sur TrueNAS). Les règles de ton `AGENTS.md` et de la skill du dépôt
restent applicables.

### Réservé à la Workstation : ne le demande jamais

`tofu`/`terragrunt` `apply`, Cloudflare, secrets et Vaultwarden, déploiement
ou redémarrage d'une App, `just *-apply`, `truenas-*`, SSH vers un hôte : seul
le propriétaire les lance. Un item qui en dépend est `RUNTIME` : parque-le
avec la commande exacte, **sans** question, ni sur le déroulé de cette skill.

## 1. Triage

```bash
/home/coder/bin/pass-triage start <repo>
```

Avec `exec` et `yieldMs: 120000`. La porte dure souvent plus (`uv sync`,
`npm ci`) : si `exec` rend un identifiant de session ou si la sortie commence
par `EN_COURS`, relance **exactement la même commande** jusqu'au résultat ;
`EN_COURS` n'est ni un échec ni un résultat. Le résultat donne :

- `Branche` : ta branche `openclaw/roadmap-pass-*`, reprise de la PR de passe
  ouverte avec `master` fusionné, ou neuve depuis `master` ;
- `Services` : `status/homelab-health.json` du heartbeat ; absent ou vieux de
  plus de 2 h, état `STALE`, jamais `PASS`, et **jamais bloquant** ; puis les
  alertes Prometheus `firing` ;
- `Porte` (`PASS`, `FAIL`, `NOT_RUN`) et sa dernière ligne, `ERREUR` (première
  ligne d'erreur, journal complet dans `gate.log`) ; `ENV_CASSÉ` : le script a
  retiré le lien `.venv` cassé et relancé la porte, note-le dans les blocages ;
- `TEST_ROUGE` : chaque test en échec sur `master`, rejoué sur ta branche
  (`VERT` = déjà corrigé, en attente du merge) ;
- `CI master`, `PR ouvertes`, `Réconciliation` ;
- **`ITEM`** : le travail imposé de la passe, avec ses commandes.

L'item suit l'ordre du propriétaire : conflit de ta branche, porte rouge,
`TEST_ROUGE`, PR en conflit, PR au check rouge, PR en retard, CI de `master`
rouge sur le code, puis la roadmap. C'est l'item de la passe : il passe avant
les étapes 3 et 4. Un `TEST_ROUGE` en est un **même si ta porte hors ligne est
verte**, car elle ne lance qu'une partie des tests : il va dans `Commits`
(corrigé) ou les blocages, jamais dans `Propositions`.

Après chaque commit, relance la porte (et les tests rouges de `master`) :

```bash
/home/coder/bin/pass-triage check <repo>
```

Elle refuse un arbre non commité (`ARBRE_NON_COMMITÉ`) et se reprend comme
`start` sur `EN_COURS`. Une porte rouge se répare par un commit sur ta branche
de passe, avant toute autre chose : lis l'erreur dans `gate.log`. Un type ou un
fichier absent d'un clone neuf est souvent généré : cherche la commande qui le
produit (28/11 : `next typegen`).

Lis aussi le dernier `docs/runbooks/*roadmap*.md` du dépôt : ses items parqués
ne se retentent pas sans fait nouveau.

### Alertes et pannes de service

Une anomalie de service que le code de `<repo>` explique devient l'item `CODE`
prioritaire. Chaque alerte `firing` reçoit une analyse avant toute conclusion :

```bash
curl -s http://172.17.0.24:9090/api/v1/rules | python3 -c 'import json,sys;[print(r["name"],r.get("duration"),r["query"]) for g in json.load(sys.stdin)["data"]["groups"] for r in g["rules"] if r["name"]=="<Nom>"]'
s=$(date -d '-24 hours' +%s); curl -s "http://172.17.0.24:9090/api/v1/query_range?query=ALERTS%7Balertname%3D%22<Nom>%22%7D&start=$s&end=$(date +%s)&step=300" | python3 -c 'import json,sys,time;v=[float(p[0]) for r in json.load(sys.stdin)["data"]["result"] for p in r["values"]];print("depuis",time.strftime("%F %R",time.localtime(min(v))) if v and min(v)>'$s'+300 else "plus de 24 h")'
cd <repo> && git grep -n 'alert: <Nom>'
```

Quatre points : **depuis**, **cause probable** (expression, valeur actuelle de
sa métrique, configuration du service), **correctif** (fichier qui le porte),
**reprise** (commande runtime, `RUNTIME`).

- Règle juste, cause runtime (App `STOPPED`, conteneur absent ou unhealthy) :
  **aucun commit**, l'alerte est `RUNTIME` avec sa commande de reprise. Un test
  de contrat ajouté doit
  échouer sur `master` sans ton correctif (30/11 : nabla-compose#484).
- Règle dans ton clone : correctif en PR Draft (healthcheck, configuration,
  seuil, runbook) avec son test de contrat ; la reprise reste `RUNTIME`.
- Introuvable, sur un autre dépôt que nabla-compose : transmets ton analyse
  au référent infra, une alerte `critical` par passe au plus, par un
  `sessions_send` à `agent:coder:nabla-compose-infra` (`timeoutSeconds: 300`)
  de `[skills/nabla-infra-referee/SKILL.md] ALERTE_INFRA alerte=<Nom> depuis=<AAAA-MM-JJ HH:MM> cause=<une phrase> correctif=<fichier ou piste> demandeur=<repo>-roadmap-pass`.
  `NOTÉ` ou `DÉJÀ` : la passe nabla-compose la recevra ; toute autre réponse
  se note telle quelle, sans nouvel envoi.

`nabla-compose` seulement : demande aussi les pannes transmises, par un
`sessions_send` à `agent:coder:nabla-compose-infra` (`timeoutSeconds: 300`) de
`[skills/nabla-infra-referee/SKILL.md] INFRA_EN_ATTENTE?` ; chaque ligne
`INFRA` est une anomalie confirmée, traitée comme ci-dessus. Aucun autre
envoi : le référent ne répond qu'à ces formats.

## 2. Traiter l'item imposé

Suis les commandes de l'`ITEM`. Pour une PR, au plus **2 PR par passe**,
sans jamais pousser sur la branche de la PR elle-même : la correction part
d'une branche `openclaw/fix-pr-<numéro>-<AAAAMMJJ>`, en PR Draft dont la base
est la branche de la PR, commit « fix: ... » en anglais. Un échec qui demande
un secret, un workflow ou un service : note-le, ne le contourne pas (jamais de
test désactivé ni de `skip`).

Cause d'une CI de `master` rouge, telle que `CI master` la classe :

| Cause | Action |
|---|---|
| `TEST_ROUGE`, `CODE` : test, lint, typage ou script du dépôt, y compris propre à un OS (macOS : bash 3.2, sans `mapfile`) | corrige-la par un commit sur ta branche de passe, avec un test qui l'empêche de revenir |
| `DÉCISION_WORKFLOW` : un fichier de `.github/workflows/` (actionlint, zizmor) | tu ne l'édites pas : `DÉCISION` dans 🚧 Blocages, avec `fichier:ligne` et le diff proposé (10 lignes au plus) |
| `DÉCISION_PERMISSION` : permission ou secret (HTTP 401/403, `Resource not accessible by integration`) | nomme la permission ou le secret manquant et l'action du propriétaire ; jamais de relance |
| `RUNTIME` : service externe ou déploiement (`Dependabot Updates`, smoke, scan d'exposition) | `RUNTIME`, avec la ligne d'erreur |

Sans correction au bout de 15 min : note l'erreur exacte et ce que tu as tenté
dans les blocages, puis passe à l'étape 3.

## 3. Refactorer, accélérer, stabiliser (≤ 6 min)

Au plus un commit par axe, chacun **mesuré** avant et après dans cette passe
(sinon pas de commit) ; comportement inchangé, porte verte :

| Axe | Cible | Mesure à citer |
|---|---|---|
| Refactor | duplication, fonction trop longue, code mort, dans le module que la roadmap ou les derniers commits touchent | lignes ou branches retirées, tests verts avant et après |
| Performance | test, script ou fonction lent (`uv run pytest -q --durations=10`, `node --test` et ses durées) | durée avant et après (`/usr/bin/time -f %e`) : gain d'au moins 10 % |
| Stabilité | test instable (3 exécutions), erreur non gérée, délai ou nouvelle tentative absents, `TODO`/`FIXME` de robustesse | test qui reproduit le défaut, en échec avant et vert après |

Sources de cibles : le module le moins couvert
(`timeout 110 uv run pytest -q --cov --cov-report=term-missing:skip-covered` ;
`fastapi-sample` : `--cov=nabla --cov-config=pyproject.toml` ; sites :
`timeout 110 node --test --experimental-test-coverage` ; `nabla-yubikey` :
`cd <repo> && timeout 110 python3 -m trace --count --summary --missing -C ../cover --module unittest discover -s tests -p 'test_*.py' -q 2>&1 | grep -F "($PWD/" | grep -v /tests/ | sort -k2 -n | head`),
puis `git grep -nE 'TODO|FIXME' -- '*.py' '*.ts' '*.sh'`, puis un avertissement
de lint ou de dépréciation. Les mesures restent bornées par `timeout 110` et se lancent avec `exec` et
`yieldMs: 120000` : une sortie 124 vaut `NOT_RUN` (délai), passe à la source
suivante. Un axe sans commit cite la commande lancée et pourquoi elle n'a rien
donné.

## 4. Itérer sur la roadmap

Sources : celles que `pass-triage` affiche, dans leur ordre, lues **dans le
clone** :

```bash
cd <repo> && ls -1 docs/*roadmap*.md
```

Liste vide dans le clone : l'étape est en `FAIL`, jamais « aucun item ».

**Réconcilier d'abord**, quand `Réconciliation : à faire` : la roadmap doit
refléter `master` avant que tu choisisses un item.

```bash
cd <repo> && gh pr list --state merged --search "merged:>=<AAAA-MM-JJ de l'en-tête>" --limit 50 --json number,title,mergedAt --jq '.[] | [.number, .mergedAt[:10], .title] | @tsv'
cd <repo> && git grep -n -i 'réconciliation mise à jour' -- tests/
```

Chaque PR fusionnée qui livre un item ouvert le passe à `CODED` avec
`#<numéro>` ; un item livré qui n'est plus ouvert nulle part rejoint « Travaux
terminés ». Mets à jour la date et le SHA de `master` de l'en-tête, ou ajoute
`> Réconciliation mise à jour le <AAAA-MM-JJ> (master <sha>)` en tête de la
première source. Un test qui fige cet en-tête (seconde commande) change dans
le même commit. Commit `docs(roadmap): reconcile with master <sha court>` :
il justifie la PR, sans remplacer le commit de code.

`pass-triage start` liste les items ouverts des tableaux de roadmap (ligne
`Roadmap`) et son `ITEM : ROADMAP` impose le premier que le dernier runbook
n'a pas parqué ; sans tableau exploitable, il propose un `TODO`/`FIXME` du
code. Complète la liste depuis les sources si besoin : « Aucun item traitable »
sans cette liste est une passe ratée. Classe l'item imposé, puis les suivants :

| Classe | Critère | Action |
|---|---|---|
| `CODE` | faisable et testable hors ligne : script, test, doc, catalogue, Compose non déployé | l'implémenter |
| `RUNTIME` | exige un hôte, Docker, un secret, un `apply` ou un déploiement | parquer avec la commande de réception Workstation |
| `DÉCISION` | exige un arbitrage du propriétaire | parquer, avec la question |

Pour chaque item `CODE` : le plus petit changement complet, le test le plus
proche, un commit par item (message conventionnel en anglais), puis
`pass-triage check`. Dans la roadmap, marque l'item `CODED` ou `TESTED` avec la
commande lancée ; jamais `DEPLOYED` ni `ACCEPTED`. Un item `RUNTIME` avance
souvent côté code (test de contrat, script de réception, doc de la commande) :
cette part est `CODE`. Un item déjà livré sur `master` n'est **pas** un item
traité par toi : ferme-le à la boucle 1 avec sa référence.

Bloqué : note le blocage, passe à l'item suivant, **aucune** question en cours
de passe. Au plus 3 items `CODE` par passe, ≤ 10 fichiers et ≤ 400 lignes
chacun ; après 15 minutes, termine l'item en cours et passe à l'étape 5.
**Toujours aucun commit de code à ce stade : implémente maintenant la plus
petite de tes 3 propositions** (≤ 3 fichiers, avec son test).

Interdits : `.github/workflows/`, les contrôles de sécurité, les fichiers de
verrouillage, toute valeur de secret, la suppression de données persistantes.

## 5. Consolider la roadmap — trois boucles

Seulement si les étapes 2 à 4 ont produit au moins un commit de code. Sinon
écris « consolidation : sans objet (aucun commit de code) » et passe à
l'étape 6. Chaque boucle relit les fichiers et finit par un commit
`docs(roadmap): ...` :

1. **Statuts** : chaque item touché porte son statut, sa preuve (commande,
   SHA) et la preuve manquante.
2. **Doublons et obsolètes** : fusionne les doublons entre les sources,
   retire ce qui ne s'applique plus, garde les liens.
3. **Recommandations** : relis le diff de la passe, ajoute au plus 3
   recommandations priorisées dans « Recommandations de la passe du
   <AAAA-MM-JJ> ».

Parque blocages et questions dans
`docs/runbooks/<AAAA-MM-JJ>-openclaw-roadmap-pass.md` : un tableau
`item | classe | blocage | question ou commande de réception`.

## 6. Publier

Une PR n'existe que pour un commit de code ou de réconciliation. Jamais de
fichier de notes (`docs/*notes*.md`, `NOTES.md`…).

Écris d'abord `pr-body.md` à la racine de ton espace de travail, en français,
25 lignes au plus, pour le relecteur (ni compteurs de services, ni budget) :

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

`✨ Changements` couvre toute la PR (`git log --oneline origin/master..HEAD`).
`💡 Suite` porte les **3 propositions d'amélioration** : `fichier:ligne`, la
sortie d'outil de cette passe qui la justifie et l'effort. Chaque
`PASS`/`FAIL` cite une commande de cette passe et la dernière ligne de sa
sortie.

**Jamais de push sur `master`** : le push ne part que d'une branche
`openclaw/*`.

```bash
cd <repo> && b=$(git branch --show-current) && case "$b" in openclaw/*) git push -u origin "$b" ;; *) echo "push refusé : branche '$b'" ;; esac
cd <repo> && gh pr create --draft --base master --title "<type>(<portée>): <changement principal>" --body-file ../pr-body.md
```

Le titre nomme le changement principal, jamais « openclaw roadmap pass ». La
PR existe déjà : `gh pr edit <numéro> --body-file ../pr-body.md`. Push ou PR
refusé (403) : `git format-patch origin/master -o ~/outbox/<repo>-roadmap-pass-<AAAAMMJJ>/`
et réponds `BLOQUÉ: push` avec ce chemin.

`nabla-compose` : si la passe a traité une entrée `INFRA`, envoie
`[skills/nabla-infra-referee/SKILL.md] BILAN_INFRA` avec les services touchés
et l'URL de la PR (`timeoutSeconds: 0`).

## 7. Compte rendu (livré par le planificateur)

```bash
/home/coder/bin/pass-triage report <repo>
```

Il fixe l'icône (`✅` seulement avec un commit de code de cette passe, une
porte `PASS` relancée après le dernier commit et les tests rouges de `master`
verts sur la branche) et dit si `NO_REPLY` est permis. `AVANT LE COMPTE
RENDU` : fais ce qu'il demande (push, PR), puis relance-le. Recopie ensuite
son gabarit pré-rempli et remplace les `<…>` : au plus
15 lignes et 1 500 caractères, sans titre ni tableau, sans rien envoyer
toi-même. Gabarit, dans cet ordre :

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

- `AUTOMATION_FAILED` à la place de l'icône quand la passe n'a pas pu se
  dérouler.
- Lignes `PR ouvertes`, `Blocages` et `Questions` sans objet : omises.
- `NO_REPLY : permis` : la réponse est exactement `NO_REPLY`, sans gabarit.
  Sinon, jamais `NO_REPLY` : une porte rouge n'est jamais silencieuse, même
  déjà signalée, et `CI_ROUGE` ou `TEST_ROUGE` interdit `NO_REPLY`.
- Pas de ligne `Services` : le heartbeat les rapporte, sauf anomalie relevant
  de ce dépôt (item `CODE`) ou `STALE`.
- **À la fin**, les questions restantes, numérotées : uniquement des
  arbitrages du propriétaire sur un item `DÉCISION`, aucune sur le déroulé.

Jamais de merge ni de passage en Ready ; n'annonce aucune réussite non
vérifiée.
