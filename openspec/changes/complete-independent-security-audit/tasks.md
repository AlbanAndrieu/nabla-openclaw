# Tâches — Réception de l'audit indépendant et des preuves CTEM

## 1. Résidus à réceptionner

- [ ] 1.1 [H13] Conserver le job quotidien et archives ZFS reçus le 11/12 et export needs_validation Info (#88) ; après SF-04, recevoir le worker OpenHands isolé sans egress ni secrets, vérification indépendante des constats et SARIF/DefectDojo. Maintenir une seule planification et distinguer refus/non testé. Code du 20/12 : `verify` + sous-agent `audit-verifier` (TESTED) ; recette `docs/recettes/audit-independant.md` NOT_RUN.
- [ ] 1.2 [H13/CRYPTO-01] Recetter ingestion de compteurs/états expurgés Compose H13 vers FastAPI CTEM et notifications du Gateway sur échec/refus/stale, sans rapports bruts, empreintes sensibles, secrets ni nouveau scanner réseau.

## 2. Validation et clôture

- [ ] 2.1 Valider le changement avec `openspec validate complete-independent-security-audit --strict` (CLI local épinglé), puis gates natives au SHA exact.
- [ ] 2.2 Enregistrer les preuves/écarts et propriétaires dans la roadmap ; archiver seulement après recette indépendante et revue.
