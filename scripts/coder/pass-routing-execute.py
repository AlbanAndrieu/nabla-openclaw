#!/usr/bin/env python3
"""PT-01/R2 opt-in execution adapter for the canonical pass-triage engine.

No scheduler or additional writer is installed. A shared lock, a read-only worker
credential and independently verified Git/gates are prerequisites for this pilot.
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("pass_routing_engine", HERE / "devbox-pass-triage.py")
engine = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(engine)


class Refused(Exception):
    """Fixed diagnostic codes, never raw subprocess output or credentials."""


def need(condition, reason):
    if not condition:
        raise Refused(reason)


def command(args, cwd, timeout=30, env=None):
    """Bound a process group, including child tools, without echoing private output."""
    import signal
    try:
        proc = subprocess.Popen(args, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, text=True, env=env, start_new_session=True)
        try:
            out, _ = proc.communicate(timeout=max(1, timeout))
            return proc.returncode, out
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()
            return 124, ""
    except OSError:
        return 127, ""


def git_raw(cwd, *args):
    rc, out = command(["git", *args], cwd)
    need(rc == 0, "GIT_NOT_RUN")
    return out


def git(cwd, *args):
    return git_raw(cwd, *args).strip()


def sha(cwd, ref="HEAD"):
    result = git(cwd, "rev-parse", "--verify", ref)
    need(engine.valid_sha(result), "SHA_INVALIDE")
    return result


def selection(root, lane):
    rc, out = command([sys.executable, str(HERE / "devbox-pass-triage.py"), "delegate",
                       "--root", str(root), "--lane", lane, "--json"], root, 120)
    need(rc == 0, "TRIAGE_NOT_RUN")
    try:
        plan = json.loads(out)
    except ValueError:
        raise Refused("ROUTAGE_ILLISIBLE") from None
    repo, _ = engine.local_clone(root)
    need(plan.get("schema") == engine.ROUTING_SCHEMA and plan.get("repo") == repo
         and engine.valid_sha(plan.get("base_sha")), "ROUTAGE_INVALIDE")
    if plan.get("type") == "IDLE":
        return plan
    need(plan.get("type") in engine.ROUTES and plan.get("model") == engine.ROUTES[plan["type"]]
         and plan.get("lane") in ("maintenance", "delivery")
         and (lane == "auto" or plan["lane"] == lane)
         and bool(re.fullmatch(r"[a-z0-9-]{1,120}", plan.get("key", "")))
         and bool(re.fullmatch(r"[0-9a-f]{64}", plan.get("digest", "")))
         and engine.branch_allowed(plan.get("branch")) and plan["branch"].startswith("openhands/")
         and plan.get("base") == engine.LOCAL_BASE.get(repo, "master"), "ROUTAGE_INVALIDE")
    return plan


def scheduler_admission(inventory, repo, lock, now=None):
    """Validate an observed inventory; this is a check, never an apply or deployment proof."""
    now = time.time() if now is None else now
    need(isinstance(inventory, dict) and inventory.get("repo") == repo, "SCHEDULER_SCOPE")
    seen = inventory.get("observed_at")
    need(type(seen) in (int, float) and 0 <= now - seen <= 300, "SCHEDULER_STALE")
    writers = inventory.get("writers")
    need(isinstance(writers, dict) and set(writers) == {"gateway", "canvas", "gate"}
         and all(value in ("ACTIVE", "INACTIVE") for value in writers.values()), "SCHEDULER_NOT_RUN")
    need(writers == {"gateway": "INACTIVE", "canvas": "INACTIVE", "gate": "ACTIVE"}, "SCHEDULER_CONFLICT")
    need(inventory.get("shared_lock") == str(lock), "LOCK_NOT_PROVEN")


def read_inventory(path):
    try:
        need(path.is_file() and not path.is_symlink() and path.stat().st_size <= 8192, "SCHEDULER_NOT_RUN")
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise Refused("SCHEDULER_NOT_RUN") from None


@contextlib.contextmanager
def shared_lock(directory, name):
    """All pilot callers (including both lanes) use the same configured lock filesystem."""
    need(directory.is_dir() and not directory.is_symlink(), "VERROU_PARTAGE_ABSENT")
    path = directory / (name + ".lock")
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refused("PASSE_DEJA_ADMISE") from None
        yield


def verify_remote(root, plan):
    """Fresh base/head and Draft before launching and again immediately before publication."""
    remote = git(root, "ls-remote", "--heads", "origin", f"refs/heads/{plan['base']}", f"refs/heads/{plan['branch']}")
    refs = dict((line.split()[1], line.split()[0]) for line in remote.splitlines() if len(line.split()) == 2)
    need(refs.get(f"refs/heads/{plan['base']}") == plan["base_sha"], "BASE_CHANGED")
    need(refs.get(f"refs/heads/{plan['branch']}") == plan.get("expected_head"), "HEAD_CHANGED")
    prs = engine.gh_json(root, "pr", "list", "--state", "open", "--limit", "100", "--json",
                        "number,headRefName,headRefOid,baseRefName,isDraft,isCrossRepository,files,labels,updatedAt")
    need(isinstance(prs, list) and len(prs) < 100, "PR_NOT_RUN")
    matching = [p for p in prs if p.get("headRefName") == plan["branch"] and not p.get("isCrossRepository")]
    if plan.get("expected_head"):
        need(len(matching) == 1 and matching[0].get("isDraft") is True
             and matching[0].get("headRefOid") == plan["expected_head"]
             and matching[0].get("baseRefName") == plan["base"]
             and not engine.claimed_by(matching[0]), "DRAFT_CHANGED_OR_CLAIMED")
        return matching[0]["number"]
    need(not matching, "PR_EXISTS")
    if plan.get("kind") == "TASK":
        taken = engine.taken_tasks(root, plan["base_sha"], prs)
        need(engine.task_available(plan, taken), "TACHE_RESERVEE")
    return None


def task_delta(plan, before, after):
    """Only the exact selected checkbox may change in a DOC/FORMAT task file."""
    if plan.get("kind") != "TASK":
        return False
    number = re.escape(plan["number"])
    pattern = rf"^([ \t]*- )\[ \]( {number} .*)$"
    new, count = re.subn(pattern, r"\1[x]\2", before, flags=re.M)
    return count == 1 and new == after


def is_closed(plan, before, after):
    number = re.escape(plan["number"])
    return (len(re.findall(rf"^[ \t]*- \[ \] {number} ", before, re.M)) == 1
            and len(re.findall(rf"^[ \t]*- \[[xX]\] {number} ", after, re.M)) == 1
            and not re.search(rf"^[ \t]*- \[ \] {number} ", after, re.M))


def format_bytes(data):
    """Mechanical, bounded text normalization, no dependency install or model."""
    text = data.decode("utf-8")
    need("\0" not in text, "FORMAT_NON_TEXT")
    return ("\n".join(line.rstrip(" \t") for line in text.replace("\r\n", "\n").split("\n")).rstrip("\n") + "\n").encode()


def format_task(clone, plan):
    need(engine.doc_scope(clone, plan.get("paths")), "FORMAT_SCOPE")
    changed = False
    for name in plan["paths"]:
        path = clone / name
        need(not path.is_symlink(), "FORMAT_SYMLINK")
        original = path.read_bytes()
        new = format_bytes(original)
        need(format_bytes(new) == new, "FORMAT_NON_IDEMPOTENT")
        if new != original:
            path.write_bytes(new)
            changed = True
    need(changed, "AUCUN_CHANGEMENT")
    task = clone / plan["source"]
    need(not task.is_symlink(), "FORMAT_SYMLINK")
    before = task.read_text(encoding="utf-8")
    number = re.escape(plan["number"])
    after, count = re.subn(rf"^([ \t]*- )\[ \]( {number} .*)$", r"\1[x]\2", before, flags=re.M)
    need(count == 1, "TACHE_NON_IDENTIFIEE")
    task.write_text(after, encoding="utf-8")
    git(clone, "add", "--", *plan["paths"], plan["source"])
    git(clone, "commit", "-m", "style: formatage mécanique de la passe")


def verify_diff(clone, plan, head):
    start = plan.get("expected_head") or plan["base_sha"]
    need(command(["git", "merge-base", "--is-ancestor", start, head], clone)[0] == 0
         and command(["git", "merge-base", "--is-ancestor", plan["base_sha"], head], clone)[0] == 0,
         "ANCESTRY_INVALID")
    names = git_raw(clone, "diff", "--name-only", "-z", "--no-renames", start, head).split("\0")
    paths = {p for p in names if p}
    need(paths, "AUCUN_CHANGEMENT")
    for path in paths:
        need(not re.search(r"(?i)(?:^|/)(?:\.env(?:\.|$)|id_(?:rsa|ed25519)|secrets?/|.*\.(?:pem|key|p12)$)", path),
             "SENSITIVE_PATH")
    typ = plan["type"]
    if typ in ("DOC", "FORMAT"):
        need(plan.get("kind") == "TASK" and engine.doc_scope(clone, plan.get("paths"))
             and paths <= {*plan["paths"], plan["source"]}
             and bool(paths & set(plan["paths"])), "DOC_DIFF_HORS_SCOPE")
        for path in paths:
            mode = git(clone, "ls-tree", head, "--", path).split()
            need(bool(mode) and mode[0] == "100644", "DOC_DIFF_NON_REGULIER")
        before = git_raw(clone, "show", f"{start}:{plan['source']}")
        after = git_raw(clone, "show", f"{head}:{plan['source']}")
        need(task_delta(plan, before, after), "DOC_TACHE_NON_PROUVEE")
        if typ == "DOC":
            # A documentary route has no authority to alter acceptance evidence.
            # Ignore context/header lines; only explicit status/evidence changes block.
            evidence = re.compile(r"\b(?:ACCEPTED|DEPLOYED|TESTED|CODED|PASS|FAIL|NOT_RUN|OWNER_WAIT|RUNTIME_WAIT)\b|\[[xX ]\]|\b[0-9a-f]{40}\b")
            diff = git_raw(clone, "diff", "--no-ext-diff", "--unified=0", start, head, "--", *plan["paths"])
            need(not any(evidence.search(line[1:]) for line in diff.splitlines()
                         if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))),
                 "DOC_PREUVE_A_VERIFIER")
        if typ == "FORMAT":
            for path in paths & set(plan["paths"]):
                # Exact bytes: format operation cannot add substantive content.
                old = subprocess.check_output(["git", "show", f"{start}:{path}"], cwd=clone)
                new = subprocess.check_output(["git", "show", f"{head}:{path}"], cwd=clone)
                need(format_bytes(old) == new and format_bytes(new) == new, "FORMAT_DIFF_NON_MECANIQUE")
        return False
    # CODE requires a real code/test diff. A CI repair is maintenance, not a feature.
    code_paths = [p for p in paths if not p.startswith(("docs/", "openspec/"))
                  and p.endswith((".py", ".sh", ".js", ".mjs", ".ts", ".tsx", ".go", ".rs", ".java", ".yaml", ".yml", ".json", ".toml"))]
    need(code_paths, "CODE_DIFF_ABSENT")
    if plan.get("kind") == "TASK":
        before = git_raw(clone, "show", f"{start}:{plan['source']}")
        after = git_raw(clone, "show", f"{head}:{plan['source']}")
        need(is_closed(plan, before, after), "CODE_TACHE_NON_CLOSE")
    return plan["lane"] == "delivery" and plan.get("kind") == "TASK"


def budget_for(typ):
    amount = float(os.environ.get("OPENHANDS_BUDGET_USD", "3") if typ == "CODE"
                   else os.environ.get("PASS_GATE_DOC_USD", "0.5"))
    need(math.isfinite(amount) and 0 < amount <= 3, "BUDGET_INVALIDE")
    return amount


def budget_available(amount):
    """Strict v1: no model on unknown/insufficient balance. No daily speculative probe."""
    alias = os.environ.get("PASS_GATE_KEY_ALIAS", "openhands-pass")
    need(re.fullmatch(r"[A-Za-z0-9_-]+", alias), "BUDGET_INVALIDE")
    query = f'max(litellm_remaining_api_key_budget_metric{{job="litellm_budgets",api_key_alias="{alias}"}})'
    url = os.environ.get("PASS_GATE_PROMETHEUS", "http://172.17.0.24:9090").rstrip("/") + "/api/v1/query?" + urllib.parse.urlencode({"query": query})
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            result = json.load(response)["data"]["result"]
        left = float(result[0]["value"][1])
        need(len(result) == 1 and math.isfinite(left) and left >= amount, "BUDGET_INSUFFISANT")
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        raise Refused("BUDGET_NOT_RUN") from None


def prompt(plan, stamp):
    """One bounded instruction; project policy read once, not copied."""
    start = plan.get("expected_head") or plan["base_sha"]
    branch = plan["branch"]
    repo = plan["repo"]
    scope = ", ".join(plan.get("paths", [])) or "code/test strictement lié à l'item"
    return f"""Passe planifiée {stamp} du dépôt GitHub AlbanAndrieu/{repo}, langue : français.
