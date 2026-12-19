## ADDED Requirements

### Requirement: Validation indépendante

Le suivi SHALL rester needs_validation jusqu'à vérification indépendante. Les reçus SHALL identifier le SHA, le périmètre et le résultat attendu/observé sans données privées.

#### Scenario: Validation indépendante — contrôle négatif
- **WHEN** un finding ne possède qu'un reçu déclaratif de l'agent
- **THEN** le suivi SHALL rester needs_validation jusqu'à vérification indépendante.

### Requirement: Notification minimisée

La notification SHALL refuser le contenu privé et distinguer l'absence de preuve d'une panne. Les reçus SHALL identifier le SHA, le périmètre et le résultat attendu/observé sans données privées.

#### Scenario: Notification minimisée — contrôle négatif
- **WHEN** un reçu est incomplet, expiré ou contient un champ privé
- **THEN** la notification SHALL refuser le contenu privé et distinguer l'absence de preuve d'une panne.
