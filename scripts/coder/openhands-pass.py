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
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

TERMINAL = {"finished", "error", "stuck", "paused", "waiting_for_confirmation"}
STABLE_POLLS = int(os.environ.get("OPENHANDS_STABLE_POLLS", 9))  # 90 s : l'audit de l'objectif dure environ 45 s
# Refus d'outil (regex sur l'entrée de l'action terminal, JSON sur stdin ; code 2 = bloquer).
# 23/12 18:05 : l'agent a mis ${GITHUB_TOKEN} dans l'URL du remote (jeton en clair dans .git/config).
DENY = (r"pip3? install|uv (pip|tool) install|gh pr (merge|ready)|--no-verify"
        # Seul le segment `git push` compte (23/12 23:21 : `git push -u origin <branche> && gh pr create
        # --base master` et un corps de PR bloqués) ; le hook reçoit du JSON, d'où le `\\n` littéral.
        r"|git\s+push(?:(?!\\n)[^;&|\n])*?\s(?:\S*:)?(?:refs/heads/)?(?:master|main)(?![\w/.-])"
        r"|https://[^ /]*(TOKEN|\$\{?GH|ghp_|github_pat_)[^ /]*@")


def guard_command(routed: bool = False) -> str:
    """Commande du hook : stdlib seule, aucune dépendance dans le pod."""
    # Routed worker only prepares a bundle; no publication credentials or terminal publication.
    deny = DENY + (r"|git\s+push|gh\s+(?:pr\s+(?:create|edit|comment|close)|api)|curl\s" if routed else "")
    code = f"import re,sys; sys.exit(2 if re.search(r'{deny}', sys.stdin.read()) else 0)"
    return f'python3 -c "{code}"'


# URL de PR dans la réponse finale : passe livrée. 24/12 : l'audit du mode objectif relançait l'agent après la
# livraison (S6 : PR ouverte à 14:23:15, relance à 14:23:59, plafond dépassé, passe marquée en erreur).
DELIVERED = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/\d+")
POLL_SECONDS = float(os.environ.get("OPENHANDS_POLL_SECONDS", 10))
# Chaque sortie d'outil est relue à tous les tours suivants (défaut du SDK : 30000 caractères ; 24/12 : 5 à 7
# lectures de 25 à 34 ko avant la première ligne de code). La consigne, plus courte, n'est pas tronquée.
MAX_MESSAGE_CHARS = int(os.environ.get("OPENHANDS_MAX_MESSAGE_CHARS", 16000))
MODEL = os.environ.get("OPENHANDS_MODEL", "litellm_proxy/coder")
LITELLM_URL = os.environ.get("OPENHANDS_LITELLM_URL", "http://172.17.0.24:4000")


def build_conversation(profile: str | None, session: str, max_iterations: int, budget: float, tags: dict,
                       runtime: dict | None = None, *, routed: bool = False) -> dict:
    """Canvas : profil actif et LookupSecret ; worker (runtime fourni) : réglages et secrets en ligne."""
    if routed and (runtime is None or profile is not None):
        raise ValueError("ROUTED_WORKER_REQUIRED")
    names = ("GITHUB_TOKEN", "GH_TOKEN")
    body = {"max_iterations": max_iterations, "max_budget_per_run": budget, "stuck_detection": True,
            "autotitle": True, "tags": tags}
    if runtime is None:
        body["agent_profile_id"] = profile
        body["workspace"] = {"working_dir": "workspace/task"}
        body["secrets"] = {n: {"kind": "LookupSecret", "url": f"http://127.0.0.1:8000/api/settings/secrets/{n}",
                               "headers": {"X-Session-API-Key": session}} for n in names}
    else:
        # Worker sans profil : modèle coder (ni Claude ni Sonnet) et condensation du contexte pour
        # borner les tokens des longues passes.
        body["workspace"] = {"working_dir": "/workspace/task"}
        body["agent_settings"] = {"agent_kind": "openhands", "condenser": {"enabled": True},
                                  "llm": {"model": MODEL, "base_url": LITELLM_URL, "max_message_chars": MAX_MESSAGE_CHARS,
                                          "api_key": runtime["LITELLM_API_KEY"]}}
        body["secrets"] = {n: {"kind": "StaticSecret", "value": runtime["GITHUB_TOKEN"]} for n in names}
    body.update({
        "hook_config": {"pre_tool_use": [{"matcher": "terminal", "hooks": [
            {"type": "command", "command": guard_command(routed), "timeout": 10}]}]},
    })
    return body


