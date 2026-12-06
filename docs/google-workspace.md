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
diffère, il refuse de l'écraser, sauf une version précédente revue dont le
SHA-256 est épinglé dans le script (06/12 : lecteur de #59). En cas d'installation partielle, contrôler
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

Le jeton n'est **pas** celui de `openclaw gateway auth-token --show` sur la
Workstation : cette commande lit le profil local `~/.openclaw`, donc le jeton
de l'ancien Gateway (refusé le 06/12). Le Gateway TrueNAS lit le sien dans
`gateway.env`, chargé en dernier. Le copier dans le presse-papiers sans
l'afficher :

```bash
ssh truenas 'sudo -n sed -n "s/^OPENCLAW_GATEWAY_TOKEN=//p" /mnt/cpool/secrets/runtime/openclaw/gateway.env' | tr -d '"\n' | wl-copy
```

`/readyz` peut répondre 503 sans gêner l'interface : son champ `failing`
nomme le composant en cause (06/12 : `whatsapp`).

### Client CLI propriétaire (pas un worker)

Profil séparé `truenas`, sans toucher à `~/.openclaw` conservé pour le
rollback. Sur la Workstation vérifiée, une fois le correctif client fusionné :

```bash
just workstation-openclaw-client setup
# Le jeton Gateway est fourni dans le shell privé par le mécanisme de
# secrets approuvé ; jamais en argument, jamais un token OAuth Google.
just workstation-openclaw-client health
just workstation-openclaw-client tui
```

- `setup` crée uniquement le profil 0700 / config 0600 si absent. Il refuse
  une configuration divergente ou un lien ; il ne démarre aucun service.
- `health` et `tui` vérifient que l'ancien Gateway est arrêté, le pin
  Node/OpenClaw et le profil exact. Ils ignorent les chemins ou cibles
  OpenClaw ambiants et les credentials locaux sans rapport. Ils ouvrent
  un tunnel SSH privé dédié à leur invocation, avec vérification de la
  clé hôte et refus d'un port occupé, puis ferment uniquement leur tunnel.
  Ne pas les lancer en parallèle du tunnel manuel pour l'UI.
- `health` ne publie qu'un code de joignabilité ; cela ne valide pas les API
  Google. `tui` ouvre une session main distincte sans livraison automatique
  vers les canaux. L'opérateur peut lire ses résultats en privé.
- Le retour `gateway_token_not_provided` demande l'injection privée du
  jeton Gateway existant ; il ne justifie ni une réautorisation Google
  ni une lecture de secrets par un agent. Si un appairage est demandé,
  suivre la procédure propriétaire approuvée. Aucun fallback local.
- Ne pas utiliser `openclaw chat`, `--local` ou `gateway start` :
  le mode local ne dispose pas du trousseau TrueNAS. L'interface web via
  le tunnel manuel reste une alternative si le pin CLI est indisponible.

Référence : [OpenClaw TUI](https://docs.openclaw.ai/cli/tui).

## Recette / rollback

1. Vérifier le Gateway TrueNAS en service et le service Workstation arrêté ;
   tester distinctement `workstation-openclaw-client health` et
   `workstation-google-check` : Gmail **et** Calendar verified.
2. Depuis l'UI distante authentifiée ou le TUI, ouvrir une session main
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
