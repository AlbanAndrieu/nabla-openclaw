# Conception — Réception de l'audit indépendant et des preuves CTEM

## Contexte et décisions

H13, CRYPTO-01, audit sécurité quotidien : conserver les preuves historiques et réutiliser les scripts, services et contrats existants. La première tâche non cochée compatible avec la priorité est le point d'entrée ; une preuve manquante reste NOT_RUN, jamais DOWN ou ACCEPTED.

## Responsabilités et dépendances

- **H13** — Conserver le job quotidien et archives ZFS reçus le 11/12 et export needs_validation Info (#88) ; après SF-04, recevoir le worker OpenHands isolé sans egress ni secrets, vérification indépendante des constats et SARIF/DefectDojo. Maintenir une seule planification et distinguer refus/non testé.
- **H13/CRYPTO-01** — Recetter ingestion de compteurs/états expurgés Compose H13 vers FastAPI CTEM et notifications du Gateway sur échec/refus/stale, sans rapports bruts, empreintes sensibles, secrets ni nouveau scanner réseau.

## Risques et rollback

Conserver le contrôle de l'arbre Git propre, les gates natives, le moindre privilège et les preuves privées expurgées. Aucun nouveau cron, token réel en Git, accès admin, installation de skill externe ou déploiement implicite. Avant toute recette connectée : accord opérateur, sauvegarde et retour arrière documentés ; ne pas retirer un ancien chemin avant parité et réception. Les mesures d'un autre SHA ne prouvent pas le HEAD.
