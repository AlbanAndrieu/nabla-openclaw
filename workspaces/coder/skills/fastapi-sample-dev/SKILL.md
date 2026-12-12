---
name: fastapi-sample-dev
description: Cloner, modifier, tester et publier en PR Draft le dépôt AlbanAndrieu/fastapi-sample depuis la devbox. À lire avant toute tâche de code sur fastapi-sample.
---

# fastapi-sample — boucle de développement sur la devbox

Commandes exactes, à lancer avec `exec` depuis la racine de l'espace de travail
de la session. Ne pas inventer d'autres scripts ou options : en cas de doute,
lire le `justfile` ou le `AGENTS.md` du dépôt.

Pour une passe roadmap planifiée, les sections de clone, branche, porte et
publication ci-dessous sont réservées au mode interactif. Utilise uniquement
les commandes du moteur `pass-triage` pour ces étapes ; garde les reproductions
ciblées et bornées pour le diagnostic.

## 1. Préparer le clone (une fois par session)

```bash
test -d fastapi-sample/.git || /home/coder/bin/clone-repo fastapi-sample
cd fastapi-sample && git fetch origin master && git status --short --branch
```

Lire ensuite, dans le clone, `AGENTS.md`, puis la seule section utile à la
tâche (`just agent-context <ui|api|quality|...>` aide à la choisir). Les skills
du dépôt sont dans `.agents/skills/` ; `local-first-quality` décrit les gates.

## 2. Branche de travail

```bash
cd fastapi-sample && git switch -c openclaw/<sujet-court> origin/master
```

## 3. Vérifications et règles du dépôt

Elles vivent dans le dépôt, lues par tout exécutant (devbox, OpenHands,
workstation) : lire `fastapi-sample/.agents/skills/fastapi-sample-dev/SKILL.md` dans le
clone, puis l'appliquer. Ici ne restent que les spécificités de la devbox :
tout ce qui sort de l'allowlist du proxy est `NOT_RUN` avec sa raison.
Si ce fichier manque dans le clone, le signaler (`NOT_RUN`) et s'en tenir
à `AGENTS.md` du dépôt.

## 4. Publier (uniquement sur demande explicite du propriétaire)

```bash
cd fastapi-sample && git add -- <fichiers modifiés> && git diff --cached --stat
cd fastapi-sample && git commit -m "<type>(<scope>): <résumé en anglais> [skip ci]"
cd fastapi-sample && git push -u origin HEAD
cd fastapi-sample && gh pr create --draft --base master --title "<titre en français>" --body-file <fichier>
```

- Messages de commit au format Conventional Commits, comme l'historique du
  dépôt ; `[skip ci]` seulement en mode local-first demandé par le
  propriétaire, et la PR reste Draft.
- Corps de PR en français : contexte, changements, vérifications
  `PASS`/`FAIL`/`NOT_RUN`, risques. Terminer par
  `Généré par l'agent OpenClaw coder (devbox TrueNAS).`
- Après la PR, donner son URL et s'arrêter : pas de merge, pas de Ready.

## Échecs fréquents

| Symptôme | Cause | Action |
| --- | --- | --- |
| `403` ou `CONNECT tunnel failed` | domaine hors allowlist du proxy | le signaler, ne pas contourner |
| `remote: Permission denied` sur `.github/workflows` | le token n'a pas ce droit, c'est voulu | retirer ce changement |
| `QG_LOCKED` (code 75) | une autre gate tourne sur ce checkout | attendre, ne pas supprimer le verrou |
