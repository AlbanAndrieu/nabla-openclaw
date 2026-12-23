# Blocages « propriétaire » contestés — 23/12/2026

Classification transverse appliquée par toute passe (`skills/nabla-roadmap-pass/SKILL.md`,
section « Décisions »). Une passe qui rencontre un ID ci-dessous applique sa ligne : défaut
pour **FAUSSE**, commande pour **DIAGNOSTIC** (exécutée si elle ne demande ni SSH, ni LAN, ni
secret ; sinon recopiée dans la fiche `docs/recettes/<item>.md` avec `RUNTIME_WAIT`).
**VRAIE** reste dans `docs/owner-questions.md` du dépôt, avec le défaut gardé en attendant.

Relevé fait sur `origin/master` de chaque dépôt le 23/12 ; une ligne de roadmap modifiée
depuis prime sur ce tableau.

## FAUSSE : défaut à appliquer, marqueur à retirer

| Dépôt | ID | Défaut |
|---|---|---|
| nabla-site-alban | AUTH (exposition, rang) | Émetteur `https://keycloak.albandrieu.com/realms/nabla` déjà public (découverte OIDC HTTP 200, confirmé par le propriétaire) ; rang après A6. |
| nabla-site-alban | AUTH (variables) | `SITE_SESSION_SECRET` aléatoire généré par script et client OIDC public : travail Workstation (`bw-session`, CLI Vercel), pas une décision. |
| nabla-site-alban | A1, A9 V3, ordre des rangs | Déjà requalifiés dans `docs/owner-questions.md` du site. |
| nabla-site-bababou | BB-12 | Rang après BB-10. |
| nabla-site-bababou | BB-06 | Donnée attendue, pas une décision : registre inchangé, statut `DATA_WAIT`. |
| nabla-site-bababou | BB-08 | Offre Hobby déjà décidée ; seules les alertes restent (voir DIAGNOSTIC). |
| fastapi-sample | Lien DefectDojo | Déclaration LAN au catalogue V2, pas WAN : `git -C nabla-compose grep -n defectdojo.int origin/master`. |
| fastapi-sample | CI-01 | Décisions du 22/12 déjà prises. |
| fastapi-sample | H05 : `TRUENAS_SERVICE_STATUS_RELAY_SEND_INACTIVE` | Déjà `true` dans Compose (nabla-compose#627) ; retour arrière `false`. |
| fastapi-sample | H17 : lecteurs V1 | Catalogue V2 accepté par le propriétaire le 23/12 ; aucun lecteur V1 dans FastAPI (inventaire du 17/12). |
| fastapi-sample | Alertes Dependabot sans correctif | Les laisser ouvertes : un rejet masquerait un correctif futur. |
| fastapi-sample | AISEC : appels cloud des évaluations | Budget du groupe LiteLLM `coder` (30 USD / 7 j), décidé le 23/12 ; matrice hors ligne d'abord, cas synthétiques seulement. |
| fastapi-sample | H21 : FreshRSS sur le Site Alban | Activation décidée le 23/12 (Cloud HTTP 200, 2 articles) ; variables Vercel à poser par le propriétaire. |
| fastapi-sample | Jobs PostgreSQL/Redis obligatoires | Non (décision du 23/12) : ils restent facultatifs. |
| fastapi-sample | Deception, profils TrueNAS (H04/H10) | Prouver l'isolation d'abord (décision du 23/12) ; aucune activation avant. |
| tous | Passe lancée à la main avec Claude | Autorisée dans la session du propriétaire (23/12) ; `pass-gate.sh` et les crons restent sans Claude. |
| nabla-compose | `claude setup-token`, confiance du dossier | Sans objet : les passes n'utilisent plus Claude (moteur Codex, `codex login` déjà actif). |
| nabla-compose | OpenCRE, H08 | Déjà décidés : ne pas déployer. |
| nabla-compose | IPS inline | Défaut en place : alerte seule. |
| nabla-openclaw | Modèle du job d'audit | Déjà accepté. |
| nabla-openclaw | Retrait des scripts Workstation de Compose | Changement de code : PR ordinaire. |
| ansible-workstation | W08 | Cadence APT faite le 29/11. |
| ansible-workstation | W11 | Défaut : conserver `~/.gvm` et `~/.nvm` (aucune suppression). |

## DIAGNOSTIC : la passe tranche par une commande

| Dépôt | ID | Commande |
|---|---|---|
| nabla-site-alban | A6 | Playwright a11y, projets mobiles compris, contre l'URL de production publique. |
| nabla-site-bababou | BB-08 alertes | `vercel usage` sur la Workstation (fiche bb08). |
| fastapi-sample | RUN-01 | Réception API reçue le 17/12 ; reste le rendu de l'UI OWNER, à ouvrir avec la connexion du propriétaire. |
| fastapi-sample | Relais #597 | `git -C nabla-compose grep -n RELAY_SEND_DETAIL origin/master`, puis `truenas-ops check` (Workstation). |
| fastapi-sample | H17 : reçu Cloud | `GET /api/homelab/versions` avec une identité OWNER ou une clé de diagnostic (Workstation) ; aucune clé n'est donnée à la passe. |
| nabla-compose | H19 | `git grep -nE 'trusted_(proxies|networks)|ip_ban' origin/master -- apps/` |
| nabla-openclaw | `.env APP_DOMAIN` | `truenas-ops check` (Workstation). |
| nabla-yubikey, ansible-workstation | Recette PAM | `mise run audit-drift` (ansible, lecture seule). |
| ansible-workstation | W16 | Recette H11/SF-05 côté Compose. |

## VRAIE : reste au propriétaire

Fusion des PR ; Stripe A5 et Marketplace (paiement, dépense) ; BB-01 (classement public),
BB-04 (bascule de `/`), BB-07 (WAN) ; DAST-01/03 (tarifs et plafonds ; défaut pour la
portée : actifs publics du catalogue) ; H07 (remplaçant du Netgate) ; H10 (clé tailscale) ;
Discord et import de clé Vaultwarden ; PIV 0x82 ; suppression de la copie NAS du fichier
clé ; fastapi-sample : activation de Deception, des profils TrueNAS ou de la DAST
connectée (H04/H10/H13) une fois l'isolation prouvée ; W02 (fournisseur hors site) ; W05 (MOK, Secure Boot à la console) ; SSD `sdc`.