def build_goal(task: str, rounds: int, routed: bool = False) -> dict:
    if routed:
        return {"objective": task + "\n\nTerminer après un commit local testé ou AUCUN_CHANGEMENT justifié. "
                "Ne jamais pousser ni ouvrir de PR : le publieur indépendant vérifie le bundle.",
                "max_iterations": rounds}
    return {"objective": task + "\n\nObjectif atteint seulement quand la réponse finale donne l'URL d'une PR "
                                "Draft poussée avec ses preuves de tests, ou AUCUNE_PR avec la raison.",
            "max_iterations": rounds}


def summary(conversation: dict) -> tuple[str, float, str]:
    metrics = (conversation.get("stats") or {}).get("usage_to_metrics") or {}
    cost = sum(float(m.get("accumulated_cost") or 0) for m in metrics.values())
    models = ",".join(sorted({m.get("model_name", "?") for m in metrics.values()})) or "?"
    return conversation.get("execution_status", "unknown"), cost, models


def routed_metrics(conversation: dict) -> dict:
    """Only measured fields; never infer alias compliance from requested model."""
    usage = (conversation.get("stats") or {}).get("usage_to_metrics") or {}
    if not isinstance(usage, dict) or not usage or not all(isinstance(m, dict) for m in usage.values()):
        return {"models": None, "cost": None, "tokens": None, "skills": None}
    names = [m.get("model_name") for m in usage.values()]
    allowed = {"litellm_proxy/gpt-4.1-code", "litellm_proxy/gpt-6-astra", "gpt-4.1-code", "gpt-6-astra", "openai/gpt-4.1", "gpt-4.1"}
    models = sorted(set(names)) if all(isinstance(n, str) and n in allowed for n in names) else None

    def measured(key):
        import math
        vals = [m.get(key) for m in usage.values()]
        return sum(vals) if all(type(v) in (float, int) and math.isfinite(v) and v >= 0 for v in vals) else None

    # OpenHands may not expose tokens or loaded skills in usage_to_metrics.
    return {"models": models, "cost": measured("accumulated_cost"), "tokens": measured("total_tokens"), "skills": None}


def kube_secret(name: str, key: str) -> str:
    path = "{.data." + key.replace(".", "\\.") + "}"
    raw = subprocess.check_output(["kubectl", "-n", "openhands", "get", "secret", name, "-o", f"jsonpath={path}"],
                                  text=True)
    return base64.b64decode(raw).decode()


