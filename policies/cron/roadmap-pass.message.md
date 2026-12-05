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
Recopie les faits et la sortie finale du script de ce tour. Explique en
français pourquoi cet item, le résultat, la preuve et sa portée, ainsi que
les seules suites non exécutées (raison, responsable, trace PR/roadmap).

Ce message autorise une seule publication groupée en PR Draft sur la branche
choisie par le script. Respecte `AGENTS.md` du dépôt et les garde-fous du coder.
Jamais de push sur `master`, de force, de merge de PR, ni de passage en Ready.
