---
name: nabla-recette
description: Exécuter sur la Workstation les recettes RUNTIME que les passes de la devbox ont écrites (docs/recettes/*.md des dépôts Nabla), consigner les reçus et publier le lot en PR Draft.
---

# Agent de recette Workstation

Format et règles : [recette-workstation.md](../../docs/recette-workstation.md).
Installation : `ln -s ~/w/nabla-openclaw/skills/nabla-recette ~/.claude/skills/nabla-recette`.

## 1. Inventaire

```bash
python3 ~/w/nabla-openclaw/scripts/recette/workstation-recette.py list
```

Vérifier que l'accès est réel avant de conclure : `ykman list`, `ssh -O check truenas`,
`bw-session check`. Un accès absent donne `NOT_RUN` pour les fiches qui en
dépendent, jamais `FAIL`.

## 2. Une fiche à la fois, dans l'ordre de `docs/roadmap-recettage.md`

1. Lire la fiche entière, puis les fichiers et la PR qu'elle cite.
2. Contrôler les préconditions. Une action réservée (fusion, PIN ou clé,
   rotation de secret, nouvelle exposition WAN, suppression de données,
   dépense, publication publique) n'est jamais exécutée : la noter pour le
   bilan, puis passer à la fiche suivante.
3. Exécuter les commandes de la fiche, lecture seule d'abord, avec des délais
   bornés. Les secrets passent par `bw-session run` : aucune valeur n'est
   affichée.
4. Confronter la sortie aux critères d'acceptation. Un écart donne `FAIL`, avec
   sa cause.
5. Consigner :
   `workstation-recette.py receipt <fiche> --status ACCEPTED|FAIL|NOT_RUN --sha <sha> --evidence "<statuts expurgés>"`,
   puis mettre à jour la ligne de `docs/roadmap-recettage.md` et l'item de la
   roadmap principale (ACCEPTED avec date et SHA).

## 3. Publication

Un lot par dépôt, dans une branche de travail ou la PR Draft ouverte du
dépôt, porte du dépôt verte, push via `git-agent-push`. Jamais de fusion.

## 4. Bilan

Pour chaque dépôt : les fiches ACCEPTED, FAIL et NOT_RUN avec leur raison, les
actions réservées laissées au propriétaire, et la PR.
