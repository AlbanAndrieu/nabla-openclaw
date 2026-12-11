#!/usr/bin/env python3
"""Transport en lecture vers OpenHands (SF-04, tranche 1) : une seule requête GET.

Lit le plan `PREPARED_NOT_RUN` produit par `adapters.py prepare`, interroge
`GET /api/conversations/{uuid}` et écrit l'observation attendue par
`adapters.py reconcile`. Aucun POST, démarrage, réémission ni publication.

- L'URL n'est jamais fournie par la tâche : seul un port-forward local
  (`http://127.0.0.1:<port>`) est accepté, par exemple
  `kubectl -n openhands port-forward svc/agent-server-taloswk02 18000:8000`.
- La clé de session vient de `OPENHANDS_SESSION_API_KEY` (shell privé,
  `bw-session run`) ; elle n'est jamais affichée ni écrite.
- 200 et 404 sont des lectures complètes. 401/403, timeout, 5xx ou réponse
  illisible donnent `complete=false` : jamais une absence, donc jamais une
  création.
"""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.request

KEY_ENV = "OPENHANDS_SESSION_API_KEY"
LOCAL_URL = re.compile(r"http://127\.0\.0\.1:(\d{2,5})")
CONVERSATION = re.compile(r"/api/conversations/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
TASK_TAG, SHA_TAG = "nablataskid", "nablatasksha256"


def observe(plan, base_url, api_key, timeout=10):
    """Retourne (observation, raison) ; la raison reste hors de l'observation."""
    if plan.get("backend") != "openhands" or plan.get("status") != "PREPARED_NOT_RUN":
        raise ValueError("PLAN_INVALIDE")
    lookup = plan["lookup"]
    if lookup.get("method") != "GET" or not CONVERSATION.fullmatch(lookup.get("path", "")):
        raise ValueError("PLAN_INVALIDE")
    if not LOCAL_URL.fullmatch(base_url):
        raise ValueError("URL_NON_LOCALE")
    incomplete = {"backend": "openhands", "complete": False, "matches": []}
    if not api_key:
        return incomplete, "CLE_ABSENTE"
    request = urllib.request.Request(base_url + lookup["path"], headers={"X-Session-API-Key": api_key})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            info = json.loads(response.read(1_000_000))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return {"backend": "openhands", "complete": True, "matches": []}, "ABSENT_404"
        return incomplete, f"HTTP_{error.code}"
    except (OSError, ValueError):  # timeout, refus de connexion, JSON illisible
        return incomplete, "TRANSPORT_INCOMPLET"
    tags = info.get("tags") if isinstance(info, dict) else None
    if not isinstance(tags, dict) or not isinstance(info.get("id"), str):
        return incomplete, "REPONSE_INATTENDUE"
    task_id, task_sha = tags.get(TASK_TAG), tags.get(SHA_TAG)
    if not all(isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v) for v in (task_id, task_sha)):
        # Même UUID, tags absents ou étrangers : à revoir, surtout pas une absence.
        return incomplete, "IDENTITE_ETRANGERE"
    match = {"id": info["id"],
             "task_id": task_id, "task_sha256": task_sha,
             "native_status": str(info.get("execution_status", ""))}
    return {"backend": "openhands", "complete": True, "matches": [match]}, "TROUVEE"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--plan", required=True, type=Path, help="sortie JSON de adapters.py prepare")
    parser.add_argument("--base-url", required=True, help="port-forward local, http://127.0.0.1:<port>")
    args = parser.parse_args()
    try:
        observation, reason = observe(json.loads(args.plan.read_text(encoding="utf-8")),
                                      args.base_url, os.environ.get(KEY_ENV, ""))
    except (ValueError, KeyError, OSError) as error:
        print(f"REFUS : {error}", file=sys.stderr)
        return 2
    print(json.dumps(observation, ensure_ascii=False))
    print(f"lecture : {reason}", file=sys.stderr)
    return 0 if observation["complete"] else 3


if __name__ == "__main__":
    sys.exit(main())
