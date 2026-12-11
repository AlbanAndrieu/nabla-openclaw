# Passe de roadmap du 11/12/2026

Le moteur lit désormais les cases à cocher (#76) : 14 items ouverts au lieu de 1.

| item | classe | blocage | réception |
|---|---|---|---|
| 10 | DÉCISION | étape 10 vit dans nabla-compose (autre rédacteur) : 2e lot de retrait des scripts `scripts/workstation/` ; les 2 scripts de la gateway du poste sont retirés par nabla-compose#578 | fusion de nabla-compose#578, puis audit des consommateurs restants |
| GOOGLE-01 | RUNTIME | API et UI ACCEPTED ; seul le client CLI distant reste, suivi par GOOGLE-02 | voir GOOGLE-02 |
| GOOGLE-02 | RUNTIME | 11/12 : `just workstation-openclaw-client setup` → `REMOTE_PROFILE_READY` ; `health` → `UNVERIFIED: gateway_token_not_provided`. La recette réserve l'injection du jeton Gateway au propriétaire, et l'acceptation lit la boîte et l'agenda en privé | le propriétaire injecte `OPENCLAW_GATEWAY_TOKEN` dans son shell privé, puis lance `health`, `tui` et les étapes 2-3 de la [recette](../google-workspace.md#recette--rollback) |
| Audit complet indépendant dans un sandbox dédié | RUNTIME | Décision du propriétaire (11/12) : OpenHands sur Talos. Le worker dédié, sans egress ni secrets, attend l'admission et le transport SF-04 | SF-04 livré, puis un run d'audit sur un worker OpenHands |
| Vérifier aussi Fluid Provisioned Memory | RUNTIME | 11/12 : CLI connectée ; l'export réel est `allowances[]` (`Active CPU`, `Provisioned Memory`, `Function Invocations`…) et non `services[]` : le contrôle CPU actuel répond `NOT_MEASURED` (`active-cpu-not-present`). Correctif à faire dans `scripts/finops/` | lecture de `allowances[]`, puis relevé PASS du contrôle |
| Régénérer le jeton d'application Slack | DÉCISION | Rotation de secret : réservée au propriétaire | nouveau `xapp-` dans Vaultwarden, ancien révoqué |
| SF-01 | RUNTIME | #57 fusionnée et déployée ; la réception des retours PR et Telegram par la devbox n'est pas observée | une passe dont le retour Telegram et la lecture des commentaires GitHub sont constatés |
| SF-03 | RUNTIME | Validateur hors ligne testé ; le benchmark demande LiteLLM et Ollama sur la factory pilote | benchmark des 13 scénarios sur SF-05 |
| SF-05 | RUNTIME | 11/12 : 3 pods OpenHands Running, `/alive` 200 ; aucun LLM ni GitHub branché, aucune tâche réelle | branchement LLM et GitHub restreint, puis une tâche de bout en bout |
| NET-01 | RUNTIME | Réseau sain et panne Pi-hole diagnostiqués ; la panne physique (câble, R7000, Freebox) demande une manipulation | essai câble débranché par le propriétaire |
