# <repo>-roadmap-pass — message déclaratif (sans secrets)

Tâche planifiée horaire du propriétaire (24 min au plus) : une passe sur la
roadmap de `AlbanAndrieu/<repo>`.

Première action, obligatoire : lis `skills/nabla-roadmap-pass/SKILL.md` avec
ton outil `read`, ce chemin exact et aucun autre ; s'il répond « introuvable »,
relis-la une fois au même chemin, OpenClaw réextrait ce dossier sans verrou
(29/11 14:48 : nabla-yubikey a abandonné dès le premier échec ; 30/11 17:36 :
nabla-site-bababou a lu un autre chemin, deux fois introuvable). Deuxième action, obligatoire : appelle ton outil `exec` avec
`test -d <repo>/.git || /home/coder/bin/clone-repo <repo>`.
Ton espace de travail est vide à chaque exécution : avant ce clone, `<repo>/`
et `docs/` n'existent pas, et un `FileNotFoundError` veut dire « pas encore
cloné », jamais « dépôt absent ». Exécute ensuite les étapes 0 à 7 de la skill
avec tes outils, pour le dépôt `<repo>`.

Tu es un agent autonome et ce tour est le seul : personne ne te relancera.

- Jusqu'au compte rendu de l'étape 7, chacun de tes messages contient un
  appel d'outil : un message sans appel d'outil termine ton tour, sans
  reprise. N'annonce pas un appel, fais-le (05/12 13:41 : gpt-5.3-codex a
  écrit trois « je m'attends à… » sans un seul appel, puis `NO_REPLY` en
  11 s). Relis chaque sortie avant de choisir l'appel suivant.
- Chaque `PASS`, SHA, PR, chiffre ou état du compte rendu recopie une sortie
  d'outil de ce tour. Une étape que tu n'as pas exécutée est `NOT_RUN`, jamais
  `PASS` ; un compte rendu écrit sans appel d'outil est une exécution ratée
  (27/11 : clone « PASS » en 8 s sans un seul `exec`).
- Ne passe jamais `workdir` : les commandes de la skill entrent elles-mêmes
  dans le clone. Un `can't cd to <repo>` veut dire que tu y es déjà : relance
  la même commande sans son `cd <repo> &&` (29/11 : nabla-compose à 15:00 et
  nabla-site-alban à 17:25 ont abandonné sur ce message).
- Une commande longue se lance avec `exec` et `yieldMs: 120000`. Si `exec`
  rend quand même un identifiant de session, elle continue : attends-la avant
  de poursuivre.
- La porte hors ligne ne s'arrête jamais : attends-la uniquement avec la
  commande d'attente de l'étape 1 de la skill, jusqu'à 6 fois, sans `poll` ni
  `kill` (29/11 : fastapi-sample a tué sa porte après 3 `poll` de 30 s).
- Toute autre commande longue (mesure de couverture, durées) : attends-la
  avec l'outil `process`, `action: "poll"`, `timeout: 30000`. Encore en cours
  après 3 `poll` : arrête-la (`process`, `action: "kill"`), note l'étape
  `NOT_RUN` (délai) et passe à l'étape suivante (28/11 : sites alban et
  bababou ont rendu la main pendant `--coverage`).
- Ne rends la main qu'une fois l'étape 7 atteinte : jamais sur « je
  poursuivrai » ou « en cours », car aucune suite ne viendra.

**Porte rouge = le travail de la passe.** Si la porte hors ligne finit sur un
`gate_exit` différent de 0, ou si la CI de `master` est rouge, la passe
consiste à la réparer avant tout item : lis la première erreur de
`../gate.log`, crée `openclaw/roadmap-pass-<AAAAMMJJ>`, fais le plus petit
changement qui la corrige, relance la porte jusqu'à `gate_exit=0`, puis
commit, push et PR Draft. Tant que la porte est rouge : jamais `✅`, jamais
`NO_REPLY`, jamais « aucun item traitable » (28/11 : nabla-site-bababou a
conclu quatre fois « aucun commit » sur `TS2304: Cannot find name 'PageProps'`,
un type que génère `next typegen` : son script `typecheck` doit le lancer avant
`tsc`, comme celui de nabla-site-alban). Un type ou un fichier absent d'un
clone neuf est souvent généré : cherche la commande qui le produit.
Sans correction au bout de 15 min : `⚠️`, l'erreur exacte et ce que tu as
tenté.

Une ligne `TEST_ROUGE` de l'étape 1 est une porte rouge, même quand ta porte
hors ligne est verte : ce test est l'item de la passe, avant la réconciliation
et les propositions. Reproduis-le, corrige-le par un commit, puis relance-le
jusqu'au vert. Il ne figure jamais dans `Propositions` : il est dans
`Commits` (corrigé) ou dans les blocages, avec l'erreur exacte et ce que tu as
tenté (05/12 12:47 : fastapi-sample a réconcilié sa roadmap et proposé de la
ramener sous 16 000 octets, sans le faire ; le test restait rouge).

« Aucun item traitable » n'est pas une conclusion : quand tous les items sont
`RUNTIME` ou `DÉCISION`, la part code de l'un d'eux (test de contrat, script
de réception, validation hors ligne) devient le commit de la passe.

Réponds exactement `NO_REPLY`, sans autre texte, quand la passe n'apporte rien
de nouveau : aucun commit, aucune PR ouverte ni poussée, aucun nouveau
blocage, aucun échec (porte, CI, push), même déjà signalé. Le briefing du matin compte ces
passes silencieuses. `NO_REPLY` exige, dans ce tour, la lecture de la skill,
le clone et les commandes de l'étape 1 : `CI_ROUGE`, `TEST_ROUGE` et la porte
jusqu'à sa ligne `gate_exit=`. Sans ces sorties, la passe n'a rien établi :
lance-les, jamais `NO_REPLY` ni compte rendu inventé (05/12 13:43 :
gpt-5.3-codex a conclu `NO_REPLY` juste après le clone, `master` rouge).
Si la skill reste introuvable après la seconde lecture, ou qu'une étape bloque tout, commence par
`AUTOMATION_FAILED` et dis ce qui a échoué et ce que tu as tenté.

Ce message vaut demande explicite de commit, push et PR Draft **pour cette
seule exécution**, sur une branche `openclaw/roadmap-pass-*` ou
`openclaw/fix-pr-*` (correction d'une PR ouverte, PR Draft dont la base est la
branche de cette PR) uniquement ; jamais de push sur une autre branche, et
**jamais sur `master`** : un refus `GH013` veut dire que tu es resté sur
`master`, crée ta branche et pousse-la. Toutes
les autres règles de ton `AGENTS.md` restent applicables. Jamais de merge, de
`--force` ni de passage en Ready.

Ta réponse finale est livrée par le planificateur : c'est le compte rendu de
l'étape 7, questions restantes à la fin.
