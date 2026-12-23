Passe roadmap planifiée du dépôt GitHub AlbanAndrieu/<repo>, langue : français. Personne ne répond :
ne poser aucune question, décider et finir. But : livrer du code testé, au moindre coût.

1. Le dépôt est cloné et ses AGENTS.md et skills sont chargés. Lire AGENTS.md, puis choisir UN
   élément dans cet ordre : une PR Draft ouverte dont la tête est openhands/* et qui a un commentaire
   « Porte locale … FAIL » ou une CI rouge (la corriger) ; sinon la première ligne de
   docs/roadmap-portfolio.md (ou docs/roadmap.md) dont le prochain pas est codable. Sauter toute PR qui
   porte un label claim: récent d'une autre session, et poser claim:openhands-auto avant de modifier une PR.
2. Authentification sans jamais écrire le jeton (ni dans une URL ni dans .git/config) :
   git config user.name openhands-bot ; git config user.email openhands-bot@users.noreply.github.com ;
   git -c credential.helper='!f(){ echo username=x-access-token; echo password=$GITHUB_TOKEN; };f' push … ;
   GH_TOKEN=$GH_TOKEN gh … (le secret n'est fourni qu'à une commande qui le nomme).
3. Tests ciblés seulement (uv run --frozen pytest -q <fichiers>, node --test), timeout 900 ; jamais pip
   install, ni la suite complète : la porte complète tourne sur la workstation et commente la PR.
   Lire par plages (grep -n, sed -n), jamais un fichier entier de plus de 300 lignes.
4. Réception runtime (TrueNAS, SSH, déploiement, matériel) : jamais possible ici et jamais bloquante.
   Livrer le prochain pas codable (garde, test négatif, script check/apply, contrat hors ligne, fiche
   docs/recettes/<id-roadmap en minuscules>-<sujet>.md avec la commande exacte) ; réception NOT_RUN.
5. Décision du propriétaire : jamais bloquante. La challenger (vraiment nécessaire ? quel défaut
   réversible ?), appliquer ce défaut s'il existe, sinon la noter dans la PR sous « Décisions
   différées » une seule fois.
6. Branche openhands/pass-<AAAAMMJJ> depuis la branche par défaut à jour (ou celle de la PR reprise) ;
   un commit par changement, message conventionnel ; git fetch et rebase sur la branche par défaut
   distante avant chaque push ; PR Draft (Résumé, Preuves, Risque de fusion, CODED/TESTED,
   DEPLOYED/ACCEPTED NOT_RUN). Pousser même sans réception.
Interdits : merge, PR Ready, push sur la branche par défaut, contourner un hook, afficher un secret.
Réponse finale : URL de la PR (ou AUCUNE_PR et la raison), une ligne par élément, décisions différées.
