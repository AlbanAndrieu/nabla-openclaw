---
name: nabla-site-dev
description: Cloner, modifier, tester et publier en PR Draft les sites Next.js AlbanAndrieu/nabla-site-alban et AlbanAndrieu/nabla-site-bababou depuis la devbox. À lire avant toute tâche de code sur l'un de ces deux sites.
---

# nabla-site-alban et nabla-site-bababou — boucle de développement sur la devbox

Deux sites Next.js publics, déployés par Vercel. La devbox a Node 24 et npm 12
(versions exigées par `engines`) ; le proxy n'autorise que GitHub, PyPI et
`registry.npmjs.org`. Remplacer `<site>` par `nabla-site-alban` ou
`nabla-site-bababou`.

Pour une passe roadmap planifiée, les sections de clone, branche, porte et
publication ci-dessous sont réservées au mode interactif. Utilise uniquement
les commandes du moteur `pass-triage` pour ces étapes ; garde les reproductions
ciblées et bornées pour le diagnostic.

## 1. Préparer le clone (une fois par session)

```bash
test -d <site>/.git || /home/coder/bin/clone-repo <site>
cd <site> && git fetch origin master && git status --short --branch
```

Lire ensuite, dans le clone, `AGENTS.md` (mode d'exécution, gates, règles de
publication propres au site) puis la seule skill utile dans `.agents/skills/`.
La devbox n'est ni la Workstation ni le LAN : sondes OWNER/LAN, Vercel, Sops
et navigateurs sont `NOT_RUN`.

## 2. Branche de travail

```bash
cd <site> && git switch -c openclaw/<sujet-court> origin/master
```

## 3. Vérifications et règles du dépôt

Elles vivent dans le dépôt, lues par tout exécutant (devbox, OpenHands,
workstation) : lire `<site>/.agents/skills/<site>-dev/SKILL.md` dans le
clone, puis l'appliquer. Ici ne restent que les spécificités de la devbox :
tout ce qui sort de l'allowlist du proxy est `NOT_RUN` avec sa raison.
Si ce fichier manque dans le clone, le signaler (`NOT_RUN`) et s'en tenir
à `AGENTS.md` du dépôt.

## 4. Publier (uniquement sur demande explicite du propriétaire)

Même procédure que la skill `fastapi-sample-dev` (section 4), dans `<site>/`,
en respectant les règles de commit et de PR de l'`AGENTS.md` du site (par
exemple : pas de `[skip ci]` sur `nabla-site-bababou`).
