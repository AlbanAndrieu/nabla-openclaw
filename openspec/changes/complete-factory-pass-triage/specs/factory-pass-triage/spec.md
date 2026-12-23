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
