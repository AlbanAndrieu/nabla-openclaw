# Recette GOOGLE-02 — client OpenClaw distant de la Workstation

## Item
GOOGLE-02, `docs/roadmap.md` (P0 accès Google) ; recette complète dans
[google-workspace.md](../google-workspace.md#recette--rollback).

## Préconditions
- Gateway TrueNAS en service, service OpenClaw Workstation arrêté.
- Jeton Gateway lu par `bw-session run`, exporté dans le seul shell de la
  recette, jamais affiché ni écrit dans un fichier.
- Les étapes 2 et 3 lisent la boîte et l'agenda en privé : aucun contenu dans
  le reçu, seulement les statuts.

## Commandes
```bash
cd ~/w/nabla-openclaw
just workstation-openclaw-client health
just workstation-google-check
```

## Critères d'acceptation
- `health` sans `UNVERIFIED` ; Gmail **et** Calendar `verified`.
- Étapes 2 et 3 de la recette : la skill appelle réellement `check`, puis les
  résumés 24 h / 7 jours sont rendus (vides attestés acceptés).

## Reçu
NOT_RUN
