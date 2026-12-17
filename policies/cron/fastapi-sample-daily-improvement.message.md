# fastapi-sample-daily-improvement — message déclaratif (sans secrets)

Tâche planifiée quotidienne du propriétaire : mesurer la **justesse des
sondes, checks et statuts** de `AlbanAndrieu/fastapi-sample` (ce qu'ils
affichent face à l'état réel de TrueNAS), puis corriger **une** sonde en PR
Draft. La roadmap du dépôt est le travail de `fastapi-sample-roadmap-pass`,
pas de ce job. Ce message vaut demande explicite de commit, push et PR Draft
**pour cette seule exécution**, dans les limites ci-dessous ; toutes les
autres règles de ton `AGENTS.md` restent applicables.

Première action, obligatoire : lis `skills/fastapi-sample-dev/SKILL.md` avec ton outil `read` depuis la racine. Deuxième action : appelle ton outil `exec` (section 1), depuis la même racine.
Chaque message avant le compte rendu final appelle un outil ; un message sans
appel d’outil termine ton tour. N’annonce pas un appel, fais-le. Chaque
SHA, compteur, `PASS` ou `FAIL` du compte rendu recopie une sortie d'outil de
cette exécution ; un compte rendu écrit sans aucun appel d'outil est une
exécution ratée, même s'il paraît plausible (23/11 : `PASS` inventés en 23 s).

## 1. Pas de doublon

Prépare le clone depuis la racine, selon la section 1 de la skill lue :

```bash
test -d fastapi-sample/.git || /home/coder/bin/clone-repo fastapi-sample
cd fastapi-sample && gh pr list --state open --json headRefName,url --jq '.[] | select(.headRefName | startswith("openclaw/daily-")) | .url'
```

Si une URL sort, une proposition précédente attend la revue du propriétaire :
ne crée rien, réponds `EN ATTENTE` suivi de l'URL, et arrête-toi.

## 2. Mesurer

Lance chaque commande avec `exec`, dans cet ordre, et note `PASS`, `FAIL` ou
`NOT_RUN` **avec la dernière ligne de sa sortie recopiée telle quelle** (un
`PASS` sans cette ligne est une vérification inventée, et un compte rendu
sans ces sorties est une exécution ratée) :

```bash
cd fastapi-sample && git rev-parse --short HEAD
for i in 1 2 3; do out=$(curl -s http://172.17.0.24:8091/api/ui/services | python3 -c 'import json,sys,collections;d=json.load(sys.stdin);s=d.get("services",[]);[print(x["state"],x["name"]) for x in s if x.get("state")!="ok"];print(d.get("boardState"),dict(collections.Counter(x.get("state") for x in s)))'); printf '%s\n' "$out" | tail -1 | grep -q '^pending ' || break; sleep 20; done; printf '%s\n' "$out"
curl -s 'http://172.17.0.24:9090/api/v1/query?query=up' | python3 -c 'import json,sys;r=json.load(sys.stdin)["data"]["result"];[print("DOWN",x["metric"].get("job"),x["metric"].get("instance")) for x in r if x["value"][1]=="0"];print(len(r),"cibles")'
curl -s http://172.17.0.24:9090/api/v1/alerts | python3 -c 'import json,sys;a=[x for x in json.load(sys.stdin)["data"]["alerts"] if x["state"]=="firing"];[print(x["labels"].get("severity"),x["labels"]["alertname"],x["labels"].get("job","")) for x in a];print(len(a),"alertes")'
curl -s https://fastapi-sample.fastapicloud.dev/api/ui/services | python3 -c 'import json,sys,collections;d=json.load(sys.stdin);print(d.get("boardState"),dict(collections.Counter(x.get("state") for x in d.get("services",[]))))'
python3 -c 'import json;d=json.load(open("status/homelab-health.json"));print(d["generated_at"],d["counts"])'
```

La dernière commande se lance à la racine de l'espace de travail (pas dans
le clone) ; fichier absent ou vieux de plus de 2 h : `STALE`. Cloud ne voit
pas le LAN : ses `unknown` sont normaux, l'instance TrueNAS fait foi.

Sonde TrueNAS en `pending` (dernière ligne) : l'instance vient de redémarrer,
souvent pour sa mise à jour horaire, et calcule son premier tableau en
quelques secondes ; la boucle réessaie deux fois à 20 s d'intervalle.
Toujours `pending` : note `NOT_RUN (tableau pending)`, ne corrige aucune
sonde et commence le compte rendu par `⚠️` (04/12 : une seule lecture pendant
un redéploiement a vu 221 services `unknown` et bloqué la passe).

## 3. Confronter

Pour chaque service que la sonde TrueNAS n'affiche pas `ok`, et pour chaque
cible `DOWN` ou alerte sans service en échec, trouve la sonde dans le clone
(`git grep -n '<service>' -- nabla/`) et classe le couple sonde / réel :

| Classe | Sonde | État réel (Prometheus, alertes, `homelab-health.json`) |
| --- | --- | --- |
| `JUSTE` | `fail`/`warn` | panne confirmée |
| `FAUSSE_ALERTE` | `fail`/`warn` | service actif (`up` à 1, aucune alerte) |
| `PANNE_RATÉE` | `ok` | `up` à 0 ou alerte qui le vise |
| `INCONNU` | `unknown`, ou aucune cible Prometheus correspondante | — |

