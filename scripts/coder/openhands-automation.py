#!/usr/bin/env python3
"""Déclare la passe roadmap d'un dépôt comme automatisation OpenHands planifiée (23/12/2026).

Le serveur d'automatisation du canvas (Automations Service, port 18001, exposé par le canvas sous
/api/automation) planifie lui-même les passes : déclencheur cron, clone du dépôt, AGENTS.md et skills
chargés, conversation avec le profil LLM `coder` (ni Claude ni Sonnet). C'est le planificateur
unique ; la crontab de la workstation ne garde que la porte locale (pass-gate.sh, PASS_GATE_RUNNER=gate).

Usage : openhands-automation.py check|apply <dépôt> [--cron "17 */4 * * *"] [--timeout 1800]
Idempotent : une automatisation du même nom est mise à jour (PATCH), jamais dupliquée.
Rollback : PATCH state=INACTIVE, ou DELETE /api/automation/v1/<id>.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("openhands_pass", HERE / "openhands-pass.py")
oh = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(oh)
PROMPT = HERE.parents[1] / "policies/openhands/roadmap-pass.prompt.md"


def desired(repo: str, cron: str, timeout: int) -> dict:
    return {"name": f"{repo}-roadmap-pass", "description": "Passe roadmap planifiée (pass-triage, moteur OpenHands)",
            "prompt": PROMPT.read_text(encoding="utf-8").replace("<repo>", repo),
            "trigger": {"type": "cron", "schedule": cron, "timezone": "Europe/Paris"},
            "repos": [{"url": f"https://github.com/AlbanAndrieu/{repo}", "provider": "github"}],
            "model": "coder", "timeout": timeout,
            "state": "ACTIVE"}


def drift(current, want):
    return [k for k in ("trigger", "state", "timeout", "model", "prompt", "repos") if current.get(k) != want[k]]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["check", "apply"])
    parser.add_argument("repo")
    parser.add_argument("--cron", default="17 */4 * * *")
    parser.add_argument("--timeout", type=int, default=1800)
    args = parser.parse_args(argv)
    if args.action == "apply" and os.environ.get("PASS_GATE_ROUTING") == "v1":
        print("openhands_automation=REFUSED (single canonical gate; no Canvas activation)")
        return 3
    os.environ.setdefault("OPENHANDS_TARGET", "canvas")
    os.environ.setdefault("OPENHANDS_LOCAL_PORT", "18813")
    canvas = oh.Canvas()
    try:
        want = desired(args.repo, args.cron, args.timeout)
        found = [a for a in canvas.api("/api/automation/v1").get("automations", []) if a.get("name") == want["name"]]
        if len(found) > 1:
            print("openhands_automation=REFUSED (duplicate writers)")
            return 3
        if found:
            current = found[0]
            changed = drift(current, want)
            print(f"openhands_automation={'DRIFT' if changed else 'CONVERGED'} {want['name']} champs={','.join(changed)}")
            if args.action == "apply" and changed:
                if set(changed) & {"model", "prompt", "repos"}:
                    print("openhands_automation=REFUSED (model/prompt/repo drift requires review)")
                    return 3
                body = {k: want[k] for k in ("trigger", "state", "timeout", "description")}
                canvas.api(f"/api/automation/v1/{current['id']}", body, method="PATCH")
                print(f"openhands_automation=UPDATED {want['name']}")
            return 0 if not changed or args.action == "apply" else 3
        print(f"openhands_automation=ABSENT {want['name']}")
        if args.action != "apply":
            return 3
        created = canvas.api("/api/automation/v1/preset/prompt", want)
        print(f"openhands_automation=CREATED {want['name']} id={created.get('id')}")
        return 0
    finally:
        canvas.close()


if __name__ == "__main__":
    sys.exit(main())
