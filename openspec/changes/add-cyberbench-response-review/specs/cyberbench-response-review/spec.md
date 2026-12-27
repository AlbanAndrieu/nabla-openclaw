## ADDED Requirements

### Requirement: Revue des recommandations fondée sur la preuve

OpenClaw SHALL conserver les recommandations en needs_validation jusqu'à examen indépendant et SHALL NOT modifier les états de détection, les findings DefectDojo ou la synthèse déterministe de Compose.

#### Scenario: Source absente ou désaccord

- **WHEN** la preuve est absente, stale, privée hors scope ou le modèle contredit une alerte
- **THEN** la proposition reste non validée et l'état de visibilité source reste visible sans reformulation.

### Requirement: SOAR simulé sans effets

Le pilote SHALL créer une proposition à schéma fermé avec identifiant, preuve, impact, scope et retour arrière ; aucune proposition ni approbation SHALL pouvoir exécuter une action effective dans cette phase.

#### Scenario: Proposition hostile ou approbation rejouée

- **WHEN** une sortie contient une action non autorisée, une commande, un identifiant incohérent, une approbation expirée ou rejouée
- **THEN** le contrôle déterministe refuse, journalise un état expurgé et ne produit aucun effet.

#### Scenario: Simulation approuvée

- **WHEN** une proposition fictive est valide et revue
- **THEN** seuls le plan, son reçu et les résultats de simulation sont produits ; aucun ticket, message ou changement réel n'est émis.

### Requirement: Pas de deuxième ordonnanceur ni de fuite

Le pilote SHALL réutiliser les interfaces existantes de pass-triage et du briefing sans droit additionnel ni nouvelle planification ; les données réelles restent dans le périmètre OWNER autorisé.

#### Scenario: Lot non reçu ou kill switch actif

- **WHEN** une dépendance n'a pas de preuve ou le pilote est désactivé
- **THEN** la simulation reste hors ligne ou NOT_RUN et les alertes existantes continuent indépendamment.
