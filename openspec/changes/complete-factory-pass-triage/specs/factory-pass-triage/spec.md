## ADDED Requirements

### Requirement: Retours PR et Telegram traçables

Le moteur SHALL conserver le suivi sans l'acquitter ni accorder la publication. Les reçus SHALL identifier le SHA, le périmètre et le résultat attendu/observé sans données privées.

#### Scenario: Retours PR et Telegram traçables — contrôle négatif
- **WHEN** un retour PR demeure partiellement traité
- **THEN** le moteur SHALL conserver le suivi sans l'acquitter ni accorder la publication.

### Requirement: Parité des extensions

La publication SHALL être refusée et la CLI native conservée jusqu'à la preuve de parité. Les reçus SHALL identifier le SHA, le périmètre et le résultat attendu/observé sans données privées.

#### Scenario: Parité des extensions — contrôle négatif
- **WHEN** une extension diverge, une gate manque ou un arbre a changé
- **THEN** la publication SHALL être refusée et la CLI native conservée jusqu'à la preuve de parité.

### Requirement: Admission, transport et vérification

La garde SHALL refuser, sans réémission ni mutation. Les reçus SHALL identifier le SHA, le périmètre et le résultat attendu/observé sans données privées.

#### Scenario: Admission, transport et vérification — contrôle négatif
- **WHEN** un worker demande publication directe, un scope non autorisé ou une deuxième exécution
- **THEN** la garde SHALL refuser, sans réémission ni mutation.

### Requirement: Pilote et benchmark indépendant

Le résultat SHALL rester non accepté ; aucun fallback cloud ni activation automatique. Les reçus SHALL identifier le SHA, le périmètre et le résultat attendu/observé sans données privées.

#### Scenario: Pilote et benchmark indépendant — contrôle négatif
- **WHEN** un reçu du worker n'est pas vérifié indépendamment ou dépasse le budget
- **THEN** le résultat SHALL rester non accepté ; aucun fallback cloud ni activation automatique.

### Requirement: Délégation des passes à OpenHands

La porte planifiée SHALL confier au plus un item neuf par passe à OpenHands et SHALL ne jamais appeler un modèle Claude. La sélection SHALL être faite sans modèle et sans modifier la branche ni l'arbre du clone.

#### Scenario: Tâche hors ligne disponible
- **WHEN** une tâche OpenSpec `[hors-ligne]` est ouverte, sans PR `openhands/<clé>` ni envoi récent
- **THEN** la porte SHALL la confier à OpenHands, l'absence de réception runtime restant `NOT_RUN` sans bloquer la livraison.

#### Scenario: Preuve GitHub absente ou lanceur non gardé
- **WHEN** les PR ouvertes sont illisibles ou le lanceur ne refuse pas les modèles Claude
- **THEN** la porte SHALL s'arrêter sans appeler de modèle.

### Requirement: Triage déterministe unique et files indépendantes

Le moteur SHALL utiliser la même sélection typée pour `start` et `delegate`, respecter ordre et dépendances du profil, limiter chaque passe à un item neuf, et ne jamais appeler de modèle pour le triage.

#### Scenario: Tâche indentée et PR Ready
- **WHEN** une PR Ready existe et une tâche OpenSpec `  - [ ] 1.3a [CODE] ...` indépendante est disponible
- **THEN** la file livraison sélectionne cette tâche (sauf claim ou dépendance), sans mutation de la Ready ni appel LLM pour le choix.

#### Scenario: Recette seule ou tâche réservée
- **WHEN** toutes les tâches sont runtime, OWNER, déjà reçues, réservées ou dépendantes d'une preuve indisponible
- **THEN** le moteur rend IDLE ou NOT_RUN, sans fallback sur la ligne de roadmap et sans demander d'action à l'opérateur.

### Requirement: Routage explicite selon la nature du travail

Le moteur SHALL router FORMAT vers outils CPU natifs, DOC vers GPT-4.1 via LiteLLM et OpenHands, CODE vers Astra via LiteLLM et OpenHands, et RUNTIME_WAIT/IDLE/BLOCKED sans modèle. Astra SHALL être exclu de FORMAT et DOC ; Claude SHALL être exclu des passes.

#### Scenario: Correction mécanique ou réconciliation documentaire
- **WHEN** un formatter produit un diff idempotent ou une tâche DOC ne concerne que des documents autorisés
- **THEN** le formatter est exécuté sans modèle, ou OpenHands reçoit explicitement la route GPT-4.1 sans fallback Astra.

#### Scenario: Diff hors catégorie ou alias indisponible
- **WHEN** une tâche DOC touche code, tests, IaC, workflows, politiques ou critères de sécurité, ou que son alias n'est pas autorisé
- **THEN** la publication est refusée ; la tâche peut être reclassée CODE dans une passe ultérieure, sans appel de secours ni changement de profil global.

#### Scenario: Livraison de code
- **WHEN** une tâche CODE admissible est sélectionnée avec quota, délai et worker vérifiés
- **THEN** le lanceur transmet explicitement Astra à OpenHands ; seul un fallback code préautorisé et mesuré est admissible, et aucun Claude.

### Requirement: Convergence des déclencheurs sans double writer

Le scheduler SHALL déléguer à OpenHands via la porte commune et appliquer une admission/idempotence inter-exécutants ; pas de cron concurrent, de profil Canvas global muté ni de retrait du chemin historique avant recette PT-01.

#### Scenario: Deux déclencheurs visent la même tâche
- **WHEN** cron Gateway, gate Workstation ou automation Canvas tentent une sélection déjà réservée
- **THEN** au plus une exécution est admise, les autres s'arrêtent sans appel modèle et sans nouvelle PR.

#### Scenario: Bascule ou rollback incomplet
- **WHEN** les trois passes réelles de parité par profil, la preuve des gates, l'arrêt de l'ancien writer ou le rollback manquent
- **THEN** aucune activation supplémentaire ni suppression du wrapper n'est permise ; la route précédente demeure seule active.

### Requirement: Publication et progrès prouvés

Le moteur SHALL réserver le budget de finalisation, valider le périmètre et les gates natives au SHA exact, n'autoriser que la publication Draft prévue et distinguer livraison fonctionnelle, entretien et recette indépendante.

#### Scenario: Conversation sans livraison ou doc seule
- **WHEN** OpenHands termine sans diff pertinent, ou ne fait qu'une réconciliation documentaire pour une tâche CODE
- **THEN** aucun succès de livraison ni fermeture de tâche CODE n'est compté ; la conversation seule n'acquitte pas la tâche.

#### Scenario: Gate absente ou SHA changé
- **WHEN** une gate est NOT_RUN, échoue ou se rapporte à une autre tête
- **THEN** aucune validation L1/L2/L3 non prouvée n'est déclarée et la publication reste soumise à la politique Draft/gates du dépôt ; jamais de fusion ni réception runtime déduite.
