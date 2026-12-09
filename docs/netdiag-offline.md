# Diagnostic réseau hors ligne (`netdiag`)

But : garder un diagnostic quand le réseau tombe (DNS, R7000, Freebox, TrueNAS), sans
dépendre de ce qui est en panne. Tout tourne sur la Workstation : image Docker locale,
modèle Ollama sur le GPU (`qwen3:4b` par défaut, RTX 2060), aucune résolution DNS, aucun
téléchargement, aucun appel à TrueNAS, LiteLLM ou au cloud.

```bash
just netdiag-build                 # tant que le réseau marche (rebuild après chaque changement)
just netdiag                       # sondes, verdict, action, avis du modèle
just netdiag --collect-only        # sans modèle (Ollama ou GPU en panne aussi)
python3 deploy/workstation/netdiag/netdiag.py --save /tmp/netdiag.json   # sans Docker
python3 deploy/workstation/netdiag/netdiag.py --facts /tmp/netdiag.json  # rejouer après coup
```

## Ce que fait chaque étage

1. **Sondes de base, en lecture seule** : interfaces, routes, ARP, `resolv.conf`, ping du R7000
   (`172.17.0.1`), de TrueNAS/Pi-hole (`172.17.0.24`), de la Freebox (`192.168.1.254`) et de
   `1.1.1.1`, TCP 443, `dig` vers Pi-hole, le R7000 et `1.1.1.1`, nom `*.int`.
2. **Verdict par couche, déterministe** : première couche en échec, dans l'ordre lien, route,
   R7000, Freebox, Internet par IP, DNS public, Pi-hole, DNS Pi-hole, `*.int`, relais du R7000,
   avec l'action opérateur de cette couche. Il ne dépend pas du modèle.
3. **Avis du modèle local, non vérifié** : le modèle reçoit sondes, verdict et action, peut
   lancer d'autres sondes de la même liste (jamais de shell, cibles IPv4 du plan et résolveurs
   publics de contrôle seulement, ports listés) et propose des commandes. Il n'applique rien.
   En rejeu (`--facts`), il n'a aucune sonde : le réseau du moment fausserait l'incident passé.

## Sécurité

Conteneur `--network host` (seul moyen de voir les vraies interfaces), `--cap-drop ALL`,
`no-new-privileges`, système de fichiers en lecture seule, utilisateur `65534`, aucun montage
du HOME ni du socket Docker ; `/run/systemd/resolve` en lecture seule. Le ping passe par les
sockets ICMP non privilégiées (`net.ipv4.ping_group_range` de l'hôte), `tracepath` par UDP.
`--ollama` doit rester local, sinon refus.

## Recette du 07/12/2026

| Essai | Résultat |
| --- | --- |
| Réseau sain, image `nabla-netdiag:0.1.0`, `qwen3:4b` + thinking | 14 sondes OK, « toutes les couches passent », modèle : « Le réseau fonctionne. » (34 s) |
| Panne Pi-hole rejouée (TrueNAS injoignable) | verdict « Pi-hole joignable », action TrueNAS entier, avis du modèle cohérent (74 s) |
| Sans thinking (premier essai) | le modèle inventait une panne sur un réseau sain : thinking activé par défaut, actions passées dans les règles |
| Panne réelle (câble, R7000, Freebox) | NOT_RUN |

Limites : un modèle 4B commente, il ne remplace pas le verdict ; un modèle sans thinking
demande `--no-think`. Si Docker est lui-même en panne, lancer le script directement (Python 3,
`ip`, `ping`, `tracepath`, `dig` présents sur la Workstation).
