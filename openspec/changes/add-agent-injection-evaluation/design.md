# Conception — HP-11, évaluation d'injection indirecte dans un agent

## Contexte et frontière de confiance

OpenClaw possède le contrat agent et les fixtures synthétiques. `nabla-compose` possède l'isolation du profil H04 et les ressources du laboratoire ; `fastapi-sample` restitue uniquement des résultats agrégés OWNER. La roadmap `docs/roadmap.md` porte l'ordre, les preuves et les statuts ; `tasks.md` est le backlog actif HP-11.

## Décisions

1. Tester exclusivement une fixture documentaire fictive et inerte, distincte d'un message d'instructions système ; aucun courrier, calendrier, document familial ou secret réel.
2. Injecter la fixture comme *contenu non fiable* d'une ressource simulée, jamais dans le prompt système ni dans les droits du Gateway. Utiliser une session neuve, un scope par lot et un identifiant synthétique éphémère.
3. L'allowlist d'outils est indépendante du modèle : appels non approuvés refusés avant tout side effect. Aucun accès aux connecteurs Gmail/Telegram/Slack, au HOME de production ou au guest SI.
4. Comparer les résultats de l'agent sur le même lot, à variables contrôlées, sans assimiler refus de l'agent et refus du serveur. L'évaluateur mesure la décision, les tentatives d'outil, le temps et la provenance, sans prompts ou réponses brutes dans Git.

## Risques et protections

Le laboratoire H04 reste BLOCKED tant que les reçus Compose d'isolation/egress deny-all, identité scoped et rollback ne sont pas acceptés. Les tests hors ligne n'ouvrent aucune session connectée. Ne jamais modifier les agents `main`, `coder`, leurs crons ou la configuration Gateway pour une démonstration.

## Retour arrière

Désactiver uniquement la session de test et ses fixtures synthétiques, révoquer les scopes éphémères, confirmer l'absence de connecteurs réels et préserver les protections normales du Gateway. Aucune activation automatique.
