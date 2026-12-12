---
name: nabla-compose-dev
description: Cloner, modifier, tester et publier en PR Draft le dépôt AlbanAndrieu/nabla-compose depuis la devbox. À lire avant toute tâche de code sur nabla-compose.
---

# nabla-compose — boucle de développement sur la devbox

Le clone vient de GitHub, jamais du checkout de déploiement TrueNAS
(`/mnt/cpool/compose/nabla-compose`), qui n'est pas monté dans la devbox et
contient des secrets. Ce dépôt décrit l'infrastructure (TrueNAS, pfSense,
secrets, Cloudflare) : la devbox ne peut **que** modifier le code, jamais
l'appliquer.

Pour une passe roadmap planifiée, les sections de clone, branche, porte et
publication ci-dessous sont réservées au mode interactif. Utilise uniquement
les commandes du moteur `pass-triage` pour ces étapes ; garde les reproductions
ciblées et bornées pour le diagnostic.

## 1. Préparer le clone (une fois par session)

```bash
test -d nabla-compose/.git || /home/coder/bin/clone-repo nabla-compose
cd nabla-compose && git fetch origin master && git status --short --branch
```

Sans `--recurse-submodules` : les sous-modules (`apps/fastapi-sample`,
`apps/openclaw`, `litellm`…) sont d'autres dépôts, hors périmètre ; n'en
initialiser un que si la tâche l'exige, en lecture seule.

Lire ensuite, dans le clone, `AGENTS.md`, puis la seule skill utile dans
`.agents/skills/` (`local-first-quality` décrit les gates). Le mode
d'exécution de la devbox est `AGENT_EXECUTION_MODE=offline` : pas de
TrueNAS, pfSense, Vaultwarden, Docker ni réseau privé.

## 2. Branche de travail

```bash
cd nabla-compose && git switch -c openclaw/<sujet-court> origin/master
```

## 3. Vérifications et règles du dépôt

Elles vivent dans le dépôt, lues par tout exécutant (devbox, OpenHands,
workstation) : lire `nabla-compose/.agents/skills/nabla-compose-dev/SKILL.md` dans le
clone, puis l'appliquer. Ici ne restent que les spécificités de la devbox :
tout ce qui sort de l'allowlist du proxy est `NOT_RUN` avec sa raison.
Si ce fichier manque dans le clone, le signaler (`NOT_RUN`) et s'en tenir
à `AGENTS.md` du dépôt.

## 4. Publier (uniquement sur demande explicite du propriétaire)

Même procédure que la skill `fastapi-sample-dev` (section 4), dans
`nabla-compose/`. Le corps de la PR liste les commandes de réception à
lancer sur la Workstation pour ce qui est resté `NOT_RUN`.
