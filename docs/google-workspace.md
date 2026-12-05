# Gmail et agenda après migration TrueNAS — 05/12

## Diagnostic

Le contrat de migration indique `source.state=stopped_disabled_rollback_ready`
et `target.status=active` : la Workstation n'exécute plus le Gateway
de production. Ce dernier dispose d'un état neuf, dont le trousseau file
`gogcli` et le binaire `tools/gog` sont persistés sur TrueNAS.
Le briefing du 11/11 attestait les services Gmail et Calendar du compte
alias `openclaw` et six lectures Gmail réussies ; ce n'est pas une preuve
d'authentification aujourd'hui.

Le collecteur Gmail était la seule intégration versionnée utilisant ces
chemins. Aucun lecteur d'agenda partagé ni profil client distant n'était
versionné. Le sandbox historique qui monte des calendriers de la Workstation
n'est pas le Gateway TrueNAS. L'incident précis (client local, jeton, API
ou skill non disponible) est **UNVERIFIED** jusqu'à la recette live.

## Architecture cible

```mermaid
flowchart LR
  WS[Workstation : UI ou CLI distante] -->|SSH : loopback uniquement| GW[TrueNAS Gateway : agent main]
  GW --> READ[Lecteur Google commun]
  BR[Briefing existant : Gmail uniquement] --> READ
  READ -->|gog readonly, alias openclaw| G[Gmail et Calendar primaire]
  READ --- K[Trousseau persistant privé sur TrueNAS]
  W[Coder / workers Software Factory] -. aucun accès .- GW
```

Pas de restauration/copier-coller de trousseau, pas de réactivation du
Gateway Workstation, aucun port public, aucune nouvelle permission SSH,
aucune modification d'agenda ni envoi de mail. Le compte Google est limité
par le grant OAuth réel et par les opérations fixes du lecteur. `--readonly`
est une protection du CLI, pas une preuve que les scopes du grant existant
sont eux-mêmes en lecture seule. La politique de la skill ne constitue pas
une frontière de sécurité autonome ; préserver la séparation de la sandbox
coder, les allowlists privées du Gateway et les contrôles d'identité.

## Déploiement ciblé (opérateur uniquement)

Après revue, fusion et accord de déploiement, sur la Workstation habituelle
avec sa connexion SSH existante :

```bash
cd ~/w/nabla-openclaw
git switch master
git pull --ff-only
just test
NABLA_RUNTIME_CHANGE_APPROVED=yes just truenas-apply-google-workspace
just workstation-google-check
```

Ce script exige des sources fusionnées et non modifiées ; il installe
uniquement le lecteur et la skill du workspace main, en UID 1000, sans
redémarrage, sans toucher à la config ni aux crons. Si un fichier cible
diffère, il refuse de l'écraser. En cas d'installation partielle, contrôler
le conflit puis relancer ; la réinstallation à l'identique est possible.
Le briefing actuel reste en place ; quand sa nouvelle version sera
appliquée par le chemin habituel, elle utilisera le même lecteur Gmail.
Ne pas relancer le briefing ou ajouter l'agenda à Telegram pour cette recette.

`workstation-google-check` utilise le SSH opérateur existant et le
`docker exec --user 1000` fixe ; ne pas accorder ce droit aux agents, ni
déployer de clé SSH d'administration dans un worker. Retour JSON : horodatage,
`checks.gmail`, `checks.calendar` et `PASS` seulement si les deux API
répondent avec un JSON valide (une liste vide est valide). Aucun contenu
de mail/agendas ni stderr Google n'est transmis par la sonde. Elle peut
rafraîchir le jeton du même trousseau, sans mutation de données Google.

| Code | Signification et action opérateur |
| --- | --- |
| verified | API interrogée avec succès, y compris si aucun résultat |
| keyring_unavailable / gog_unavailable | Vérifier l'installation et les permissions du trousseau/binaire sur TrueNAS, sans afficher leur contenu |
| authentication_required | Autorisation Google absente/expirée/révoquée ; réautorisation indépendante, explicitement approuvée, du seul alias OpenClaw |
| permission_unverified | Vérifier les scopes/API Gmail ou Calendar du client OAuth existant |
| network_unverified / timeout / rate_limited | Vérifier DNS, TLS, disponibilité ou quota depuis TrueNAS, pas la configuration Google locale |
| invalid_response / google_unverified | Échec non classifié ou contrat CLI différent ; vérifier la version et les journaux côté opérateur, sans publication de contenu |
| Échec SSH sans rapport | Vérifier SSH, conteneur, installation ; ne pas interpréter comme panne Google |

