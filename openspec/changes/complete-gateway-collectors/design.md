# Conception — Réception des collecteurs et outils propriétaires

## Contexte et décisions

GOOGLE-01/02, FinOps Vercel, NET-01, CRYPTO-01 : conserver les preuves historiques et réutiliser les scripts, services et contrats existants. La première tâche non cochée compatible avec la priorité est le point d'entrée ; une preuve manquante reste NOT_RUN, jamais DOWN ou ACCEPTED.

## Responsabilités et dépendances

- **GOOGLE-01/02** — Conserver les reçus Gmail/Calendar et UI du 06/12 ; recevoir client CLI distant et garde Workstation/ancien Gateway, tunnel par invocation et session main distincte ; tester refus d'identité/scope. Ne pas relancer l'onboarding accepté.
- **FinOps** — Recevoir export Usage réel de 30 jours, Fluid Active CPU, mémoire, invocations et ventilation des quatre projets ; transfert SSH expurgé 0600, transitions 50/75/90 %, non-répétition. Timer seulement après un premier relevé automatique valide et décision ; conserver collecteur installé et seuils codés, pas de nouveau plan.
- **NET-01/CRYPTO-01** — Recevoir diagnostic câble/R7000/Freebox sur décision avec modèle local ; vérifier tunnel SSH host-key, négociation hybride selon capacité, refus des suites legacy et récupération console avec Workstation. Ne pas rebrancher pfSense ni modifier le réseau.

## Risques et rollback

Conserver le contrôle de l'arbre Git propre, les gates natives, le moindre privilège et les preuves privées expurgées. Aucun nouveau cron, token réel en Git, accès admin, installation de skill externe ou déploiement implicite. Avant toute recette connectée : accord opérateur, sauvegarde et retour arrière documentés ; ne pas retirer un ancien chemin avant parité et réception. Les mesures d'un autre SHA ne prouvent pas le HEAD.
