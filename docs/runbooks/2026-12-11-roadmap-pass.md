# Passe de roadmap du 11/12/2026

Le moteur lit désormais les cases à cocher (#76) : 14 items ouverts au lieu de 1.

| item | classe | blocage | réception |
|---|---|---|---|
| 10 | DÉCISION | étape 10 vit dans nabla-compose (autre rédacteur) : 2e lot de retrait des scripts `scripts/workstation/` ; les 2 scripts de la gateway du poste sont retirés par nabla-compose#578 | fusion de nabla-compose#578, puis audit des consommateurs restants |
| GOOGLE-01 | RUNTIME | API et UI ACCEPTED ; seul le client CLI distant reste, suivi par GOOGLE-02 | voir GOOGLE-02 |
| GOOGLE-02 | RUNTIME | 11/12 : `just workstation-openclaw-client setup` → `REMOTE_PROFILE_READY` ; `health` → `UNVERIFIED: gateway_token_not_provided`. La recette réserve l'injection du jeton Gateway au propriétaire, et l'acceptation lit la boîte et l'agenda en privé | le propriétaire injecte `OPENCLAW_GATEWAY_TOKEN` dans son shell privé, puis lance `health`, `tui` et les étapes 2-3 de la [recette](../google-workspace.md#recette--rollback) |
