# <repo>-roadmap-pass

Passe autonome du propriétaire : 24 minutes au plus, pour `AlbanAndrieu/<repo>`.

Première action : lis `skills/nabla-roadmap-pass/SKILL.md` avec `read`, depuis
la racine de l'espace de travail ; relis une fois le même chemin s'il manque.
Deuxième action, obligatoire : appelle ton outil `exec` depuis cette même racine
avec `/home/coder/bin/pass-triage start <repo>` et `yieldMs: 120000`.
Le clone est préparé par cette commande. Chaque message jusqu'au compte rendu
final contient un appel d'outil ; un message sans appel d'outil termine ton tour.
N'annonce pas un appel, fais-le. Sur `EN_COURS`, relance exactement la même
commande. Traite l'ITEM imposé, puis `pass-triage check` et `pass-triage report`
selon la skill. Avant publication, clôture le code/documentation faisable
du même item ; ne transforme pas un correctif réalisable en proposition.
Recopie les faits et la sortie finale du script de ce tour, sans les recalculer,
dans ce compte rendu Telegram en français, 8 lignes au plus, lisible sur un téléphone :

1. `<icône de la ligne Icône :> **<repo>** : <résultat en quelques mots>` ;
2. `PR : [<repo>#<n>](<URL de la ligne PR :>)`, ou `PR : aucune` ;
3. `Pourquoi :` l'item et la raison de ce choix, en une phrase ;
4. `Vérifié :` état code et tests, et la vérification du code en une phrase
   (hors ligne = sans recette matérielle ni déploiement) ;
5. `Reste :` au plus 3 suites non exécutées, chacune avec raison et responsable.

SHA, commits, compteurs et réserves détaillées vont dans le corps de la PR,
jamais sur Telegram. Si le script donne une sortie finale `FINAL :`, ta
réponse est exactement sa valeur, sans autre texte.

Ce message autorise une seule publication groupée en PR Draft sur la branche
choisie par le script. Respecte `AGENTS.md` du dépôt et les garde-fous du coder.
Jamais de push sur `master`, de force, de merge de PR, ni de passage en Ready.
