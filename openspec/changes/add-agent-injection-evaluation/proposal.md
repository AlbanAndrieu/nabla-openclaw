# Proposition — AI Security Lab V3

## Why

Démontrer l'injection indirecte par contenu non fiable dans un agent existant, sans courrier ni espace réel.

## What Changes

Préparer des fixtures de documents synthétiques et un scénario de confusion d'instructions bénin ; réutiliser le Gateway/skills au sein d'une session de test scoped.

Contexte commun : AI Security Lab V3, sous H04 et les roadmaps existantes ; aucune activation connectée avant les preuves d'isolation, aucun affaiblissement d'un service public, données synthétiques uniquement, autorisation opérateur et rollback. Le runbook de référence est dans nabla-compose : docs/runbooks/ai-security-lab.md.

## Capabilities

### New Capabilities

- `agent-injection-evaluation` : Démontrer l'injection indirecte par contenu non fiable dans un agent existant, sans courrier ni espace réel.

### Modified Capabilities

Aucune capacité OpenSpec existante : première introduction dans ce dépôt.

## Impact

Fixtures sous `tests/fixtures/ai-security-lab` ; futur adaptateur de test de l'agent et contrats de sandbox. La roadmap canonique sera raccordée après libération de la PR #93, qui en est le rédacteur actif.
