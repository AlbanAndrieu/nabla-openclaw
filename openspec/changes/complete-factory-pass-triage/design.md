# Conception — Réception Software Factory et moteur commun

## Contexte et décisions

SF-01, SF-03, SF-04, SF-05, PT-01, H11/H20 : conserver les preuves historiques et réutiliser les scripts, services et contrats existants. La première tâche non cochée compatible avec la priorité est le point d'entrée ; une preuve manquante reste NOT_RUN, jamais DOWN ou ACCEPTED.

## Responsabilités et dépendances

- **SF-01** — Recetter sélection d'un ITEM, identifiants durables des commentaires GitHub, réception Telegram et statut NOT_RUN distinct de FAIL. Vérifier un seul accusé sur correction au SHA prouvé.
- **PT-01** — Recevoir les extensions FastAPI, Compose, Site/Bababou et autres profils autorisés au même SHA, avec reçus et portes L1/L2/L3 réelles. Conserver six dépôts en mode local, tests hermétiques et parité #93 ; corriger seulement les écarts. Ne pas installer automatiquement ni déplacer le scheduler.
- **SF-04** — Terminer câblage admission/transport de #90 et bundle natif, runner et vérificateur indépendant ; contrôler identité de tâche, non-réémission, rollback testé et scopes GitHub App dédiés. Slack F18 en sortie seule, secrets non exportés. Aucun double cron, writer ou élargissement de dépôt.
- **SF-05/SF-03** — Recevoir les 13 scénarios (modèle simulé puis Ollama local-only via LiteLLM, modèles cloud uniquement selon autorisation/budget), CPU/RAM/disque, coûts, latence, sauvegarde PV et retour arrière avec Compose H11 et Workstation W16. Vérifier trois jobs spécialisés et un seul ordonnanceur avant bascule, sans HOME, socket hôte, accès admin ni GPU implicite.

## Risques et rollback

Conserver le contrôle de l'arbre Git propre, les gates natives, le moindre privilège et les preuves privées expurgées. Aucun nouveau cron, token réel en Git, accès admin, installation de skill externe ou déploiement implicite. Avant toute recette connectée : accord opérateur, sauvegarde et retour arrière documentés ; ne pas retirer un ancien chemin avant parité et réception. Les mesures d'un autre SHA ne prouvent pas le HEAD.
