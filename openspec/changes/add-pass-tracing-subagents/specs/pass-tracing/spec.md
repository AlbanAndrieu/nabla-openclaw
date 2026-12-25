## ADDED Requirements

### Requirement: Identité de passe et journal des items

Chaque passe SHALL porter un `PASS_ID` stable, dérivé du dépôt, de la date et du `start_head`. Chaque item émis SHALL être journalisé avec son préfixe, son heure de début et son issue (commit, recette, question, parqué, bloqué).

#### Scenario: Passe à trois items

- **WHEN** une passe traite un item `RECETTES`, puis un item `ROADMAP` qui aboutit à un commit, puis un item parqué en `DÉCISION (fusion)`
- **THEN** `report` cite le `PASS_ID` et `state.json` contient trois items avec leurs issues respectives.

### Requirement: Trace Langfuse par passe et span par item

L'exporteur Workstation SHALL écrire dans le Langfuse TrueNAS une trace par passe (session = dépôt) et un span par item, avec le modèle, le nombre de requêtes et le coût lus dans les SpendLogs de la clé de la passe. L'export SHALL être idempotent : rejouer l'export ne duplique ni trace ni span.

#### Scenario: Export rejoué

- **WHEN** l'exporteur est lancé deux fois sur la même passe
- **THEN** Langfuse contient une seule trace pour ce `PASS_ID`, avec un span par item.

#### Scenario: SpendLogs illisibles

- **WHEN** la lecture des SpendLogs échoue
- **THEN** la trace est écrite avec un coût `NOT_RUN` et aucun coût n'est estimé.

### Requirement: Scores d'efficacité par passe et par item

L'exporteur SHALL pousser pour chaque PR de passe close les scores `confidence` et `efficiency` du scorecard, et pour chaque item un score d'issue (1 pour un commit testé, 0,5 pour une recette ou une question, 0 pour un parquage ou un blocage), afin de comparer modèles, jobs et types d'item dans le temps.

#### Scenario: Item parqué sans travail

- **WHEN** un item se termine parqué sans commit
- **THEN** son span porte le score d'issue 0 et l'issue `parqué` ou `bloqué`, sans texte libre.

### Requirement: Sous-agents OpenHands tracés et sans critic hébergé

Les conversations OpenHands des passes SHALL exporter leurs traces en OTLP vers le Langfuse TrueNAS, la conversation parente servant de session et les sous-agents étant reliés par `parent_conversation_id`. Le critic hébergé par All Hands SHALL rester désactivé ; la vérification SHALL être faite par le sous-agent `pass-verifier`, servi par le LiteLLM du homelab.

#### Scenario: Délégation à un vérificateur

- **WHEN** l'agent d'une passe délègue la vérification à `pass-verifier`
- **THEN** Langfuse montre la conversation enfant sous la session de la passe, et aucun appel ne part vers un service critic externe.

### Requirement: Données expurgées et local seulement

L'exporteur SHALL n'envoyer que des identifiants, statuts, durées, modèles, coûts et scores ; il SHALL refuser d'exporter un champ qui ressemble à un secret, et SHALL n'écrire que vers le Langfuse du homelab.

#### Scenario: Champ suspect

- **WHEN** une issue d'item contient une chaîne qui ressemble à un jeton
- **THEN** l'exporteur remplace la valeur par `<expurgé>` et signale l'item.

### Requirement: Evidence de route et progrès mesuré

Le journal commun SHALL conserver par item la file, le type, l'identité de tâche, le modèle demandé et le modèle effectivement attesté (ou NOT_RUN), les skills effectivement chargés (ou NOT_RUN), tokens, durée et coût mesurés (ou NOT_RUN), issue, SHA et statut des gates, sans prompt ni secret. Il SHALL distinguer maintenance de livraison et préserver l'export idempotent.

#### Scenario: Modèle demandé différent ou métrique manquante
- **WHEN** une conversation fournit un modèle différent de la route demandée, ou ne fournit pas les tokens/coût/skills
- **THEN** le reçu signale la divergence ou NOT_RUN, jamais une valeur estimée ni une conformité présumée ; exporter via le journal existant, sans nouveau canal.

#### Scenario: Code non livré
- **WHEN** une passe CODE produit seulement un diff documentaire, une correction de CI non liée ou aucune preuve L1 au SHA exact
- **THEN** le reçu ne compte pas une livraison fonctionnelle, même si une PR ou conversation existe.