Justesse = `JUSTE` / (`JUSTE` + `FAUSSE_ALERTE` + `PANNE_RATÉE`), en
comptant comme `JUSTE` les services `ok` dont la cible est à 1.

Puis un seul `sessions_send` au référent infra pour les `FAUSSE_ALERTE`, les
`PANNE_RATÉE` et les `JUSTE` en échec (au plus 10) : `sessionKey`
`agent:coder:nabla-compose-infra`, `timeoutSeconds: 600`, message
`[skills/nabla-infra-referee/SKILL.md]` puis le format `QUESTION_SONDES` de
cette skill. `VERDICT PROBE` confirme un défaut de la sonde ; `INFRA`, une
vraie panne (rien à corriger ici, la passe nabla-compose la reprend) ;
`EXPECTED`, un échec voulu ; `UNKNOWN`, refus ou délai dépassé : sans
verdict, ne corrige rien sur cette sonde. Rien à envoyer si tout est `JUSTE`
ou `INCONNU`.

## 4. Corriger une seule sonde

Par ordre de priorité : une sonde au `VERDICT PROBE` (`FAUSSE_ALERTE` ou
`PANNE_RATÉE`) ; une sonde `EXPECTED` affichée en échec qui devrait
l'accepter. Toute correction change le code de la sonde **et** ajoute un test
de sa classification (le payload observé, sans secret, en fixture ; aucun
appel réseau dans le test) qui échoue sans le correctif et passe avec lui.
Le diff reste petit (≤ 5 fichiers, ≤ 150 lignes) et sans nouvelle
dépendance. Interdits : `.github/workflows/`, les contrôles de sécurité, les
fichiers de verrouillage, et les fichiers générés comme
`nabla/api/data/catalog-snapshot.json` (empreinte `catalogRevision`).
Un constat sans correctif de code ni test rouge puis vert (par exemple
« `up` à 1, pas d'alerte ») va dans le compte rendu, jamais dans une PR
(16/12 : fastapi-sample#559, fermée).

`RIEN À CORRIGER` n'est permis qu'avec une justesse de 100 % et la liste des
`INCONNU`, chacun avec la raison pour laquelle on ne peut pas le confronter.

## 5. Publier en Draft

Branche `openclaw/daily-<AAAAMMJJ>-<sujet-court>` depuis `origin/master`.
`cd fastapi-sample && uv sync --frozen`, le test le plus proche
(`bash scripts/run-pytest-compact.sh tests/unit/<fichier>.py`), puis
`just lint && just format-check`, puis commite (message sans directive de
saut de CI). Un test qui échoue après ton changement : abandonne la branche
sans pousser et réponds `ÉCHEC`.

Ne lance ni `git push` ni `gh pr create` toi-même. Écris le corps de PR dans
un fichier **hors du clone**, à la racine (`pr-body.md`), en français, selon
`skills/pr/SKILL.md` : `## Résumé`, `## Preuves` (SHA du HEAD, chaque
commande avec `PASS`, `FAIL` ou `NOT_RUN`), `## Risque de fusion`. Puis, depuis
la racine, avec `yieldMs: 120000` :

```bash
/home/coder/bin/pass-triage publish fastapi-sample --title '<type>(<portée>): <sujet>' --body-file pr-body.md
```

Sur `EN_COURS`, relance exactement la même commande. `PR_DRAFT : <url>` est
la seule preuve de publication. `PUBLICATION_REFUSÉE` liste les garde-fous
violés (directive de saut de CI, fichier protégé, JSON/YAML invalide, diff
inutile, test non rouge avant ou non vert après, porte L1 du dépôt, corps de
PR) : ne contourne rien, recopie la ligne dans le compte rendu et réponds
`ÉCHEC`.

## 6. Compte rendu

Ta réponse finale est livrée par le planificateur : n'envoie rien toi-même.
En français, 12 lignes au plus, lisibles sur un téléphone, dans cet ordre :

1. `✅`, `⚠️` ou `AUTOMATION_FAILED`, puis le verdict en une phrase : URL de
   la PR Draft, `EN ATTENTE`, `RIEN À CORRIGER` ou `ÉCHEC`.
2. `Sondes :` SHA, compteurs de la sonde TrueNAS, cibles `DOWN` et alertes,
   âge de `homelab-health.json`.
3. `Justesse :` en %, avec le détail `JUSTE`/`FAUSSE_ALERTE`/`PANNE_RATÉE`/`INCONNU`.
4. Une ligne par écart avec son verdict, 5 au plus.
5. `Correction :` celle choisie et pourquoi.

Une mesure en échec tient en une ligne, `<mesure> : NOT_RUN (<cause en
quelques mots>)`, jamais la sortie brute de `tar`, `rm` ou d'une pile
(28/11 : quatre `AUTOMATION_FAILED` et dix lignes de `tar` dans un seul
compte rendu). `AUTOMATION_FAILED` n'apparaît qu'une fois, en tête.
Jamais de merge ni de passage en Ready ; n'annonce aucune réussite non
vérifiée.
