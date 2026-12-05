# État de la boucle de roadmap — 05/12/2026

Mode sprint (`nabla-roadmap-loop`), demandé par le propriétaire le 05/12 vers
23:20. Branche de ce dépôt : `chore/roadmap-20261205`, depuis `origin/master`
`be233ce` (#58). La seule PR ouverte, #59, porte le client Google Workstation :
ce lot n'y est pas mélangé.

## Périmètre de cette session

| Dépôt | Écrivain | Raison |
|---|---|---|
| `nabla-openclaw` | cette session | aucune autre session n'y écrit |
| `nabla-compose` | session IAM (PR #530, `chore/roadmap-20261205`) | un seul auteur pour le portfolio : la preuve H12 de cette session lui est transmise |
| `fastapi-sample` | session « Sample status services » (PR #506 à #508) | rien ici |
| `nabla-yubikey`, `nabla-compose` H11 | sessions factory (PR #10, #529) | rien ici |

## Passe 1 (05/12, 23:20-)

| Item | Statut | Preuve ou blocage |
|---|---|---|
| Tests du master `be233ce` | `TESTED` | `just test` : 244 tests Python OK (8 skipped), node OK |
| PT-01, #56 à #58 sur la devbox | non déployés, bloqués | `apply-cron-truenas.sh` répond `DEVBOX_REPROVISIONNEMENT_INTERDIT` (`legacy_provisioning=false`, SF-04). La devbox garde le pass-triage de #55 (`d0b8038c…`, 15:21) |
| Passes roadmap sur Claude (#55, nabla-compose#515) | `ACCEPTED` sur le coût | `LiteLLM_SpendLogs`, clé `openclaw-coder` : créneau 17:00 à 0,84 USD (58 appels, 90 % en cache), 20:00 à 0,86 USD (65, 91 %), 23:00 partiel à 0,55 USD (87 %). Environ 0,15 USD par passe, 31 USD sur 7 jours pour un plafond de 50 USD |
| Passe fastapi-sample de 23:12 | échec runtime, pas de code | `ECONNREFUSED` vers LiteLLM de 23:15 à 23:16 : conteneur `litellm` redémarré à 23:14 par une autre session (#520/#533) |
| P0 audit sécurité | `CODED`/`TESTED` `080a61d`, déploiement bloqué | runs du 03/12 et du 05/12 réservés par `prepare`, jamais remplis : l'outil `write` est limité à l'espace de session. `finish --from audit` déplace les fichiers écrits dans l'espace ; 10 tests OK. Même garde que PT-01 |
| Amélioration quotidienne fastapi-sample | 3 échecs consécutifs | 05/12 00:45 : gpt-4.1 cherche un outil `skills_read` inexistant. Le message de #56 (lecture par `read`) corrige ce point mais n'est pas déployé (même garde) |
| Heartbeat `main` de 22:32 | erreur isolée | `worker task timed out` à 60 s (gpt-4.1-mini), `consecutiveErrors` 1 |
| H12 nabla-compose (#520) | `DEPLOYED`, refus de périmètre `ACCEPTED` pour la clé coder | `/key/info` : 90 USD / 7 j, groupe `code` ; `legal` et `uncensored` en 403, `coder-small` en 200. Transmis à la session IAM pour #530 |

## Questions parquées

- **Maintenance de l'ancienne devbox.** `legacy_provisioning=false` bloque aussi
  les correctifs des jobs historiques qui tournent encore chaque nuit : l'audit
  sécurité ne se scelle pas, l'amélioration quotidienne échoue, et #56 à #58
  attendent. Faut-il autoriser un déploiement de maintenance (PR qui bascule le
  drapeau le temps d'un `apply`, puis le remet), ou désactiver ces jobs jusqu'à
  l'activation de la factory ?
