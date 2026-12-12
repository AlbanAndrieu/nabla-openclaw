#!/usr/bin/env python3
"""Transport OpenHands SF-04 : GET local uniquement, aucune mutation."""
import argparse
import http.client
import json
import os
from pathlib import Path
import re
import sys

KEY_ENV = "OPENHANDS_SESSION_API_KEY"
LOCAL_URL = re.compile(r"http://127\.0\.0\.1:(\d{2,5})")
CONVERSATION = re.compile(r"/api/conversations/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
TASK_TAG, SHA_TAG = "nablataskid", "nablatasksha256"
MAX_PLAN = 65_536
MAX_RESPONSE = 1_000_000


def strict_json(raw, limit):
    """Reject oversized, duplicate-key and non-finite JSON documents."""
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("JSON_DUPLICATE_KEY")
            result[key] = value
        return result

    def invalid_constant(_):
        raise ValueError("JSON_NON_FINITE")

    if len(raw) > limit:
        raise ValueError("JSON_TOO_LARGE")
    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid_constant)


def read_local_json(port, path, headers, timeout):
    """One direct HTTP GET; no proxy, redirect, retry or request body."""
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        connection.request("GET", path, headers=headers)
        with connection.getresponse() as response:
            if response.status != 200:
                return response.status, None
            raw = response.read(MAX_RESPONSE + 1)
            if response.length not in (None, 0):
                raise ValueError("HTTP_INCOMPLETE")
            return 200, strict_json(raw, MAX_RESPONSE)
    finally:
        connection.close()


def observe(plan, base_url, api_key, timeout=10):
    """Return (redacted observation, fixed reason); never authorize creation."""
    if not isinstance(plan, dict) or plan.get("backend") != "openhands" or plan.get("status") != "PREPARED_NOT_RUN":
        raise ValueError("PLAN_INVALIDE")
    lookup = plan["lookup"]
    body = plan["create"]["json"]
    path = lookup.get("path", "")
    expected_tags = {TASK_TAG: plan["task_id"], SHA_TAG: plan["task_sha256"]}
    if (lookup.get("method") != "GET" or not CONVERSATION.fullmatch(path)
            or path != "/api/conversations/" + body["conversation_id"]
            or lookup.get("match") != expected_tags or body.get("tags") != expected_tags
            # prepare() porte le non-démarrage dans initial_message.run.
            or (body.get("initial_message") or {}).get("run") is not False
            or plan.get("start_authorized") is not False
            or plan.get("publication_authorized") is not False):
        raise ValueError("PLAN_INVALIDE")
    url = LOCAL_URL.fullmatch(base_url)
    if not url or not 1 <= int(url.group(1)) <= 65535:
        raise ValueError("URL_NON_LOCALE")
    incomplete = {"backend": "openhands", "complete": False, "matches": []}
    if not api_key:
        return incomplete, "CLE_ABSENTE"
    try:
        code, info = read_local_json(int(url.group(1)), path, {"X-Session-API-Key": api_key}, timeout)
    except (OSError, ValueError, http.client.HTTPException, RecursionError):
        return incomplete, "TRANSPORT_INCOMPLET"
    if code == 404:
        return {"backend": "openhands", "complete": True, "matches": []}, "ABSENT_404"
    if code != 200:
        return incomplete, f"HTTP_{code}"
    tags = info.get("tags") if isinstance(info, dict) else None
    if not isinstance(tags, dict) or info.get("id") != body["conversation_id"]:
        return incomplete, "REPONSE_INATTENDUE"
    task_id, task_sha = tags.get(TASK_TAG), tags.get(SHA_TAG)
    if not all(isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v) and v != "0" * 64 for v in (task_id, task_sha)):
        return incomplete, "IDENTITE_ETRANGERE"
    status = info.get("execution_status")
    if not isinstance(status, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}", status):
        return incomplete, "REPONSE_INATTENDUE"
    match = {"id": info["id"], "task_id": task_id, "task_sha256": task_sha, "native_status": status}
    return {"backend": "openhands", "complete": True, "matches": [match]}, "TROUVEE"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path, help="sortie JSON de adapters.py prepare")
    parser.add_argument("--base-url", required=True, help="port-forward local, http://127.0.0.1:<port>")
    args = parser.parse_args()
    try:
        with args.plan.open("rb") as stream:
            plan = strict_json(stream.read(MAX_PLAN + 1), MAX_PLAN)
        observation, reason = observe(plan, args.base_url, os.environ.get(KEY_ENV, ""))
    except (ValueError, KeyError, TypeError, AttributeError, OSError, RecursionError):
        print("REFUS : plan ou paramètres invalides", file=sys.stderr)
        return 2
    print(json.dumps(observation, ensure_ascii=False))
    print(f"lecture : {reason}", file=sys.stderr)
    return 0 if observation["complete"] else 3


if __name__ == "__main__":
    sys.exit(main())
