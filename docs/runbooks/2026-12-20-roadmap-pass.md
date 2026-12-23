# Passe du 20/12/2026 — reclassement des items parqués

Le parquage du 11/12 gardait 11 lignes `RUNTIME` et une `DÉCISION`. Seules trois
sont des recettes Workstation : elles ont maintenant une fiche. NET-01 demande
une manipulation physique. SF-03, SF-04, SF-05, PT-01, HP-11, l'audit
indépendant et l'étape 10 (retrait des scripts pfSense de nabla-compose) sont
du code : ils ne sont plus parqués et redeviennent des items de passe.

| item | classe | blocage | fiche de recette ou question |
|---|---|---|---|
| GOOGLE-01 | RUNTIME | API et UI ACCEPTED ; reste le client CLI de GOOGLE-02 | docs/recettes/google-02.md |
| GOOGLE-02 | RUNTIME | jeton Gateway et lecture privée sur la Workstation | docs/recettes/google-02.md |
| Vérifier aussi Fluid Provisioned Memory | RUNTIME | CLI Vercel authentifiée sur la Workstation | docs/recettes/vercel-fluid-memory.md |
| SF-01 | RUNTIME | passe devbox nabla-compose à lancer (tunnel `ssht`), puis commentaire du propriétaire sur sa Draft | docs/recettes/sf-01.md |
| Audit complet indépendant dans un sandbox dédié, e | RUNTIME | verdicts OpenHands sur un run scellé réel | docs/recettes/audit-independant.md |
| SF-03 | RUNTIME | 13 scénarios sur OpenHands local_only, publieur SF-04 pour E11 | docs/recettes/sf-03.md |
| SF-04 | RUNTIME | pas de bascule avant qualification des passes OpenHands ≥ devbox (propriétaire, 23/12) ; devbox et OpenHands en parallèle ; reprise vers le 26/12 | docs/recettes/sf-04.md |
| SF-05 | RUNTIME | dépend de la bascule SF-04, des 13 scénarios SF-03 et de PT-01 ; chart H11 dans nabla-compose | docs/recettes/sf-05.md |
| PT-01 | RUNTIME | reçus L1/L2/L3 réels au SHA dans les clones FastAPI et Bababou | docs/recettes/pt-01.md |
| HP-11 / AISEC | RUNTIME | runner de confiance après gates Compose H04 | docs/recettes/hp-11.md |
| NET-01 | DÉCISION (matériel) | en attente sur décision du propriétaire (23/12) : essai câble débranché (R7000, Freebox) | manipulation par le propriétaire, non planifiée |
