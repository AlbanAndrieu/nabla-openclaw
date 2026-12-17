# Passe de roadmap du 11/12/2026

Le moteur lit désormais les cases à cocher (#76) : 14 items ouverts au lieu de 1.

| item | classe | blocage | réception |
|---|---|---|---|
| 10 | DÉCISION | étape 10 vit dans nabla-compose (autre rédacteur) : 2e lot de retrait des scripts `scripts/workstation/` ; les 2 scripts de la gateway du poste sont retirés par nabla-compose#578 | fusion de nabla-compose#578, puis audit des consommateurs restants |
| GOOGLE-01 | RUNTIME | API et UI ACCEPTED ; seul le client CLI distant reste, suivi par GOOGLE-02 | voir GOOGLE-02 |
| GOOGLE-02 | RUNTIME | 11/12 : `just workstation-openclaw-client setup` → `REMOTE_PROFILE_READY` ; `health` → `UNVERIFIED: gateway_token_not_provided`. La recette réserve l'injection du jeton Gateway au propriétaire, et l'acceptation lit la boîte et l'agenda en privé | le propriétaire injecte `OPENCLAW_GATEWAY_TOKEN` dans son shell privé, puis lance `health`, `tui` et les étapes 2-3 de la [recette](../google-workspace.md#recette--rollback) |
| Audit complet indépendant dans un sandbox dédié | RUNTIME | Décision du propriétaire (11/12) : OpenHands sur Talos. Le worker dédié, sans egress ni secrets, attend l'admission et le transport SF-04 | SF-04 livré, puis un run d'audit sur un worker OpenHands |
| Vérifier aussi Fluid Provisioned Memory | RUNTIME | 11/12 : le contrôle CPU lit de nouveau l'export réel (`allowances[]`, CLI 69) et mesure **3,40 h sur 4 h, soit 85 %, `INVESTIGATE`**. La mémoire provisionnée et les invocations sont dans le même export, mais la ventilation par projet n'y figure pas | relevé du heartbeat après déploiement ; ventilation par projet à trouver dans une autre source |
| Régénérer le jeton d'application Slack | DÉCISION | Rotation de secret : réservée au propriétaire | nouveau `xapp-` dans Vaultwarden, ancien révoqué |
| SF-01 | RUNTIME | #57 fusionnée et déployée ; la réception des retours PR et Telegram par la devbox n'est pas observée | une passe dont le retour Telegram et la lecture des commentaires GitHub sont constatés |
| SF-03 | RUNTIME | Validateur hors ligne testé ; le benchmark demande LiteLLM et Ollama sur la factory pilote | benchmark des 13 scénarios sur SF-05 |
| PT-01 | RUNTIME | 17/12 : moteur, protocole 3, mode local sur six dépôts et itérations dans la même Draft (PR #89) codés et testés ; restent la parité exhaustive des reçus face aux portes natives et la comparaison de trois modèles, qui demandent des passes réelles et un budget API | relevé des reçus d'une semaine de passes réelles contre les portes natives, puis budget accordé par le propriétaire pour la comparaison |
| SF-04 | RUNTIME | 17/12 : création vide, transport POST local, admission Telegram et vérificateur codés et testés hors réseau, aucun raccordé (PR #89) ; restent le raccordement Gateway/GitHub, le clone isolé du vérificateur, la preuve que rien ne démarre et le test de collision réel | une tâche de bout en bout sur la factory SF-05 : admission d'un retour Telegram, conversation vide sans démarrage, vérification au SHA exact |
| SF-05 | RUNTIME | 11/12 : 3 pods OpenHands Running, `/alive` 200 ; aucun LLM ni GitHub branché, aucune tâche réelle | branchement LLM et GitHub restreint, puis une tâche de bout en bout |
| NET-01 | RUNTIME | Réseau sain et panne Pi-hole diagnostiqués ; la panne physique (câble, R7000, Freebox) demande une manipulation | essai câble débranché par le propriétaire |
