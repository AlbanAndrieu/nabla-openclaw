# Conception — Assistant de réponse CyberBench

## Décisions

Réutiliser le moteur pass-triage et l'audit indépendant existants sans nouveau scheduler, writer, accès secret, skill externe ou agent de production. Consommer seulement les recommandations privées autorisées de FastAPI CB-05/07 sous contrat de preuve (findingRef/assetRef/catalogRevision, evidenceRefs, date, modèle/révision, incertitude, mitigation et validation, needs_validation). Aucun journal brut, instruction ou sortie libre de modèle dans le briefing ou un canal. Les états du collecteur H13/H05 et la synthèse 24 h Slack/Telegram restent calculés et rendus selon `define-intrusion-alerting`, y compris VISIBILITE_PERDUE ; aucune notification concurrente. Le pilote ne réécrit pas les alertes existantes, ne transforme pas une hypothèse en incident confirmé.

Le SOAR (Security Orchestration, Automation and Response) initial n'est qu'une simulation ou fiche de décision. Un objet fermé propose un type d'action sur un actif autorisé, preuve, impact, dépendances, vérifications pré/post, rollback, durée de validité et identifiant idempotent. Allowlist de propositions : vérifier, ouvrir un ticket fictif, suggérer correction/configuration ou confinement pour revue. Refuser toute commande arbitraire, exécution de scan, émission de message, blocage IP, isolement, révocation, changement IAM ou clôture DefectDojo. Le modèle ne possède aucun outil d'écriture. La preuve humaine future doit lier le SHA/identifiant, scope, action, durée et validation ; une approbation ne lance encore aucun effet dans cette phase. Authentification et contrôle de politique hors modèle, refus par défaut si non autorisé, expiré, modifié ou dupliqué. Aucun fallback cloud ; kill switch du pilote, trace expurgée et rollback de la simulation.

## Dépendances

P2 après qualification CB-01, CTEM CB-05 et flux CB-06/assistant CB-07 reçus pour données réelles ; P3 après revue des écarts XDR/Deception de CB-09, H04/H10 restent BLOCKED tant que l'isolation n'est pas prouvée. Le code de simulation peut être testé sur fixtures sans accès LAN, Slack, Telegram, coffre ni Gateway. HP-11 conserve ses tests d'injection et l'audit indépendant conserve la validation des findings. Aucun runtime n'est déduit des tests.

## Risques et retour arrière

Suggestion non justifiée → abstention ou needs_validation, état source inchangé. Sortie hostile → schéma fermé ; séparer données et instructions, contrôle déterministe et audit independent. Déduplication idempotente et arrêt pilote ; préserver le briefing et les gates natives. Une future réponse effective exige une nouvelle décision et un changement OpenSpec séparé avec autorisation par action, rollback testé et critères de réception.
