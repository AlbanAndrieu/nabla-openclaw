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
rendu Telegram en français, 6 lignes au plus : la ligne `Titre Telegram :` du script
sans ce préfixe, les capacités spécifiées et leurs tests en une ligne chacune, et
`Reste :` en une ligne. Sur une ligne `RÉPÉTITION :`, une seule ligne : le titre et
« même cause depuis <heure> ». SHA, commits et réserves détaillées vont dans le corps
de la PR, jamais dans un bloc de code (```). Une seule publication groupée en PR Draft
sur la branche choisie par le script. Respecte `AGENTS.md` du dépôt et les garde-fous
du coder. Jamais de push sur `master`, de force, de merge de PR, ni de passage en Ready.

La réponse finale est du texte UTF-8 brut non vide, 6 lignes et 1 600 caractères
au plus, sans Markdown, HTML, JSON, balise text_markup, bloc de code, backticks
ou guillemets autour du message. URL HTTPS brutes uniquement ; le planificateur
livre le texte, aucun appel à l'outil message. Respecte le verdict de silence
seulement si FINAL le fournit explicitement.
