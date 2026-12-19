# Tâches — Réception des collecteurs et outils propriétaires

## 1. Résidus à réceptionner

- [ ] 1.1 [GOOGLE-01/02] Conserver les reçus Gmail/Calendar et UI du 06/12 ; recevoir client CLI distant et garde Workstation/ancien Gateway, tunnel par invocation et session main distincte ; tester refus d'identité/scope. Ne pas relancer l'onboarding accepté.
- [ ] 1.2 [FinOps] Recevoir export Usage réel de 30 jours, Fluid Active CPU, mémoire, invocations et ventilation des quatre projets ; transfert SSH expurgé 0600, transitions 50/75/90 %, non-répétition. Timer seulement après un premier relevé automatique valide et décision ; conserver collecteur installé et seuils codés, pas de nouveau plan.
- [ ] 1.3 [NET-01/CRYPTO-01] Recevoir diagnostic câble/R7000/Freebox sur décision avec modèle local ; vérifier tunnel SSH host-key, négociation hybride selon capacité, refus des suites legacy et récupération console avec Workstation. Ne pas rebrancher pfSense ni modifier le réseau.

## 2. Validation et clôture

- [ ] 2.1 Valider le changement avec `openspec validate complete-gateway-collectors --strict` (CLI local épinglé), puis gates natives au SHA exact.
- [ ] 2.2 Enregistrer les preuves/écarts et propriétaires dans la roadmap ; archiver seulement après recette indépendante et revue.
