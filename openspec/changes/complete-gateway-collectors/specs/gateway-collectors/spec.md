## ADDED Requirements

### Requirement: CLI propriétaire sans nouveau connecteur

Le CLI SHALL refuser sans exporter de donnée réelle ni jeton. Les reçus SHALL identifier le SHA, le périmètre et le résultat attendu/observé sans données privées.

#### Scenario: CLI propriétaire sans nouveau connecteur — contrôle négatif
- **WHEN** un compte ou une portée n'est pas autorisé
- **THEN** le CLI SHALL refuser sans exporter de donnée réelle ni jeton.

### Requirement: Relevé et alertes Vercel

Le collecteur SHALL signaler NOT_MEASURED avec provenance et dédupliquer l'alerte, sans zéro fictif ni jeton sur Gateway. Les reçus SHALL identifier le SHA, le périmètre et le résultat attendu/observé sans données privées.

#### Scenario: Relevé et alertes Vercel — contrôle négatif
- **WHEN** Hobby ne fournit pas la mesure ou le fichier est périmé
- **THEN** le collecteur SHALL signaler NOT_MEASURED avec provenance et dédupliquer l'alerte, sans zéro fictif ni jeton sur Gateway.

### Requirement: Diagnostic et transports

Le diagnostic SHALL garder UNVERIFIED et ne pas contourner l'authentification ni basculer vers le cloud. Les reçus SHALL identifier le SHA, le périmètre et le résultat attendu/observé sans données privées.

#### Scenario: Diagnostic et transports — contrôle négatif
- **WHEN** un probe réseau/crypto est indisponible
- **THEN** le diagnostic SHALL garder UNVERIFIED et ne pas contourner l'authentification ni basculer vers le cloud.