## Accès depuis la Workstation

Dans un terminal :

```bash
just workstation-openclaw-tunnel
```

Ouvrir http://127.0.0.1:18789/ et s'authentifier avec le **jeton Gateway**
TrueNAS déjà approuvé, par la méthode privée habituelle (jamais le jeton OAuth
Google). Ne pas contourner l'appairage. L'interface contactera le Gateway
TrueNAS, et non le service désactivé de la Workstation. Le tunnel échoue si
le port local est occupé ; identifier son propriétaire sans tuer de processus.

Pour la CLI, profil séparé `truenas`, sans toucher à `~/.openclaw`
conservé pour rollback. Si ce profil n'existe pas, installer le template :

```bash
umask 077
mkdir -p ~/.openclaw-truenas
# Ne pas écraser un profil préexistant.
if [ ! -e ~/.openclaw-truenas/openclaw.json ] && [ ! -L ~/.openclaw-truenas/openclaw.json ]; then
  (set -o noclobber; cat deploy/workstation/remote-client.json > ~/.openclaw-truenas/openclaw.json)
fi
# Dans le shell privé où OPENCLAW_GATEWAY_TOKEN est fourni par le mécanisme
# de secrets approuvé (ne jamais mettre sa valeur dans la commande).
openclaw --profile truenas health
```

Vérifier que le profil effectif est bien celui-ci et qu'aucune variable
d'environnement de chemin/configuration ne redirige l'ancienne instance.
Ne pas utiliser `--local`, `gateway start` ni un fallback local si la
commande distante échoue. Utiliser l'UI pour les demandes agentiques
privées si la CLI ne confirme pas le Gateway ou les permissions.

## Recette / rollback

1. Vérifier le Gateway TrueNAS en service et le service Workstation arrêté ;
   test `workstation-google-check` : Gmail **et** Calendar verified.
2. Depuis l'UI distante authentifiée, ouvrir une nouvelle session main
   privée afin de charger la skill. Demander « Vérifie l'accès à ma boîte
   OpenClaw et à son agenda » ; le modèle doit réellement appeler le lecteur
   `check`, puis rapporter les deux statuts (aucun contenu).
3. Dans la même conversation privée, demander le résumé de la boîte
   (24 h, 40 fils maximum) puis de l'agenda primaire (7 jours, 40 événements
   maximum). Les réponses doivent être non vides ou vides mais attestées ;
   signaler une pagination. Ne transmettre aucune donnée à GitHub ou aux
   groupes Telegram. Vérifier que coder et workers ne peuvent pas accéder
   à la skill/trousseau. Pas d'envoi ni de création d'événement.
4. Si l'accès Google live fonctionne mais pas l'UI, diagnostiquer la
   connexion distante/chargement de skill au lieu de renouveler OAuth.
   Si l'agenda demandé est CalDAV ou un agenda partagé autre que le primaire
   du compte OpenClaw, identifier la source en privé avant toute extension.

Rollback : fermer le tunnel (Ctrl-C), cesser d'utiliser le profil distant ;
le profil historique reste inchangé. Pour le serveur, désactiver la nouvelle
skill en retirant uniquement son fichier installé après vérification de son
empreinte, puis retirer le lecteur **seulement** si le briefing installé
ne l'importe pas ; sinon restaurer d'abord la version précédente du
briefing par le mécanisme opérateur. Aucun trousseau, cron ou fichier
d'état ne doit être effacé.

Références : [OpenClaw Remote access](https://docs.openclaw.ai/gateway/remote),
[gog v0.33.0](https://github.com/steipete/gogcli/tree/v0.33.0),
[gog calendar events](https://gogcli.sh/commands/gog-calendar-events.html).

**CODED** ; tests hermétiques (voir PR). **DEPLOYED / ACCEPTED : NOT_RUN**.
