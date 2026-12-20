# Audit sécurité quotidien sur la devbox OpenClaw

Le job `security-audit-daily` tourne à 21:30 Europe/Paris, 25 minutes max, sur
`claude-sonnet-5-5` avec thinking medium (décision du 07/12 : sur gpt-4.1, le run
de 21:30 n'a pas lancé le runner et a inventé son résumé),
entre la passe de 20:48 et celle de 23:00, hors fenêtre d'IO TrueNAS. À 00:00
(snapshots récursifs de cpool), le pic d'IO de 00-01 h faisait expirer une tâche
worker de la Gateway (échec à 623 s le 07/12). Il alterne chaque jour
nabla-compose, fastapi-sample, nabla-site-alban et nabla-site-bababou (un dépôt
par jour, au plus six unités). Le skill Cloudflare déjà vendored est épinglé
à c1c8a8c1471069fb0e188eeaff69b8e8db6564a8 ; les huit fichiers nécessaires
sont contrôlés SHA-256 avant utilisation.

## Persistance et limite de sécurité

`/home/coder/security-audit-skill/<repo>/run-YYYY-MM-DD/` est directement dans
le bind mount existant `/mnt/cpool/openclaw-devbox/home` de TrueNAS, pas dans le
workspace éphémère d'une session. Les dossiers sont 0700, les fichiers 0600.
Le runner réserve un seul run par jour, enregistre SHA, scope et historique
compatible, refuse de remplacer un run, contrôle les fichiers et scelle un
résumé à partir des deux validateurs Node épinglés, avec manifeste SHA-256
privé pour détecter des corruptions avant réutilisation (pas une signature). Le code audité n'est
jamais exécuté. Un run interrompu reste incomplet et non scellé. Une revue
quick source-only **n'est pas** le full audit Cloudflare : les sous-agents
indépendants et l'isolation requise sont indisponibles (NOT_RUN).
Le stockage n'isole pas deux processus du même UID coder : c'est une limite
d'accès, pas une attestation d'intégrité face à un agent compromis.

L'archive reste locale, sans nouveaux droits, endpoint ou export réseau.
Le pool ZFS n'est pas à lui seul une sauvegarde : vérifier snapshots et
restauration autorisée de ce dataset, et définir une rétention (aucune
suppression automatique initiale). Un dépôt public ne doit jamais contenir
les runs, traces, hypothèses, fingerprints, logs ou preuves brutes, ni les
sources familiales. Git est adapté au code, politique et schémas ; au besoin
une synthèse agrégée validée manuellement pourra être publiée, pas un push
quotidien (historique immuable, coût CI et fuite potentielle).
summary.json est une projection à champs fixes, destinée aux métriques
privées (sans chemins, titres de findings ni extraits de code), non une
autorisation de publication.

**DefectDojo (décision du 15/12)** : les hypothèses sourcées sont importées
comme **non vérifiées**. L'agent écrit dans `findings.json` au plus 12
enregistrements `needs_validation` du schéma upstream (le runner refuse
`confirmed` et `rejected`), et `summary.json` les compte
(`needs_validation_findings`). L'agent n'importe rien et ne voit aucun jeton
DefectDojo : un cron TrueNAS de nabla-compose lit les runs scellés, les exporte
avec `export-security-audit-findings.py` (sévérité `Info`, titre préfixé
`[needs validation]`, ni payload ni patch) et les réimporte avec
`verified=false` dans l'engagement « Security audit skill » de chaque produit.

**Vérification indépendante (20/12)** : `security-audit-run.py verify --day
<date> --skill <skill> --verified <fichier> --verifier openhands:audit-verifier`
rattache à un run scellé les verdicts du sous-agent OpenHands
[`audit-verifier`](../deploy/openhands/agents/audit-verifier.md). Le runner
refuse un vérificateur `openclaw*` (l'auteur), un run non scellé ou altéré
(manifeste), une empreinte omise, ajoutée ou dupliquée, un verdict hors
`confirmed`/`rejected`/`needs_validation` et une seconde vérification ; les
verdicts passent par le validateur Cloudflare épinglé. Il écrit
`verification.json` et `verification-summary.json` (0600) sans modifier les
fichiers scellés, qui restent des reçus réutilisables. L'export DefectDojo de
ces verdicts appartient à nabla-compose.

**Accès en lecture seule (décision du 15/12)** : pour résoudre une étape
`deployment` d'un `validation_plan`, l'agent peut faire des GET ponctuels vers
les points `egress.lan_readonly` du contrat (Prometheus, FastAPI Sample, Gatus)
et l'API Cloudflare avec un jeton en lecture seule. Aucun scan actif ni requête
vers une route applicative ; Vercel et FastAPI Cloud restent hors du périmètre,
faute de jeton en lecture seule. Un finding reste `needs_validation` même
après une telle lecture : seule la vérification indépendante confirme.

**OpenGrep en indices (décision du 20/12)** : `prepare` lance OpenGrep sur les
chemins approuvés du dépôt du jour. Binaire et règles sont épinglés par
nabla-compose (`config/security/opengrep-pins.json`, règles vendorisées
`config/security/opengrep/rules.yml`) et lus dans son clone vérifié (origine,
checkout propre), jamais redéfinis ici ; règles et binaire sont contrôlés par
SHA-256, sans récupération distante. Le contrat d'egress autoriserait GitHub
via le proxy, mais le runner reste hors réseau : `just truenas-apply-coder-cron
security-audit-daily` télécharge le binaire sur la workstation, vérifie son
SHA-256 contre les pins du checkout `~/w/nabla-compose` (`NABLA_COMPOSE_DIR`),
puis l'installe comme le runner dans `/home/coder/.local/opengrep/<version>/opengrep`
(0755, remplacement atomique, sans montage ni egress nouveau). Le scan tourne
avec un HOME temporaire, sans variable de proxy, `--metrics=off` et un délai de
300 s ; avec `unshare -rn` si le conteneur l'autorise, sinon le réseau Docker
`internal` sans proxy n'offre aucune route sortante (champ `network` du
résumé). Le SARIF complet (`opengrep.sarif`) et `opengrep-leads.json` (au plus
50 indices : règle, niveau, chemin relatif, ligne, sans extrait) restent dans
le run privé, en 0600. Pins absents ou binaire non installé :
`OPENGREP_NOT_PROVISIONED` ; empreinte fausse ou échec : `OPENGREP_FAILED`
avec une raison fixe. Aucun de ces cas ne bloque la revue. Un indice n'est
jamais un finding : il ne peut donner qu'une hypothèse `needs_validation`
sourcée par l'agent. **Pas d'import DefectDojo depuis ce chemin** : les
résultats OpenGrep bruts sont importés par le cron TrueNAS séparé de
nabla-compose, pour éviter les doublons.

## Application et recette (workstation autorisée)

Après revue du checkout exact et tests :
```bash
python3 -m unittest discover -s tests -p 'test_coder_cron.py'
python3 -m unittest discover -s tests -p 'test_security_audit_run.py'
bash -n scripts/coder/apply-cron-truenas.sh
just truenas-apply-coder-cron security-audit-daily
```
La commande déploie le runner en tant que coder et déclare le cron avec sa
clé stable, sans redémarrage. Contrôler via `openclaw cron list --all` depuis
le Gateway (un seul nom, prochain passage 00:00). Déclencher un seul
`openclaw cron run <id>` en fenêtre hors charge seulement après revue
du budget et de la config. Vérifier en lecture seule les permissions des
dossiers et summary.json sur le dataset, le SHA, les validateurs, puis la
réutilisation au passage suivant du même dépôt. Un échec ou run incomplet
n'est jamais un constat d'absence de vulnérabilité. Rollback : désactiver
la déclaration par son id exact via cron CLI, garder le dataset intact.
Ne pas effacer un run incomplet pour rejouer sans décision opérateur.

L'agent écrit les six fichiers dans `audit/` de son espace de session, puis
`finish --from audit` les copie dans le run privé ; ils ne quittent `audit/`
qu'une fois le run scellé. Un contenu refusé renvoie `AUDIT_CONTENT_INVALID` et
une raison fixe du runner (jamais un extrait), pour que l'agent corrige et renvoie. L'outil `write` d'OpenClaw
ne sort pas de l'espace de session (`fs.workspaceOnly`) : les 03/12 et 05/12,
gpt-4.1 a réservé le run puis abandonné sur « sandbox inaccessible », dossier
pourtant inscriptible par coder.

**État : DEPLOYED. Runs du 03/12 et du 05/12 réservés mais non scellés ;
celui du 06/12 (nabla-compose) a reçu ses fichiers par `--from`, puis a été
refusé pour une unité `planned`, sans que l'agent connaisse la raison. Raison
renvoyée et recopie à chaque finish : CODED/TESTED. Le 07/12 à 21:30, gpt-4.1 a répondu
`ok` sans lancer le runner (faux positif). Run manuel sur claude-sonnet-5-5 à 21:44 :
`fastapi-sample/run-2026-12-07` scellé en 82 s, validateurs PASS, `incomplete` par conception
(vérification indépendante NOT_RUN), 6 unités couvertes, 1 candidate, 3 différées,
0 finding confirmé : premier run complet de la chaîne, ACCEPTED. Horaire de 21:30 ACCEPTED :
run planifié du 08/12 (claude-sonnet-5-5, 159 s) scellé, `nabla-site-alban/run-2026-12-08`,
validateurs PASS, 6 unités couvertes, 1 candidate, 0 finding confirmé.** Prochaines étapes : recette TrueNAS,
vérification indépendante en environnement dédié sans egress ni secrets,
export des findings confirmés vers DefectDojo/SARIF et ingestion des
synthèses privées par FastAPI Sample, sans exposer les preuves.
