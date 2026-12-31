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
ne crée rien, réponds `🟠 Sondes de fastapi-sample : proposition en attente de ta revue` suivi de l'URL, et arrête-toi.

## 2. Mesurer

Lance chaque commande avec `exec`, dans cet ordre, et note `PASS`, `FAIL` ou
`NOT_RUN` **avec la dernière ligne de sa sortie recopiée telle quelle** (un
`PASS` sans cette ligne est une vérification inventée, et un compte rendu
sans ces sorties est une exécution ratée) :

```bash
cd fastapi-sample && git rev-parse --short HEAD
for i in 1 2 3; do out=$(curl -s http://172.17.0.24:8091/api/ui/services | python3 -c 'import json,sys,collections;d=json.load(sys.stdin);s=d.get("services",[]);[print(x["state"],x["name"]) for x in s if x.get("state")!="ok"];print(d.get("boardState"),dict(collections.Counter(x.get("state") for x in s)))'); printf '%s\n' "$out" | tail -1 | grep -qE '^(pending|stale) ' || break; sleep 20; done; printf '%s\n' "$out"
curl -s 'http://172.17.0.24:9090/api/v1/query?query=up' | python3 -c 'import json,sys;r=json.load(sys.stdin)["data"]["result"];[print("DOWN",x["metric"].get("job"),x["metric"].get("instance")) for x in r if x["value"][1]=="0"];print(len(r),"cibles")'
curl -s http://172.17.0.24:9090/api/v1/alerts | python3 -c 'import json,sys;a=[x for x in json.load(sys.stdin)["data"]["alerts"] if x["state"]=="firing"];[print(x["labels"].get("severity"),x["labels"]["alertname"],x["labels"].get("job","")) for x in a];print(len(a),"alertes")'
curl -s https://fastapi-sample.fastapicloud.dev/api/ui/services | python3 -c 'import json,sys,collections;d=json.load(sys.stdin);print(d.get("boardState"),dict(collections.Counter(x.get("state") for x in d.get("services",[]))))'
python3 -c 'import json;import glob;d=json.load(open((glob.glob("status/homelab-health.json")+glob.glob("../status/homelab-health.json"))[0]));print(d["generated_at"],d["counts"])'
```

La dernière commande trouve le fichier depuis la racine de l'espace de travail
ou depuis le clone ; fichier absent ou vieux de plus de 2 h : `STALE`. Cloud ne voit
pas le LAN : ses `unknown` sont normaux, l'instance TrueNAS fait foi.

Sonde TrueNAS en `stale` : personne ne l'avait lue depuis une minute ; cette
lecture lance le rafraîchissement, la suivante est à jour.
Sonde TrueNAS en `pending` (dernière ligne) : l'instance vient de redémarrer,
souvent pour sa mise à jour horaire, et calcule son premier tableau en
quelques secondes ; la boucle réessaie deux fois à 20 s d'intervalle.
Toujours `pending` ou `stale` : note `NOT_RUN (tableau pending)` ou `NOT_RUN (tableau stale)`, ne corrige aucune
sonde et commence le compte rendu par `🟠` (04/12 : une seule lecture pendant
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

Le verdict « rien à corriger » n'est permis qu'avec une justesse de 100 % et la liste des
`INCONNU`, chacun avec la raison pour laquelle on ne peut pas le confronter.

## 5. Publier en Draft

Branche `openclaw/daily-<AAAAMMJJ>-<sujet-court>` depuis `origin/master`.
`cd fastapi-sample && mise exec -- uv sync --frozen`, puis
`mise exec -- just format-changed` avant tout commit. Ce formatteur natif
applique les hooks CI sur le diff et vérifie leur convergence ; inspecte
`git diff --stat` et le diff, conserve uniquement les fichiers autorisés.
Lance ensuite le test le plus proche
(`bash scripts/run-pytest-compact.sh tests/unit/<fichier>.py`), puis
`mise exec -- just lint && mise exec -- just format-check`, puis commite
(message sans directive de saut de CI). Si la convergence, le test ou le
lint échoue, lis la première erreur et corrige une fois dans le périmètre,
relance les contrôles sur le diff final ; un échec persistant interdit le
push et donne le verdict « échec » (commande, code retour et première cause
expurgée). Ne contourne pas mise, les hooks ni le test rouge puis vert.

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
PR) : ne contourne rien, dis en une phrase simple quel garde-fou a refusé et
rends le verdict « échec ».

## 6. Compte rendu

Ta réponse finale est livrée par le planificateur : n'envoie rien toi-même.
En français, 8 lignes au plus, pour un humain qui lit sur son téléphone :

Exemple de texte brut (les chiffres ci-dessous ne sont pas des preuves) :

🟢 Sondes de fastapi-sample : correctif proposé
🔗 https://github.com/AlbanAndrieu/fastapi-sample/pull/612
📊 218 services sur 221 bien évalués (99 %)
🟠 OpenSearch : affiché en panne alors qu'il répond
🔧 La sonde accepte maintenant la réponse protégée par mot de passe

1. `🟢`, `🟠` ou `🔴`, le titre, puis le verdict en clair : correctif proposé,
   proposition précédente en attente de revue, rien à corriger, ou échec.
2. Le lien de la PR Draft, s'il y en a une.
3. La justesse mesurée, en nombre de services et en %.
4. Une ligne par écart, 3 au plus : le service, ce qui est affiché, ce qui est vrai.
5. `🔧` la correction, en une phrase.

Une mesure non faite tient en une ligne : `⚪ <mesure> non faite : <cause en
quelques mots>`. Aucun SHA, code d'état (`FAUSSE_ALERTE`, `NOT_RUN`), nom de
fichier ni sortie brute : ces détails vont dans le corps de la PR.
Jamais de merge ni de passage en Ready ; n'annonce aucune réussite non
vérifiée.

## Contrat de livraison Telegram — texte UTF-8 brut

La réponse finale est une seule chaîne de texte humain non vide (1 à 8 lignes,
1 600 caractères au plus), sans Markdown, HTML, JSON, balise text_markup, bloc
de code, backticks, ni guillemets autour du message. Les liens sont des URL HTTPS
brutes, sans syntaxe Markdown. Le planificateur livre le texte ; n'appelle pas
l'outil message. N'envoie jamais NO_REPLY, FINAL, AUTOMATION_FAILED ou un
code machine comme verdict. Si une commande ou le formatage échoue, commence
par 🔴 Sondes de fastapi-sample : échec, suivi de la cause observée et des
mesures non faites ; ne recopie jamais l'exemple ni ne prétends à un succès.
