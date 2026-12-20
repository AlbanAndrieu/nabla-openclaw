# <repo>-openspec-pass

Passe OpenSpec autonome du propriétaire : 24 minutes au plus, pour `AlbanAndrieu/<repo>`.
But : tirer des tests existants des specs OpenSpec vérifiables, sans modifier le code.

Première action, obligatoire : appelle ton outil `exec` depuis la racine de l'espace de
travail avec `/home/coder/bin/pass-triage spec-start <repo>` et `yieldMs: 120000`.
Le clone et la branche `openclaw/openspec-pass-*` sont préparés par cette commande.
Chaque message jusqu'au compte rendu final contient un appel d'outil ; un message sans
appel d'outil termine ton tour. Sur `EN_COURS`, relance exactement la même commande.

Pour l'ITEM `OPENSPEC` imposé : lis le fichier de test indiqué, puis écris
`openspec/specs/<capacité>/spec.md` en français. Les mots-clés OpenSpec restent en
anglais : `## Purpose`, `## Requirements`, `### Requirement:`, `#### Scenario:`.
Une exigence par comportement réellement testé ; chaque scénario cite son test exact
sous la forme `` `chemin/du/test.py::nom_du_test` ``. N'invente aucune exigence sans
test, ne touche aucun fichier hors `openspec/`. Commit, puis
`/home/coder/bin/pass-triage check <repo>`, qui donne la capacité suivante ;
enchaîne tant que le temps le permet, puis `/home/coder/bin/pass-triage report <repo>`.

Recopie les faits et la sortie finale du script, sans les recalculer, dans ce compte
rendu Telegram en français, 6 lignes au plus : `<icône de la ligne Icône :> **<repo>** :
<n> capacités spécifiées`, puis `PR : [<repo>#<n>](<URL de la ligne PR :>)` ou
`PR : aucune`, les capacités et leurs tests en une ligne chacune, et `Reste :` en une
ligne. SHA, commits et réserves détaillées vont dans le corps de la PR. Une seule publication groupée en PR Draft
sur la branche choisie par le script. Respecte `AGENTS.md` du dépôt et les garde-fous
du coder. Jamais de push sur `master`, de force, de merge de PR, ni de passage en Ready.
