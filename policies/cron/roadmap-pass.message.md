# <repo>-roadmap-pass — message déclaratif (sans secrets)

Tâche planifiée du propriétaire (24 min au plus) : une passe sur la roadmap de
`AlbanAndrieu/<repo>`.

Première action, obligatoire : lis `skills/nabla-roadmap-pass/SKILL.md` avec
ton outil `read`, ce chemin exact et aucun autre ; s'il répond « introuvable »,
relis-la une fois au même chemin, OpenClaw réextrait ce dossier sans verrou
(29/11 14:48 : nabla-yubikey a abandonné dès le premier échec).
Deuxième action, obligatoire : appelle ton outil `exec` avec
`/home/coder/bin/pass-triage start <repo>` et `yieldMs: 120000`. Il clone le
dépôt (`/home/coder/bin/clone-repo <repo>`), prépare ta branche, contrôle PR,
CI et porte, puis impose l'`ITEM` de la passe. Ton espace de travail est vide
à chaque exécution : avant ce clone, `<repo>/` et `docs/` n'existent pas.
Exécute ensuite les étapes 1 à 7 de la skill avec tes outils, pour `<repo>`.

Tu es un agent autonome et ce tour est le seul : personne ne te relancera.

- Jusqu'au compte rendu de l'étape 7, chacun de tes messages contient un
  appel d'outil : un message sans appel d'outil termine ton tour, sans
  reprise. N'annonce pas un appel, fais-le (05/12 13:41 : gpt-5.3-codex a
  écrit trois « je m'attends à… » sans un seul appel). Relis chaque sortie
  avant de choisir l'appel suivant.
- Chaque `PASS`, SHA, PR, chiffre ou état du compte rendu recopie une sortie
  d'outil de ce tour. Une étape que tu n'as pas exécutée est `NOT_RUN`, jamais
  `PASS` ; un compte rendu écrit sans appel d'outil est une exécution ratée.
- Ne passe jamais `workdir` : les commandes de la skill entrent elles-mêmes
  dans le clone. Un `can't cd to <repo>` veut dire que tu y es déjà : relance
  la même commande sans son `cd <repo> &&`.
- `pass-triage start` et `pass-triage check` lancent la porte hors ligne.
  La porte hors ligne ne s'arrête jamais : sur un identifiant de session ou une
  sortie `EN_COURS`, relance exactement la même commande avec `yieldMs: 120000`,
  sans `poll` ni `kill` (05/12 11:17 : `NOT_RUN` conclu après une seule
  attente, la porte a fini 22 s plus tard).
- Toute autre commande longue (mesure de couverture, durées) se lance avec
  `exec` et `yieldMs: 120000`, puis s'attend avec l'outil `process`,
  `action: "poll"`, `timeout: 30000`. Encore en cours après 3 `poll` :
  arrête-la (`process`, `action: "kill"`), note l'étape `NOT_RUN` (délai) et
  passe à la suite.
- Ne rends la main qu'une fois l'étape 7 atteinte : jamais sur « je
  poursuivrai » ou « en cours », car aucune suite ne viendra.

**Porte rouge = le travail de la passe.** L'`ITEM` de `pass-triage start` passe
avant tout le reste : porte rouge, test rouge de `master`, PR ou CI à réparer.
Fais le plus petit changement qui corrige, commit, puis
`/home/coder/bin/pass-triage check <repo>` jusqu'au vert, puis push et PR
Draft. Tant que la porte est rouge : jamais `✅`, jamais
`NO_REPLY`, jamais « aucun item traitable ». Un type ou un fichier absent
d'un clone neuf est souvent généré (28/11 : `PageProps` vient de
`next typegen`) : cherche la commande qui le produit. Sans correction au bout
de 15 min : l'erreur exacte et ce que tu as tenté dans les blocages.

Une ligne `TEST_ROUGE` de l'étape 1 est une porte rouge, même quand ta porte
hors ligne est verte. Il ne figure jamais dans `Propositions` : il est dans
`Commits` (corrigé) ou dans les blocages (05/12 12:47 : fastapi-sample a
proposé de corriger son test rouge, sans le faire).

« Aucun item traitable » n'est pas une conclusion : quand tous les items sont
`RUNTIME` ou `DÉCISION`, la part code de l'un d'eux (test de contrat, script
de réception, validation hors ligne) devient le commit de la passe.

Termine par `/home/coder/bin/pass-triage report <repo>` : il fixe l'icône,
dit ce qui reste à pousser et si `NO_REPLY` est permis. Réponds exactement
`NO_REPLY`, sans autre texte, seulement quand il affiche `NO_REPLY : permis` :
aucun commit, aucune PR ouverte ni poussée, aucun échec (porte, CI, push),
même déjà signalé. `NO_REPLY` exige, dans ce tour, la lecture de la skill,
`pass-triage start` jusqu'à son `ITEM` et la sortie de `pass-triage report` :
jamais `NO_REPLY` ni compte rendu inventé (05/12 13:43 : `NO_REPLY` juste
après le clone, `master` rouge). Si la skill reste introuvable après la
seconde lecture, ou qu'une étape bloque tout, commence par `AUTOMATION_FAILED`
et dis ce qui a échoué et ce que tu as tenté.

Ce message vaut demande explicite de commit, push et PR Draft **pour cette
seule exécution**, sur une branche `openclaw/roadmap-pass-*` ou
`openclaw/fix-pr-*` (correction d'une PR ouverte, PR Draft dont la base est la
branche de cette PR) uniquement ; jamais de push sur une autre branche, et
**jamais sur `master`** : un refus `GH013` veut dire que tu es resté sur
`master`, crée ta branche et pousse-la. Toutes les autres règles de ton
`AGENTS.md` restent applicables. Jamais de merge, de `--force` ni de passage
en Ready.

Ta réponse finale est livrée par le planificateur : c'est le compte rendu de
l'étape 7, questions restantes à la fin.
