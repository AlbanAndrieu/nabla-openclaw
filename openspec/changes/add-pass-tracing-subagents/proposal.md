# Proposition — Traçage des passes dans Langfuse et sous-agents OpenHands

## Why

Le 20/12, le scorecard mesure une efficacité de 4,1/10 sur 32 PR de passes,
mais seulement **par PR**, en reconstituant après coup le coût sur une fenêtre
de 30 minutes. On ne sait ni quels items d'une passe coûtent, ni lesquels
aboutissent. Langfuse tourne sur TrueNAS, et LiteLLM y exporte déjà chaque
appel (`langfuse_otel`, clé `openclaw-coder`). Les traces existent donc, mais
sans regroupement par passe, par item ou par sous-agent. Les sous-agents
OpenHands à venir (délégation, vérificateur) ajouteront des conversations
enfants qu'il faudra relier à leur passe.

Vérification préalable (20/12, Agent Canvas 1.67 sur Talos) :

- OpenHands n'a **pas d'intégration Langfuse dédiée**. Il exporte ses traces
  en OpenTelemetry (`OTEL_EXPORTER_OTLP_*`, Laminar facultatif), et Langfuse
  accepte ce protocole sur son point d'entrée OTLP.
- Les sous-agents de projet (`.agents/agents/*.md` du dépôt de travail) sont
  chargés : sonde `/api/sub-agents` du 20/12. L'outil de délégation
  `task_tool_set` est absent des outils par défaut (`enable_sub_agents=False`)
  et doit être déclaré dans le profil.
- Le critic n'est servi que par un service dédié (`critic_server_url`,
  `critic_model_name`). Le service par défaut est hébergé chez All Hands et
  recevrait le code : il est refusé. Le rôle de critic revient donc à un
  sous-agent vérificateur, servi par notre LiteLLM.

## What Changes

- Identité de passe (`PASS_ID`) et journal des items dans l'état de
  pass-triage. Le rapport cite le `PASS_ID`.
- Exporteur sur la Workstation (extension de `pr-scorecard.py`). Il crée dans
  Langfuse une trace par passe (session = dépôt) et un span par item (issue :
  commit, recette, question, parqué). Il y attache le coût et le modèle lus
  dans les SpendLogs, puis pousse les scores de confiance et d'efficacité.
- OpenHands : export OTLP vers le Langfuse TrueNAS. Profil `pass` avec
  `task_tool_set` et `tool_concurrency_limit: 2`. Sous-agents versionnés
  `pass-explorer` et `pass-verifier` ; le second remplace le critic hébergé.
- Aucun changement du Gateway OpenClaw ni des clés LiteLLM dans ce
  changement. Le regroupement natif par requête (métadonnées `session_id`
  envoyées par le Gateway) est une étape ultérieure.

## Capabilities

### New Capabilities

- `pass-tracing` : traçage des passes, des items et des sous-agents dans Langfuse, avec scores d'efficacité.

## Impact

- `scripts/coder/devbox-pass-triage.py` (identité, journal des items),
  `scripts/coder/pr-scorecard.py` (export Langfuse), `deploy/openhands/agents/`
  (sous-agents), nabla-compose pour le profil et l'export OTLP d'OpenHands.
- Données : statuts, durées, coûts et identifiants seulement. Aucun prompt ni
  aucune réponse brute n'est ajouté par l'exporteur au-delà de ce que LiteLLM
  journalise déjà. Langfuse reste local (TrueNAS), sans service cloud.
