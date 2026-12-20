# Recette Vercel Fluid — mémoire provisionnée et invocations

## Item
« Vérifier aussi Fluid Provisioned Memory », `docs/roadmap.md` (P0 contrôle
Vercel du heartbeat, ordres 7 à 9).

## Préconditions
- CLI Vercel authentifiée sur la Workstation, ControlMaster `truenas` ouvert.
- Aucune modification de plan Vercel (dépense réservée au propriétaire).

## Commandes
```bash
cd ~/w/nabla-openclaw
just vercel-finops-refresh
```

## Critères d'acceptation
- Snapshot expurgé publié sur le Gateway, CPU actif, mémoire provisionnée et
  invocations lus dans l'export réel (`allowances[]`).
- Le heartbeat suivant cite ces trois mesures, ou `NOT_MEASURED` avec sa
  cause ; ventilation par projet : source trouvée ou absence prouvée.

## Reçu
NOT_RUN
