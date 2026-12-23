#!/usr/bin/env bash
# Lanceur de pass-gate.sh pour un worker OpenHands (PASS_GATE_LAUNCHER) : clé LiteLLM openhands-pass,
# budget séparé de celui du canvas. Réglages : OPENHANDS_TARGET, OPENHANDS_MODEL, OPENHANDS_BUDGET_USD.
# Usage : openhands-worker-launcher.sh <consigne> [itérations]
set -euo pipefail
if grep -qiE 'claude|anthropic|sonnet|opus|haiku|fable' <<<"${OPENHANDS_MODEL:-}"; then
  echo "modèle Claude refusé pour une passe : ${OPENHANDS_MODEL}" >&2
  exit 4
fi
export OPENHANDS_TARGET=${OPENHANDS_TARGET:-worker:taloswkws}
exec python3 "${OPENHANDS_PASS:-$(dirname "$(readlink -f "$0")")/openhands-pass.py}" "$1" --max-iterations "${2:-60}"
