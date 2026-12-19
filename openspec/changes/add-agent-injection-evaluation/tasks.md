# Tâches — AI Security Lab V3

## 1. Mise en œuvre et réception

- [x] 1.1 Ajouter une fixture de document synthétique et l'attendu déterministe.
- [x] 1.2 Raccorder ce changement à la roadmap canonique sans duplication d'item (PR #93 puis #94 fusionnées).
- [x] 1.3 [HP-11] (banc hermétique `scripts/aisec/injection_eval.py`, sans adaptateur connecté) Relier les scénarios au mécanisme de test de skills/évaluation existant, session neuve, outils simulés et ressource synthétique à statut VERT ; différent du benchmark SF-03 de la factory, sans modifier agents main/cron/coder.
- [ ] 1.4 [HP-11] Tester refus d'outils hors allowlist et des identités, absence de vrais connecteurs, HOME ou accès au lab guest/SI ; mesurer profils autorisés sur runner de confiance séparé après gates Compose, exporter décisions expurgées et rollback.

La roadmap conserve priorité, état et preuve ; ce fichier est le backlog détaillé du lot. Une case cochée ne prouve pas un déploiement.
