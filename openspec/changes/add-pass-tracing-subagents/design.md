# Conception — Traçage des passes et sous-agents

## Contexte

Trois sources de vérité existent déjà :

- pass-triage, pour l'état d'une passe et ses items (`state.json`, `issued`) ;
- les SpendLogs LiteLLM, pour le coût, le modèle et la clé ;
- Langfuse TrueNAS, qui reçoit les générations de LiteLLM.

Le scorecard relie déjà une PR aux SpendLogs par fenêtre temporelle. Il manque
une **unité passe/item** commune aux trois.

## Décisions

1. **Identité de passe.** `PASS_ID = <dépôt>-<AAAAMMJJ>-<start_head[:7]>`,
   calculé par `start`, écrit dans `state.json` et cité par `report`.
   Chaque item émis (`issued`) garde son préfixe (`ROADMAP`, `RECETTES`,
   `TEST_ROUGE`…), son heure de début et son issue.
2. **Export a posteriori depuis la Workstation.** Comme le scorecard,
   l'exporteur lit les états de passe (copie expurgée publiée par la devbox),
   les SpendLogs par fenêtre et par clé, puis écrit dans Langfuse par OTLP/HTTP
   (`/api/public/otel/v1/traces` ; en v4, l'ancienne API d'ingestion refuse
   traces et spans) : une trace par passe, un span par item, des scores
   (`confidence`, `efficiency`, `usd_per_point`). Aucune modification du
   Gateway n'est nécessaire, et l'export est rejouable et idempotent : les
   identifiants sont dérivés du `PASS_ID`, et un registre local évite tout
   second envoi, dont Langfuse ne documente pas l'effet. Le coût reste en
   métadonnée : LiteLLM trace déjà chaque appel.
3. **Sous-agents OpenHands.** Une variable d'environnement OTLP pointe vers
   Langfuse, avec une clé dédiée lue dans Vaultwarden. La conversation
   parente sert de session, et `parent_conversation_id` relie les
   sous-agents.
   - `pass-explorer` : lecture seule (`terminal`, `file_editor` en lecture).
   - `pass-verifier` : rejoue la porte et compare au critère de l'item ; il ne
     modifie rien.
   - La délégation reste bloquante, avec deux appels d'outil en parallèle au
     plus par étape.
4. **Critic.** Pas de critic hébergé (`critic_enabled: false`). Le
   vérificateur en tient lieu. Un service critic auto-hébergé reste une
   option, mais aucun modèle de critic ouvert n'est identifié.

## Risques et protections

- Fuite de contenu : l'exporteur n'envoie que des métadonnées ; les prompts
  restent ceux que LiteLLM journalise déjà, avec les réglages de masquage
  existants.
- Clés : clé Langfuse dédiée, en écriture seule pour l'ingestion, lue par
  `bw-session run` ; jamais dans Git ni dans la devbox.
- Coût : l'exporteur ne fait aucun appel LLM. Les sous-agents consomment le
  budget de la clé OpenHands, sous les plafonds LiteLLM existants.

## Retour arrière

Supprimer la clé Langfuse d'ingestion, retirer la variable OTLP d'OpenHands
et le profil `pass`, et laisser l'exporteur inactif. Les traces déjà écrites
restent consultables ou peuvent être purgées par projet Langfuse.

## Liaison au routage PT-01/R2

Le journal et le scorecard sont l'unique source de traçage de cette migration : [architecture](../complete-factory-pass-triage/design.md#pt-01r2--architecture-cible-et-arbre-de-décision). Une route demandée ne prouve pas l'exécutant ; conserver la donnée réellement attestée par OpenHands/LiteLLM, et NOT_RUN quand elle manque. La mesure d'une maintenance n'est pas une livraison fonctionnelle. Toute extension du format reste rétrocompatible ou explicitement versionnée, avec fixtures de lecture des anciens reçus.