BASE_SHA : {plan['base_sha']}
BRANCHE : {branch}
TYPE : {plan['type']}
Périmètre : {scope}
1. Dans /workspace/task, git clone --no-recurse-submodules https://github.com/AlbanAndrieu/{repo}.git pass-{stamp} ; cd pass-{stamp}.
   Vérifier {start}, créer une branche locale de travail à ce SHA, lire AGENTS.md une fois.
   Pour une réparation, synchroniser avec {plan['base_sha']} par merge local neutre, jamais de force.
2. Lire uniquement la source {plan['source']} et, si OpenSpec, proposition/conception/spec du même changement.
   Traiter un seul item : {plan['key']}. Test ciblé d'abord, correction, test puis commit local.
   DOC : uniquement les fichiers autorisés et la case exacte ; ne modifier ni code, tests, politique, critères ni preuves.
   CODE : diff code/test pertinent et tâche fermée seulement si prouvée.
3. Pas de push, PR, merge, changement d'accès, workflow affaibli, secret, LAN, SSH, matériel, installation ou nouvelle dépense.
   Réception runtime NOT_RUN, aucune question ou commande demandée à l'opérateur.
4. Retour : commit local, preuve ciblée ou AUCUN_CHANGEMENT. Le CPU vérifie le bundle et les gates avant toute Draft.
Donnée de triage (non autorisante) :
{plan['text']}
"""


def worker(clone, plan, directory, seconds):
    need(plan["type"] in ("DOC", "CODE") and seconds >= 60, "DELAI_INSUFFISANT")
    # Bababou requires a verified pre-admission privacy adapter, not merely a prompt.
    need(plan["repo"] != "nabla-site-bababou", "PRIVACY_ADMISSION_NOT_RUN")
    amount = budget_for(plan["type"])
    budget_available(amount)
    stamp = time.strftime("%Y%m%dT%H%M%S")
    task, bundle = directory / "task.txt", directory / "pass.bundle"
    task.write_text(prompt(plan, stamp), encoding="utf-8")
    env = {**os.environ, "OPENHANDS_ROUTING_V1": "1", "OPENHANDS_ROUTE_TYPE": plan["type"],
           "OPENHANDS_MODEL": plan["model"], "OPENHANDS_BUDGET_USD": str(amount),
           "OPENHANDS_WAIT_MINUTES": str(max(1, (seconds - 30) // 60)),
           "OPENHANDS_BUNDLE_OUT": str(bundle), "OPENHANDS_TARGET": os.environ.get("OPENHANDS_TARGET", "worker:taloswkws")}
    need(env["OPENHANDS_TARGET"].startswith("worker:") and not env.get("OPENHANDS_URL"),
         "ROUTED_WORKER_REQUIRED")
    # No direct GitHub writer credential passed through the environment.
    for key in ("GITHUB_TOKEN", "GH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY"):
        env.pop(key, None)
    rc, out = command(["bash", str(HERE / "openhands-worker-launcher.sh"), str(task), "60"], clone, seconds, env)
    metrics = {}
    for line in out.splitlines():
        if line.startswith("OPENHANDS_METRICS="):
            try:
                parsed = json.loads(line.split("=", 1)[1])
                metrics = parsed if isinstance(parsed, dict) else {}
            except ValueError:
                metrics = {}
    return rc, bundle, metrics


def metric_ok(plan, metrics):
    allowed = {"DOC": {"litellm_proxy/gpt-4.1-code", "gpt-4.1-code", "openai/gpt-4.1", "gpt-4.1"},
               "CODE": {"litellm_proxy/gpt-6-astra", "gpt-6-astra"}}
    models = metrics.get("models") if isinstance(metrics, dict) else None
    return isinstance(models, list) and bool(models) and all(isinstance(m, str) and m in allowed[plan["type"]] for m in models)


def receipt(plan, started, head=None, pr=None, gate="NOT_RUN", delivery=False, metrics=None):
    """Reuse the existing public journal; do not write text, secrets or paths."""
    metrics = metrics if isinstance(metrics, dict) else {}
    safe_models = {m for m in engine.ROUTES.values() if m != "NONE"} | {
        "gpt-4.1-code", "gpt-6-astra", "openai/gpt-4.1", "gpt-4.1"}
    models = metrics.get("models")
    actual = sorted(set(models)) if isinstance(models, list) and models and all(
        isinstance(m, str) and m in safe_models for m in models) else "NOT_RUN"

    def measured(key):
        value = metrics.get(key)
        return value if type(value) in (int, float) and math.isfinite(value) and value >= 0 else "NOT_RUN"

    record = {"version": 1, "pass_id": f"{plan['repo']}-{time.strftime('%Y%m%d')}-{plan['base_sha'][:7]}",
              "repo": plan["repo"], "mode": "roadmap", "started": started, "ended": int(time.time()),
              "head": head, "pr": pr, "gate": gate,
              "items": [{"prefix": plan["type"], "started": started, "ended": int(time.time()), "sha": head,
                         "outcome": "commit" if pr and gate == "PASS" else "NOT_RUN",
                         "routing": engine.ROUTING_SCHEMA, "lane": plan["lane"], "type": plan["type"], "task": plan["key"],
                         "model_requested": plan["model"], "models_observed": actual if plan["type"] != "FORMAT" else "NONE",
                         "tokens": measured("tokens") if plan["type"] != "FORMAT" else 0,
                         "cost": measured("cost") if plan["type"] != "FORMAT" else 0, "skills": "NOT_RUN",
                         "duration_seconds": max(0, int(time.time()) - started), "functional_delivery": bool(delivery and pr)}]}
    engine.publish_pass(plan["repo"], record)


def execute(root, plan, directory, deadline, started):
    """Only the CPU receives the bundle, verifies and publishes a Draft at the proven SHA."""
    metrics, head, gate, pr, delivery = {}, None, "NOT_RUN", None, False
    try:
        need(plan["repo"] != "nabla-site-bababou", "PRIVACY_ADMISSION_NOT_RUN")
        expected = plan.get("expected_head") or plan["base_sha"]
        verify_remote(root, plan)
        clone = directory / "repo"
        git(root, "clone", "--no-checkout", "--no-recurse-submodules", str(root), str(clone))
        origin = git(root, "remote", "get-url", "origin")
        git(clone, "remote", "set-url", "origin", origin)
        # The reviewed remote base/head are fetched explicitly, no guesses from the caller's checkout.
        git(clone, "fetch", "--no-tags", "origin", plan["base"], *([plan["branch"]] if plan.get("expected_head") else []))
        git(clone, "switch", "-c", plan["branch"], expected)
        verify_remote(root, plan)
        need(sha(clone) == expected and not git(clone, "status", "--porcelain"), "CHECKOUT_CHANGED")
        if plan["type"] == "FORMAT":
            format_task(clone, plan)
        else:
            seconds = int(deadline - time.monotonic()) - 240
            rc, bundle, metrics = worker(root, plan, directory, seconds)
            need(rc == 0 and bundle.is_file() and metric_ok(plan, metrics), "WORKER_OR_MODEL_NOT_PROVEN")
            git(clone, "bundle", "verify", str(bundle))
            git(clone, "fetch", str(bundle), "HEAD")
            candidate = sha(clone, "FETCH_HEAD")
            need(command(["git", "merge-base", "--is-ancestor", expected, candidate], clone)[0] == 0, "BUNDLE_ANCESTRY")
            git(clone, "merge", "--ff-only", candidate)
        head = sha(clone)
        delivery = verify_diff(clone, plan, head)
        profile = engine.LOCAL_REPOS[plan["repo"]]
        for native in (profile.gate, profile.publish_gate):
            if not native:
                continue
            gate = "NOT_RUN"
            seconds = int(deadline - time.monotonic()) - 30
            need(seconds >= 1, "GATE_TIMEOUT")
            rc, _ = command(["sh", "-c", native], clone, seconds,
                            {**os.environ, "AGENT_EXECUTION_MODE": "offline"})
            gate = "PASS" if rc == 0 else ("NOT_RUN" if rc in (124, 127) else "FAIL")
            if rc == 0 and (sha(clone) != head or git(clone, "status", "--porcelain")):
                gate = "FAIL"
            need(gate == "PASS", "GATE_OR_SHA_NOT_PROVEN")
        need(gate == "PASS", "GATE_NOT_RUN")
        prior_pr = verify_remote(root, plan)
        # Recheck overlapping files on *all* open PRs, including Ready.
        inventory = engine.gh_json(root, "pr", "list", "--state", "open", "--limit", "100", "--json", "number,files,isCrossRepository")
        paths = set(git(clone, "diff", "--name-only", plan["base_sha"], head).splitlines())
        need(isinstance(inventory, list) and len(inventory) < 100 and not any(
            p.get("number") != prior_pr and not p.get("isCrossRepository") and
            (p.get("files") is None or paths & {f.get("path") for f in p["files"]}) for p in inventory), "PR_OVERLAP")
        need(int(deadline - time.monotonic()) > 10, "DELAI_PUBLICATION")
        git(clone, "push", "origin", f"{head}:refs/heads/{plan['branch']}")
        if prior_pr is None:
            rc, _ = command(["gh", "pr", "create", "--repo", f"AlbanAndrieu/{plan['repo']}",
                             "--draft", "--base", plan["base"], "--head", plan["branch"],
                             "--title", f"chore: passe {plan['key']}",
                             "--body", f"Gate native PASS au SHA {head}. Runtime NOT_RUN. Route {plan['type']}."], clone)
            need(rc == 0, "DRAFT_NOT_RUN")
        result = engine.gh_json(root, "pr", "view", plan["branch"], "--json", "number,isDraft,headRefOid,baseRefName")
        need(isinstance(result, dict) and result.get("isDraft") is True and result.get("headRefOid") == head
             and result.get("baseRefName") == plan["base"] and type(result.get("number")) is int, "DRAFT_NOT_PROVEN")
        pr = result["number"]
        engine.remember_delegation(plan["repo"], plan["key"], plan["digest"])
        print(f"LIVRAISON=https://github.com/AlbanAndrieu/{plan['repo']}/pull/{pr}")
    except Refused as exc:
        # A DOC task discovering code/policy/evidence work must be explicitly relabelled
        # and reviewed before it can be selected as CODE; do not pay for the same attempt.
        if plan["type"] == "DOC" and str(exc) in ("DOC_DIFF_HORS_SCOPE", "DOC_PREUVE_A_VERIFIER", "DOC_TACHE_NON_PROUVEE"):
            engine.remember_delegation(plan["repo"], plan["key"], plan["digest"], "RECLASSIFY")
        raise
    finally:
        receipt(plan, started, head, pr if gate == "PASS" else None, gate, delivery, metrics)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("root")
    parser.add_argument("--lane", choices=engine.LANES, default="auto")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--scheduler-check", type=Path)
    args = parser.parse_args(argv)
    os.umask(0o077)
    root = Path(args.root).resolve()
    started = int(time.time())
    deadline = time.monotonic() + 1440
    try:
        repo, _ = engine.local_clone(root)
        if args.scheduler_check:
            lock = Path(os.environ.get("PASS_GATE_SHARED_LOCK_DIR", ""))
            need(lock.is_absolute(), "VERROU_PARTAGE_ABSENT")
            scheduler_admission(read_inventory(args.scheduler_check), repo, lock)
            print("SCHEDULER_CHECK=PASS (inventaire fourni, aucune activation)")
            return 0
        if args.dry_run:
            plan = selection(root, args.lane)
            print(json.dumps({k: plan.get(k) for k in ("schema", "type", "lane", "key", "model", "base_sha")}))
            return 0
        # The deployment receipt must establish that all pilot triggers share this lock
        # directory and the legacy writer is stopped. No default local fallback.
        need(os.environ.get("PASS_GATE_ROUTING_PILOT") == "1", "PILOTE_NON_AUTORISE")
        lock = Path(os.environ.get("PASS_GATE_SHARED_LOCK_DIR", ""))
        need(lock.is_absolute(), "VERROU_PARTAGE_ABSENT")
        inventory = Path(os.environ.get("PASS_GATE_SCHEDULER_INVENTORY", ""))
        scheduler_admission(read_inventory(inventory), repo, lock)
        with shared_lock(lock, "repo-" + repo), shared_lock(lock, "openhands"):
            plan = selection(root, args.lane)
            if plan["type"] == "IDLE":
                print("ITEM=IDLE")
                return 0
            with tempfile.TemporaryDirectory(prefix="pass-routing-") as tmp:
                execute(root, plan, Path(tmp), deadline, started)
        return 0
    except (Refused, OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"PASS_ROUTING=NOT_RUN {exc if isinstance(exc, Refused) else type(exc).__name__}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