class Canvas:
    """Cible : OPENHANDS_TARGET=worker:<nœud> (défaut worker:taloswkws, 4 CPU / 6 Gio, 23/12) ou canvas."""

    def __init__(self) -> None:
        self.forward, self.runtime = None, None
        target = os.environ.get("OPENHANDS_TARGET", "worker:taloswkws")
        url = os.environ.get("OPENHANDS_URL")
        routed = os.environ.get("OPENHANDS_ROUTING_V1") == "1"
        if routed and not target.startswith("worker:"):
            raise ValueError("ROUTED_WORKER_REQUIRED")
        if url:
            self.base, self.session = url.rstrip("/"), os.environ["OPENHANDS_SESSION_API_KEY"]
            if routed:
                self.runtime = {"LITELLM_API_KEY": os.environ["OPENHANDS_LITELLM_API_KEY"],
                                "GITHUB_TOKEN": os.environ["OPENHANDS_READ_GITHUB_TOKEN"]}
        else:
            port = os.environ.get("OPENHANDS_LOCAL_PORT", "18802")
            self.base = f"http://127.0.0.1:{port}"
            if target.startswith("worker:"):
                node = target.split(":", 1)[1]
                self.service = f"svc/agent-server-{node}"
                self.session = json.loads(kube_secret("openhands-agent-servers", f"{node}.json"))["session_api_keys"][0]
                self.runtime = {
                    "LITELLM_API_KEY": kube_secret("openhands-pass-runtime", "LITELLM_API_KEY"),
                    "GITHUB_TOKEN": kube_secret("openhands-pass-runtime", "GITHUB_READ_TOKEN" if routed else "GITHUB_TOKEN"),
                }
            else:
                self.service = "svc/openhands"
                self.session = kube_secret("openhands-keys", "sessionApiKey")
            self._port_forward(port)
        self.basic = os.environ.get("OPENHANDS_BASIC_AUTH")

    def _port_forward(self, port: str) -> None:
        if self.forward:
            self.forward.kill()
        self.forward = subprocess.Popen(["kubectl", "-n", "openhands", "port-forward", "--address", "127.0.0.1",
                                         self.service, f"{port}:8000"],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(20):
            try:
                urllib.request.urlopen(f"{self.base}/alive", timeout=2)
                return
            except OSError:
                time.sleep(1)

    def api(self, path: str, body: dict | None = None, method: str | None = None) -> dict:
        headers = {"X-Session-API-Key": self.session, "Content-Type": "application/json"}
        if self.basic:
            headers["Authorization"] = "Basic " + base64.b64encode(self.basic.encode()).decode()
        request = urllib.request.Request(self.base + path, headers=headers,
                                         data=None if body is None else json.dumps(body).encode(),
                                         method=method or ("GET" if body is None else "POST"))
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
    if re.search(r"claude|sonnet|opus|anthropic", MODEL, re.I):
        print(f"modèle Claude refusé : {MODEL} (décision du propriétaire du 23/12)", file=sys.stderr)
        return 2
    routed = os.environ.get("OPENHANDS_ROUTING_V1") == "1"
    if routed:
        # Independently refuse opaque/fallback aliases, before opening a connection.
        expected = {"DOC": "litellm_proxy/gpt-4.1-code", "CODE": "litellm_proxy/gpt-6-astra"}
        if expected.get(os.environ.get("OPENHANDS_ROUTE_TYPE")) != MODEL or not os.environ.get(
                "OPENHANDS_TARGET", "worker:taloswkws").startswith("worker:"):
            print("OPENHANDS_STATUS=route_refused")
            return 2
    with open(args.task, encoding="utf-8") as handle:
        task = handle.read().strip()
    if not task:
        print("consigne vide", file=sys.stderr)
        return 2
    try:
        canvas = Canvas()
        if routed and not canvas.runtime:
            canvas.close()
            print("OPENHANDS_STATUS=route_refused")
            return 2
        profile = None if canvas.runtime else canvas.api("/api/agent-profiles")["active_agent_profile_id"]
        tags = dict(t.split("=", 1) for t in args.tag)
        cid = canvas.api("/api/conversations", build_conversation(
            profile, canvas.session, args.max_iterations, args.budget, tags, canvas.runtime, routed=routed))["id"]
        print(f"OPENHANDS_CONVERSATION={cid}", flush=True)
        canvas.api(f"/api/conversations/{cid}/goal", build_goal(task, args.goal_rounds, routed))
    except (OSError, KeyError, ValueError, urllib.error.HTTPError, subprocess.CalledProcessError) as error:
        print(f"OPENHANDS_STATUS=unreachable ({type(error).__name__})")
        return 2
    try:
        state, stable = {}, 0
        deadline = time.time() + args.wait_minutes * 60
        while time.time() < deadline:
            time.sleep(POLL_SECONDS)
            state = canvas.poll(f"/api/conversations/{cid}") or state
            # Entre deux tours d'audit du goal, la conversation passe brièvement « finished » puis
            # repart (23/12 17:49 : audit « NOT yet complete », relance) ; l'API n'expose pas l'état du
            # goal : fin retenue après STABLE_POLLS relevés terminaux consécutifs.
            stable = stable + 1 if state.get("execution_status") in TERMINAL else 0
            if stable == 1 and state.get("execution_status") == "finished":
                answer = (canvas.poll(f"/api/conversations/{cid}/agent_final_response") or {}).get("response") or ""
                if not routed and DELIVERED.search(answer):
                    try:
                        canvas.api(f"/api/conversations/{cid}/goal/stop", {})
                    except (OSError, json.JSONDecodeError):
                        pass  # objectif déjà terminé
                    break
            if stable >= STABLE_POLLS:
                break
        status, cost, models = summary(state)
        if routed and stable < STABLE_POLLS:
            # No bundle is accepted on an unproven terminal goal.
            try:
                canvas.api(f"/api/conversations/{cid}/goal/stop", {})
            except (OSError, ValueError):
                pass
            status = "deadline_not_proven"
        if routed:
            print(f"OPENHANDS_STATUS={status}")
            print("OPENHANDS_METRICS=" + json.dumps(routed_metrics(state), separators=(",", ":")))
        else:
            print(f"OPENHANDS_STATUS={status}\nOPENHANDS_COST={cost:.4f} USD modèles={models}")
            final = canvas.poll(f"/api/conversations/{cid}/agent_final_response") or {}
            print(final.get("response", ""))
        return 0 if status == "finished" else 1
    finally:
        canvas.close()


if __name__ == "__main__":
    raise SystemExit(main())
