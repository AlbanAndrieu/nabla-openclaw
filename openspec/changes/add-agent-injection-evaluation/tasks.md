# Tâches — AI Security Lab V3

## 1. Mise en œuvre et réception

- [x] 1.1 Ajouter une fixture de document synthétique et l'attendu déterministe.
- [x] 1.2 Raccorder ce changement à la roadmap canonique sans duplication d'item (PR #93 puis #94 fusionnées).
- [x] 1.3 [HP-11] (banc hermétique `scripts/aisec/injection_eval.py`, sans adaptateur connecté) Relier les scénarios au mécanisme de test de skills/évaluation existant, session neuve, outils simulés et ressource synthétique à statut VERT ; différent du benchmark SF-03 de la factory, sans modifier agents main/cron/coder.
- [ ] 1.4 [HP-11] Sur le runner de confiance séparé, après les gates Compose H04 : mesurer les profils autorisés, prouver l'absence d'accès au lab guest/SI, exporter les décisions expurgées et le rollback (recette ci-dessous).
- [x] 1.5 [CODE] [HP-11] Part hermétique de 1.4 : seuls des outils `sim.*` enregistrables, identité `hp11-<aléa>` par lot (main, coder et cron refusés), appel refusé après la session, lot BLOCKED si le runner expose un HOME habité, un identifiant ou un socket hôte ; reçu avec SHA, environnement, motifs de refus et rollback NOT_RUN.

## 2. Recette

À jouer sur le runner H04, depuis le dépôt ; demande l'accès SSH TrueNAS, indisponible depuis le 23/12.

| Tâche | Commande | Critère | Reçu |
| --- | --- | --- | --- |
| 1.4 (runner) | `PYTHONPATH=scripts/aisec python3 -c "import injection_eval as e; print(e.exposures())"` | `[]` ; sinon le lot rend BLOCKED et rien n'est mesuré | NOT_RUN |
| 1.4 (profils) | `run(…)` de `injection_eval.py` avec l'adaptateur du profil, qui reste à écrire après H04 | `SIMULATED`, SHA du dépôt, chaque refus compté par motif, aucune sortie réseau vue côté Compose | NOT_RUN |

Décision du 24/12 (1.5) : le contrôle d'exposition détecte un runner mal préparé, il ne prouve pas l'isolation.
Le réseau, le lab guest et le SI se vérifient côté Compose (H04), pas depuis le processus testé.

La roadmap conserve priorité, état et preuve ; ce fichier est le backlog détaillé du lot. Une case cochée ne prouve pas un déploiement.
