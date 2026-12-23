#!/usr/bin/env python3
"""Confie une passe à OpenHands (canvas sur Talos) et attend son résultat (23/12/2026).

Moteur cible des passes (décision du propriétaire : « Le moteur doit etre openhands »). Fonctions
OpenHands utilisées, toutes vérifiées sur le canvas 1.67 :
- mode objectif (`/goal`) : l'agent poursuit l'objectif et l'audite, avec plusieurs tours si besoin. C'est la
  relance sous condition, native : une passe qui s'arrête sur une annonce (« je vais livrer ») est
  reprise tant que l'objectif (PR livrée ou AUCUNE_PR justifiée) n'est pas atteint ;
- hook `pre_tool_use` sur le terminal : refuse `pip install`, `gh pr merge`, `--no-verify`, un push
  vers master/main (le hook bloque l'action, l'agent voit le refus et change d'approche) ;
- plafond de coût `max_budget_per_run`, `max_iterations`, `stuck_detection` ;
- secrets GitHub par `LookupSecret` (une conversation de l'API ne reçoit pas les secrets enregistrés) ;
- coût, modèle et tokens relevés dans `stats.usage_to_metrics` ;
- sous-conversations : la consigne peut demander une relecture par `start_child_conversation` en
  worktree (outil natif du canvas).
La clé de session n'est jamais affichée ni écrite. Sans OPENHANDS_URL, accès par
`kubectl port-forward` (workstation) ; avec OPENHANDS_URL (devbox, `openhands.int`),
OPENHANDS_SESSION_API_KEY et, derrière Traefik, OPENHANDS_BASIC_AUTH (user:mot de passe).

Usage : openhands-pass.py <consigne.txt> [--max-iterations 120] [--budget 3] [--goal-rounds 3]
Sortie : OPENHANDS_CONVERSATION=, OPENHANDS_STATUS=, OPENHANDS_COST=, puis la réponse finale.
Code : 0 si l'objectif est atteint (finished), 1 sinon, 2 si OpenHands est injoignable.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

TERMINAL = {"finished", "error", "stuck", "paused", "waiting_for_confirmation"}
STABLE_POLLS = int(os.environ.get("OPENHANDS_STABLE_POLLS", 3))
# Refus d'outil (regex sur l'entrée de l'action terminal, JSON sur stdin ; code 2 = bloquer).
# 23/12 18:05 : l'agent a mis ${GITHUB_TOKEN} dans l'URL du remote (jeton en clair dans .git/config).
DENY = (r"pip3? install|uv (pip|tool) install|gh pr (merge|ready)|--no-verify"
        r"|push[^\n]*\b(origin\s+)?(HEAD:)?(master|main)\b"
        r"|https://[^ /]*(TOKEN|\$\{?GH|ghp_|github_pat_)[^ /]*@")


def guard_command() -> str:
    """Commande du hook : stdlib seule, aucune dépendance dans le pod."""
    code = f"import re,sys; sys.exit(2 if re.search(r'{DENY}', sys.stdin.read()) else 0)"
    return f'python3 -c "{code}"'


def build_conversation(profile: str, session: str, max_iterations: int, budget: float, tags: dict) -> dict:
    lookup = {name: {"kind": "LookupSecret", "url": f"http://127.0.0.1:8000/api/settings/secrets/{name}",
                     "headers": {"X-Session-API-Key": session}} for name in ("GITHUB_TOKEN", "GH_TOKEN")}
    return {
        "agent_profile_id": profile, "workspace": {"working_dir": "workspace/task"},
        "max_iterations": max_iterations, "max_budget_per_run": budget, "stuck_detection": True,
        "autotitle": True, "tags": tags, "secrets": lookup,
        "hook_config": {"pre_tool_use": [{"matcher": "terminal", "hooks": [
            {"type": "command", "command": guard_command(), "timeout": 10}]}]},
    }


def build_goal(task: str, rounds: int) -> dict:
    return {"objective": task + "\n\nObjectif atteint seulement quand la réponse finale donne l'URL d'une PR "
                                "Draft poussée avec ses preuves de tests, ou AUCUNE_PR avec la raison.",
            "max_iterations": rounds}


def summary(conversation: dict) -> tuple[str, float, str]:
    metrics = (conversation.get("stats") or {}).get("usage_to_metrics") or {}
    cost = sum(float(m.get("accumulated_cost") or 0) for m in metrics.values())
    models = ",".join(sorted({m.get("model_name", "?") for m in metrics.values()})) or "?"
    return conversation.get("execution_status", "unknown"), cost, models


class Canvas:
    def __init__(self) -> None:
        self.forward = None
        url = os.environ.get("OPENHANDS_URL")
        if url:
            self.base, self.session = url.rstrip("/"), os.environ["OPENHANDS_SESSION_API_KEY"]
        else:
            port = os.environ.get("OPENHANDS_LOCAL_PORT", "18802")
            self.base = f"http://127.0.0.1:{port}"
            self._port_forward(port)
            raw = subprocess.check_output(["kubectl", "-n", "openhands", "get", "secret", "openhands-keys",
                                           "-o", "jsonpath={.data.sessionApiKey}"], text=True)
            self.session = base64.b64decode(raw).decode()
        self.basic = os.environ.get("OPENHANDS_BASIC_AUTH")

    def _port_forward(self, port: str) -> None:
        if self.forward:
            self.forward.kill()
        self.forward = subprocess.Popen(["kubectl", "-n", "openhands", "port-forward", "--address", "127.0.0.1",
                                         "svc/openhands", f"{port}:8000"],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(20):
            try:
                urllib.request.urlopen(f"{self.base}/alive", timeout=2)
                return
            except OSError:
                time.sleep(1)

    def api(self, path: str, body: dict | None = None) -> dict:
        headers = {"X-Session-API-Key": self.session, "Content-Type": "application/json"}
        if self.basic:
            headers["Authorization"] = "Basic " + base64.b64encode(self.basic.encode()).decode()
        request = urllib.request.Request(self.base + path, headers=headers,
                                         data=None if body is None else json.dumps(body).encode(),
                                         method="GET" if body is None else "POST")
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)

    def poll(self, path: str) -> dict | None:
        # Le canvas se relance quand son agent-server ne répond plus : réessayer au tour suivant.
        try:
            return self.api(path)
        except (OSError, urllib.error.HTTPError, json.JSONDecodeError):
            if not os.environ.get("OPENHANDS_URL"):
                self._port_forward(self.base.rsplit(":", 1)[1])
            return None

    def close(self) -> None:
        if self.forward:
            self.forward.kill()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("task")
    parser.add_argument("--max-iterations", type=int, default=int(os.environ.get("OPENHANDS_MAX_ITERATIONS", 120)))
    parser.add_argument("--budget", type=float, default=float(os.environ.get("OPENHANDS_BUDGET_USD", 3)))
    parser.add_argument("--goal-rounds", type=int, default=int(os.environ.get("OPENHANDS_GOAL_ROUNDS", 3)))
    parser.add_argument("--wait-minutes", type=int, default=int(os.environ.get("OPENHANDS_WAIT_MINUTES", 90)))
    parser.add_argument("--tag", action="append", default=[], help="clé=valeur (observabilité)")
    args = parser.parse_args(argv)
    task = open(args.task, encoding="utf-8").read().strip()
    if not task:
        print("consigne vide", file=sys.stderr)
        return 2
    try:
        canvas = Canvas()
        profile = canvas.api("/api/agent-profiles")["active_agent_profile_id"]
        tags = dict(t.split("=", 1) for t in args.tag)
        cid = canvas.api("/api/conversations", build_conversation(
            profile, canvas.session, args.max_iterations, args.budget, tags))["id"]
        print(f"OPENHANDS_CONVERSATION={cid}", flush=True)
        canvas.api(f"/api/conversations/{cid}/goal", build_goal(task, args.goal_rounds))
    except (OSError, KeyError, urllib.error.HTTPError, subprocess.CalledProcessError) as error:
        print(f"OPENHANDS_STATUS=unreachable ({type(error).__name__})")
        return 2
    try:
        state, stable = {}, 0
        deadline = time.time() + args.wait_minutes * 60
        while time.time() < deadline:
            time.sleep(30)
            state = canvas.poll(f"/api/conversations/{cid}") or state
            # Entre deux tours d'audit du goal, la conversation passe brièvement « finished » puis
            # repart (23/12 17:49 : audit « NOT yet complete », relance) ; l'API n'expose pas l'état du
            # goal : fin retenue après STABLE_POLLS relevés terminaux consécutifs.
            stable = stable + 1 if state.get("execution_status") in TERMINAL else 0
            if stable >= STABLE_POLLS:
                break
        status, cost, models = summary(state)
        print(f"OPENHANDS_STATUS={status}\nOPENHANDS_COST={cost:.4f} USD modèles={models}")
        final = canvas.poll(f"/api/conversations/{cid}/agent_final_response") or {}
        print(final.get("response", ""))
        return 0 if status == "finished" else 1
    finally:
        canvas.close()


if __name__ == "__main__":
    raise SystemExit(main())
