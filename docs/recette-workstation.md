# Recettes Workstation

Les passes de la devbox livrent le code, mais pas les recettes qui demandent
le LAN, un secret Vaultwarden, une YubiKey ou un artefact GitHub privé. Le
20/12, 42 items attendaient ainsi en `RUNTIME` dans six runbooks, dont certains
dataient du 23/11. Personne ne venait les chercher.

Une recette devient donc une **fiche** exécutable par un second agent, sur la
Workstation du propriétaire : la skill [`nabla-recette`](../skills/nabla-recette/SKILL.md),
lancée depuis Claude Code.

## Fiche `docs/recettes/<item>.md`

Une fiche par recette, dans le dépôt qui porte le code. Sections obligatoires,
dans cet ordre (vérifiées par `pass-triage report` et par
`scripts/recette/workstation-recette.py check`) :

```markdown
# Recette <item> — <titre court>

## Item
<identifiant de roadmap>, <fichier source>:<ligne> ; PR qui a livré le code.

## Préconditions
- Accès requis : ControlMaster `truenas`, YubiKey, `bw-session`, artefact…
- Actions réservées éventuelles (fusion, PIN, rotation de secret, WAN,
  suppression, dépense, publication) : elles restent au propriétaire.

## Commandes
```bash
# Lecture seule d'abord, puis la commande de réception versionnée.
just <recette>
```

## Critères d'acceptation
- Sortie attendue (`STATE=PASS`, code 0, compte de lignes…) et SHA déployé.

## Reçu
NOT_RUN
```

Le reçu suit toujours le format
`STATUT — AAAA-MM-JJ — SHA <sha> — preuve expurgée`, avec un statut parmi
`ACCEPTED`, `FAIL` ou `NOT_RUN`. Une preuve ne contient que des statuts, des
comptes et des codes de sortie : jamais de jeton, de clé, de numéro de série
ni de sortie brute. `workstation-recette.py receipt` refuse une preuve qui
ressemble à un secret.

## Roadmap de recettage `docs/roadmap-recettage.md`

C'est l'index des fiches de chaque dépôt :

```markdown
| Fiche | Item | État | Dernier reçu |
|---|---|---|---|
| docs/recettes/h05.md | H05 | NOT_RUN | — |
```

La roadmap principale du dépôt (première source du profil pass-triage) lie
cette roadmap dans ses 40 premières lignes : les recettes en attente passent
avant le reste. Une passe qui écrit ou modifie une fiche est refusée par
`report` si la fiche est mal formée (`RECETTE_FORMAT`), non indexée
(`RECETTE_NON_INDEXÉE`) ou si le lien manque en tête (`RECETTES_EN_TÊTE`).

## Parquage

Dans le runbook de passe :

- `| H05 | RUNTIME | recette TrueNAS | docs/recettes/h05.md |` : une ligne
  `RUNTIME` cite sa fiche, sinon `RECETTE_ABSENTE`.
- `| 0b | DÉCISION (suppression) | … | … |` : seule une action réservée se
  parque. Les catégories sont `fusion`, `matériel`, `secret`, `WAN`,
  `suppression`, `dépense` et `publication`. Une autre `DÉCISION` est refusée
  (`DÉCISION_NON_RÉSERVÉE`) : la passe prend l'option par défaut, la code et
  pose la question dans `## Questions` de la PR.

## Agent de recette (Workstation)

```bash
python3 ~/w/nabla-openclaw/scripts/recette/workstation-recette.py list
```

La commande liste les fiches `NOT_RUN` et `FAIL` de tous les checkouts
`~/w/<dépôt>`. L'agent les prend dans l'ordre de la roadmap de recettage. Pour
chaque fiche, il exécute les commandes sous les règles d'autonomie de la
YubiKey (`~/.claude/CLAUDE.md`), consigne le reçu, met à jour la ligne de
l'index et publie le lot dans la PR Draft du dépôt. Il laisse au propriétaire
les actions réservées, dans un bilan de fin.
