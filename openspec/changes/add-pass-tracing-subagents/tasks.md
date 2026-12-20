# Tâches — Traçage des passes et sous-agents OpenHands

## 1. Identité et journal des passes

- [ ] 1.1 `start` calcule `PASS_ID`, `report` le cite ; chaque item de `issued` garde préfixe, début et issue (test hermétique).
- [ ] 1.2 La devbox publie un état de passe expurgé (sans chemin privé ni contenu) lisible par la Workstation.

## 2. Export Langfuse (Workstation)

- [ ] 2.1 Créer dans Vaultwarden une clé Langfuse d'ingestion dédiée au projet des passes (propriétaire : création de clé).
- [ ] 2.2 `pr-scorecard.py --langfuse` : trace par passe, span par item, coût et modèle des SpendLogs, identifiants dérivés du `PASS_ID` (export idempotent, tests sans réseau).
- [ ] 2.3 Scores `confidence`, `efficiency`, `usd_per_point` par PR et score d'issue par item ; expurgation des champs suspects.
- [ ] 2.4 Réception : une semaine de passes visible par dépôt, modèle et type d'item ; comparaison avec le scorecard.

## 3. Sous-agents OpenHands

- [x] 3.1 Sonde du 20/12 : sous-agents de projet chargés depuis `.agents/agents/*.md`, `task_tool_set` absent des outils par défaut, critic par service dédié seulement.
- [x] 3.2 Sous-agents versionnés `pass-explorer` (lecture seule) et `pass-verifier` (porte et critère, sans écriture) dans `deploy/openhands/agents/`.
- [ ] 3.3 Profil Agent Canvas `pass` (nabla-compose) : `task_tool_set` déclaré, `tool_concurrency_limit: 2`, `critic_enabled: false`, script `check` puis `apply` versionné.
- [ ] 3.4 Export OTLP d'OpenHands vers le Langfuse TrueNAS (variables du déploiement Talos, clé lue dans Vaultwarden).
- [ ] 3.5 Réception : une tâche de passe déléguant à `pass-verifier`, conversation enfant visible dans Langfuse sous la session parente, aucun appel critic externe.

La roadmap conserve la priorité et les preuves ; ce fichier est le backlog détaillé du lot. Une case cochée ne prouve pas un déploiement.
