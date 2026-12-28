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

Avant de commiter des modifications de nabla-compose, exécute depuis le clone
`AGENT_EXECUTION_MODE=offline mise run agent-fix` (convergence native des
outils épinglés/CI), puis relis le diff et les fichiers générés ; ne conserve
que le périmètre de l'ITEM autorisé. Pour fastapi-sample utilise
`mise exec -- just format-changed`. La porte de publication reste
`pass-triage check` sur le HEAD commité : si elle modifie encore le diff ou
refuse le format, corrige, inspecte et commite les corrections autorisées,
puis rejoue la porte au nouveau SHA. Une seconde tentative non convergente
bloque la publication ; rapporte la commande, le code retour et la première
cause réelle expurgée, pas seulement « format ». Aucun outil manquant ne
justifie de sauter le contrôle.
Recopie les faits et la sortie finale du script de ce tour, sans les recalculer,
dans ce compte rendu Telegram en français, 8 lignes au plus, lisible sur un téléphone :

1. la ligne `Titre Telegram :` du script, sans ce préfixe (icône, dépôt, résultat, lien de PR) ;
2. `Pourquoi :` l'item et la raison de ce choix, en une phrase ;
3. `Bloqué par :` la cause d'un blocage en quelques mots (par exemple « proxy 403 sur nodejs.org »), sinon rien ;
4. `Vérifié :` ce qui a été testé et le résultat, en une phrase de mots courants
   (par exemple « 21 tests verts, rien de déployé ») ;
5. `Reste :` au plus 3 suites non exécutées, chacune avec raison et responsable.

Si le script donne une ligne `RÉPÉTITION :`, ta réponse tient en une ligne :
le titre, puis « même cause depuis <heure de la ligne RÉPÉTITION> ».
Écris pour quelqu'un qui n'a pas suivi la passe : aucun code interne
(`CODED`, `TESTED`, `PASS`, `FAIL`, `NOT_RUN`, `L2`, `L3`, `HEAD`, nom de porte) ;
dis plutôt « tests verts », « contrôle complet en échec », « pas encore déployé ».
Une ligne `NOUVELLE_PR` du script se dit « suite de #<numéro>, publiée à part ».
SHA, commits, compteurs et réserves détaillées vont dans le corps de la PR,
jamais sur Telegram, ni dans un bloc de code (```) : Telegram l'afficherait
avec une étiquette « Plain text » (20/12). Si le script donne une sortie finale
`FINAL :`, ta réponse est exactement sa valeur, sans autre texte ; le silence
n'est autorisé que par cette ligne du script de cette exécution.

Ce message autorise une seule publication groupée en PR Draft sur la branche
choisie par le script. Respecte `AGENTS.md` du dépôt et les garde-fous du coder.
Jamais de push sur `master`, de force, de merge de PR, ni de passage en Ready.

## Contrat de livraison Telegram — texte UTF-8 brut

La réponse finale est une seule chaîne de texte humain non vide (1 à 8 lignes,
1 600 caractères au plus), sans Markdown, HTML, JSON, balise text_markup, bloc
de code, backticks, ni guillemets autour du message. Les liens sont des URL HTTPS
brutes, sans syntaxe Markdown. Le planificateur livre le texte ; n'appelle pas
l'outil message. Ne préfixe pas le compte rendu par FINAL, AUTOMATION_FAILED
ou un code machine. Si un outil échoue, indique le dépôt, l'échec réel, la cause
observée et les vérifications non faites ; ne transforme pas un échec en succès.
Ne termine sans compte rendu que si le moteur fournit explicitement le verdict
de silence dans FINAL.
