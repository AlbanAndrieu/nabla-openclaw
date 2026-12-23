#!/usr/bin/env bash
# Lanceur compatible PASS_GATE_LAUNCHER de pass-gate.sh : `bash openhands-pass.sh <consigne> [itérations]`.
# Délègue à openhands-pass.py (goal audité, hook de garde, worker taloswkws, coût mesuré) ;
# modèle Claude refusé (ni Claude ni Sonnet pour les passes, décision du propriétaire du 23/12).
set -euo pipefail
exec python3 "$(dirname "$(readlink -f "$0")")/openhands-pass.py" "${1:?consigne}" --max-iterations "${2:-60}"
