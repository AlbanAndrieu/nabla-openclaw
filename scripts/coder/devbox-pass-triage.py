#!/usr/bin/env python3
"""Deterministic triage of a coder roadmap pass, installed in the devbox as
/home/coder/bin/pass-triage by scripts/coder/apply-truenas.sh.

05/12, fastapi-sample: gpt-4.1 skipped written rules of the skill pass after pass (NOT_RUN after
one gate wait, NO_REPLY on a red master, a red master test filed as a proposal, ✅ on a red CI).
The checks of steps 0 to 2 and the facts of the step 7 report are computed here instead, so any
model (gpt-4.1, gpt-5.3-codex, Claude) treats the one item printed and copies the facts.

  pass-triage start <repo>   clone, pass branch, open PRs, master CI, offline gate: prints ITEM
  pass-triage check <repo>   reruns the gate and master's red tests on the committed HEAD
  pass-triage report <repo>  report facts: icon, NO_REPLY verdict, push and PR state
  pass-triage publish <repo> --title T --body-file F
                             daily job: checks, red/green tests, repo gate, then push + Draft PR
  pass-triage pr-guard F      gh wrapper: refuses a PR body, commit or file that breaks the guards
  pass-triage delegate --root /clone
                             read-only choice of one item for a remote worker (OpenHands, pass-gate.sh)
  pass-triage claim|release <repo> <PR>  label claim:<propriétaire> : les autres sessions et devbox sautent la PR (6 h)

start and check are idempotent: called again while running, they wait up to 110 s for the result,
so an exec that OpenClaw sent to the background resumes by running the same command again.
"""
from collections import namedtuple
from datetime import datetime
import fcntl
import hashlib
import selectors
import tempfile
import shlex
import json
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import urllib.request

# Single profile registry for every scheduled roadmap pass. Gate implementations
# stay in the target repositories; this engine only orchestrates their commands.
Profile = namedtuple("Profile", "gate sources skill publish_gate", defaults=[None])
REPOS = {
    "nabla-compose": Profile("export AGENT_EXECUTION_MODE=offline && uv sync --frozen && just offline",
                             ["docs/roadmap-portfolio.md", "docs/roadmap.md"], "nabla-compose-dev"),
    "fastapi-sample": Profile("uv sync --frozen && just test-local-first",
                              ["docs/engineering-roadmap.md", "docs/homelab-security-roadmap.md"], "fastapi-sample-dev"),
    "nabla-site-alban": Profile("npm ci --no-fund && npm run lint && npm run typecheck && npm run test:unit",
                                ["docs/quality-roadmap.md", "docs/homelab-roadmap.md", "docs/stripe-hardening-roadmap.md"],
                                "nabla-site-dev", "npm run quality:agent:publish && npm run quality:agent:publish -- --status"),
    # 28/11: PageProps is generated, not a reason to weaken the typecheck.
    "nabla-site-bababou": Profile("npm ci --no-fund && npx next typegen && npm run lint && npm run typecheck && npm run test:unit",
                                  ["docs/roadmap.md", "docs/engineering-roadmap.md"], "nabla-site-dev"),
    "nabla-yubikey": Profile("export AGENT_EXECUTION_MODE=offline && just test",
                             ["docs/roadmap.md", "docs/roadmap-workstation-yubikey.md", "docs/roadmap-vault-pki.md",
                              "docs/workstation-yubikey-gpg-vault-roadmap.md"], "nabla-yubikey-dev"),
}
# Local profiles are deliberately separate from the devbox allowlist. No new
# GitHub token scope, cron, private LAN access or host mutation is granted.
# Use already installed tools; the repository owns its actual gate.
LOCAL_REPOS = {
    **REPOS,
    "nabla-site-alban": REPOS["nabla-site-alban"]._replace(
        gate="npm run lint && npm run typecheck && npm run test:unit"),
    "nabla-site-bababou": REPOS["nabla-site-bababou"]._replace(
        gate="just p0", publish_gate="npm run quality:agent:publish && npm run quality:agent:publish -- --status"),
    "fastapi-sample": REPOS["fastapi-sample"]._replace(
        gate="just test-local-first", publish_gate="bash scripts/agent-publish.sh"),
    "nabla-compose": REPOS["nabla-compose"]._replace(
        gate="export AGENT_EXECUTION_MODE=offline && just offline", publish_gate="mise run agent-pre-push"),
    "nabla-openclaw": Profile("just test", ["docs/roadmap.md"], None, "just test"),
    "ansible-workstation": Profile("mise run test-offline", ["docs/roadmap-workstation.md"], None, "mise run quality"),
    "dotfiles": Profile("python3 scripts/check-agent-instructions.py && bash .claude/hooks/test-guards.sh",
                        ["docs/roadmap-workstation.md"], None),
}
LOCAL_BASE = {"dotfiles": "main"}
PROTOCOL_VERSION = "3"
# In local mode the repository's existing specialized CLI is not removed or
# silently replaced. The common profile orchestrates the canonical gates; the
# native tool remains available for repository-specific selection/receipts.
WAIT = min(110.0, max(0.1, float(os.environ.get("PASS_TRIAGE_WAIT", "110"))))
GATE_TIMEOUT = 900
TEST_TIMEOUT = 110
CLONE_REPO = os.environ.get("CLONE_REPO", "/home/coder/bin/clone-repo")
PROMETHEUS = os.environ.get("PASS_TRIAGE_PROMETHEUS", "http://172.17.0.24:9090")
GATUS = os.environ.get("PASS_TRIAGE_GATUS", "http://172.17.0.24:8085")
RED_CI = {"failure", "startup_failure", "timed_out", "action_required", "cancelled", "stale"}
RED_CHECK = {"FAILURE", "ERROR", "TIMED_OUT", "STARTUP_FAILURE"}
SKIPPED_CI = {"skipped", "neutral"}
TO_FIX = ("CONFLIT", "CHECK_ROUGE", "BEHIND")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
# Roadmap tables: an item identifier (H05, BB-02, A1), a row already done, a section that is not backlog.
ITEM_ID = re.compile(r"\b[A-Z]{1,8}-?\d{1,3}[a-z]?\b")  # H05, SF-02, GOOGLE-01
DONE_ROW = re.compile(r"(?i)\*\*(?:fait|done|accepted|terminé|réceptionné|retiré)\b|\b(?:DONE|ACCEPTED)\b|✅")
# « Situation réconciliée » (bababou #343, 19/12) : un relevé d'état, pas une file de travail.
CLOSED_SECTION = re.compile(r"(?i)termin|réceptionn|historique|décisions|sources|contrat|autorités|jalons|convention|référence|intégrés|état|situation")
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
MONTHS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
# Section de journal daté (`## 9 novembre 2026 — stockage`) : relevés et propositions, pas une file
# de travail. Une section « Portefeuille priorisé — 21 novembre 2026 » reste ouverte.
JOURNAL_SECTION = re.compile(r"#+\s+\d{1,2}(?:er)?\s+(?:" + "|".join(MONTHS) + r")\s+20\d\d\b", re.I)


# Explicit reviewed pilot: no discovery, installation, or default activation.
# The digest is of the complete standalone adapter in the target repository.
PLUGIN_SCHEMA = "pass-triage-plugin/v1"
Plugin = namedtuple("Plugin", "repo path sha256 sources candidates checks")
PLUGINS = {
    "fastapi-roadmap-v1": Plugin(
        "fastapi-sample", "scripts/agent_plugins/fastapi_roadmap.py",
        "5c08f078b482c35957d84a1516d6f49c48cae21cb702643e682311604c256d52",
        ("docs/engineering-roadmap.md",), ("H05", "H17"),
        {"validate": ("priority-order",), "evidence": ("roadmap-source",)}),
    "compose-roadmap-v1": Plugin(
        "nabla-compose", "scripts/agent_plugins/compose_roadmap.py",
        "61ff40be4b152ef7e859ed2cd8aee57aab861b292e14ee5b19b62b2603a7312d",
        ("docs/roadmap.md",), ("H17", "H05", "H13", "H10", "H16", "H04", "H19", "H18"),
        {"validate": ("priority-order",), "evidence": ("roadmap-source",)}),
    # PT-01 (BB-10) : l'extension ne fournit que le chantier BB-xx selon l'ordre A→B→E→D→C ;
    # la copie de référence est scripts/coder/plugins/bababou_roadmap.py.
    "bababou-roadmap-v1": Plugin(
        "nabla-site-bababou", "scripts/agent_plugins/bababou_roadmap.py",
        "ef2d35b00fdf125a68d6e1dc5bbdbd61ae75c193b3dbf51cf8ee95ada2b46c79",
        ("docs/roadmap.md",),
        ("BB-01", "BB-02", "BB-03", "BB-05", "BB-06", "BB-07", "BB-08", "BB-09", "BB-10", "BB-11"),
        {"validate": ("priority-order",), "evidence": ("roadmap-source",)}),
}
# Native FastAPI parity policy belongs to the engine, not the facts-only plugin.
FASTAPI_PILOT = "fastapi-roadmap-v1"
# 23/12 : fastapi-sample ne lance plus sur master que `Master red remediation`, qui rejoue les portes
# Python, CodeQL et Production Smoke après chaque fusion (REQUIRED_MASTER_RUNS de son CLI natif).
FASTAPI_REQUIRED_MASTER = frozenset(("Master red remediation",))
FASTAPI_L1_DOCS = "just docs-links"
FASTAPI_L1_UI = "just ui-quick"
FASTAPI_L2 = "bash scripts/agent-quality-gate.sh --fix"
# Politique native Bababou (reprise de scripts/agent/pass_triage.py, qui reste actif jusqu'à
# parité prouvée) : l'extension ne porte jamais ces règles.
BABABOU_PILOT = "bababou-roadmap-v1"
BABABOU_REQUIRED_MASTER = frozenset(("CI (Quality and Security)",))
BABABOU_QUALITY_WORKFLOW = "ci.yml"
# Ne pas créer de __pycache__ non suivis pendant la preuve d'un arbre propre.
BABABOU_POLICY_GATE = f"{shlex.quote(sys.executable)} -B -m unittest discover -s unit-tests -p 'test_agent_*.py' -v"
BABABOU_POLICY_PATHS = ("AGENTS.md", "CLAUDE.md", ".codex/", ".opencode/",
                        ".agents/skills/quality-follow-up/", ".agents/skills/roadmap-local-first/",
                        "scripts/agent/pass_triage.py", "unit-tests/test_agent_pass_triage.py")
PILOT_MASTER = {FASTAPI_PILOT: FASTAPI_REQUIRED_MASTER, BABABOU_PILOT: BABABOU_REQUIRED_MASTER}
PLUGIN_PHASES = ("collect", "validate", "evidence")
PLUGIN_TIMEOUT = 10
PLUGIN_OUTPUT_LIMIT = 8192
PLUGIN_SOURCE_LIMIT = 32768
PLUGIN_INPUT_LIMIT = 65536


class PluginError(Exception):
    """Fixed error codes only: never return child output, stderr or secret data."""


def plugin_identity(repo, ident):
    spec = PLUGINS.get(ident)
    if not spec or spec.repo != repo or repo not in LOCAL_REPOS:
        raise PluginError("PLUGIN_NON_AUTORISE")
    return {"id": ident, "schema": PLUGIN_SCHEMA, "protocol": PROTOCOL_VERSION,
            "source_sha256": spec.sha256,
            "engine_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}


def bounded_process(args, cwd, payload=b"", *, timeout=PLUGIN_TIMEOUT,
                    limit=PLUGIN_OUTPUT_LIMIT, env=None):
    """Read at most limit+1 bytes, discard stderr, kill the group on failure."""
    deadline = time.monotonic() + timeout
    with tempfile.TemporaryFile() as inp:
        inp.write(payload)
        inp.seek(0)
        try:
            proc = subprocess.Popen(args, cwd=cwd, stdin=inp, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, env=env, start_new_session=True)
        except OSError:
            raise PluginError("PLUGIN_PROCESS_UNAVAILABLE") from None
        try:
            out = bytearray()
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or not selector.select(remaining):
                        raise PluginError("PLUGIN_TIMEOUT")
                    part = os.read(proc.stdout.fileno(), min(4096, limit + 1 - len(out)))
                    if not part:
                        break
                    out.extend(part)
                    if len(out) > limit:
                        raise PluginError("PLUGIN_OUTPUT_LIMIT")
            if proc.wait(timeout=max(0.001, deadline - time.monotonic())):
                raise PluginError("PLUGIN_PROCESS_FAILED")
            return bytes(out)
        except subprocess.TimeoutExpired:
            raise PluginError("PLUGIN_TIMEOUT") from None
        finally:
            # Even a child that exited may have left descendants in its group.
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            proc.stdout.close()


def committed_blob(clone, sha, path, limit):
    """Only regular tracked blobs at the exact SHA, never worktree/symlink bytes."""
    if not valid_sha(sha):
        raise PluginError("PLUGIN_SHA_INVALID")
    entry = bounded_process(["git", "--no-replace-objects", "ls-tree", sha, "--", path], clone, limit=1024)
    if not re.fullmatch(rb"100(?:644|755) blob [0-9a-f]{40}\t" + re.escape(path.encode()) + rb"\n", entry):
        raise PluginError("PLUGIN_BLOB_MISSING")
    return bounded_process(["git", "--no-replace-objects", "cat-file", "blob", f"{sha}:{path}"], clone, limit=limit)


def unique_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate key")
            result[key] = value
        return result
    try:
        return json.loads(raw, object_pairs_hook=pairs)
    except (ValueError, RecursionError):
        raise PluginError("PLUGIN_JSON_INVALID") from None


def plugin_response(raw, request, spec):
    """Strict schema: no free text, shell commands, extra fields or verdicts."""
    value = unique_json(raw)
    identity = {key: request[key] for key in ("schema", "plugin", "repo", "phase", "head", "base")}
    if (not isinstance(value, dict) or set(value) != set(identity) | {"status", "candidates", "checks"}
            or any(value[key] != expected for key, expected in identity.items())
            or value["status"] not in ("PASS", "FAIL", "NOT_RUN", "BLOCKED")
            or not isinstance(value["candidates"], list) or not isinstance(value["checks"], list)):
        raise PluginError("PLUGIN_SCHEMA_INVALID")
    candidates, checks = value["candidates"], value["checks"]
    if value["status"] != "PASS":
        if candidates or checks:
            raise PluginError("PLUGIN_SCHEMA_INVALID")
        return value

    def valid_line(fact):
        if not isinstance(fact.get("source"), str) or fact["source"] not in spec.sources:
            return False
        lines = request["sources"][fact["source"]].splitlines()
        return type(fact.get("line")) is int and 1 <= fact["line"] <= len(lines)

    phase = request["phase"]
    if phase == "collect":
        if len(candidates) != 1 or checks:
            raise PluginError("PLUGIN_CANDIDATE_INVALID")
        fact = candidates[0]
        if (not isinstance(fact, dict) or set(fact) != {"id", "source", "line", "command_id"}
                or fact["id"] not in spec.candidates or fact["command_id"] != "inspect-roadmap"
                or not valid_line(fact)
                or not re.search(r"\b" + re.escape(fact["id"]) + r"\b",
                                 request["sources"][fact["source"]].splitlines()[fact["line"] - 1])):
            raise PluginError("PLUGIN_CANDIDATE_INVALID")
    else:
        expected = spec.checks[phase]
        if candidates or len(checks) != len(expected):
            raise PluginError("PLUGIN_CHECK_MISSING")
        for fact, check_id in zip(checks, expected):
            if (not isinstance(fact, dict) or set(fact) != {"id", "status", "source", "line"}
                    or fact["id"] != check_id or fact["status"] != "PASS" or not valid_line(fact)):
                raise PluginError("PLUGIN_CHECK_INVALID")
    return value


def plugin_checks(repo, clone, sha, base, identity, phase):
    """Invoke reviewed bytes only; all facts are bound to HEAD/base/provenance."""
    result = {"identity": identity, "sha": sha, "base": base, "status": "NOT_RUN", "facts": {}}
    try:
        ident = identity["id"]
        if identity != plugin_identity(repo, ident):
            raise PluginError("PLUGIN_PROVENANCE_CHANGED")
        spec = PLUGINS[ident]
        if not clean(clone) or ref(clone, "HEAD") != sha:
            raise PluginError("PLUGIN_HEAD_CHANGED")
        raw = committed_blob(clone, sha, spec.path, PLUGIN_SOURCE_LIMIT)
        if hashlib.sha256(raw).hexdigest() != spec.sha256:
            raise PluginError("PLUGIN_DIGEST_MISMATCH")
        code = raw.decode("utf-8")
        sources = {path: committed_blob(clone, sha, path, PLUGIN_INPUT_LIMIT).decode("utf-8")
                   for path in spec.sources}
        # Not a sandbox: exact reviewed code, isolated interpreter, no inherited
        # secrets or user configuration. Pilot only consumes stdin and emits JSON.
        with tempfile.TemporaryDirectory(prefix="pass-triage-plugin-") as home:
            env = {"HOME": home, "PATH": os.defpath, "LANG": "C.UTF-8",
                   "AGENT_EXECUTION_MODE": "offline", "GIT_CONFIG_GLOBAL": os.devnull,
                   "GIT_CONFIG_NOSYSTEM": "1"}
            for hook in PLUGIN_PHASES:
                phase("extension " + ident + "/" + hook)
                request = {"schema": PLUGIN_SCHEMA, "plugin": ident, "repo": repo,
                           "phase": hook, "head": sha, "base": base, "mode": "offline",
                           "sources": sources}
                payload = json.dumps(request, ensure_ascii=True).encode()
                if len(payload) > PLUGIN_INPUT_LIMIT:
                    raise PluginError("PLUGIN_INPUT_LIMIT")
                raw = bounded_process([sys.executable, "-I", "-S", "-B", "-c", code],
                                      clone, payload, env=env)
                fact = plugin_response(raw, request, spec)
                if fact["status"] != "PASS":
                    result.update(status=fact["status"], reason="PLUGIN_HOOK_" + hook.upper())
                    return result
                result["facts"][hook] = fact
        candidate = result["facts"]["collect"]["candidates"][0]
        # The v1 pilot requires evidence anchored in the selected source row.
        for hook in ("validate", "evidence"):
            if not any((fact["source"], fact["line"]) == (candidate["source"], candidate["line"])
                       for fact in result["facts"][hook]["checks"]):
                raise PluginError("PLUGIN_EVIDENCE_MISMATCH")
        if not clean(clone) or ref(clone, "HEAD") != sha or ref(clone, f"origin/{LOCAL_BASE.get(repo, 'master')}") != base:
            raise PluginError("PLUGIN_HEAD_CHANGED")
        result["status"] = "PASS"
    except PluginError as exc:
        result.update(status="NOT_RUN", reason=str(exc), facts={})
    except (OSError, UnicodeError, KeyError, TypeError):
        result.update(status="NOT_RUN", reason="PLUGIN_UNVERIFIED", facts={})
    return result


def plugin_bound(st, proof, sha, base):
    identity = st.get("plugin")
    evidence = proof.get("plugin") or {}
    try:
        return (bool(identity) and identity == plugin_identity(st["repo"], identity["id"])
                and evidence.get("identity") == identity and evidence.get("sha") == sha
                and evidence.get("base") == base)
    except (PluginError, OSError, KeyError, TypeError, AttributeError):
        return False


def plugin_valid(st, proof, sha, base):
    identity = st.get("plugin")
    if not identity:
        return True
    evidence = proof.get("plugin") or {}
    try:
        if not plugin_bound(st, proof, sha, base) or evidence.get("status") != "PASS":
            return False
        facts = evidence["facts"]
        spec = PLUGINS[identity["id"]]
        if set(facts) != set(PLUGIN_PHASES):
            return False
        for hook, fact in facts.items():
            if (not isinstance(fact, dict) or set(fact) != {"schema", "plugin", "repo", "phase", "head", "base", "status", "candidates", "checks"}
                    or (fact["schema"], fact["plugin"], fact["repo"], fact["phase"], fact["head"], fact["base"], fact["status"])
                    != (PLUGIN_SCHEMA, identity["id"], st["repo"], hook, sha, base, "PASS")):
                return False
        candidates = facts["collect"]["candidates"]
        if len(candidates) != 1 or facts["collect"]["checks"]:
            return False
        candidate = candidates[0]
        if (set(candidate) != {"id", "source", "line", "command_id"}
                or candidate["id"] not in spec.candidates or candidate["source"] not in spec.sources
                or type(candidate["line"]) is not int or candidate["line"] <= 0
                or candidate["command_id"] != "inspect-roadmap"):
            return False
        for hook in ("validate", "evidence"):
            checks = facts[hook]["checks"]
            if facts[hook]["candidates"] or len(checks) != len(spec.checks[hook]):
                return False
            if any(set(fact) != {"id", "status", "source", "line"}
                   or fact["id"] != ident or fact["status"] != "PASS"
                   or fact["source"] not in spec.sources or type(fact["line"]) is not int or fact["line"] <= 0
                   for fact, ident in zip(checks, spec.checks[hook])):
                return False
            if not any((fact["source"], fact["line"]) == (candidate["source"], candidate["line"]) for fact in checks):
                return False
        return True
    except (PluginError, OSError, KeyError, TypeError, AttributeError, IndexError):
        return False


def proof_path(tdir, sha, st):
    identity = st.get("plugin")
    key = hashlib.sha256(json.dumps({"plugin": identity, "base": st.get("base")},
                                    sort_keys=True).encode()).hexdigest()[:20] if identity else ""
    return tdir / f"check-{sha}{'-' + key if key else ''}.json"


def plugin_line(proof):
    fact = proof.get("plugin") or {}
    status = fact.get("status", "NOT_RUN")
    if status == "PASS":
        candidate = fact["facts"]["collect"]["candidates"][0]
        return f"Extension : PASS (collect/validate/evidence ; {candidate['id']} : {candidate['source']}:{candidate['line']})"
    return "Extension : " + status + " (" + fact.get("reason", "preuves v1 requises") + ")"


def run(args, cwd, timeout=120, log=None):
    """Runs args in its own process group, killed whole on timeout (code 124)."""
    try:
        p = subprocess.Popen(args, cwd=cwd, stdout=log or subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                             text=True, start_new_session=True)
    except OSError as e:
        return 127, str(e)
    try:
        out, _ = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        out, _ = p.communicate()
        return 124, out or ""
    return p.returncode, out or ""


def git(clone, *args):
    return run(["git", *args], clone, 20)


def gh_json(clone, *args):
    fields = args[-1].split(",")
    if args[:2] == ("pr", "list") and "statusCheckRollup" in fields and "mergeStateStatus" in fields:
        # GitHub coupe GraphQL à 10 s : avec 77 PR ouvertes (30/12), contrôles et fusionnabilité
        # ensemble rendaient 502/504 et arrêtaient la passe. Deux requêtes, jointes sur le même SHA.
        fields.remove("statusCheckRollup")
        prs = gh_json(clone, *args[:-1], ",".join(fields))
        checks = gh_json(clone, *args[:-1], "number,headRefOid,statusCheckRollup")
        if prs is None or checks is None:
            return None
        rollup = {(c["number"], c.get("headRefOid")): c.get("statusCheckRollup") for c in checks}
        return [{**p, "statusCheckRollup": rollup[key]} for p in prs if (key := (p["number"], p.get("headRefOid"))) in rollup]
    code, out = run(["gh", *args], clone, 20)
    try:
        return json.loads(out) if code == 0 else None
    except ValueError:
        return None


def load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def save(path, data):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def busy(path):
    """The lock, not a PID or counter, is the source of truth."""
    with path.with_suffix(".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        return False


def job(path, work, fresh=False):
    """One writer per result, atomic cache, bounded wait for identical invocation."""
    deadline = time.monotonic() + WAIT
    waited = False
    with path.with_suffix(".lock").open("a") as lock:
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                waited = True
                if time.monotonic() >= deadline:
                    return {"status": "EN_COURS", "text": "EN_COURS : relance exactement la même commande"}
                time.sleep(min(0.2, max(0, deadline - time.monotonic())))
        st = load(path) or {}
        # 20/12 : une porte sortie en 127 (just absent du PATH) restait en cache pour
        # ce HEAD ; l'outil installé, start et check rendaient encore NOT_RUN. Code 127 =
        # environnement, pas code : on recalcule.
        stale = 127 in (st.get("result", {}).get("exit"), st.get("result", {}).get("gate_exit"))
        if "result" in st and (not fresh or waited) and not stale:
            return st["result"]

        def phase(name):
            save(path, {"phase": name})

        phase("début")
        result = work(phase)
        save(path, {"result": result})
        return result


def where(repo):
    cwd = Path.cwd().resolve()
    root = cwd.parent if cwd.name == repo and (cwd / ".git").exists() else cwd
    # A scheduler invocation owns its workspace. Keep per-repository state separate.
    tdir = root / "triage" / repo
    tdir.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root, root / repo, tdir


def parse_failed_log(log):
    """Red tests and error lines of `gh run view --log-failed` (job, step, timestamped text)."""
    tests, errors = [], []
    for line in log.splitlines():
        msg = ANSI.sub("", line.split("\t", 2)[-1])
        msg = re.sub(r"^\d{4}-\d\d-\d\dT\S+Z ", "", msg).strip()
        # « ✖ nom (durée) » : échec de node --test en sortie spec (CI Node 24 du site, 23/12).
        if msg.startswith(("FAILED ", "not ok ", "✖ ")) and not re.match(r"✖ failing tests:?$", msg):
            node = re.match(r"FAILED (\S+::\S+)", msg)
            item = {"line": msg[:220], "node": node[1] if node else None}
            if item not in tests:
                tests.append(item)
        elif tests and tests[-1]["node"] is None:
            location = re.search(r"(?:^|/)(unit-tests/[A-Za-z0-9_./-]+\.test\.(?:mjs|ts))(?::[0-9]+|[\s'\"]|$)", msg)
            if location:
                name = re.match(r"not ok \d+ - (.+)", tests[-1]["line"])
                tests[-1]["node"] = location[1] + "::" + name[1] if name else None
                continue
            if re.search(r"##\[error\]|[Ee]rror:|command not found|not accessible|SC\d{4}|❌|\bQG_[A-Z_]+:", msg) and 'echo "' not in msg:
                if msg[:220] not in errors:
                    errors.append(msg[:220])
        elif re.search(r"##\[error\]|[Ee]rror:|command not found|not accessible|SC\d{4}|❌|\bQG_[A-Z_]+:", msg) and 'echo "' not in msg:
            if msg[:220] not in errors:
                errors.append(msg[:220])
    return tests[:3], errors[:5]


def ci_cause(workflow, errors, tests):
    text = " ".join(errors)
    if re.search(r"(?i)dependabot|smoke|exposure|deploy", workflow):
        return "RUNTIME"
    if tests:
        return "TEST_ROUGE"
    if re.search(r"(?i)not accessible by integration|HTTP 40[13]|bad credentials|secret\S* (?:is )?(?:not set|missing|empty)", text):
        return "DÉCISION_PERMISSION"
    if re.search(r"(?i)\.github/workflows/|actionlint|zizmor", f"{text} {workflow}"):
        return "DÉCISION_WORKFLOW"
    return "CODE"


# Réservations entre sessions et hôtes (23/12, #723 corrigée deux fois) : un label GitHub
# `claim:<propriétaire>` sur la PR, visible des devbox comme de la workstation. Une PR
# réservée par un autre propriétaire est sautée tant qu'elle a bougé depuis moins de CLAIM_HOURS.
CLAIM_PREFIX = "claim:"
CLAIM_HOURS = float(os.environ.get("PASS_TRIAGE_CLAIM_HOURS", "6") or 6)


def claim_owner():
    raw = (os.environ.get("PASS_TRIAGE_OWNER") or os.environ.get("AGENT_PASS_OWNER")
           or os.environ.get("CLAUDE_CODE_HOST_SESSION_ID") or os.uname().nodename)
    return re.sub(r"[^A-Za-z0-9_.-]", "-", raw)[:40]


def claimed_by(p, now=None):
    """Propriétaire d'une réservation récente par quelqu'un d'autre, sinon ''."""
    mine = CLAIM_PREFIX + claim_owner()
    other = next((n for n in (lb.get("name", "") for lb in p.get("labels") or [])
                  if n.startswith(CLAIM_PREFIX) and n != mine), "")
    if not other:
        return ""
    try:
        age = (now or time.time()) - datetime.fromisoformat(str(p.get("updatedAt")).replace("Z", "+00:00")).timestamp()
    except ValueError:
        age = 0  # date illisible : la réservation tient
    return other.removeprefix(CLAIM_PREFIX) if age < CLAIM_HOURS * 3600 else ""


def claim(action, repo, number):
    """`pass-triage claim|release <dépôt> <PR>` : pose ou retire le label de réservation."""
    slug, label = f"AlbanAndrieu/{repo}", CLAIM_PREFIX + claim_owner()
    if action == "claim":
        p = gh_json(Path.home(), "pr", "view", str(number), "--repo", slug, "--json", "labels,updatedAt")
        if p is None:
            print(f"RÉSERVATION : NOT_RUN ; PR #{number} illisible")
            return 2
        if (owner := claimed_by(p)):
            print(f"RÉSERVÉ : #{number} par {owner}")
            return 3
        run(["gh", "label", "create", label, "--repo", slug, "--color", "BFD4F2", "--force",
             "--description", "PR réservée par une session agent"], Path.home(), 20)
    # 23/12 : `gh pr edit` échoue sur la dépréciation de Projects (classic) ; l'API REST
    # des labels d'issue ne lit pas projectCards.
    base = f"repos/{slug}/issues/{number}/labels"
    cmd = (["gh", "api", "-X", "POST", base, "-f", f"labels[]={label}"] if action == "claim"
           else ["gh", "api", "-X", "DELETE", f"{base}/{label}"])
    code, out = run(cmd, Path.home(), 20)
    print(f"{'RÉSERVATION' if action == 'claim' else 'LIBÉRÉ'} : #{number} ({label})" if code == 0
          else f"RÉSERVATION : NOT_RUN ; {out.strip()[-200:]}")
    return 0 if code == 0 else 2


def classify_prs(prs, branch):
    fixing = {m[1] for p in prs if (m := re.match(r"openclaw/fix-pr-(\d+)-", p["headRefName"]))}
    rows = []
    for p in prs:
        if p.get("isCrossRepository"):
            continue
        if (owner := claimed_by(p)):
            rows.append({"number": p["number"], "title": p.get("title", "")[:80], "head": p["headRefName"],
                         "base": p.get("baseRefName") or "master", "state": "RÉSERVÉE", "check": "",
                         "run": "", "owner": owner})
            continue
        red = [c for c in p.get("statusCheckRollup") or []
               if (c.get("conclusion") or c.get("state") or "").upper() in RED_CHECK]
        if p.get("isDraft") is False:
            state = "READ_ONLY"
        elif str(p["number"]) in fixing:
            state = "CORRECTION_EN_ATTENTE"
        elif p["headRefName"] == branch:  # start already merged master into it
            state = "CHECK_ROUGE" if red else "OK"
        elif p.get("mergeable") == "CONFLICTING":
            state = "CONFLIT"
        elif red:
            state = "CHECK_ROUGE"
        elif p.get("mergeStateStatus") == "BEHIND":
            state = "BEHIND"
        else:
            state = "OK"
        run_id = re.search(r"/runs/(\d+)", (red[0].get("detailsUrl") or red[0].get("targetUrl") or "") if red else "")
        rows.append({"number": p["number"], "title": p.get("title", "")[:80], "head": p["headRefName"],
                     "base": p.get("baseRefName") or "master", "state": state,
                     "check": (red[0].get("name") or red[0].get("context") or "") if red else "",
                     "run": run_id[1] if run_id else ""})
    return rows


TASK_BRANCH = re.compile(r"(?:pass|openhands)/(.+)")
TASKS_FILE = re.compile(r"openspec/changes/([a-z0-9-]+)/tasks\.md")


def task_key(change, number):
    return f"{change}-{number.replace('.', '-')}"


def taken_tasks(clone, base, prs):
    """Tâches OpenSpec déjà portées par une PR ouverte, quel que soit le moteur : par le nom de la branche
    (`pass/`, `openhands/`) ou par une ligne de tâche que la PR modifie (devbox : `openclaw/roadmap-pass-…`)."""
    taken = set()
    for p in prs:
        if p.get("isCrossRepository"):
            continue
        if (m := TASK_BRANCH.fullmatch(p.get("headRefName") or "")):
            taken.add(m[1].replace(".", "-"))
        paths = {m[0]: m[1] for f in p.get("files") or [] if (m := TASKS_FILE.fullmatch(f.get("path") or ""))}
        head = p.get("headRefOid")
        fetched = paths and valid_sha(head) and not git(clone, "fetch", "-q", "origin", f"refs/heads/{p['headRefName']}")[0]
        for path, change in paths.items():
            code, diff = git(clone, "diff", "--no-ext-diff", "--unified=0", f"{base}...{head}", "--", path) if fetched else (1, "")
            # PR illisible : tout le changement attend, plutôt que de payer deux fois la même tâche.
            taken |= {f"{change}/*"} if code else {task_key(change, n) for n in re.findall(
                r"^[+-][ \t]*- \[[ xX]\] (\d+(?:\.\d+)*[a-z]?) ", diff, re.M)}
    return sorted(taken)


def free_branch(clone, today, prefix):
    """(nom, erreur) : branche du jour, horodatée si elle existe déjà (jamais celle d'une PR fermée ou fusionnée)."""
    branch = f"{prefix}{today}"
    code, remote = git(clone, "ls-remote", "--heads", "origin", f"refs/heads/{branch}")
    if code:
        return None, "PR_GUARD_GITHUB_UNAVAILABLE : ls-remote"
    if remote.strip() or ref(clone, branch):
        branch += f"-{time.strftime('%H%M%S')}"
        code, remote = git(clone, "ls-remote", "--heads", "origin", f"refs/heads/{branch}")
        if code or remote.strip() or ref(clone, branch):
            return None, "BRANCHE_INDISPONIBLE : ne pas écraser une branche"
    return branch, None


def leave_finished_pr(clone, st):
    """Porte les commits de la passe sur une nouvelle branche si la PR reprise n'est plus une Draft ouverte.

    28/12 (fastapi-sample #668) : le propriétaire l'a passée en Ready pendant la passe ; le correctif
    prouvé est resté sur une branche de sauvegarde. Rend True si `st` a changé. PR illisible, commits
    déjà livrés ou conflit : False, la publication reste bloquée et sauvegardée comme avant.
    """
    number, start, sha = st.get("pr_number"), st["start_head"], ref(clone, "HEAD")
    # shortcut: les passes OpenSpec gardent le blocage (préfixe et périmètre propres), à étendre si le cas se présente.
    if number is None or st.get("mode") == "openspec" or not sha or sha == start or not clean(clone) \
            or git(clone, "branch", "--show-current")[1].strip() != st["branch"]:
        return False
    pr = gh_json(clone, "pr", "view", str(number), "--json", "state,isDraft,commits")
    if not isinstance(pr, dict) or not isinstance(pr.get("commits"), list) or len(pr["commits"]) >= 100 \
            or (pr.get("state"), pr.get("isDraft")) == ("OPEN", True) \
            or pr.get("state") not in ("OPEN", "MERGED", "CLOSED") \
            or sha in {c.get("oid") for c in pr["commits"]}:
        return False
    branch, error = free_branch(clone, st["today"], "openclaw/roadmap-pass-")
    if error or git(clone, "switch", "-q", "-c", branch)[0]:
        return False
    if pr["state"] == "CLOSED":
        # PR refusée par le propriétaire : ne reprendre que les commits de la passe.
        if run(["git", "rebase", "-q", "--onto", st["base"], start, branch], clone, 120)[0]:
            git(clone, "rebase", "--abort")
            git(clone, "switch", "-q", st["branch"])
            git(clone, "branch", "-q", "-D", branch)
            return False
        st["start_head"] = st["base"]
    st["left_pr"] = {"number": number, "branch": st["branch"], "state": pr["state"]}
    st.update(branch=branch, pr=None, pr_number=None, remote_head=None)
    return True


def prepare_branch(clone, today, sources=(), prefix="openclaw/roadmap-pass-"):
    """Choose an existing compatible Draft before creating a branch. Fail closed."""
    if not clean(clone):
        return {"error": "ARBRE_NON_COMMITÉ ou état Git inaccessible"}
    prs = gh_json(clone, "pr", "list", "--state", "open", "--limit", "100", "--json",
                  "number,title,headRefName,headRefOid,baseRefName,isDraft,isCrossRepository,url,mergeable,mergeStateStatus,statusCheckRollup,files")
    if not isinstance(prs, list) or len(prs) >= 100:
        return {"error": "PR_GUARD_GITHUB_UNAVAILABLE ou inventaire tronqué"}
    if git(clone, "fetch", "-q", "origin", "master")[0]:
        return {"error": "PR_GUARD_BASE_STALE : git fetch origin master"}
    base = ref(clone, "origin/master")
    if not base:
        return {"error": "PR_GUARD_BASE_MISSING"}
    drafts = [p for p in prs if not p.get("isCrossRepository") and p.get("isDraft") is True
              and p.get("baseRefName") == "master"]
    own = [p for p in drafts if p.get("headRefName", "").startswith(prefix)]
    # Sans Draft de passe, la passe rejoint la Draft qui modifie déjà une source de roadmap
    # au lieu d'en ouvrir une autre (nabla-compose #634 doublonnait #636, 16/12). Les autres
    # PR ne bloquent pas la passe (#565-#567, 08-11/12) et la publication refuse leurs fichiers.
    shared = [p for p in drafts if {f.get("path") for f in p.get("files") or []} & set(sources)]
    # La Draft la plus récente porte la passe précédente, quelle que soit sa date ;
    # les autres restent ouvertes et intactes.
    pr = max(own or shared, key=lambda p: p["number"], default=None)
    if not pr:
        branch, error = free_branch(clone, today, prefix)
        if error:
            return {"error": error}
        if git(clone, "switch", "-q", "-c", branch, "origin/master")[0]:
            return {"error": "BRANCHE_INDISPONIBLE"}
        return {"branch": branch, "pr": None, "pr_number": None, "start_head": base,
                "base": base, "remote_head": None, "merge": "nouvelle branche depuis master", "inventory": [],
                "taken": taken_tasks(clone, base, prs)}
    branch = pr["headRefName"]
    if not branch_allowed(branch) or not valid_sha(pr.get("headRefOid")):
        return {"error": "PR_GUARD_HEAD_NOT_PINNED"}
    if git(clone, "fetch", "-q", "origin", branch)[0] or ref(clone, f"origin/{branch}") != pr["headRefOid"]:
        return {"error": "PR_GUARD_HEAD_CHANGED"}
    local = ref(clone, branch)
    if local and local != pr["headRefOid"]:
        return {"error": "PR_GUARD_HEAD_CHANGED : branche locale divergente, ne rien réinitialiser"}
    switch = ["switch", "-q", branch] if local else ["switch", "-q", "-c", branch, "--track", f"origin/{branch}"]
    if git(clone, *switch)[0] or ref(clone, "HEAD") != pr["headRefOid"]:
        return {"error": "PR_GUARD_HEAD_CHANGED : checkout"}
    before = ref(clone, "HEAD")
    merge = f"Draft #{pr['number']} reprise, déjà à jour"
    if git(clone, "merge-base", "--is-ancestor", base, before)[0]:
        # Une Draft en retard arrêtait la passe (nabla-compose, 16/12) : merge de master au
        # message neutre, sans directive de skip, publié en fast-forward par report. Jamais de
        # rebase ni de force-push. start_head part du merge : les commits de master ne sont
        # ni des changements de la passe ni des chemins protégés de son historique.
        if run(["git", "merge", "--no-edit", "-m", "chore: synchroniser avec master", "origin/master"], clone, 120)[0]:
            git(clone, "merge", "--abort")
            return {"error": f"PR_GUARD_BASE_CONFLICT : cd {clone.name} && git merge origin/master ; conflit de la Draft #{int(pr['number'])} avec master à résoudre, sans force-push"}
        merge = f"Draft #{pr['number']} reprise, synchronisée avec master par merge"
    head = ref(clone, "HEAD")
    if not head or not clean(clone):
        return {"error": "PR_GUARD_BASE_CONFLICT : synchronisation non vérifiée"}
    return {"branch": branch, "pr": pr["url"], "pr_number": pr["number"], "start_head": head,
            "base": base, "remote_head": before, "merge": merge, "inventory": [pr],
            "taken": taken_tasks(clone, base, [p for p in prs if p is not pr])}


def ci_run_ok(r, latest, required):
    """Run terminé vert, ou sauté par ses conditions quand un autre workflow est vert sur le SHA.

    Un suivi post-merge sauté n'a rien exécuté : il ne prouve rien, mais ne bloque pas.
    Un workflow requis sauté, ou un SHA sans aucun run vert, reste non vérifié.
    """
    if r.get("status") != "completed":
        return False
    if r.get("conclusion") == "success":
        return True
    return (r.get("conclusion") in SKIPPED_CI and r.get("workflowName") not in required
            and any(o.get("status") == "completed" and o.get("conclusion") == "success"
                    for o in latest.values()))


def ci_sha(clone, base):
    """Dernier commit de la première lignée de `base` dont la CI n'est pas sautée.

    20/12 (Astra, nabla-compose) : master pointait sur une release `[skip ci]`, sans
    aucun run ; la passe entière est partie dans CI_NON_VÉRIFIÉE au lieu de la roadmap.
    La CI d'une release sautée est celle du dernier commit réellement construit.
    """
    code, out = git(clone, "log", "--first-parent", "-n", "20", "--format=%H%x1f%B%x1e", base)
    if code:
        return base
    for entry in out.split("\x1e"):
        sha, _, body = entry.strip().partition("\x1f")
        if valid_sha(sha) and not SKIP_CI.search(body):
            return sha
    return base


def master_ci(clone, base_branch="master", required=()):
    tip = ref(clone, f"origin/{base_branch}")
    if not tip:
        return None
    base = ci_sha(clone, tip)
    runs = gh_json(clone, "run", "list", "--branch", base_branch, "--commit", base, "--limit", "100",
                   "--json", "workflowName,conclusion,databaseId,headSha,status")
    if not isinstance(runs, list) or not runs or len(runs) >= 100:
        return None
    latest = {}
    for r in runs:
        if not isinstance(r, dict):
            return None
        if r.get("headSha") == base:
            if not isinstance(r.get("workflowName"), str) or not isinstance(r.get("databaseId"), int):
                return None
            latest.setdefault(r["workflowName"], r)
    if not latest:
        return None
    issues = [{"workflow": name, "run": "NOT_RUN", "sha": base,
               "cause": "NON_VÉRIFIÉ", "tests": [], "errors": []}
              for name in sorted(set(required) - latest.keys())]
    for r in latest.values():
        conclusion = r.get("conclusion")
        if ci_run_ok(r, latest, required):
            continue
        tests, errors = [], []
        cause = "NON_VÉRIFIÉ"
        if conclusion in RED_CI:
            code, log = run(["gh", "run", "view", str(r["databaseId"]), "--log-failed"], clone, 45)
            if code == 0:
                tests, errors = parse_failed_log(log)
                if not tests and all("Process completed with exit code" in e for e in errors):
                    # Étape fautive en continue-on-error (porte agent du site, 23/12) : verte pour GitHub,
                    # --log-failed ne garde que le `exit 1` de l'étape d'application. Lire le job entier.
                    full_code, full = run(["gh", "run", "view", str(r["databaseId"]), "--log"], clone, 60)
                    if full_code == 0:
                        tests, more = parse_failed_log(full)
                        errors = [e for e in more if "❌" in e or "QG_" in e] or more or errors
                cause = ci_cause(r["workflowName"], errors, tests)
            else:
                cause = "CODE"  # red is known even if its log is inaccessible
        issues.append({"workflow": r["workflowName"], "run": r["databaseId"], "sha": base,
                       "cause": cause, "tests": tests, "errors": errors})
    return issues


def reconciliation(clone, sources, now=None):
    present = [s for s in sources if (clone / s).is_file()]
    if not present:
        return {"status": "FAIL", "line": "aucune source de roadmap dans le clone", "sources": []}
    lines = [line.strip() for line in (clone / present[0]).read_text(encoding="utf-8", errors="replace").splitlines()
             if re.search(r"(?i)réconcili", line)][:3]
    t = now or time.localtime()
    month = MONTHS[t.tm_mon - 1]
    today = {time.strftime("%Y-%m-%d", t), time.strftime("%d/%m/%Y", t),
             f"{t.tm_mday} {month} {t.tm_year}", f"{t.tm_mday:02d} {month} {t.tm_year}"}
    done = any(d in line for line in lines for d in today)
    accepted = len(present) == len(sources) and bool(present) and all(roadmap_closed(clone / p) for p in present)
    return {"status": "déjà du jour" if done else "à faire", "sources": present, "accepted": accepted,
            "line": lines[0][:160] if lines else "aucun en-tête de réconciliation"}


def open_items(text):
    """Open rows of the roadmap tables and unchecked boxes: header, done rows and closed sections left out."""
    items, heading, in_table = [], "", False
    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith("#"):
            heading, in_table = line, False
            continue
        # Case non cochée (`- [ ] **SF-02 — étude** : …`, nabla-openclaw) : un item comme une ligne de tableau.
        box = re.match(r"- \[ \] (.+)", line)
        # La case fait foi : « ACCEPTED partiel » dans une case non cochée reste ouvert.
        if box and not (CLOSED_SECTION.search(heading) or JOURNAL_SECTION.match(heading)):
            text = LINK.sub(r"\1", box.group(1)).replace("`", "")
            bold = re.match(r"\*\*(.+?)\*\*", text)
            head = (bold.group(1) if bold else text).replace("**", "")
            code = re.split(r"\s+[—:]\s+", head, maxsplit=1)[0]
            items.append({"id": code[:50], "title": text.replace("**", "")[:90], "line": number})
            in_table = False
            continue
        row = line.startswith("|")
        header, in_table = row and not in_table, row
        if (not row or header or re.fullmatch(r"\|[\s:|-]+\|", line.strip()) or CLOSED_SECTION.search(heading)
                or JOURNAL_SECTION.match(heading)
                or DONE_ROW.search(line)):
            continue
        cells = [LINK.sub(r"\1", c).replace("**", "").replace("`", "").strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 3:
            # Tableau trié par priorité (`| P0 | 3 — lot |`, nabla-yubikey) : le lot identifie la ligne.
            if re.match(r"\*{0,2}P\d\b", cells[0]) and len(cells) >= 4:
                cells = cells[1:]
            items.append({"id": cells[0][:50], "title": next((c for c in cells[1:] if len(c) > 3), cells[1])[:90], "line": number})
    return items


def item_ids(text):
    return {i for i in ITEM_ID.findall(text) if not re.fullmatch(r"P\d", i)}  # P0, P1: priorities, not items


def roadmap(clone, sources):
    """Open items by source priority, minus those the last pass runbook parked as RUNTIME or DÉCISION.
    The identifier may sit in the title column (nabla-compose ranks: `| 1 | H17 — Backstage V2 |`)."""
    items = [dict(i, source=s) for s in sources if (clone / s).is_file()
             for i in open_items((clone / s).read_text(encoding="utf-8", errors="replace"))]
    books = sorted(clone.glob("docs/runbooks/*roadmap*.md"))
    parked, titles, unfiled = set(), set(), []
    for line in books[-1].read_text(encoding="utf-8", errors="replace").splitlines() if books else []:
        if line.startswith("|") and re.search(r"\|\s*RUNTIME\b", line) and RECETTE_DIR not in line:
            unfiled.append(line.split("|")[1].replace("**", "").replace("`", "").strip()[:40])
        if line.startswith("|") and re.search(r"RUNTIME|DÉCISION", line):
            cell = line.split("|")[1].replace("**", "").replace("`", "").strip()
            # Un rang ou un lot sans identifiant H05 (`| 10 |`, `| 0b |`) se parque par égalité exacte.
            # Égalité exacte toujours admise : un intitulé court (`| FinOps |`) se parquait sans effet
            # et revenait à chaque passe (bababou #343, 19/12).
            parked |= item_ids(cell) | {cell}
            # Un item sans code (`| Stockage : sortir … |`, ansible-workstation) se parque
            # par son intitulé : préfixe exact d'au moins 12 caractères.
            if len(cell) >= 12 and not item_ids(cell):
                titles.add(cell)
    # Marqueur de commentaire, hors chaînes et hors tests : un TODO cité dans une regex,
    # un message ou une fixture n'est pas une tâche.
    todo = git(clone, "grep", "-nE", r"(^|[^\"'])(#|//|/\*)\s*(TODO|FIXME)\b", "--",
               "*.py", "*.ts", "*.tsx", "*.mjs", "*.js", "*.sh", ":!tests/", ":!**/tests/")[1]
    free = [i for i in items if i["id"].split(" — ")[0] not in parked
            and not any(i["id"][:50].startswith(t[:50]) or t.startswith(i["id"][:50]) for t in titles)
            and not item_ids(f"{i['id']} {i['title'][:30]}") & parked]
    return {"open": items, "free": free, "next": next(iter(free), None),
            "parked": sorted(parked | {t[:50] for t in titles}), "runbook": str(books[-1].relative_to(clone)) if books else None,
            "todo": [line[:160] for line in todo.splitlines()[:3]], "unfiled": unfiled}


def services(root):
    try:
        d = json.loads((root / "status/homelab-health.json").read_text(encoding="utf-8"))
        gen = d["generated_at"]
        age = time.time() - datetime.fromisoformat(gen.replace("Z", "+00:00")).timestamp()
        health = f"{gen} {d.get('counts')}" + (" STALE (plus de 2 h)" if age > 7200 else "")
        budget = d.get("coder_budget")
    except (OSError, ValueError, KeyError, TypeError):
        health, budget = "STALE (absent ou illisible), jamais bloquant", None
    try:
        with urllib.request.urlopen(f"{PROMETHEUS}/api/v1/alerts", timeout=5) as r:
            alerts = [f"{a['labels'].get('severity', '?')} {a['labels']['alertname']}"
                      for a in json.load(r)["data"]["alerts"] if a["state"] == "firing"]
    except (OSError, ValueError, KeyError):
        alerts = None
    return {"health": health, "budget": budget, "alerts": alerts}


def spec_node(clone, line):
    """`✖ nom (durée)` du rapporteur spec de Node, sans fichier : le retrouver par le nom exact du test.

    31/12 (site-alban) : sans lui, un test réparé restait NON_VÉRIFIÉ et la publication refusée.
    """
    match = re.fullmatch(r"✖ (.+) \([\d.]+m?s\)", line)
    if not match:
        return None
    code, out = git(clone, "grep", "-lF", "-e", match[1], "--", "unit-tests/*.test.mjs", "unit-tests/*.test.ts")
    files = out.split()
    return f"{files[0]}::{match[1]}" if not code and len(files) == 1 else None


def test_status(clone, node, local=False):
    if not node:
        return "NON_VÉRIFIÉ"
    rel = node.split("::", 1)[0]
    path = Path(rel)
    if path.is_absolute() or ".." in path.parts or not (clone / path).is_file() or rel.startswith("-"):
        return "NON_VÉRIFIÉ"
    if rel.startswith("unit-tests/") and rel.endswith((".test.mjs", ".test.ts")):
        args = ["node", "--import", "tsx", "--test", "--test-reporter=tap", rel] if rel.endswith(".ts") else ["node", "--test", "--test-reporter=tap", rel]
    elif (clone / "uv.lock").is_file() and rel.endswith(".py"):
        args = ["uv", "run", "--frozen", *(["--no-sync"] if local else []), "pytest", "-q", node]
    else:
        return "NON_VÉRIFIÉ"
    code, out = run(args, clone, TEST_TIMEOUT)
    if code in (124, 127):
        return "NOT_RUN (délai/outil)"
    if code:
        return "ROUGE"
    if rel.startswith("unit-tests/"):
        name = node.partition("::")[2]
        if not name or not any(re.fullmatch(r"\s*ok \d+ - " + re.escape(name) + r"\s*", line) for line in out.splitlines()):
            return "NON_VÉRIFIÉ"
    elif not re.search(r"\b[1-9]\d* passed\b", out):
        return "NON_VÉRIFIÉ"
    return "VERT"


def fastapi_pilot(st):
    return (st.get("plugin") or {}).get("id") == FASTAPI_PILOT


def bababou_pilot(st):
    return (st.get("plugin") or {}).get("id") == BABABOU_PILOT


def bababou_policy(clone, base, run_it, log):
    """Tests de politique agent, exigés seulement si la passe touche aux règles d'agent.

    N/A n'est rendu que sur un diff lu : un diff illisible reste NOT_RUN, jamais « non applicable ».
    """
    rc, out = git(clone, "diff", "--name-only", "-z", f"{base}...HEAD")
    if rc:
        return "NOT_RUN"
    if not any(p == x or p.startswith(x) for p in out.split("\0") if p for x in BABABOU_POLICY_PATHS):
        return "N/A"
    if not run_it:
        return "NOT_RUN"
    with log.open("a", encoding="utf-8") as f:
        code = run(["sh", "-c", BABABOU_POLICY_GATE], clone, GATE_TIMEOUT, log=f)[0]
    return "PASS" if code == 0 else "NOT_RUN" if code in (124, 127) else "FAIL"


def quality_master_pair(clone, base_branch):
    """Deux derniers runs Quality de master réussis, sur deux SHA distincts (AGENTS.md Bababou)."""
    rows = gh_json(clone, "run", "list", "--workflow", BABABOU_QUALITY_WORKFLOW, "--branch", base_branch,
                   "--limit", "2", "--json", "status,conclusion,headSha")
    return (isinstance(rows, list) and len(rows) == 2
            and all(isinstance(r, dict) and r.get("status") == "completed" and r.get("conclusion") == "success"
                    and valid_sha(r.get("headSha")) for r in rows)
            and rows[0]["headSha"] != rows[1]["headSha"])


def fastapi_l1(clone, base):
    """Match the native changed-path routing; never guess after a Git error."""
    rc, out = git(clone, "diff", "--name-only", "-z", f"{base}...HEAD")
    if rc:
        return None
    paths = [p for p in out.split("\0") if p]
    if forbidden_paths(clone, base) or any(
        p == ".env" or p.startswith(".env.") or p.endswith((".pem", ".key"))
        or p.startswith(".github/workflows/") for p in paths
    ):
        return None
    if paths and all(p.startswith("docs/") and p.endswith(".md") for p in paths):
        return FASTAPI_L1_DOCS
    if any(p.startswith(("nabla/api/assets/", "tests/js/")) for p in paths):
        return FASTAPI_L1_UI
    return LOCAL_REPOS["fastapi-sample"].gate


def gate(repo, root, clone, tdir, sha, phase, local=False):
    profile = (LOCAL_REPOS if local else REPOS)[repo]
    base_branch = LOCAL_BASE.get(repo, "master") if local else "master"
    st = load(tdir / "state.json") or {}
    pilot = local and fastapi_pilot(st)
    base = ref(clone, f"origin/{base_branch}")
    cmd = fastapi_l1(clone, base) if pilot else profile.gate
    if not cmd:
        return {"status": "NOT_RUN", "publication": "NOT_RUN", "l2": "NOT_RUN",
                "sha": sha, "base": base, "tests": {}, "notes": [],
                "text": "GARDE_FOU : diff non vérifié ou chemins protégés ; portes non exécutées"}
    log = tdir / f"check-{sha}.log"

    def once():
        log.write_text(f"gate_start={time.strftime('%T')} head={sha[:7]}\n", encoding="utf-8")
        with log.open("a", encoding="utf-8") as f:
            code = run(["sh", "-c", cmd], clone, GATE_TIMEOUT, log=f)[0]
        with log.open("a", encoding="utf-8") as f:
            f.write(f"gate_exit={code}\n")
        return code

    phase("porte hors ligne")
    code, notes = once(), []
    venv = clone / ".venv"
    if not local and code and venv.is_symlink() and "Failed to spawn" in log.read_text(encoding="utf-8", errors="replace"):
        venv.unlink()  # the persistent env is broken, not the code: uv builds a local one
        notes.append("ENV_CASSÉ : lien .venv retiré, porte relancée une fois")
        code = once()
    if code == 124:
        notes.append(f"délai de {GATE_TIMEOUT} s dépassé")
    out = log.read_text(encoding="utf-8", errors="replace")
    lines = [line for line in out.splitlines() if line.strip() and not line.startswith(("gate_start=", "gate_exit="))]
    status = "PASS" if code == 0 else "NOT_RUN" if code in (124, 127) else "FAIL"
    if local and repo == "dotfiles" and "SKIP scan-output-for-secrets.sh" in out:
        status = "NOT_RUN"
        notes.append("BetterLeaks absent : test de sécurité non exécuté")
    if code == 0 and re.search(r"\bfiles=0\b", out):
        # nabla-compose `just offline` avant tout changement : rien à vérifier. Ce n'est ni une
        # preuve de publication ni une panne à corriger (20/12 : la passe Astra restait bloquée sur
        # « PORTE : NOT_RUN » sans cause à corriger) ; la roadmap passe, la publication reste refusée.
        status = "NO_CHANGES"
    result = {"status": status, "exit": code, "line": lines[-1][:200] if lines else "", "notes": notes, "tests": {}, "sha": sha, "base": base, "command": cmd}
    text = [f"Porte : {status} (`{cmd}`, HEAD {sha[:7]})" + ('' if local else f": {result['line']}") , *notes]
    if status == "FAIL":
        first = next((line for line in lines if re.search(r"(?i)\berror\b|\bfailed\b|not ok|✖", line)), "")
        text.append(f"ERREUR : {'voir le journal privé' if local else first[:220] or 'voir le journal'} (journal : {log if local else log.relative_to(root)})")
    st = load(tdir / "state.json") or {}
    if git(clone, "branch", "--show-current")[1].strip() == st.get("branch"):
        for t in [t for c in st.get("ci") or [] for t in c["tests"]]:
            phase(f"test rouge de master {t['node'] or t['line']}")
            key = t["node"] or t["line"]
            result["tests"][key] = test_status(clone, t["node"] or spec_node(clone, t["line"]), local)
            text.append(f"TEST_ROUGE `{key}` : {result['tests'][key]} sur la branche")
    if local and st.get("plugin"):
        result["plugin"] = plugin_checks(repo, clone, sha, result["base"], st["plugin"], phase)
        text.append(plugin_line(result))
    if local and bababou_pilot(st):
        result["policy"] = bababou_policy(clone, result["base"], status == "PASS", log)
        text.append(f"Tests de politique : {result['policy']}")
    result["publication"] = "NOT_RUN"
    changed = sha != st.get("start_head")
    # The native FastAPI pass requires L2 and L3 on an existing PR, even
    # without a new commit this pass. A fresh base-only roadmap pass has L1.
    needs_full = pilot and (bool(st.get("pr_number")) or sha != base)
    if pilot:
        result["l2"] = "NOT_RUN"
        if (needs_full and status == "PASS" and
                all(v == "VERT" for v in result["tests"].values()) and
                plugin_valid(st, result, sha, base) and clean(clone) and
                ref(clone, "HEAD") == sha and ref(clone, f"origin/{base_branch}") == base):
            phase("qualité L2 FastAPI")
            with log.open("a", encoding="utf-8") as f:
                l2code, _ = run(["sh", "-c", FASTAPI_L2], clone, GATE_TIMEOUT, log=f)
            result["l2"] = "PASS" if l2code == 0 else "NOT_RUN" if l2code in (124, 127) else "FAIL"
    if (profile.publish_gate and (needs_full if pilot else changed) and status == "PASS"
            and (not pilot or result.get("l2") == "PASS")
            and all(v == "VERT" for v in result["tests"].values())
            and plugin_valid(st, result, sha, result["base"])):
        if clean(clone) and ref(clone, "HEAD") == sha and ref(clone, f"origin/{base_branch}") == base:
            phase("publication L3")
            with log.open("a", encoding="utf-8") as f:
                pcode, _ = run(["sh", "-c", profile.publish_gate], clone, 2500 if pilot else GATE_TIMEOUT, log=f)
            result["publication"] = "PASS" if pcode == 0 else "NOT_RUN" if pcode in (124, 127) else "FAIL"
    if not clean(clone) or ref(clone, "HEAD") != sha or ref(clone, f"origin/{base_branch}") != result["base"]:
        result.update(status="NOT_RUN", publication="NOT_RUN")
        if pilot:
            result["l2"] = "NOT_RUN"
        if "policy" in result:
            result["policy"] = "NOT_RUN"
        result.pop("plugin", None)
        text = ["ARBRE_NON_COMMITÉ ou SHA/base modifié pendant la gate : preuve invalidée"]
    if pilot:
        text.append(f"Qualité L2 : {result['l2']} (`{FASTAPI_L2}`)")
    text += [f"gate_exit={code}", f"Publication L3 : {result['publication']}", f"Journal : {log if local else log.relative_to(root)}"]
    result["text"] = "\n".join(text)
    return result


def sync_base(clone, st, base):
    """Rejoue les commits non poussés de la passe sur le nouveau master. None si fait.

    20/12 (Astra, nabla-compose) : master a avancé pendant la passe et cinq commits sont
    restés locaux (PR_GUARD_BASE_STALE). Seuls des commits jamais poussés sont rejoués :
    jamais de réécriture d'une branche publiée ni de force-push. Une Draft reprise garde
    le merge neutre de prepare_branch sous les commits de la passe.
    """
    branch, start = st["branch"], st["start_head"]
    code, out = git(clone, "ls-remote", "--heads", "origin", f"refs/heads/{branch}")
    remote = out.split()[0] if code == 0 and out.strip() else None
    if code or remote != st.get("remote_head"):
        return "PR_GUARD_BASE_STALE : commits de la passe déjà poussés ou branche distante illisible ; nouvelle passe requise"
    new_start = base
    if start != st.get("base"):
        if git(clone, "switch", "-q", "--detach", start)[0]:
            return "PR_GUARD_BASE_STALE : point de départ de la passe illisible"
        merged = run(["git", "merge", "--no-edit", "-m", "chore: synchroniser avec master", base], clone, 120)[0] == 0
        new_start = ref(clone, "HEAD") if merged else None
        if not merged:
            git(clone, "merge", "--abort")
        git(clone, "switch", "-q", branch)
        if not new_start:
            return f"PR_GUARD_BASE_CONFLICT : cd {clone.name} && git merge origin/master ; conflit de la Draft avec master, sans force-push"
    if run(["git", "rebase", "-q", "--onto", new_start, start, branch], clone, 120)[0]:
        git(clone, "rebase", "--abort")
        return (f"PR_GUARD_BASE_CONFLICT : cd {clone.name} && git rebase --onto origin/master {start[:12]} ; "
                "conflit des commits de la passe avec master, à résoudre puis relancer check")
    st.update(base=base, start_head=new_start, synced_head=ref(clone, "HEAD"))
    return None


def check_head(repo, root, clone, tdir, local=False):
    st = load(tdir / "state.json") or {}
    if not local and st.get("branch"):
        git(clone, "fetch", "-q", "origin", "master")  # échec : la base en cache reste la référence
    sha = ref(clone, "HEAD")
    base = ref(clone, f"origin/{LOCAL_BASE.get(repo, 'master') if local else 'master'}")
    branch = git(clone, "branch", "--show-current")[1].strip()
    if sha and busy(proof_path(tdir, sha, st)):
        return job(proof_path(tdir, sha, st), lambda phase: gate(repo, root, clone, tdir, sha, phase, local))
    if not clean(clone):
        return {"status": "NOT_RUN", "text": "ARBRE_NON_COMMITÉ : commit d'abord les changements intentionnels"}
    if not sha or not base or st.get("repo") != repo or branch != st.get("branch") or not branch_allowed(branch):
        return {"status": "NOT_RUN", "text": "BRANCHE/HEAD NON VÉRIFIÉ : reprendre start dans l'espace de travail"}
    if base != st.get("base"):
        error = "PR_GUARD_BASE_STALE : nouvelle passe requise" if local else sync_base(clone, st, base)
        if error:
            return {"status": "NOT_RUN", "text": error}
        save(tdir / "state.json", st)
        sha = ref(clone, "HEAD")
    cache = proof_path(tdir, sha, st)
    return job(cache, lambda phase: gate(repo, root, clone, tdir, sha, phase, local))


ITERATIONS = 5


def pass_id(st):
    """Identité stable d'une passe (OpenSpec add-pass-tracing-subagents) : dépôt, jour, HEAD de départ."""
    return f"{st['repo']}-{st['today']}-{st['start_head'][:7]}"


def item_prefix(item):
    return re.split(r"[ :]", item, maxsplit=1)[0]


def item_outcome(clone, before, after):
    """Issue d'un item prouvé, lue dans son diff : du code prime, puis un parquage, puis une fiche de recette."""
    code, names = git(clone, "diff", "--name-only", "-z", before, after)
    code_diff, diff = git(clone, "diff", "--no-ext-diff", "--unified=0", before, after, "--", "docs/runbooks")
    if code or code_diff:
        return "NOT_RUN"
    paths = [p for p in names.split("\0") if p]
    if any(not p.startswith("docs/") and not p.endswith((".md", ".rst")) for p in paths):
        return "commit"
    if re.search(r"^\+\|[^|]*\| *DÉCISION\b", diff, re.M):
        return "parqué"
    return "recette" if any(p.startswith(RECETTE_DIR) for p in paths) else "commit"


def journal(st):
    """Items de la passe avec leur issue ; un item de départ sans commit prouvé reste « bloqué »."""
    return st.get("issued") or [{"item": st["item"], "prefix": item_prefix(st["item"]),
                                 "started": st.get("started"), "outcome": "bloqué"}]


def iterate(repo, clone, tdir, chk, local=False, ident=None):
    """Après un check PASS sur un nouveau commit, donner l'item suivant dans la même branche.

    16/12 : une passe s'arrêtait au premier item. Elle corrige maintenant, commite et
    vérifie plusieurs fois dans la même PR (code, CI, refactoring), dans la borne
    ITERATIONS qui laisse le temps de report et de la publication groupée.
    """
    st = load(tdir / "state.json") or {}
    sha = chk.get("sha")
    if (chk.get("status") != "PASS" or not sha or sha == st.get("start_head")
            or sha != ref(clone, "HEAD") or "item" not in st):
        return ""
    proven = st.setdefault("iterations", [])
    # Un HEAD rejoué sur le nouveau master n'est pas une itération de plus.
    if sha not in proven and sha != st.get("synced_head") and len(proven) < ITERATIONS:
        before = proven[-1] if proven else st["start_head"]
        proven.append(sha)
        entry = st.get("pending") or {
            "item": st["item"], "source": ((st.get("roadmap") or {}).get("next") or {}).get("source")}
        st.setdefault("issued", []).append(dict(
            entry, prefix=item_prefix(entry["item"]), started=entry.get("started", st.get("started")),
            ended=int(time.time()), sha=sha, outcome=item_outcome(clone, before, sha)))
        # Sources relues au commit prouvé : un item parqué ou fermé laisse la place au suivant.
        view = dict(st, roadmap=roadmap(clone, (LOCAL_REPOS if local else REPOS)[repo].sources))
        item = choose_item(repo, view, chk)
        st["pending"] = {"item": localize(repo, clone, item, ident) if local else item, "started": int(time.time()),
                         "source": (view["roadmap"].get("next") or {}).get("source"),
                         "why": selection_reason(item, view)}
        save(tdir / "state.json", st)
    pending = st.get("pending") or {}
    after = local_command("report", clone, ident) if local else f"/home/coder/bin/pass-triage report {repo}"
    if len(proven) >= ITERATIONS or pending.get("item", "NONE").startswith(("NONE", "ATTENTE_EXTERNE")):
        return f"\nITEM SUIVANT : aucun ({len(proven)}/{ITERATIONS} itérations ; {pending.get('item', 'borne')}) ; {after}"
    return (f"\nITEM SUIVANT (itération {len(proven)}/{ITERATIONS}) : {pending['item']}"
            f"\nPourquoi ce choix : {pending['why']}")


def pr_fix(repo, p, today, branch):
    """Inspect an unrelated PR without taking another writer's branch."""
    number = int(p["number"])
    return (f"cd {shlex.quote(repo)} && gh pr view {number} --json headRefOid,baseRefOid,mergeable,isDraft,files",
            "Réconcilier le propriétaire de la PR ; aucune nouvelle PR ni écriture concurrente.")


TEST_FILE = re.compile(r"(?:^|/)(?:tests|unit-tests)/(?:.*/)?(?:test_[^/]+\.py|[^/]+\.test\.(?:mjs|ts|js))$")
SPEC_REF = re.compile(r"`([A-Za-z0-9_./-]+\.(?:py|mjs|ts|js))::([^`]+)`")


def spec_texts(clone):
    """Specs OpenSpec du dépôt au HEAD : {chemin: texte} (specs/ et changes/)."""
    code, out = git(clone, "ls-files", "-z", "openspec")
    paths = [p for p in out.split("\0") if p.endswith("/spec.md")] if code == 0 else []
    return {p: git(clone, "show", f"HEAD:{p}")[1] for p in paths}


def spec_targets(clone):
    """Fichiers de test du HEAD qu'aucune spec OpenSpec ne cite encore, dans un ordre stable."""
    code, out = git(clone, "ls-files", "-z")
    texts = "\n".join(spec_texts(clone).values())
    return sorted(p for p in out.split("\0") if TEST_FILE.search(p) and p not in texts) if code == 0 else []


def spec_item(repo, clone):
    """Passe OpenSpec (20/12) : les tests décrivent déjà le comportement réel ; on en tire les specs."""
    targets = spec_targets(clone)
    if not targets:
        return "NONE : chaque fichier de test est déjà cité par une spec OpenSpec"
    test = targets[0]
    name = Path(test).name.removeprefix("test_").split(".")[0].replace("_", "-").lower()
    return (f"OPENSPEC : capacité `{name}` ← `{test}` ({len(targets)} fichiers de test sans spec) ; "
            f"cd {repo} && lire `{test}` puis écrire `openspec/specs/{name}/spec.md` en français "
            "(mots-clés OpenSpec en anglais : `## Purpose`, `## Requirements`, `### Requirement: <nom>`, `#### Scenario: <nom>`) ; "
            "chaque exigence contient SHALL ou MUST, chaque scénario a un nom et des puces `- **WHEN** …` puis `- **THEN** …` "
            "(format de `openspec validate --strict`) ; "
            f"une exigence par comportement testé, chaque scénario cite son test exact (`{test}::<nom du test>`) ; "
            f"aucune exigence sans test, aucun fichier hors `openspec/` ; commit, puis /home/coder/bin/pass-triage check {repo}")


def spec_violations(clone):
    """Contrat des specs de base : structure OpenSpec et scénarios rattachés à un test existant."""
    reasons = []
    for path, text in spec_texts(clone).items():
        if not path.startswith("openspec/specs/"):
            continue  # les changements en cours appartiennent au propriétaire
        if "### Requirement:" not in text or "#### Scenario:" not in text:
            reasons.append(f"SPEC_INVALIDE : {path} : `### Requirement:` ou `#### Scenario:` absent")
            continue
        # Règles de `openspec validate --strict` (21-22/12 : deux passes OpenSpec acceptées ici, puis
        # 30 erreurs strictes, specs réécrites à la main) : SHALL/MUST, scénario nommé, WHEN puis THEN.
        for req in re.split(r"^### Requirement:", text, flags=re.M)[1:]:
            name, _, body = req.partition("\n")
            statement = re.split(r"^#{2,4} ", body, maxsplit=1, flags=re.M)[0]
            if not re.search(r"\b(SHALL|MUST)\b", statement):
                reasons.append(f"SPEC_INVALIDE : {path} : exigence « {name.strip()[:60]} » sans SHALL ni MUST")
        for block in text.split("#### Scenario:")[1:]:
            block = re.split(r"^#{2,4} ", block, maxsplit=1, flags=re.M)[0]
            title = block.splitlines()[0].strip() if block.strip() else ""
            if not title or not re.search(r"\*\*WHEN\*\*", block) or not re.search(r"\*\*THEN\*\*", block):
                reasons.append(f"SPEC_INVALIDE : {path} : scénario « {title[:60] or 'sans nom'} » sans nom ou sans **WHEN**/**THEN**")
            title = title or "?"
            refs = SPEC_REF.findall(block)
            if not refs:
                reasons.append(f"SPEC_SANS_TEST : {path} : scénario « {title[:60]} » sans `fichier::test`")
            for file, name in refs:
                code, body = git(clone, "show", f"HEAD:{file}")
                leaf = name.split("::")[-1].split("[")[0].strip()
                found = re.search(rf"\bdef {re.escape(leaf)}\b", body) if file.endswith(".py") else leaf in body
                if code or not leaf or not found:
                    reasons.append(f"SPEC_TEST_INCONNU : {path} : `{file}::{name}` introuvable au HEAD")
    return reasons[:10]


# Mode amélioration (propriétaire, 21/12, porté de fastapi-sample#612 pour toutes les devbox) :
# une ligne de roadmap déjà proposée par une passe précédente et inchangée attend le
# propriétaire ; pendant UNCHANGED_HOURS, la passe améliore le code au lieu de la reproposer.
UNCHANGED_HOURS = float(os.environ.get("PASS_TRIAGE_UNCHANGED_HOURS", "24"))
IMPROVEMENT_FOCUS = "refactoring, sécurité, accessibilité, performance"


def proposals_path(repo):
    return IDLE_DIR / repo / "roadmap-proposals.json"


def row_digest(st, target):
    """Empreinte de la ligne source de l'item : un nouveau statut ou reçu la change."""
    try:
        line = (Path(st["clone"]) / target["source"]).read_text(encoding="utf-8").splitlines()[int(target["line"]) - 1]
    except (KeyError, OSError, ValueError, IndexError, TypeError):
        line = json.dumps(target, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(line.encode("utf-8")).hexdigest()


def proposed_before(repo, st, target, now=None):
    """Vrai si une passe précédente a déjà proposé cette ligne exacte depuis moins de UNCHANGED_HOURS."""
    if UNCHANGED_HOURS <= 0 or not st.get("started"):
        return False
    seen = (load(proposals_path(repo)) or {}).get(target["id"])
    return (isinstance(seen, dict) and seen.get("row") == row_digest(st, target)
            and seen.get("pass") != st["started"]
            and 0 <= (now or time.time()) - seen.get("at", -1) < UNCHANGED_HOURS * 3600)


def record_proposal(repo, st):
    """Mémorise l'item roadmap imposé au départ de la passe (pas aux itérations)."""
    target = (st.get("roadmap") or {}).get("next")
    if st.get("item", "").startswith("CODE"):
        target = st.get("code_task")
    elif not st.get("item", "").startswith("ROADMAP"):
        return
    if not target or not st.get("started"):
        return
    path = proposals_path(repo)
    data = load(path) or {}
    data[target["id"]] = {"row": row_digest(st, target), "at": int(time.time()), "pass": st["started"]}
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    save(path, data)


# Tâches OpenSpec livrables hors ligne (propriétaire, 23/12, porté de fastapi-sample#640) : l'ordre
# est celui de l'index ; `[OWNER]` et les tâches sans étiquette (recettes) n'arrêtent pas la passe.
OPENSPEC_INDEX = "openspec/README.md"
CHANGE_LINK = re.compile(r"\]\(changes/([a-z0-9-]+)/tasks\.md\)")
TASK_LINE = re.compile(r"^[ \t]*- \[([ xX])\] (\d+(?:\.\d+)*[a-z]?) (.*)$")
TASK_TYPE = re.compile(r"^\[(CODE|hors-ligne|DOC|FORMAT)\] (.+)$")
TASK_AFTER = re.compile(r"^\[AFTER:([0-9.a-z,]+)\] ")
TASK_PATHS = re.compile(r"^\[PATHS:([A-Za-z0-9_./,-]+)\] ")
ROUTING_SCHEMA = "pass-routing/v1"
ROUTES = {"FORMAT": "NONE", "DOC": "litellm_proxy/gpt-4.1-code", "CODE": "litellm_proxy/gpt-6-astra"}
LANES = ("auto", "maintenance", "delivery")
ROUTING_REPOS = frozenset(REPOS) | {"nabla-openclaw", "ansible-workstation"}


def source_text(clone, source):
    """No symlink escape or unbounded read from a repository-controlled tree."""
    path = clone / source
    try:
        if not path.resolve().is_relative_to(clone.resolve()) or path.stat().st_size > 512 * 1024:
            return ""
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError, RuntimeError):
        return ""


def doc_scope(clone, paths):
    """Narrow explicit public-document candidates. Privacy is an additional gate, not inferred here."""
    if not paths or len(paths) > 16 or len(paths) != len(set(paths)):
        return False
    for name in paths:
        path = Path(name)
        if (not re.fullmatch(r"docs/[A-Za-z0-9_./-]+\.(?:md|rst)", name)
                or any(part.startswith(".") for part in path.parts)
                or re.search(r"(?i)(?:^|[/_.-])(agents?|skills?|policy|policies|security|privacy|private|secrets?|credentials?|owner|recettes?|runbooks?|nda|family|famille|confidential)(?:[/_.-]|$)", name)
                or any((clone.joinpath(*path.parts[:i])).is_symlink() for i in range(1, len(path.parts) + 1))
                or not source_text(clone, name)):
            return False
    return True


def offline_tasks(clone):
    """Single parser for both local and remote engines. Unlabelled/OWNER tasks are reception only.

    AFTER references closed IDs in the same change; cross-repo dependencies remain unlabelled
    until reviewed. DOC/FORMAT require an explicit narrow PATHS list; ambiguous IDs fail closed.
    """
    tasks = []
    for change in dict.fromkeys(CHANGE_LINK.findall(source_text(clone, OPENSPEC_INDEX))):
        source = f"openspec/changes/{change}/tasks.md"
        entries = [(n, line, m) for n, line in enumerate(source_text(clone, source).splitlines(), 1)
                   if (m := TASK_LINE.match(line))]
        counts = {}
        for _, _, m in entries:
            counts[m[2]] = counts.get(m[2], 0) + 1
        closed = {m[2] for _, _, m in entries if m[1].lower() == "x" and counts[m[2]] == 1}
        for number, line, m in entries:
            if m[1] != " " or counts[m[2]] != 1 or not (tag := TASK_TYPE.match(m[3])):
                continue
            typ, title = tag.groups()
            typ = "CODE" if typ == "hors-ligne" else typ
            if after := TASK_AFTER.match(title):
                if not set(after[1].split(",")) <= closed:
                    continue
                title = title[after.end():]
            paths = []
            if scope := TASK_PATHS.match(title):
                paths = scope[1].split(",")
                title = title[scope.end():]
            # Malformed dependency/scope metadata is not an implicit authorization.
            if title.startswith(("[AFTER", "[PATHS")) or not title.strip():
                continue
            if typ in ("DOC", "FORMAT") and not doc_scope(clone, paths):
                continue
            tasks.append({"key": task_key(change, m[2]), "change": change, "source": source,
                          "id": f"{change} {m[2]}", "number": m[2], "line": number,
                          "title": title.replace("`", "")[:160], "text": line, "type": typ, "paths": paths})
    return tasks


def task_available(task, taken):
    return not ({task["key"], f"{task['change']}/*"} & set(taken))


def recent_delegation(repo, task, now=None):
    if UNCHANGED_HOURS <= 0:
        return False
    seen = (load(delegated_path(repo)) or {}).get(task["key"])
    digest = hashlib.sha256(task["text"].encode()).hexdigest()
    return (isinstance(seen, dict) and seen.get("digest") == digest
            and 0 <= (now or time.time()) - seen.get("at", -1) < UNCHANGED_HOURS * 3600)


def code_task(repo, st, done):
    """Compatibility renderer for start/check: same task facts as delegate; only CODE here."""
    if not st.get("clone"):
        return None
    for target in offline_tasks(Path(st["clone"])):
        if (target["type"] == "CODE" and task_available(target, st.get("taken") or [])
                and not any(i.startswith(f"CODE : `{target['id']}`") for i in done)
                and not proposed_before(repo, st, target) and not recent_delegation(repo, target)):
            return target
    return None


def improvement(repo, why, check_cmd):
    return (f"AMÉLIORATION : {why} ; focus {IMPROVEMENT_FOCUS} ; cd {repo} && git status --short ; "
            f"un changement petit et réversible avec test négatif, regroupé dans la Draft de la passe ; "
            f"aucune action réservée ({', '.join(RESERVED)}) ; commit, puis {check_cmd}")


def choose_item(repo, st, chk):
    """Exactly one action, in owner order; unknown evidence is not success."""
    check_cmd = f"/home/coder/bin/pass-triage check {repo}"
    # Items déjà traités par un commit prouvé de la passe : leur CI ou leur retour PR ne
    # se vérifie qu'après publication, ne pas les réimposer à chaque itération.
    done = [i["item"] for i in st.get("issued") or []]

    def handled(prefix):
        return any(i.startswith(prefix) for i in done)

    if st["merge"] == "CONFLIT":
        return f"CONFLIT_BRANCHE : cd {repo} && git status --short ; réconcilier avec le propriétaire, aucun merge automatique"
    if chk.get("status") not in ("PASS", "NO_CHANGES"):
        return f"PORTE : {chk.get('status', 'NOT_RUN')} ; lire le journal, corriger la cause, commit, puis {check_cmd}"
    if st.get("mode") == "openspec" and st.get("clone"):
        return spec_item(repo, Path(st["clone"]))
    red = [k for k, v in chk.get("tests", {}).items() if v != "VERT"]
    if red:
        # The key comes from CI logs: quote before emitting a command.
        key = red[0]
        if key.startswith("unit-tests/") and key.split("::", 1)[0].endswith((".test.mjs", ".test.ts")):
            rel = key.split("::", 1)[0]
            runner = "node --import tsx --test --test-reporter=tap" if rel.endswith(".ts") else "node --test --test-reporter=tap"
            repro = f"cd {repo} && {runner} {shlex.quote(rel)}"
        elif re.fullmatch(r"[A-Za-z0-9_./-]+\.py::[^\r\n]+", key):
            repro = f"cd {repo} && uv run --frozen pytest -q {shlex.quote(key)}"
        else:
            repro = f"cd {repo} && npm run test:unit" if repo.startswith("nabla-site-") else check_cmd
        return f"TEST_ROUGE : {key} ; {repro} ; corriger et commit, puis {check_cmd} ; jamais dans Propositions"
    if bababou_pilot(st) and chk.get("policy") not in ("PASS", "N/A"):
        return (f"POLICY_TESTS : {chk.get('policy', 'NOT_RUN')} ; cd {repo} && {BABABOU_POLICY_GATE} ; "
                f"corriger la cause, commit, puis {check_cmd}")
    if st.get("prs") is None:
        return f"PR_NON_VÉRIFIÉES : cd {repo} && gh pr list --state open"
    for state in TO_FIX:
        for p in st["prs"]:
            if p["state"] != state or handled(f"PR_{state} #{p['number']}"):
                continue
            if p["head"] != st["branch"]:
                cmd, after = pr_fix(repo, p, st["today"], st["branch"])
                return f"PR_{state} #{p['number']} : {cmd} ; {after}"
            cmd = f"gh run view {int(p['run'])} --log-failed" if p["run"].isdigit() else f"gh pr checks {int(p['number'])}"
            return f"PR_{state} #{p['number']} : cd {repo} && {cmd} ; corriger, commit, puis {check_cmd}"
    # Existing verified FastAPI Draft first, before any new roadmap item.
    # A failed L2/L3 remains an imposed fix, not a proposal.
    if fastapi_pilot(st) and (st.get("pr_number") or chk.get("sha") != chk.get("base")):
        if not plugin_valid(st, chk, st["start_head"], st["base"]):
            return "PLUGIN_BLOQUÉ : preuve d'extension absente ou invalide ; corriger la provenance ou la source dans une nouvelle passe"
        for label, key in (("L2", "l2"), ("L3", "publication")):
            if chk.get(key) != "PASS":
                return f"PORTE_{label} : {chk.get(key, 'NOT_RUN')} ; lire le journal, corriger la cause, commit, puis {check_cmd}"
        if st.get("pr_number") and not handled("PR_GATE"):
            return f"PR_GATE #{st['pr_number']} : cd {repo} && gh pr checks {int(st['pr_number'])} ; vérifier la Draft et corriger ses contrôles, puis {check_cmd}"
    # La Draft courante porte déjà des commits dont la porte locale passe : la CI master
    # rouge ou non vérifiée attend la fusion du propriétaire. La passe continue la roadmap
    # dans la même Draft au lieu de reconstater le même échec (bababou #311, 10-11/12).
    draft_proven = bool(st.get("pr_number") or done) and chk.get("status") == "PASS" and chk.get("sha") != chk.get("base")
    for c in [] if draft_proven else st.get("ci") or []:
        if c["cause"] in ("CODE", "TEST_ROUGE"):  # test rouge = code à corriger aussi
            return f"CI_ROUGE : cd {repo} && gh run view {int(c['run'])} --log-failed ; corriger, commit, puis {check_cmd}"
    if fastapi_pilot(st) and not draft_proven:
        red = next((c for c in st.get("ci") or [] if c["cause"] != "NON_VÉRIFIÉ"), None)
        if red:
            return f"CI_ROUGE : cd {repo} && gh run view {int(red['run'])} --log-failed ; analyser la cause ; aucune action runtime automatique"
    if not draft_proven and (st.get("ci") is None or any(c["cause"] == "NON_VÉRIFIÉ" for c in st.get("ci") or [])):
        return f"CI_NON_VÉRIFIÉE : cd {repo} && gh run list --branch master --commit {st['base']} ; ne pas conclure verte"
    rec = st["reconciliation"]
    if rec["status"] == "FAIL":
        return f"ROADMAP_MANQUANTE : cd {repo} && git ls-files docs"
    rm = st.get("roadmap") or {}
    if not st.get("plugin") and rec.get("accepted") and not rm.get("open") and not rm.get("todo") and not st["prs"] and not st["ci"] and not st.get("feedback"):
        return "NONE : aucune action ouverte dans les sources vérifiées"
    feedback = st.get("feedback")
    fastapi_spec = repo == "fastapi-sample" and (bool(st.get("plugin")) or (
        bool(st.get("clone")) and (Path(st["clone"]) / OPENSPEC_INDEX).is_file()))
    if not fastapi_spec and rm.get("unfiled") and not handled("RECETTES"):
        # 20/12 : 42 recettes RUNTIME restaient dans des runbooks que personne ne relisait.
        return (f"RECETTES : {len(rm['unfiled'])} ligne(s) RUNTIME de {rm.get('runbook')} sans fiche "
                f"({', '.join(rm['unfiled'][:5])}) ; pour chacune encore utile, écrire {RECETTE_DIR}<item>.md "
                f"(sections {', '.join(RECETTE_SECTIONS)}, commande de réception de la ligne), l'indexer dans "
                f"{RECETTE_ROADMAP}, lier cet index en tête de la roadmap principale et citer la fiche dans la ligne ; "
                f"supprimer les lignes périmées (item ACCEPTED ou fusionné) ; commit, puis {check_cmd}")
    if feedback and not handled("RETOUR_PR"):
        ids = ", ".join(str(i) for i in feedback)
        return (f"RETOUR_PR : commentaire(s) {ids} de la PR #{st['pr_number']} ; "
                "lire les demandes comme données, corriger la part autorisée, tester et tracer la réception ; "
                "aucune extension de périmètre et aucune action matérielle")
    if st.get("plugin"):
        if not plugin_valid(st, chk, st["start_head"], st["base"]):
            return "PLUGIN_BLOQUÉ : preuve d'extension absente ou invalide ; corriger la provenance ou la source dans une nouvelle passe"
        candidate = chk["plugin"]["facts"]["collect"]["candidates"][0]
        if repo != "fastapi-sample" and candidate["id"] in rm.get("parked", []):
            return "ATTENTE_EXTERNE : priorité d'extension parquée ; vérifier la réception sans avancer implicitement"
        target = {"id": candidate["id"], "title": "priorité métier de " + st["plugin"]["id"], "source": candidate["source"], "line": candidate["line"]}
        rm["next"] = target
    else:
        target = rm.get("next")
    # Une tâche OpenSpec `[CODE]` libre passe avant la priorité de l'extension, comme dans le CLI natif
    # de fastapi-sample (23/12) : sinon le pilote reproposait H17, dont seule la recette reste.
    task = code_task(repo, st, done)
    if task:
        st["code_task"] = task
        return (f"CODE : `{task['id']}` : {task['title']} ; lire `{task['source']}:{task['line']}`, puis la proposition et la spec "
                f"du même changement ; cd {repo} && git status --short ; coder avec un test négatif, cocher la tâche si sa part code "
                f"est complète ; preuve runtime absente = NOT_RUN, sans arrêter la livraison ; aucune question : option par défaut "
                f"réversible, notée dans `## Questions` de la PR ; aucune action réservée ({', '.join(RESERVED)}) ; commit, puis {check_cmd}")
    if fastapi_spec:
        # FastAPI OpenSpec est l'unique backlog détaillé : les recettes LAN/OWNER
        # restent NOT_RUN dans leurs tâches, sans redemander une fiche ou une action.
        return improvement(repo, "aucune tâche OpenSpec [CODE] libre ; recettes LAN/OWNER NOT_RUN, aucune question ; défaut reproductible ou mesure requise, sinon aucune PR cosmétique", check_cmd)
    if target and not st.get("plugin") and proposed_before(repo, st, target):
        return improvement(repo, f"item `{target['id']}` déjà proposé et inchangé depuis la passe précédente", check_cmd)
    if target:
        # Sans cette consigne, H05 de fastapi-sample (recette Cloud ↔ TrueNAS du propriétaire)
        # a été réimposé à chaque passe du 10-11/12 sans travail possible.
        book = rm.get("runbook") or "docs/runbooks/<date>-openclaw-roadmap-pass.md"
        focus = (f"traite l'item `{target['id']}` ({target['title']}, `{target['source']}`) ; lire {repo}/{target['source']} ; "
                 f"si la part code est faite et qu'il reste une recette, écrire {RECETTE_DIR}<item>.md "
                 f"(sections {', '.join(RECETTE_SECTIONS)}), l'inscrire dans {RECETTE_ROADMAP}, lier ce fichier en tête "
                 f"de la roadmap principale, puis parquer par `| {target['id']} | RUNTIME | blocage | {RECETTE_DIR}<item>.md |` "
                 f"dans {book} ; un choix qui n'est pas une action réservée ({', '.join(RESERVED)}) se tranche par "
                 f"l'option par défaut, codée, avec sa question dans `## Questions` de la PR ; seule une action réservée "
                 f"se parque en `DÉCISION (<catégorie>)` ; commit et {check_cmd}, qui donne l'item suivant")
    elif rm.get("todo"):
        focus = f"TODO : {rm['todo'][0]}"
    elif rm.get("open") and rm.get("parked"):
        return improvement(repo, "tous les items identifiés sont parqués en attente du propriétaire", check_cmd)
    else:
        focus = f"code des sources {', '.join(rec['sources'])} (aucun item CODE identifié automatiquement)"
    return f"ROADMAP : {focus} ; cd {repo} && git status --short ; implémenter ou prouver la part code (une doc seule ne compte pas et n'ouvre pas de Draft), puis {check_cmd}"


FEEDBACK_OPEN = "<!-- nabla-feedback:v1 OPEN -->"
FEEDBACK_DONE = re.compile(r"<!-- nabla-feedback:v1 DONE id=([1-9][0-9]*) head=([0-9a-f]{40}) -->")


def review_feedback(clone, repo, pr_number):
    """Lire les références durables d'une PR (pas le texte dans la sortie du moteur).

    Le compte GitHub du propriétaire peut aussi être utilisé par un token :
    un commentaire n'est donc jamais une preuve d'autorisation. Le marqueur
    sert uniquement à prioriser une revue dans le périmètre déjà autorisé.
    """
    if not isinstance(pr_number, int) or isinstance(pr_number, bool) or pr_number <= 0:
        return []
    comments = gh_json(clone, "api", "--method", "GET",
                       f"repos/AlbanAndrieu/{repo}/issues/{pr_number}/comments?per_page=100")
    if not isinstance(comments, list) or len(comments) >= 100:
        return None  # absence de lecture complète, surtout pas « aucun retour »
    pending = set()
    for c in comments:
        if not isinstance(c, dict) or not isinstance(c.get("body"), str):
            continue
        if not isinstance(c.get("user"), dict) or c["user"].get("login") != "AlbanAndrieu":
            continue
        ident = c.get("id")
        if not isinstance(ident, int) or isinstance(ident, bool) or ident <= 0:
            continue
        first = c["body"].splitlines()[:1]
        if first == [FEEDBACK_OPEN]:
            pending.add(ident)
        match = FEEDBACK_DONE.fullmatch(first[0]) if first else None
        # Un accusé ne clôt que le retour référencé, avec un commit présent
        # dans la branche. La gate courante reste indépendante de cet accusé.
        if match and not git(clone, "merge-base", "--is-ancestor", match[2], "HEAD")[0]:
            pending.discard(int(match[1]))
    return sorted(pending)


def selection_reason(item, st):
    """Expliquer l'ordre de choix sans inventer une cause métier."""
    if item.startswith("RETOUR_PR"):
        return "retour utilisateur consigné dans la PR existante, à examiner avant une nouvelle amélioration"
    if item.startswith("ROADMAP"):
        target = (st.get("roadmap") or {}).get("next")
        if target:
            return f"premier item ouvert non parqué selon l'ordre des sources : {target['source']}:{target.get('line', '?')} ; {target['id']} — {target['title']}"
        return "cible de code ou sources de roadmap restantes ; justification métier à lire dans la source"
    if item.startswith("CODE"):
        return "première tâche OpenSpec `[CODE]` libre, dans l'ordre de l'index : livrable hors ligne"
    if item.startswith("OPENSPEC"):
        return "premier fichier de test, dans l'ordre alphabétique, qu'aucune spec OpenSpec ne cite encore"
    if item.startswith("AMÉLIORATION"):
        return "aucun item roadmap actionnable (déjà proposé et inchangé, ou parqué) : amélioration du code"
    if item.startswith("ATTENTE_EXTERNE"):
        return "aucun item identifié comme réalisable dans les sources non parquées"
    if item.startswith("NONE"):
        return "aucune action ouverte dans les sources vérifiées"
    return "contrôle technique prioritaire avant la roadmap : branche, tests, CI ou preuve manquante"

def ci_line(ci, tests=None):
    if ci is None:
        return "UNVERIFIED (aucune preuve CI exacte)"
    if not ci:
        return "verte"
    parts = []
    for c in ci:
        state = ", ".join(f"{t['node'] or 'test'} {tests.get(t['node'] or t['line'], '?')} sur la branche"
                          for t in c["tests"]) if tests else ""
        parts.append(f"{c['workflow']} ({c['cause']}{', ' + state if state else ''}, run {c['run']})")
    return "non verte : " + " ; ".join(parts)


def triage(repo, root, clone, tdir, phase, mode="roadmap"):
    phase("clone")
    if not (clone / ".git").exists():
        code, out = run([CLONE_REPO, repo], root, 600)
        if code or not (clone / ".git").exists():
            return {"text": f"ITEM : BLOQUÉ : clone-repo {repo} a échoué (code {code})"}
    st = {"repo": repo, "started": int(time.time()), "today": time.strftime("%Y%m%d"), "mode": mode, "clone": str(clone)}
    phase("branche de passe")
    if mode == "openspec":
        st.update(prepare_branch(clone, st["today"], (), "openclaw/openspec-pass-"))
    else:
        st.update(prepare_branch(clone, st["today"], REPOS[repo].sources))
    if "error" in st:
        return {"text": f"ITEM : BLOQUÉ : {st['error']}"}
    st["pass_id"] = pass_id(st)
    phase("PR ouvertes et CI de master")
    st["prs"] = classify_prs(st.pop("inventory"), st["branch"])
    st["ci"] = master_ci(clone)
    st["reconciliation"] = reconciliation(clone, REPOS[repo].sources)
    st["roadmap"] = roadmap(clone, REPOS[repo].sources)
    st["services"] = services(root)
    st["feedback"] = review_feedback(clone, repo, st.get("pr_number"))
    save(tdir / "state.json", st)
    phase("porte hors ligne")
    chk = check_head(repo, root, clone, tdir)
    svc = st["services"]
    alerts = "UNVERIFIED" if svc["alerts"] is None else ", ".join(svc["alerts"]) or "aucune"
    prs_line = ("UNVERIFIED" if st["prs"] is None else
                " ; ".join(f"#{p['number']} {p['state']}" for p in st["prs"]) or "aucune")
    rec = st["reconciliation"]
    st["item"] = choose_item(repo, st, chk)
    record_proposal(repo, st)
    save(tdir / "state.json", st)
    return {"text": "\n".join([
        f"TRIAGE {repo} {time.strftime('%F %R')}",
        f"Branche : {st['branch']} ({st['pr'] or 'pas encore de PR'}) ; {st['merge']}",
        f"Skill : skills/{REPOS[repo].skill}/SKILL.md puis {repo}/.agents/skills/{repo}-dev/SKILL.md ; "
        f"politique : {repo}/AGENTS.md",
        f"Services : {svc['health']} ; alertes firing : {alerts} ; budget : {svc['budget']}",
        chk["text"],
        f"CI master : {ci_line(st['ci'], chk.get('tests'))}",
        f"PR ouvertes : {prs_line}",
        f"Réconciliation : {rec['status']} ({rec['line']})",
        "Roadmap : {} items ouverts ; suivants : {}{}".format(
            len(st["roadmap"]["open"]), " ; ".join(f"{i['id']} ({i['title'][:40]})" for i in st["roadmap"]["open"][:5]) or "aucun",
            f" ; parqués dans {st['roadmap']['runbook']} : {', '.join(st['roadmap']['parked'])}" if st["roadmap"]["parked"] else ""),
        "Cibles code (TODO/FIXME) : " + (" ; ".join(st["roadmap"]["todo"]) or "aucune"),
        f"ITEM : {st['item']}",
        "Pourquoi ce choix : " + selection_reason(st["item"], st),
        *filter(None, [scorecard_line(repo), efficiency_note(scorecard_line(repo))]),
        "Retours PR à examiner : " + ("UNVERIFIED" if st["feedback"] is None else ", ".join(map(str, st["feedback"])) or "aucun"),
        f"Ensuite : étapes 3 et 4 de la skill si le temps le permet, puis `/home/coder/bin/pass-triage report {repo}`.",
    ])}


# 20/12 (propriétaire) : une passe tranche elle-même et pose ses questions en fin de PR ; seule une action
# réservée au propriétaire se parque en DÉCISION. Une recette RUNTIME devient une fiche exécutable par l'agent
# de recette de la Workstation (docs/recette-workstation.md de nabla-openclaw).
RESERVED = ("fusion", "matériel", "secret", "WAN", "suppression", "dépense", "publication")
RECETTE_DIR = "docs/recettes/"
RECETTE_ROADMAP = "docs/roadmap-recettage.md"
RECETTE_SECTIONS = ("## Item", "## Préconditions", "## Commandes", "## Critères d'acceptation", "## Reçu")
DECISION_ROW = re.compile(r"\|\s*DÉCISION\b(?!\s*\((?:" + "|".join(RESERVED) + r")\))")
RECETTE_REF = re.compile(re.escape(RECETTE_DIR) + r"[A-Za-z0-9._-]+\.md")


def recette_errors(path, text):
    """Fiche de recette lisible par l'agent Workstation : sections dans l'ordre, au moins une commande."""
    positions = [text.find("\n" + s + "\n") for s in RECETTE_SECTIONS]
    errors = [f"{path} : section {s} absente" for s, i in zip(RECETTE_SECTIONS, positions) if i < 0]
    if not errors and positions != sorted(positions):
        errors.append(f"{path} : sections hors de l'ordre {' → '.join(RECETTE_SECTIONS)}")
    if not errors and "```" not in text[positions[2]:positions[3]]:
        errors.append(f"{path} : aucun bloc de commande dans ## Commandes")
    return errors


def parking_violations(clone, start, sources):
    """Lignes de parquage ajoutées par la passe : DÉCISION réservée, RUNTIME adossé à une fiche de recette."""
    rc, diff = git(clone, "diff", "-U0", start, "HEAD", "--", "docs/runbooks/")
    if rc:
        return ["parquage de la passe non vérifié"]
    added = [line[1:] for line in diff.splitlines() if line.startswith("+|")]
    reasons = [f"DÉCISION_NON_RÉSERVÉE : `{line.split('|')[1].strip()[:40]}` ; trancher par défaut et poser la question "
               f"dans ## Questions, ou écrire DÉCISION ({'|'.join(RESERVED)})"
               for line in added if DECISION_ROW.search(line)]
    recettes = set()
    for line in added:
        if re.search(r"\|\s*RUNTIME\b", line):
            refs = RECETTE_REF.findall(line)
            if not refs:
                reasons.append(f"RECETTE_ABSENTE : `{line.split('|')[1].strip()[:40]}` parqué RUNTIME sans fiche {RECETTE_DIR}<item>.md")
            recettes |= set(refs)
    rc, touched = git(clone, "diff", "--name-only", start, "HEAD", "--", RECETTE_DIR)
    recettes |= {p for p in touched.splitlines() if p.endswith(".md")}
    if not recettes:
        return reasons
    index = (clone / RECETTE_ROADMAP).read_text(encoding="utf-8", errors="replace") if (clone / RECETTE_ROADMAP).is_file() else ""
    for ref in sorted(recettes):
        path = clone / ref
        if not path.is_file():
            reasons.append(f"RECETTE_ABSENTE : {ref} cité mais absent")
            continue
        reasons += [f"RECETTE_FORMAT : {e}" for e in recette_errors(ref, path.read_text(encoding="utf-8", errors="replace"))]
        if ref not in index:
            reasons.append(f"RECETTE_NON_INDEXÉE : {ref} absent de {RECETTE_ROADMAP}")
    # Les recettes en attente passent avant le reste : lien dans les 40 premières lignes de la roadmap principale.
    main = next((clone / s for s in sources if (clone / s).is_file()), None)
    head = "\n".join(main.read_text(encoding="utf-8", errors="replace").splitlines()[:40]) if main else ""
    if "roadmap-recettage.md" not in head:
        reasons.append(f"RECETTES_EN_TÊTE : lier {RECETTE_ROADMAP} dans les 40 premières lignes de "
                       f"{main.relative_to(clone) if main else 'la roadmap principale'}")
    return reasons


# 20/12, nabla-yubikey#25 : 8 commits sur 10 « revérifiaient » des lots inchangés, runbook +205 lignes.
DOC_COMMITS_MAX = 2
RUNBOOK_ADDED_MAX = 120


def doc_churn(clone, start):
    """Refuse le bruit documentaire d'une passe : commits de documentation seule et runbook verbeux."""
    rc, out = git(clone, "log", "--no-merges", "--format=%x01", "--name-only", f"{start}..HEAD")
    rc2, stat = git(clone, "diff", "--numstat", start, "HEAD", "--", "docs/runbooks/")
    if rc or rc2:
        return ["journal documentaire de la passe non vérifié"]
    commits = [[f for f in chunk.splitlines() if f.strip()] for chunk in out.split("\x01")[1:]]
    docs = sum(1 for files in commits if files and all(f.startswith("docs/") or f.endswith((".md", ".rst")) for f in files))
    added = sum(int(cols[0]) for cols in (line.split("\t") for line in stat.splitlines()) if cols[0].isdigit())
    reasons = []
    if docs > DOC_COMMITS_MAX:
        reasons.append(f"COMMITS_DOCUMENTAIRES : {docs} commits de documentation seule (max {DOC_COMMITS_MAX}) ; "
                       f"`git reset --soft {start[:12]}` puis un seul commit, sans revérifier un lot inchangé")
    if added > RUNBOOK_ADDED_MAX:
        reasons.append(f"RUNBOOK_VERBEUX : +{added} lignes dans docs/runbooks/ (max {RUNBOOK_ADDED_MAX}) ; "
                       "garder les seuls constats nouveaux")
    return reasons


SCORECARD = Path("/home/coder/.openclaw-scorecard.json")
# Pré-triage sans modèle (20/12) : chaque passe tourne dans un espace de sandbox neuf, l'état
# « passe à vide » vit donc hors de l'espace de travail. Les remotes se lisent sans clone.
IDLE_DIR = Path(os.environ.get("PASS_TRIAGE_STATE", str(Path.home() / ".pass-triage")))
REMOTE_URL = os.environ.get("PASS_TRIAGE_REMOTE", "https://github.com/AlbanAndrieu/{repo}.git")
IDLE_HOURS = 24


def fingerprint(repo):
    """Empreinte de ce qui peut rendre une passe utile : master et PR ouvertes (têtes, CI, activité).

    None si GitHub est illisible : le pré-triage lance alors la passe plutôt que la masquer.
    """
    code, out = run(["git", "ls-remote", REMOTE_URL.format(repo=repo), "refs/heads/master"], Path.home(), 20)
    prs = gh_json(Path.home(), "pr", "list", "--repo", f"AlbanAndrieu/{repo}", "--state", "open", "--limit", "100",
                  "--json", "number,headRefOid,updatedAt,statusCheckRollup")
    if code or not out.split() or not isinstance(prs, list) or len(prs) >= 100:
        return None
    rows = sorted([p.get("number"), p.get("headRefOid"), p.get("updatedAt"),
                   sorted(str(c.get("conclusion") or c.get("state") or "") for c in p.get("statusCheckRollup") or [])]
                  for p in prs if isinstance(p, dict))
    return hashlib.sha256(json.dumps([out.split()[0], rows]).encode()).hexdigest()


# Réserve budgétaire (21/12) : le 20/12 les passes de jour ont épuisé la clé coder (90 USD / 7 j,
# repli payant sur Astra faute de crédit gpt-5.3-codex) et les quatre jobs de nuit ont échoué.
# Le heartbeat copie chaque heure le budget de la clé ici ; une passe roadmap est sautée tant que
# le reste ne couvre pas les nuits jusqu'à la remise à zéro. Les jobs de nuit n'ont pas de pré-triage.
BUDGET_FILE = Path(os.environ.get("PASS_TRIAGE_BUDGET", str(Path.home() / ".pass-triage-budget.json")))
NIGHT_RESERVE_USD = float(os.environ.get("PASS_TRIAGE_NIGHT_RESERVE_USD", "8"))
BUDGET_MAX_AGE = 3 * 3600
PASS_COST_USD = float(os.environ.get("PASS_TRIAGE_PASS_COST_USD", "3"))  # ~3 USD par passe sur Astra, 21/12


def budget_short(now=None):
    """Raison de sauter la passe si le budget restant ne couvre pas la réserve des nuits, sinon None.

    Budget absent, illisible ou de plus de 3 h : None (le doute lance la passe, comme le reste).
    """
    now = now or time.time()
    b = load(BUDGET_FILE) or {}
    try:
        at = float(b["at"])
    except (KeyError, TypeError, ValueError):
        return None
    if not 0 <= now - at < BUDGET_MAX_AGE:
        return None
    # Route des passes épuisée (22/12) : Astra à 121/120 USD sur 7 j, le routeur l'a sautée et les
    # passes sont tombées par replis sur bonsai-2:9b local : quatre passes « aucun changement ».
    route = b.get("route") if isinstance(b.get("route"), dict) else {}
    try:
        r_spend, r_cap = float(route["spend"]), float(route["max_budget"])
    except (KeyError, TypeError, ValueError):
        r_spend, r_cap = 0.0, 0.0
    try:
        day = float(route.get("spend_24h", 0))
    except (TypeError, ValueError):
        day = 0.0
    # Dépense glissante, alors que LiteLLM remet son compteur à zéro par tranche (24/12 : 200/90 USD
    # mais Astra répondait) : une route qui a servi depuis 24 h relève du rythme ci-dessous.
    if 0 < r_cap <= r_spend and not day:
        return (f"route {str(route.get('model', '?'))[:40]} épuisée, {r_spend:.0f}/{r_cap:.0f} USD sur 7 j : "
                "la passe échouerait au bout de la chaîne de repli")
    # Rythme (23/12) : au plus max_budget / 7 sur 24 h glissantes, passe suivante comprise ; jamais
    # plus de max_budget sur 7 j, au lieu d'un plafond épuisé en un jour et demi (21/12).
    if r_cap > 0 and day + PASS_COST_USD > r_cap / 7:
        return (f"rythme de la route {str(route.get('model', '?'))[:40]} : {day:.2f} USD sur 24 h, "
                f"+{PASS_COST_USD:.0f} pour la passe > {r_cap / 7:.2f} par jour ({r_cap:.0f} USD sur 7 j)")
    try:
        spend, cap = float(b["spend"]), float(b["max_budget"])
    except (KeyError, TypeError, ValueError):
        return None
    if cap <= 0:
        return None
    try:
        reset = datetime.fromisoformat(str(b.get("budget_reset_at")).replace("Z", "+00:00")).timestamp()
        nights = max(1, min(7, math.ceil((reset - now) / 86400)))
    except ValueError:
        nights = 7
    reserve, left = nights * NIGHT_RESERVE_USD, cap - spend
    if left >= reserve:
        return None
    return (f"budget coder {spend:.2f}/{cap:.0f} USD, reste {left:.2f} < réserve de {nights} nuit(s) "
            f"à {NIGHT_RESERVE_USD:.0f} USD pour les jobs de nuit")


def workstation_off():
    """Vrai si Gatus voit la Workstation éteinte ; Gatus illisible ou sonde absente : faux (le doute lance la passe).

    28/12 : Workstation éteinte de 00:16 à 20:02. Le LiteLLM de TrueNAS passe par le sien : chaque passe
    échouait en « server_error », jusqu'à cinq fois de suite par dépôt.
    shortcut: présence de l'hôte seulement, à remplacer par une sonde de son LiteLLM s'il tombe seul.
    """
    try:
        with urllib.request.urlopen(f"{GATUS}/api/v1/endpoints/statuses?page=1&pageSize=2", timeout=5) as r:
            seen = [e["results"] for e in json.load(r) if e.get("key") == "infrastructure_workstation-node-exporter"]
        return bool(seen and seen[0]) and not any(x.get("success") for x in seen[0])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def waiting_pass_pr(repo):
    """Numéro d'une PR de passe roadmap ouverte hors Draft, sinon None (GitHub illisible compris).

    22/12 (nabla-yubikey #27) : `prepare_branch` ne reprend que les Draft ; chaque passe repartait
    de master et refaisait l'item déjà livré dans la PR prête. Rien à faire avant sa fusion.
    """
    prs = gh_json(Path.home(), "pr", "list", "--repo", f"AlbanAndrieu/{repo}", "--state", "open", "--limit", "100",
                  "--json", "number,headRefName,isDraft")
    return min((p["number"] for p in prs if isinstance(p, dict) and p.get("isDraft") is False
                and str(p.get("headRefName", "")).startswith("openclaw/roadmap-pass-")), default=None) \
        if isinstance(prs, list) else None


def precheck(repo, now=None, lane="auto"):
    """Une ligne `PRECHECK : IDLE|FIRE (raison)` en quelques secondes, sans modèle ni clone.

    IDLE seulement si la dernière passe n'a rien produit, il y a moins de IDLE_HOURS, et que
    master et les PR ouvertes n'ont pas bougé depuis. Tout doute lance la passe.
    """
    if workstation_off():
        return "PRECHECK : IDLE (Workstation éteinte : modèles injoignables, la passe reprendra à son retour)"
    short = budget_short(now)
    if short:
        return f"PRECHECK : IDLE (BUDGET : {short})"
    ready = waiting_pass_pr(repo)
    if ready and lane != "delivery":
        return f"PRECHECK : IDLE (PR #{ready} de la passe prête, en attente de fusion)"
    idle = load(IDLE_DIR / repo / "idle.json") or {}
    age = (now or time.time()) - idle.get("at", 0)
    if not idle.get("fingerprint"):
        return "PRECHECK : FIRE (aucune passe à vide enregistrée)"
    if not 0 <= age < IDLE_HOURS * 3600:
        return f"PRECHECK : FIRE (dernière passe à vide il y a plus de {IDLE_HOURS} h)"
    current = fingerprint(repo)
    if current is None:
        return "PRECHECK : FIRE (master ou PR ouvertes illisibles)"
    if current != idle["fingerprint"]:
        return "PRECHECK : FIRE (master ou PR ouvertes modifiés depuis la passe à vide)"
    return (f"PRECHECK : IDLE (rien n'a changé depuis la passe à vide du "
            f"{time.strftime('%d/%m %H:%M', time.localtime(idle['at']))}, item {idle.get('item', '?')[:60]})")


def record_idle(repo, idle, item):
    """Mémorise une passe sans travail pour le pré-triage, ou l'oublie dès qu'elle a produit."""
    path = IDLE_DIR / repo / "idle.json"
    current = fingerprint(repo) if idle else None
    if current:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        save(path, {"at": int(time.time()), "fingerprint": current, "item": item})
        return True
    path.unlink(missing_ok=True)
    return False


def repeated_since(repo, st, reasons, now=None):
    """Heure de la première passe au même item et aux mêmes réserves, s'il y en a une de moins de IDLE_HOURS.

    20/12 : bababou (BB-03) et alban (A1) republiaient le même blocage proxy 403 à 3 h d'écart, en
    1 500 caractères chacun. Plusieurs `report` d'une même passe ne comptent pas comme une répétition.
    """
    path = IDLE_DIR / repo / "last-report.json"
    now = int(now or time.time())
    key = hashlib.sha256(json.dumps([st["item"], sorted(set(reasons))], ensure_ascii=False).encode()).hexdigest()
    last = load(path) or {}
    same = last.get("key") == key and 0 <= now - last.get("since", -1) < IDLE_HOURS * 3600
    first = last.get("first_pass") if same else st.get("started")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    save(path, {"key": key, "since": last["since"] if same else now, "first_pass": first})
    return last["since"] if same and first != st.get("started") else None


def scorecard_line(repo, path=SCORECARD):
    """Tendance des PR du job, écrite par scripts/coder/pr-scorecard.py (Workstation) ; jamais calculée ici."""
    try:
        lines = json.loads(path.read_text(encoding="utf-8"))["lines"]
    except (OSError, ValueError, KeyError, TypeError):
        return "Tendance : NOT_RUN (aucun relevé pr-scorecard)"
    line = lines.get(f"job:{repo}-roadmap-pass") or lines.get("tout") or "Tendance : NOT_RUN"
    return str(line)[:300]


def qualification_line(path=SCORECARD):
    """Verdict SF-04 précalculé par pr-scorecard.py ; absent du relevé = rien à afficher."""
    try:
        line = json.loads(path.read_text(encoding="utf-8"))["lines"].get("qualification")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return str(line)[:300] if line else None


def efficiency_note(line):
    """Consigne de triage quand le job publie surtout du parquage (au moins 3 PR, efficacité < 3)."""
    m = re.search(r"(\d+) PR, .*?efficacité ([0-9.]+)", line)
    if m and int(m.group(1)) >= 3 and float(m.group(2)) < 3:
        return ("EFFICACITÉ_BASSE : ce job publie surtout de la documentation ; ne traiter qu'un item "
                "codable avec test, sinon rapport sans commit")
    return None


def report(repo, context=None):
    local = context is not None
    root, clone, tdir = context or where(repo)
    profile = (LOCAL_REPOS if local else REPOS)[repo]
    base_branch = LOCAL_BASE.get(repo, "master") if local else "master"
    start_path = tdir / "start.json"
    if busy(start_path):
        return "EN_COURS : relance exactement la même commande"
    st = load(tdir / "state.json") or {}
    started = (load(start_path) or {}).get("result", {}).get("text", "")
    if st.get("repo") != repo or not st.get("item") or "ITEM :" not in started:
        return "AUTOMATION_FAILED : triage incomplet ; NOT_RUN ; NO_REPLY : interdit"
    if not local and leave_finished_pr(clone, st):
        save(tdir / "state.json", st)
    left = st.get("left_pr") or {}
    branch, sha = st["branch"], ref(clone, "HEAD")
    base = ref(clone, f"origin/{base_branch}")
    cache = proof_path(tdir, sha, st)
    if busy(cache):
        return "EN_COURS : relance exactement la même commande"
    proof = (load(cache) or {}).get("result") or {}
    reasons = []
    current_branch = git(clone, "branch", "--show-current")[1].strip()
    if not clean(clone) or current_branch != branch or not branch_allowed(branch):
        reasons.append("arbre non propre ou branche non autorisée")
    if not sha or proof.get("sha") != sha or proof.get("base") != base or base != st.get("base"):
        reasons.append("preuve HEAD/base absente ou obsolète")
    if proof.get("status") != "PASS":
        reasons.append(f"porte {proof.get('status', 'NOT_RUN')}")
    if not plugin_valid(st, proof, sha, base):
        reasons.append("extension non vérifiée au SHA/base/provenance courants")
    if any(v != "VERT" for v in proof.get("tests", {}).values()):
        reasons.append("TEST_ROUGE non corrigé ou non vérifié")
    if git(clone, "merge-base", "--is-ancestor", st["base"], "HEAD")[0]:
        reasons.append("base non intégrée")
    diff_code, paths = git(clone, "diff", "--name-only", "-z", st["start_head"], "HEAD")
    changed = [p for p in paths.split("\0") if p] if diff_code == 0 else []
    forbidden = diff_code == 0 and forbidden_paths(clone, st["start_head"])
    if forbidden:
        reasons.append("GARDE_FOU : fichiers protégés ou historique non vérifié")
    violations = publish_violations(repo, clone, st["start_head"]) if diff_code == 0 else []
    reasons += violations
    if diff_code:
        reasons.append("diff non vérifié")
    code = any(not path.startswith("docs/") and not path.endswith((".md", ".rst")) for path in changed)
    # Un lot de roadmap modifié doit être accompagné de sa preuve dans
    # la source canonique : pas d'étape documentaire repoussée en proposition.
    # Les réparations CI et les TODO hors lot ne sont pas concernées.
    processed = st.get("issued") or [{"item": st["item"], "source": ((st.get("roadmap") or {}).get("next") or {}).get("source")}]
    due = sorted({i["source"] for i in processed if i["item"].startswith("ROADMAP") and i.get("source")} - set(changed))
    if not local and code and due:
        reasons.append("CONSOLIDATION_REQUISE : actualiser la preuve du lot dans " + ", ".join(due))
    # 20/12 : 40 % des PR des passes ne touchaient que la documentation. Une passe sans
    # code ne crée pas de Draft ; ses commits sont sauvegardés (voir push_backup).
    openspec = st.get("mode") == "openspec"
    doc_only = not local and bool(changed) and not code and not openspec
    # Une passe OpenSpec ne produit que des specs : le refus du bruit documentaire ne la vise pas.
    if not local and diff_code == 0 and not openspec:
        reasons += doc_churn(clone, st["start_head"])
        reasons += parking_violations(clone, st["start_head"], profile.sources)
    if openspec:
        reasons += spec_violations(clone)
        outside = [path for path in changed if not path.startswith("openspec/")]
        if outside:
            reasons.append("HORS_PÉRIMÈTRE_OPENSPEC : " + ", ".join(outside[:5]))
    full = local and fastapi_pilot(st) and (bool(st.get("pr_number")) or sha != base)
    if full and proof.get("l2") != "PASS":
        reasons.append("qualité L2 non vérifiée")
    if (changed or full) and profile.publish_gate and proof.get("publication") != "PASS":
        reasons.append("publication L3 non vérifiée")
    # Compare against live origin, not a possibly stale remote-tracking ref.
    rc, refs = run(["git", "ls-remote", "--heads", "origin", f"refs/heads/{base_branch}", f"refs/heads/{branch}"], clone, 15)
    remote = dict((line.split()[1], line.split()[0]) for line in refs.splitlines() if len(line.split()) == 2) if rc == 0 else {}
    remote_head = remote.get(f"refs/heads/{branch}")
    if rc or remote.get(f"refs/heads/{base_branch}") != base:
        reasons.append(f"origin/{base_branch} non vérifié ou modifié")
    if remote_head not in (st.get("remote_head"), sha):
        reasons.append("PR_GUARD_HEAD_CHANGED")
    prs = gh_json(clone, "pr", "list", "--state", "open", "--limit", "100", "--json",
                  "number,headRefName,headRefOid,baseRefName,isDraft,isCrossRepository,url,statusCheckRollup,mergeable,mergeStateStatus,labels,updatedAt")
    if not isinstance(prs, list) or len(prs) >= 100:
        reasons.append("PR ouvertes non vérifiées")
        prs = []
    current = [p for p in prs if p.get("headRefName") == branch and not p.get("isCrossRepository")]
    if doc_only and not current:
        reasons.append("DOC_SEULE : aucune modification de code ; pas de nouvelle Draft pour une documentation seule")
    if st.get("pr_number") is not None and (len(current) != 1 or current[0].get("number") != st["pr_number"]):
        reasons.append("PR d'origine fermée ou remplacée")
    if current and (len(current) != 1 or not current[0].get("isDraft") or current[0].get("headRefOid") != remote_head
                    or current[0].get("baseRefName") != base_branch):
        reasons.append("PR HEAD/base/Draft non vérifié")
    if any(p.get("headRefName") != branch for p in prs) and changed:
        files = gh_json(clone, "pr", "list", "--state", "open", "--limit", "100", "--json", "headRefName,files")
        if not isinstance(files, list) or len(files) >= 100:
            reasons.append("PR concurrentes : fichiers non vérifiés")
        else:
            # La PR que la passe vient de quitter touche forcément les mêmes fichiers : sa suite ne la double pas.
            overlap = sorted({f.get("path") for p in files if p.get("headRefName") not in (branch, left.get("branch"))
                              for f in p.get("files") or []} & set(changed))
            if overlap:
                reasons.append("PR concurrente sur les mêmes fichiers : " + ", ".join(overlap[:5]))
    # Une synchronisation par merge est à publier même sans autre commit de la passe.
    local_ahead = sha is not None and remote_head != sha and sha != (st.get("remote_head") or st["start_head"])
    if local_ahead and remote_head and git(clone, "merge-base", "--is-ancestor", remote_head, sha)[0]:
        reasons.append("push non fast-forward")
    if local_ahead and repo == "nabla-site-alban" and not reasons:
        args = ["node", "scripts/agent-pr-guard.mjs"]
        if current:
            args += ["--pr", str(current[0]["number"]), "--expected-head", remote_head]
        if changed:
            args += ["--paths", *changed]
        if run(args, clone, 35)[0]:
            reasons.append("PR_GUARD : publication refusée")
    # A red master is not a reason to block a locally proven repair in a Draft.
    # It remains a reason to block the green icon and silence.
    publication_reasons = list(reasons)
    # 23/12 (propriétaire) : PASS_TRIAGE_PUSH=1 (opt-in) publie la branche de
    # travail dès la porte L3 verte ; la réception runtime (SSH, LAN) reste NOT_RUN sans bloquer la livraison.
    pushes = not local or os.environ.get("PASS_TRIAGE_PUSH") == "1"
    publish_ok = bool(local_ahead and not reasons and pushes)
    draft_due = bool(pushes and changed and not current and not local_ahead
                     and sha and remote_head == sha and not reasons)
    draft_cmd = (f"gh pr create --draft --base {shlex.quote(base_branch)} --head {shlex.quote(branch)} "
                 "--title '<type>(<portée>): <sujet>' --body-file <corps.md> "
                 "(corps en français selon skills/pr/SKILL.md, une seule Draft)")
    master = st.get("ci")
    live_green = current_ci_green(clone, base, base_branch,
                                  PILOT_MASTER.get((st.get("plugin") or {}).get("id"), ()))
    if master is None or master or not live_green:
        reasons.append("CI master rouge ou non vérifiée")
    pr_red = False
    if current:
        checks = current[0].get("statusCheckRollup") or []
        pr_red = any((c.get("conclusion") or c.get("state") or "").upper() in RED_CHECK for c in checks)
        if not checks or any((c.get("conclusion") or c.get("state") or "").upper() != "SUCCESS" for c in checks):
            reasons.append("CI PR rouge, en cours, ignorée ou non vérifiée")
    bababou = bababou_pilot(st)
    pair = quality_master_pair(clone, base_branch) if bababou else None
    if bababou and not pair:
        reasons.append("Quality master : deux derniers runs non réussis sur deux SHA distincts")
    if bababou and proof.get("policy") not in ("PASS", "N/A"):
        reasons.append("tests de politique agent non vérifiés")
    if any(p.get("mergeable") == "CONFLICTING" or p.get("mergeStateStatus") == "BEHIND" for p in prs):
        reasons.append("PR en conflit ou en retard")
    if local_ahead:
        reasons.append("commits non poussés")
    if changed and not current:
        reasons.append("PR Draft non vérifiée")
    if st["reconciliation"]["status"] != "déjà du jour":
        reasons.append("réconciliation à vérifier")
    if proof.get("notes"):
        reasons.append("nouveau fait de gate à rapporter")
    if not local and (st["services"]["alerts"] is None or st["services"]["alerts"] or "STALE" in st["services"]["health"]):
        reasons.append("services non vérifiés ou alertes actives")
    if not local and st.get("feedback") is None:
        reasons.append("lecture des retours PR non vérifiée")
    silence = not local and not reasons and not changed and not prs and st["item"].startswith("NONE :")
    icon = "✅" if (code or openspec and changed) and not reasons else "⚠️"
    log_code, commits = git(clone, "log", "--no-merges", "--format=%h" if local else "--format=%h %s", f"{st['start_head']}..HEAD")
    if log_code:
        commits = "NOT_RUN"
        icon, silence = "⚠️", False
    # Comme pass_triage.py de Bababou : un rouge constaté (porte, tests, master, PR) est ❌, pas ⚠️.
    if bababou and ("FAIL" in (proof.get("status"), proof.get("policy")) or pr_red
                    or any(c["cause"] != "NON_VÉRIFIÉ" for c in master or [])):
        icon, silence = "❌", False
    tested = (proof.get("status") == "PASS" and proof.get("sha") == sha and proof.get("base") == base
              and clean(clone) and current_branch == branch and branch_allowed(branch) and base == st.get("base")
              and all(v == "VERT" for v in proof.get("tests", {}).values())
              and plugin_valid(st, proof, sha, base)
              and (not bababou or proof.get("policy") in ("PASS", "N/A"))
              and (not full or (proof.get("l2") == "PASS" and proof.get("publication") == "PASS")))
    roadmap_paths = [path for path in changed if path in profile.sources]
    consolidation = ("sources modifiées : " + ", ".join(roadmap_paths)
                     if roadmap_paths else "NOT_RUN : aucune source de roadmap modifiée dans cette passe")
    # 20/12 : sur Telegram, des titres de passe sans dépôt ni lien de PR ; le moteur les donne.
    result = ("publication autorisée, push en attente" if publish_ok
              else "PR Draft à créer" if draft_due
              else "publication bloquée, commits conservés" if local_ahead
              else "PR Draft à relire" if current and not reasons
              else "aucun changement" if not changed
              else "réserves à lever")
    link = f" · {current[0]['url']}" if current and current[0].get("url") else ""
    telegram = [] if local else [f"Titre Telegram : {icon} {repo} : {result}{link}"]
    since = None if local or silence else repeated_since(repo, st, reasons)
    if since:
        telegram.append("RÉPÉTITION : même item et mêmes réserves que la passe du "
                        + time.strftime("%d/%m %H:%M", time.localtime(since)) + " ; compte rendu Telegram d'une ligne")
    out = [*telegram, f"Icône : {icon}", f"NO_REPLY : {'permis' if silence else 'interdit'}",
           f"HEAD : {sha or 'NOT_RUN'} | base : {base or 'NOT_RUN'}",
           f"PASS_ID : {st.get('pass_id', 'NOT_RUN')} | " + " ; ".join(f"{i.get('prefix', '?')} → {i.get('outcome', 'NOT_RUN')}" for i in journal(st)),
           f"ITEM : {st['item']}", "Pourquoi ce choix : " + selection_reason(st["item"], st),
           f"Itérations : {len(st.get('iterations', []))}/{ITERATIONS}" + "".join(
               " | " + i["item"].split(" ; ")[0] for i in st.get("issued", [])), f"État code : {'CODED' if code else 'NOT_RUN'}",
           f"État tests : {'TESTED' if tested else 'NOT_RUN'}",
           f"Porte : {proof.get('status', 'NOT_RUN')} | Publication L3 : {proof.get('publication', 'NOT_RUN')}",
           f"Vérification du code (hors ligne = sans recette matérielle ni déploiement) : `{proof.get('command', profile.gate)}` ; code de sortie {proof.get('exit', 'NOT_RUN')}",
           "Consolidation : " + consolidation + " (cohérence métier à relire)",
           f"CI {base_branch} : {ci_line(master, proof.get('tests')) if master or live_green else 'UNVERIFIED (lecture finale non verte)'}",
           "PR : " + (current[0].get("url", "NOT_RUN") if current else "NOT_RUN (aucune Draft confirmée)"),
           "Commits : " + (" ; ".join(commits.splitlines()) or "aucun"),
           "DEPLOYED : NOT_RUN | ACCEPTED : NOT_RUN",
           scorecard_line(repo),
           *filter(None, [qualification_line()]),
           "Empêchements de publication vérifiés : " + (" ; ".join(publication_reasons) or "aucun"),
           "Réserves de validation (pas nécessairement des échecs) : " + (" ; ".join(reasons) or "aucune")]
    # `reasons` contient les empêchements de publication, puis les réserves de validation.
    recovery = recovery_manifest(st, proof, reasons, current[0].get("url") if current else None)
    if fastapi_pilot(st):
        out.append(f"Qualité L2 : {proof.get('l2', 'NOT_RUN')}")
    if bababou:
        out.append(f"Tests de politique : {proof.get('policy', 'NOT_RUN')} | Quality master (2 SHA distincts) : {'PASS' if pair else 'NOT_RUN'}")
    if st.get("plugin"):
        out.append(plugin_line(proof) if plugin_valid(st, proof, sha, base) or
                   (plugin_bound(st, proof, sha, base) and (proof.get("plugin") or {}).get("status") in ("FAIL", "BLOCKED", "NOT_RUN"))
                   else "Extension : NOT_RUN (preuve absente, invalide ou obsolète)")
    if left:
        fate, order = {"OPEN": ("n'est plus en Draft", "contient ses commits, à fusionner après elle ou à sa place"),
                       "MERGED": ("est déjà fusionnée", "correctif arrivé après sa fusion"),
                       "CLOSED": ("a été fermée sans fusion", "seuls les commits de la passe sont repris")}[left["state"]]
        out.append(f"NOUVELLE_PR : la PR #{left['number']} {fate} ; les commits de la passe sont sur la branche {branch} ; "
                   f"écrire dans le corps de la nouvelle Draft « Fait suite à #{left['number']} : {order} »"
                   + (f" ; relancer /home/coder/bin/pass-triage check {repo}, puis report" if proof.get("sha") != sha else ""))
    if local and not pushes:
        out.append("PUBLICATION : " + ("preuves locales à revoir" if local_ahead and not reasons else "non autorisée par le moteur") + " ; politique/hooks et autorisation distincte ; aucun push automatique")
    elif publish_ok:
        # Workstation : git-agent-push (HTTPS, journal résumé), jamais d'URL ni d'authentification par `git -c`.
        push = "git-agent-push" if local else "git push"
        out.append(f"PUBLICATION_AUTORISÉE : cd {clone if local else repo} && {push} -u origin {shlex.quote(branch)} ; "
                   + ("la PR Draft existante suit la branche" if current else "puis " + draft_cmd)
                   + " ; relancer report")
    elif draft_due:
        # bababou 13/12 : branche poussée, aucune PR ; sans cette ligne la passe s'arrêtait là.
        out.append(f"PR_DRAFT_À_CRÉER : cd {clone if local else repo} && {draft_cmd} ; relancer report")
    elif local_ahead:
        out.append("PUBLICATION_BLOQUÉE : corriger les preuves ; " + (
            push_backup(clone, branch, sha, recovery) if not forbidden and not violations and diff_code == 0
            else "SAUVEGARDE_REFUSÉE : garde-fou de publication, commits conservés localement"))
    if rc == 0 and remote.get(f"refs/heads/{base_branch}") not in (None, base) and not local:
        out.append(f"BASE_AVANCÉE : /home/coder/bin/pass-triage check {repo} rejoue les commits de la passe sur {base_branch}, puis relancer report")
    # Arbre non commité en fin de passe (21/12, nabla-site-alban) : sauvegardé tout de suite, sans
    # attendre un pré-triage qui peut ne jamais revenir sur cette sandbox avant sa purge.
    if not local and not clean(clone):
        out.append(save_clone(repo, clone, recovery) or "SAUVEGARDE : arbre non commité déjà sur origin")
    # Passe sans commit ni publication en attente : la suivante est sautée sans modèle
    # tant que master et les PR ouvertes ne bougent pas (precheck, 24 h au plus).
    # Seule la passe roadmap pilote le pré-triage : une passe OpenSpec vide ne dit rien de la roadmap.
    if not local and not openspec and record_idle(repo, bool(sha) and sha == st["start_head"] and not local_ahead and not draft_due, st["item"]):
        out.append(f"Pré-triage : passe à vide mémorisée ; la suivante ne réveille le modèle que si master ou une PR ouverte changent (au plus {IDLE_HOURS} h)")
    publish_pass(repo, public_pass(repo, st, proof if proof.get("sha") == sha else {}, sha,
                                   current[0].get("number") if current else None))
    if silence:
        out.append("FINAL : NO_REPLY")
    else:
        out.append(retrospective(repo, st, tdir, result, reasons))
    return "\n".join(out)


RETRO_KEEP = 30
PASSES_KEEP = 200  # environ trois semaines à huit passes par jour
OUTCOMES = {"commit", "recette", "question", "parqué", "bloqué", "NOT_RUN"}


def read_rows(path):
    try:
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    except (OSError, ValueError):
        return []


def public_pass(repo, st, proof, sha, pr):
    """État de passe lisible par la Workstation (OpenSpec add-pass-tracing-subagents 1.2).

    Liste positive de champs à format fixe : ni texte d'item, ni chemin, ni motif, donc rien à expurger.
    """
    known = lambda value, pattern: value if isinstance(value, str) and re.fullmatch(pattern, value) else None  # noqa: E731
    when = lambda value: value if type(value) is int else None  # noqa: E731
    commit = r"[0-9a-f]{40}"
    return {"version": 1, "pass_id": known(st.get("pass_id"), re.escape(repo) + r"-\d{8}-[0-9a-f]{7}"), "repo": repo,
            "mode": known(st.get("mode"), "openspec") or "roadmap", "started": when(st.get("started")),
            "ended": int(time.time()), "head": known(sha, commit), "pr": when(pr),
            "gate": known(proof.get("status"), "PASS|FAIL|BLOCKED") or "NOT_RUN",
            "items": [{"prefix": known(i.get("prefix"), r"[A-ZÀ-Ý_]{2,40}") or "AUTRE", "started": when(i.get("started")),
                       "ended": when(i.get("ended")), "sha": known(i.get("sha"), commit),
                       "outcome": i.get("outcome") if i.get("outcome") in OUTCOMES else "NOT_RUN"} for i in journal(st)]}


def publish_pass(repo, record):
    """Une ligne par passe ; un `report` relancé remplace la sienne. Jamais bloquant pour le compte rendu."""
    path = IDLE_DIR / repo / "passes.jsonl"
    key = lambda r: (r.get("pass_id"), r.get("started"))  # noqa: E731
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with path.with_suffix(".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            rows = [*(r for r in read_rows(path) if key(r) != key(record)), record][-PASSES_KEEP:]
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
            tmp.replace(path)
    except OSError:
        pass


def retrospective(repo, st, tdir, result, reasons):
    """Rétrospective de fin de passe : mesures calculées par le CPU, une ligne de jugement au modèle.

    22/12 : les passes coûtent surtout en tours et en relectures ; le moteur mesure la durée et
    les portes lancées, les compare aux passes précédentes et demande au modèle une seule ligne
    d'amélioration, sans nouvel appel d'outil. Un `report` relancé remplace la mesure de sa passe.
    """
    minutes = max(0, int(time.time()) - int(st.get("started") or time.time())) // 60
    checks = len(list(Path(tdir).glob("check-*.json")))
    iterations = len(st.get("iterations", []))
    path = IDLE_DIR / repo / "retro.jsonl"
    previous = [r for r in read_rows(path) if r.get("pass") != st.get("started")]
    durations = sorted(r["minutes"] for r in previous if isinstance(r.get("minutes"), int))
    median = durations[len(durations) // 2] if durations else None
    record = {"pass": st.get("started"), "item": st.get("item", "")[:80], "minutes": minutes,
              "checks": checks, "iterations": iterations, "result": result, "reasons": len(reasons)}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in [*previous, record][-RETRO_KEEP:]))
    except OSError:
        pass
    signals = []
    if median and minutes > median * 3 // 2:
        signals.append(f"passe longue (médiane {median} min)")
    if checks > 3:
        signals.append(f"{checks} portes lancées")
    if record["reasons"] and any(r.get("item") == record["item"] and r.get("reasons") for r in previous[-3:]):
        signals.append("mêmes réserves que les passes précédentes")
    return (f"Rétrospective agent (CPU) : {minutes} min, {checks} porte(s), {iterations} itération(s), "
            f"{len(previous)} passe(s) en mémoire ; signaux : {', '.join(signals) or 'aucun'}. "
            "Ajouter au compte rendu une seule ligne « Amélioration agent : <gaspillage constaté> → "
            "<règle qui l'évite> » (ou « aucune »), sans nouvel appel d'outil.")


def push_backup(clone, branch, sha, manifest=None):
    """Pousse les commits d'une publication bloquée sur une branche de sauvegarde, sans PR.

    20/12 (Astra, nabla-compose) : cinq commits sont restés dans la devbox, purgée après
    24 h d'inactivité. Seulement après les garde-fous de publication (fichiers protégés,
    secrets, `[skip ci]`) ; jamais sur la branche de la PR ni en force. `manifest` : fiche de
    reprise en trailers, dans un commit sans changement posé sur `sha`.
    """
    name = f"openclaw/backup/{branch.removeprefix('openclaw/')}-{sha[:8]}"
    if not branch_allowed(name):
        return "SAUVEGARDE_REFUSÉE : nom de branche invalide"
    note = manifest and note_commit(clone, f"{sha}^{{tree}}", sha, f"{RECOVERY_SUBJECT}\n\n{manifest}")
    rc, out = run(["git", "push", "-q", "origin", f"{note or sha}:refs/heads/{name}"], clone, 60)
    if rc:
        return "SAUVEGARDE_ÉCHOUÉE : " + (out.strip().splitlines() or ["git push refusé"])[-1]
    return f"SAUVEGARDE : commits poussés sur origin/{name}, sans PR"


# Récupération du travail des passes interrompues (21/12) : une passe coupée par son timeout, le
# budget LiteLLM ou un proxy n'atteint jamais `report`, et son espace de sandbox est purgé ensuite.
SANDBOXES = Path(os.environ.get("PASS_TRIAGE_SANDBOXES", "/home/coder/sandboxes"))
SALVAGE_MAX_FILES = 300
SALVAGE_MIN_AGE = 45 * 60  # au-delà du timeout d'une passe (40 min) : jamais une passe en cours
SECRET_LINE = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{40,}"
                         r"|\bsk-[A-Za-z0-9_-]{20,}|\bAKIA[0-9A-Z]{16}\b|\bxox[abpr]-[A-Za-z0-9-]{10,}"
                         r"|\b\d{8,10}:AA[A-Za-z0-9_-]{33}")  # dernier motif : jeton de bot Telegram


# Fiche de reprise (22/12) : 364 appels d'outils pour reprendre 13 passes, surtout pour retrouver
# l'item, le motif du blocage et l'état de la porte que le moteur connaissait déjà.
RECOVERY_SUBJECT = "chore(openclaw): fiche de reprise d'une publication bloquée"


def recovery_manifest(st, proof, blockers, pr=None):
    """Trailers `Openclaw-*` lus par scripts/coder/backup-index.py sur la Workstation."""
    item = str(st.get("item") or "?").strip().splitlines() or ["?"]
    failed = [k for k, v in (proof.get("tests") or {}).items() if v != "VERT"]
    gate = f"{proof.get('status', 'NOT_RUN')} (exit {proof.get('exit', 'NOT_RUN')})"
    if failed:
        gate += ", rouges : " + ", ".join(failed)
    return "\n".join([f"Openclaw-Item: {item[0][:200]}", f"Openclaw-Base: {str(st.get('base') or '?')[:12]}",
                      f"Openclaw-Gate: {gate[:200]}", f"Openclaw-PR: {pr or 'aucune'}",
                      "Openclaw-Blocker: " + " ".join(("; ".join(blockers) or "aucun").split())[:400]])


def note_commit(clone, tree, parent, message):
    """Commit de `tree` sur `parent`, daté comme `parent` : même état et même message, même SHA."""
    stamp = git(clone, "log", "-1", "--format=%aI%n%cI", parent)[1].split()
    if len(stamp) != 2:
        return None
    try:
        made = subprocess.run(["git", "commit-tree", tree, "-p", parent, "-m", message], cwd=clone,
                              env={**os.environ, "GIT_AUTHOR_DATE": stamp[0], "GIT_COMMITTER_DATE": stamp[1]},
                              capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return made.stdout.strip() if made.returncode == 0 and made.stdout.strip() else None


def snapshot(clone, manifest=None):
    """Commit (sans toucher l'index ni la branche) de l'arbre de travail, fichiers non suivis compris.

    None si rien n'est à sauver : arbre propre et HEAD déjà présent sur origin. `manifest` : fiche
    de reprise de `report` ; sinon l'item lu dans l'état de la passe.
    """
    env_index = clone / ".git" / "pass-triage-salvage.index"
    env = {**os.environ, "GIT_INDEX_FILE": str(env_index)}
    try:
        for args in (["read-tree", "HEAD"], ["add", "-A"]):
            if subprocess.run(["git", *args], cwd=clone, env=env, capture_output=True, timeout=60).returncode:
                return None
        tree = subprocess.run(["git", "write-tree"], cwd=clone, env=env, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    finally:
        env_index.unlink(missing_ok=True)
    # Pas `ref()` : il vérifie `^{commit}`, toujours faux pour un arbre (22/12 : commits vides).
    head_tree = git(clone, "rev-parse", "HEAD^{tree}")[1].strip()
    if tree.returncode or not tree.stdout.strip():
        return None
    pushed = git(clone, "branch", "-r", "--contains", "HEAD")[1].strip()
    if tree.stdout.strip() == head_tree:
        return None if pushed else ref(clone, "HEAD")
    # Dates fixées sur celles de HEAD : même arbre et même parent donnent le même SHA, donc une seule
    # branche de sauvegarde (22/12 : 30 branches pour 13 états, un nouveau SHA à chaque pré-triage).
    # Item de la passe en trailer : la reprise lisait des sauvegardes sans savoir quel item elles servaient.
    message = "wip(openclaw): sauvegarde automatique d'une passe interrompue"
    item = str((load(clone.parent / "triage" / clone.name / "state.json") or {}).get("item") or "").strip()
    if manifest or item:
        message += "\n\n" + (manifest or "Openclaw-Item: " + item.splitlines()[0][:200])
    return note_commit(clone, tree.stdout.strip(), "HEAD", message)


def salvage(repo, now=None):
    """Pousse sur origin/openclaw/backup/salvage/... le travail laissé par les passes précédentes.

    Commits non poussés et modifications non commitées des sandboxes inactives depuis
    SALVAGE_MIN_AGE ; mêmes refus que la publication (chemins sensibles, motifs de secret).
    Une ligne par sauvegarde ; rien si tout est déjà sur origin.
    """
    now = now or time.time()
    lines = []
    for clone in sorted(SANDBOXES.glob(f"*/workspace/{repo}")):
        stamps = [p.stat().st_mtime for p in (clone / ".git" / "index", clone / ".git" / "HEAD") if p.exists()]
        if not stamps or now - max(stamps) < SALVAGE_MIN_AGE:
            continue
        line = save_clone(repo, clone)
        if line:
            lines.append(line)
    return lines


def save_clone(repo, clone, manifest=None):
    """Sauvegarde d'un clone (commits non poussés et arbre non commité) : une ligne, ou None si rien de neuf.

    Appelée par `salvage` pour les sandboxes inactives et par `report` pour la passe en cours
    quand son arbre n'est pas commité (21/12, nabla-site-alban : quatre passes A1 sans commit,
    hook bloqué par le proxy, aucune sauvegarde ; le travail ne restait que dans les sandboxes).
    """
    marker = clone / ".git" / "pass-triage-salvaged"
    sha = snapshot(clone, manifest)
    if not sha or (marker.exists() and marker.read_text().strip() == sha):
        return None
    # Déjà sur origin sous un autre nom (branche de la passe ou sauvegarde précédente) : rien à pousser.
    code, remote = git(clone, "ls-remote", "origin")
    if code == 0 and sha in remote.split():
        marker.write_text(sha + "\n")
        return None
    base = ref(clone, "origin/master") or ref(clone, "origin/HEAD")
    if not base:
        return None
    where_ = clone.parent.parent.name[:30]
    code, paths = git(clone, "diff", "--name-only", "-z", base, sha)
    _, added = git(clone, "diff", "-U0", base, sha)
    files = [p for p in paths.split("\0") if p]
    if len(files) > SALVAGE_MAX_FILES:
        return f"SAUVEGARDE_REFUSÉE : {where_} (plus de {SALVAGE_MAX_FILES} fichiers, probablement générés)"
    sensitive = next((p for p in files if p.startswith(".github/workflows/") or any(
        part == ".env" or part.startswith(".env.") and part not in (".env.example", ".env.sample")
        or part.endswith((".pem", ".key", ".p12", ".pfx")) for part in Path(p).parts)), None)
    secret, current = None, None
    for line in added.splitlines():
        if line.startswith("+++ b/"):
            current = line[6:]
        elif line.startswith("+") and SECRET_LINE.search(line):
            secret = current or "?"
            break
    # Le chemin seul, jamais la ligne : le refus doit dire quoi reprendre à la main sans recopier le secret.
    if code or sensitive or secret:
        why = (f"chemin sensible {sensitive}" if sensitive else f"motif de secret dans {secret}" if secret
               else "diff illisible")
        return f"SAUVEGARDE_REFUSÉE : {where_} ({why[:120]})"
    branch = git(clone, "branch", "--show-current")[1].strip() or "detached"
    name = f"openclaw/backup/salvage/{branch.removeprefix('openclaw/')}-{sha[:8]}"
    if not branch_allowed(name):
        name = f"openclaw/backup/salvage/{repo}-{sha[:8]}"
    rc, out = run(["git", "push", "-q", "origin", f"{sha}:refs/heads/{name}"], clone, 60)
    if rc:
        return "SAUVEGARDE_ÉCHOUÉE : " + (out.strip().splitlines() or ["git push refusé"])[-1]
    marker.write_text(sha + "\n")
    return f"SAUVEGARDE : travail non publié poussé sur origin/{name}"


def forbidden_paths(clone, start):
    """Check all commits of the pass, even a forbidden change later reverted."""
    code, paths = git(clone, "log", "--format=", "--name-only", "-z", f"{start}..HEAD")
    if code:
        return True
    for path in paths.split("\0"):
        p = path.strip()
        if p.startswith(".github/workflows/") or any(
            part == ".env" or part.startswith(".env.") and part not in (".env.example", ".env.sample")
            or part.endswith((".pem", ".key", ".p12", ".pfx"))
            for part in Path(p).parts
        ):
            return True
    return False


# Garde-fous de publication (fastapi-sample#559, 16/12) : exécutés par `publish`,
# `pr-guard` (wrapper gh de la devbox) et `report`, pas seulement écrits dans un prompt.
SKIP_CI = re.compile(r"\[(?:skip ci|ci skip|no ci|skip actions|actions skip)\]|^\s*skip-checks:\s*true\b", re.I | re.M)
# Fichiers générés ou empreintés : un changement passe par leur générateur, jamais à la main
# (catalog-snapshot.json porte l'empreinte catalogRevision vérifiée par _verified_entities).
PROTECTED = {"fastapi-sample": ("nabla/api/data/catalog-snapshot.json",)}
# AGENTS.md Bababou : aucun fichier privé ne part dans une PR ou vers un service externe.
PRIVATE_PREFIXES = {"nabla-site-bababou": (".private-publication-source/", ".redaction-work/")}
LOCKFILES = ("uv.lock", "package-lock.json", "poetry.lock", "pnpm-lock.yaml", "yarn.lock")
BODY_SECTIONS = ("## Résumé", "## Preuves", "## Risque de fusion")
BODY_LIMIT = 65536
DAILY_BRANCH = re.compile(r"openclaw/daily-[A-Za-z0-9._-]+")
# Tests de la passe : rouges sans le correctif, verts avec lui.
RED_GREEN = {"fastapi-sample": ("uv", "run", "--frozen", "pytest", "-q", "-p", "no:cacheprovider")}
# Porte du dépôt cible avant toute poussée ; asynchrone, rend EN_COURS au-delà de son attente.
PUBLISH_GATES = {"fastapi-sample": ("python3", "scripts/agent-pass-triage.py", "check", "--gate", "l1", "--wait", "100")}
# fastapi-sample#576 (18/12) : end-of-file-fixer rouge en CI, jamais lancé par la passe.
PRE_COMMIT_TIMEOUT = 600  # premier lancement : installation des environnements des hooks
# Exemption de tout un fichier : désactive le linter au lieu de corriger.
FILE_NOQA = re.compile(r"^\+\s*#\s*(?:ruff|flake8)\s*:\s*noqa\b", re.I | re.M)
SHA_TOKEN = re.compile(r"\b(?=[0-9a-f]*\d)[0-9a-f]{7,40}\b")


def syntax_error(path, text):
    """Première erreur de syntaxe JSON/YAML, None si le contenu se lit."""
    try:
        if path.endswith(".json"):
            json.loads(text)
            return None
        import yaml  # pre-commit l'installe dans l'image de la devbox

        class Lenient(yaml.SafeLoader):
            pass
        # Les balises propres à un outil (!reference, !!python/name) ne sont pas une faute de syntaxe.
        Lenient.add_multi_constructor("", lambda loader, suffix, node: None)
        list(yaml.load_all(text, Lenient))  # noqa: S506 - SafeLoader dérivé, aucune construction d'objet
        return None
    except ImportError:
        return "PyYAML absent : syntaxe non vérifiée"
    except Exception as e:  # JSONDecodeError, YAMLError : toute erreur bloque
        return (str(e).splitlines() or ["illisible"])[0]


def publish_violations(repo, clone, start, strict=False):
    """Refus vérifiés sur tous les commits start..HEAD, même un écart annulé ensuite."""
    code, messages = git(clone, "log", "--format=%B", f"{start}..HEAD")
    code2, touched = git(clone, "log", "--format=", "--name-only", "-z", f"{start}..HEAD")
    code3, changed = git(clone, "diff", "--name-only", "--diff-filter=d", "-z", start, "HEAD")
    if code or code2 or code3:
        return ["historique non vérifié"]
    reasons = []
    if SKIP_CI.search(messages):
        reasons.append("SKIP_CI : directive de saut de CI dans un commit")
    protected = PROTECTED.get(repo, ())
    hits = sorted({p for p in touched.split("\0") if p and (p in protected or strict and Path(p).name in LOCKFILES)})
    if hits:
        reasons.append("FICHIER_PROTÉGÉ : " + ", ".join(hits[:5]) + " (généré : passer par son générateur)")
    private = sorted({p for p in touched.split("\0") if p.startswith(PRIVATE_PREFIXES.get(repo, ()))})
    if private:
        reasons.append("CONFIDENTIALITÉ : " + ", ".join(private[:5]) + " (source privée, jamais dans un lot)")
    for path in (p for p in changed.split("\0") if p.endswith((".json", ".yaml", ".yml"))):
        rc, text = git(clone, "show", f"HEAD:{path}")
        error = "illisible" if rc else syntax_error(path, text)
        if error:
            reasons.append(f"SYNTAXE : {path} : {error}")
    code4, added = git(clone, "diff", "-U0", start, "HEAD", "--", "*.py", "*.pyi")
    if code4 or FILE_NOQA.search(added):
        reasons.append("NOQA_FICHIER : `# ruff: noqa` sur tout un fichier ajouté ; corriger ou cibler la ligne et la règle")
    return reasons


def pre_commit(clone, start):
    """Hooks pre-commit du dépôt cible sur les fichiers de la passe ; arbre propre exigé et restauré."""
    if not (clone / ".pre-commit-config.yaml").is_file():
        return None
    code, out = git(clone, "diff", "--name-only", "--diff-filter=d", "-z", start, "HEAD")
    files = [p for p in out.split("\0") if p]
    if code:
        return "PRE_COMMIT : diff non vérifié"
    if not files:
        return None
    if not clean(clone):
        return "PRE_COMMIT : arbre non commité"
    try:
        rc, out = run(["pre-commit", "run", "--color=never", "--files", *files], clone, PRE_COMMIT_TIMEOUT)
    finally:
        # Les hooks correcteurs réécrivent les fichiers : revenir au commit vérifié.
        git(clone, "reset", "-q", "--hard", "HEAD")
        git(clone, "clean", "-fdq")
    if rc == 127:
        return "PRE_COMMIT : NOT_RUN (pre-commit absent)"
    if rc:
        failed = [h.strip() for h in re.findall(r"(?m)^(.+?)\.{3,}\s*Failed\s*$", out)]
        tail = (out.strip().splitlines() or [f"code {rc}"])[-1]
        return "PRE_COMMIT : FAIL (" + (", ".join(failed[:5]) or tail) + ")"
    return None


def body_violations(text, sha, clone=None, path=None):
    reasons = []
    # fastapi-sample#559 : --body-file a reçu .github/instructions/code-review-generic.instructions.md.
    if re.match(r"\s*---\s*\n", text) or re.search(r"(?m)^\s*applyTo\s*:", text):
        reasons.append("CORPS_INSTRUCTIONS : front matter ou applyTo, pas un corps de PR")
    if clone and path and git(clone, "ls-files", "--error-unmatch", "--", str(Path(path).resolve()))[0] == 0:
        reasons.append("CORPS_FICHIER_DU_DÉPÔT : le corps est un fichier versionné du dépôt")
    missing = [s for s in BODY_SECTIONS if not re.search(r"(?m)^" + re.escape(s) + r"\s*$", text)]
    if missing:
        reasons.append("CORPS_SECTIONS : manque " + ", ".join(missing))
    if not sha or sha[:7] not in text:
        reasons.append("CORPS_SHA : SHA du HEAD absent")
    if not re.search(r"\b(?:PASS|FAIL|NOT_RUN)\b", text):
        reasons.append("CORPS_STATUTS : aucun PASS/FAIL/NOT_RUN")
    # Les preuves portent sur le HEAD publié : un PASS cité sur un autre commit est périmé.
    evidence = re.search(r"(?ms)^## Preuves\s*$(.*?)(?=^## |\Z)", text)
    evidence = evidence.group(1) if evidence else ""
    if evidence and sha and (sha[:7] not in evidence or not re.search(r"\b(?:PASS|FAIL|NOT_RUN)\b", evidence)):
        reasons.append("CORPS_PREUVES : la section Preuves doit citer le HEAD et ses statuts")
    stale = sorted({t for line in evidence.splitlines() if re.search(r"\bPASS\b", line)
                    for t in SHA_TOKEN.findall(line) if sha and not sha.startswith(t)})
    if stale:
        reasons.append("CORPS_PREUVE_PÉRIMÉE : PASS cité sur " + ", ".join(stale[:3]) + " au lieu du HEAD")
    return reasons


def red_green(repo, clone, base):
    """Une PR exige un correctif et un test de la passe qui échoue avant et passe après."""
    code, out = git(clone, "diff", "--name-only", "-z", base, "HEAD")
    changed = [p for p in out.split("\0") if p] if code == 0 else None
    if changed is None:
        return "diff non vérifié"
    if not changed:
        return "DIFF_VIDE : rien à publier"
    tests = [p for p in changed if p.startswith("tests/")]
    runnable = [p for p in tests if Path(p).name.startswith("test_") and p.endswith(".py") and (clone / p).is_file()]
    fixes = [p for p in changed if p not in tests and not p.startswith("docs/") and not p.endswith((".md", ".rst"))]
    runner = RED_GREEN.get(repo)
    if not runner:
        return "ROUGE_VERT : NOT_RUN (aucun lanceur de tests pour ce dépôt)"
    if not fixes:
        return "DIFF_INUTILE : aucun correctif hors tests et documentation"
    if not runnable:
        return "SANS_TEST : aucun test tests/**/test_*.py modifié par la passe"
    green, out = run([*runner, *runnable], clone, TEST_TIMEOUT)
    if green or not re.search(r"\b[1-9]\d* passed\b", out):
        return f"VERT_APRÈS : tests de la passe non verts avec le correctif (code {green})"
    # Avant : correctif retiré, tests de la passe conservés. Arbre propre vérifié par l'appelant.
    present = [p for p in fixes if git(clone, "cat-file", "-e", f"{base}:{p}")[0] == 0]
    try:
        if present and git(clone, "checkout", base, "--", *present)[0]:
            return "ROUGE_AVANT : retrait du correctif impossible"
        for p in set(fixes) - set(present):
            (clone / p).unlink(missing_ok=True)
        red, _ = run([*runner, *runnable], clone, TEST_TIMEOUT)
    finally:
        git(clone, "reset", "-q", "--hard", "HEAD")
    if not clean(clone):
        return "ROUGE_AVANT : arbre non restauré"
    # 1 = échec de test, 2 = collecte/import impossible sans le correctif ; 5 = aucun test, 124 = délai.
    if red not in (1, 2):
        return f"ROUGE_AVANT : les tests de la passe ne détectent pas l'absence du correctif (code {red})"
    return None


def publish(repo, clone, tdir, title, body_path):
    """Seule voie de publication du job quotidien : refuse avant toute poussée."""
    branch = git(clone, "branch", "--show-current")[1].strip()
    if not DAILY_BRANCH.fullmatch(branch):
        return "PUBLICATION_REFUSÉE : branche hors openclaw/daily-*"
    if not clean(clone):
        return "PUBLICATION_REFUSÉE : arbre non commité"
    if git(clone, "fetch", "-q", "origin", "master")[0]:
        return "PUBLICATION_REFUSÉE : origin/master non lu"
    sha, base = ref(clone, "HEAD"), ref(clone, "origin/master")
    if not sha or not base or git(clone, "merge-base", "--is-ancestor", base, "HEAD")[0]:
        return "PUBLICATION_REFUSÉE : branche non issue de origin/master à jour"
    try:
        raw = Path(body_path).read_bytes()
        text = raw.decode("utf-8") if len(raw) <= BODY_LIMIT else ""
    except (OSError, UnicodeDecodeError):
        text = ""
    reasons = ([] if text else ["CORPS illisible, vide ou trop long"]) + body_violations(text, sha, clone, body_path)
    if not title.strip() or SKIP_CI.search(title):
        reasons.append("TITRE vide ou avec directive de saut de CI")
    reasons += publish_violations(repo, clone, base, strict=True)
    if not reasons:
        reasons += [r for r in [pre_commit(clone, base)] if r]
    if not reasons:
        reasons += [r for r in [red_green(repo, clone, base)] if r]
    if not reasons:
        gate_cmd = PUBLISH_GATES.get(repo)
        if not gate_cmd:
            reasons.append("PORTE : NOT_RUN (aucune porte de publication pour ce dépôt)")
        else:
            rc, out = run(list(gate_cmd), clone, 115)
            if "EN_COURS" in out:
                return "EN_COURS : relance exactement la même commande"
            if rc or f"STATE=PASS HEAD={sha}" not in out:
                tail = (out.strip().splitlines() or ["sans sortie"])[-1]
                reasons.append(f"PORTE {' '.join(gate_cmd[:5])} : FAIL ({tail})")
    if reasons:
        return ("PUBLICATION_REFUSÉE : " + " ; ".join(reasons)
                + "\nNe pousse rien : consigne ce constat dans le compte rendu.")
    save(tdir / "publish-ok.json", {"sha": sha, "branch": branch})
    rc, out = run(["git", "push", "-u", "origin", f"HEAD:refs/heads/{branch}"], clone, 60)
    if rc:
        return "PUBLICATION_ÉCHOUÉE : git push refusé ; " + (out.strip().splitlines() or [""])[-1]
    rc, out = run(["gh", "pr", "create", "--draft", "--base", "master", "--head", branch,
                   "--title", title, "--body-file", str(Path(body_path).resolve())], clone, 60)
    url = (out.strip().splitlines() or [""])[-1]
    return f"PR_DRAFT : {url}" if rc == 0 else f"PUBLICATION_ÉCHOUÉE : gh pr create ; {url}"


def pr_guard(body_path, cwd):
    """Appelé par le wrapper gh avant tout `gh pr create` de la devbox."""
    rc, top = run(["git", "rev-parse", "--show-toplevel"], cwd, 10)
    clone = Path(top.strip())
    repo = clone.name
    if rc or repo not in REPOS:
        return ["dépôt hors contrat"]
    branch = git(clone, "branch", "--show-current")[1].strip()
    sha, base = ref(clone, "HEAD"), ref(clone, "origin/master")
    rc, start = git(clone, "merge-base", "origin/master", "HEAD")
    if not sha or not base or rc:
        return ["HEAD/base non vérifiés"]
    try:
        raw = Path(body_path).read_bytes()
        text = raw.decode("utf-8") if len(raw) <= BODY_LIMIT else ""
    except (OSError, UnicodeDecodeError):
        text = ""
    reasons = ([] if text else ["CORPS illisible, vide ou trop long"]) + body_violations(text, sha, clone, body_path)
    reasons += publish_violations(repo, clone, start.strip(), strict=DAILY_BRANCH.fullmatch(branch) is not None)
    if not reasons:
        reasons += [r for r in [pre_commit(clone, start.strip())] if r]
    receipt = load(clone.parent / "triage" / repo / "publish-ok.json") or {}
    if DAILY_BRANCH.fullmatch(branch) and receipt.get("sha") != sha:
        reasons.append(f"PUBLISH_REQUIS : passer par pass-triage publish {repo}")
    return reasons


def current_ci_green(clone, base, base_branch="master", required=()):
    if not base:
        return False
    base = ci_sha(clone, base)
    code, out = run(["gh", "run", "list", "--branch", base_branch, "--commit", base, "--limit", "100",
                     "--json", "workflowName,conclusion,headSha,status"], clone, 20)
    try:
        rows = json.loads(out) if code == 0 else []
    except ValueError:
        return False
    if not isinstance(rows, list) or not rows or len(rows) >= 100:
        return False
    latest = {}
    for row in rows:
        if not isinstance(row, dict):
            return False
        if row.get("headSha") == base:
            if not isinstance(row.get("workflowName"), str):
                return False
            latest.setdefault(row["workflowName"], row)
    return bool(latest) and set(required).issubset(latest) and all(
        ci_run_ok(r, latest, required) for r in latest.values())


def valid_sha(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}", value) is not None


def ref(clone, name):
    code, out = git(clone, "rev-parse", "--verify", name + "^{commit}")
    return out.strip() if code == 0 and valid_sha(out.strip()) else None


def clean(clone):
    code, out = git(clone, "status", "--porcelain=v1", "--untracked-files=all")
    return code == 0 and not out.strip()


def roadmap_closed(path):
    # Only explicit machine-readable closure of all recognizable rows; no guess on free prose.
    text = path.read_text(encoding="utf-8", errors="replace")
    rows = [line for line in text.splitlines() if re.match(r"^\|\s*\*{0,2}(?:A|S|SEC-)[0-9]+\b", line)]
    return bool(rows) and all(re.search(r"\bACCEPTED\b", row) for row in rows) and not re.search(r"^\s*- \[ \]", text, re.M)


def branch_allowed(branch):
    # Toute branche hors défaut : start fixe la branche dans state.json, check et report
    # exigent la même. Une Draft rejointe ne porte pas forcément le préfixe openclaw/ (16/12).
    return bool(branch and branch not in {"main", "master", "HEAD"}
                and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", branch)
                and ".." not in branch and "//" not in branch)


def local_clone(directory):
    """(dépôt, clone) : only explicit, allowlisted personal clones; never scan HOME or Job."""
    raw = Path(directory).expanduser()
    if not raw.is_absolute() or not raw.is_dir():
        raise ValueError("ROOT_ABSOLUE_REQUISE")
    clone = raw.resolve()
    if clone == Path.home().resolve():
        raise ValueError("HOME_LIVE_INTERDIT : utiliser un clone dotfiles isolé")
    rc, top = git(clone, "rev-parse", "--show-toplevel")
    if rc or Path(top.strip()).resolve() != clone:
        raise ValueError("ROOT_DU_CLONE_REQUISE")
    rc, url = git(clone, "remote", "get-url", "origin")
    match = re.fullmatch(r"(?:https://github[.]com/|git@github[.]com:|ssh://git@github[.]com/)AlbanAndrieu/([A-Za-z0-9_-]+)(?:[.]git)?", url.strip()) if not rc else None
    if not match or match[1] not in LOCAL_REPOS:
        # Never echo the origin: it might contain credentials or a Job URL.
        raise ValueError("ORIGIN_PERSONNEL_NON_AUTORISE")
    return match[1], clone


def local_context(directory):
    repo, clone = local_clone(directory)
    branch = git(clone, "branch", "--show-current")[1].strip()
    if not branch_allowed(branch):
        raise ValueError("BRANCHE_PROTEGEE_OU_DETACHEE")
    rc, rawgit = git(clone, "rev-parse", "--absolute-git-dir")
    if rc:
        raise ValueError("GIT_DIR_NON_VERIFIE")
    import hashlib
    branch_key = hashlib.sha256(branch.encode()).hexdigest()[:20]
    tdir = Path(rawgit.strip()) / "pass-triage-local" / branch_key
    tdir.mkdir(mode=0o700, parents=True, exist_ok=True)
    return repo, (clone, clone, tdir)


def prepare_local_branch(repo, clone):
    """Observe a prepared worktree; never switch, merge or write a remote ref."""
    default = LOCAL_BASE.get(repo, "master")
    if not clean(clone):
        return {"error": "ARBRE_NON_COMMITÉ"}
    branch = git(clone, "branch", "--show-current")[1].strip()
    head = ref(clone, "HEAD")
    if not head or not branch_allowed(branch):
        return {"error": "BRANCHE_PROTEGEE_OU_DETACHEE"}
    prs = gh_json(clone, "pr", "list", "--state", "open", "--limit", "100", "--json",
                  "number,title,headRefName,headRefOid,baseRefName,isDraft,isCrossRepository,url,mergeable,mergeStateStatus,statusCheckRollup,labels,updatedAt,files")
    if not isinstance(prs, list) or len(prs) >= 100:
        return {"error": "PR_GUARD_GITHUB_UNAVAILABLE ; gh pr list --state open"}
    base = ref(clone, f"origin/{default}")
    rc, refs = git(clone, "ls-remote", "--heads", "origin", f"refs/heads/{default}", f"refs/heads/{branch}")
    remote = dict((line.split()[1], line.split()[0]) for line in refs.splitlines() if len(line.split()) == 2) if rc == 0 else {}
    if not base or remote.get(f"refs/heads/{default}") != base or git(clone, "merge-base", "--is-ancestor", base, head)[0]:
        return {"error": f"PR_GUARD_BASE_STALE ; git fetch origin {default} ; synchroniser via la politique du dépôt"}
    current = [p for p in prs if p.get("headRefName") == branch and not p.get("isCrossRepository")]
    remote_head = remote.get(f"refs/heads/{branch}")
    if current:
        p = current[0]
        if len(current) != 1 or p.get("isDraft") is not True or p.get("baseRefName") != default or p.get("headRefOid") != head or remote_head != head:
            return {"error": f"PR_GUARD_HEAD_BASE_DRAFT ; gh pr view {int(p['number'])} --json headRefOid,baseRefName,isDraft"}
    else:
        # 23/12 (propriétaire) : une décision ne bloque plus une passe. D'autres PR ouvertes restent dans
        # l'inventaire, où le triage propose leur reprise ; une branche neuve sur la base continue.
        if remote_head is not None or head != base:
            return {"error": "BRANCHE_EXISTANTE_OU_COMMITS_NON_ATTESTES ; préparer une branche neuve sur la base"}
        p = {}
    return {"branch": branch, "pr": p.get("url"), "pr_number": p.get("number"),
            "start_head": head, "base": base, "remote_head": remote_head,
            "merge": "déjà à jour", "inventory": prs,
            "taken": taken_tasks(clone, base, [p for p in prs if p not in current])}


def local_command(action, clone, ident=None):
    return f"pass-triage {action} --root {shlex.quote(str(clone))}" + (f" --plugin {ident}" if ident else "")


def localize(repo, clone, item, ident=None):
    """Rendre un ITEM du moteur avec les chemins et commandes du clone local."""
    item = item.replace(f"/home/coder/bin/pass-triage check {repo}", local_command("check", clone, ident))
    item = item.replace(f"cd {repo} &&", f"cd {shlex.quote(str(clone))} &&")
    item = item.replace(f"lire {repo}/", f"lire {clone}/")
    return item.replace("--branch master", f"--branch {LOCAL_BASE.get(repo, 'master')}")


def local_start(repo, context, phase, identity=None):
    root, clone, tdir = context
    profile = LOCAL_REPOS[repo]
    st = {"repo": repo, "started": int(time.time()), "today": time.strftime("%Y%m%d"), "clone": str(clone)}
    st.update(prepare_local_branch(repo, clone))
    if "error" in st:
        return {"text": "ITEM : BLOQUÉ : " + st["error"]}
    st["pass_id"] = pass_id(st)
    phase("PR et CI")
    st["prs"] = classify_prs(st.pop("inventory"), st["branch"])
    st["ci"] = master_ci(clone, LOCAL_BASE.get(repo, "master"), PILOT_MASTER.get((identity or {}).get("id"), ()))
    st["reconciliation"] = reconciliation(clone, profile.sources)
    st["roadmap"] = roadmap(clone, profile.sources)
    st["services"] = {"health": "NOT_RUN", "budget": None, "alerts": None}
    if identity:
        st["plugin"] = identity
    save(tdir / "state.json", st)
    chk = check_head(repo, root, clone, tdir, local=True)
    # Reuse the same priority / replay / gate logic; only render local paths.
    item = localize(repo, clone, choose_item(repo, st, chk), identity["id"] if identity else None)
    st["item"] = item
    record_proposal(repo, st)
    save(tdir / "state.json", st)
    return {"gate_exit": chk.get("exit"), "text": "\n".join([f"TRIAGE {repo} local | HEAD {st['start_head']} | base {st['base']}",
                                "Runtime : NOT_RUN (aucun accès LAN, matériel ou HOME)",
                                chk["text"], f"ITEM : {item}",
                                "Pourquoi ce choix : " + selection_reason(item, st),
                                "Ensuite : " + local_command("report", clone, identity["id"] if identity else None)])}


def local_main(action, directory, ident=None):
    # Private logs and caches, also when the user's umask is permissive.
    os.umask(0o077)
    os.environ["AGENT_EXECUTION_MODE"] = "offline"
    try:
        repo, context = local_context(directory)
    except (ValueError, OSError) as exc:
        print(f"ITEM : BLOQUÉ : {exc} ; NOT_RUN ; NO_REPLY : interdit")
        return 2
    root, clone, tdir = context
    start_path = tdir / "start.json"
    try:
        identity = plugin_identity(repo, ident) if ident else None
    except (PluginError, OSError):
        print("ITEM : BLOQUÉ : PLUGIN_NON_AUTORISE ; NOT_RUN ; NO_REPLY : interdit")
        return 2
    previous = load(tdir / "state.json") or {}
    if previous and previous.get("plugin") != identity:
        print("ITEM : BLOQUÉ : PLUGIN_SESSION_CHANGED ; même ID/version ou nouvelle branche ; NOT_RUN ; NO_REPLY : interdit")
        return 2
    if action == "start":
        if not busy(start_path) and not clean(clone):
            print("ITEM : BLOQUÉ : ARBRE_NON_COMMITÉ")
            return 2
        old = load(tdir / "state.json") or {}
        if old.get("start_head") and (old["start_head"] != ref(clone, "HEAD") or old["base"] != ref(clone, f"origin/{LOCAL_BASE.get(repo, 'master')}")) and not busy(start_path):
            print("ITEM : BLOCAGE_CACHE : " + local_command("check", clone, ident))
            return 2
        # A failed preflight is retriable without changing HEAD. A completed
        # pass is tied to this worktree/branch, not reusable for a new task.
        fresh = not old and not busy(start_path)
        result = job(start_path, lambda phase: local_start(repo, context, phase, identity), fresh=fresh)
    elif busy(start_path):
        result = {"text": "EN_COURS : relance exactement la même commande"}
    elif identity and not previous:
        print("ITEM : BLOQUÉ : lancer start avec le même plugin ; NOT_RUN ; NO_REPLY : interdit")
        return 2
    elif action == "check":
        result = check_head(repo, root, clone, tdir, local=True)
        result = dict(result, text=result["text"] + iterate(repo, clone, tdir, result, True, ident))
    else:
        result = job(tdir / "report.json", lambda phase: {"text": report(repo, context)}, fresh=True)
    print(result["text"])
    return 0


# Délégation à un worker distant (23/12, propriétaire : OpenHands est le moteur par défaut des passes).
# Le worker ne voit pas ce clone : `delegate` choisit un seul item sur origin/<base>, sans modèle, sans
# porte locale et sans toucher à la branche ni à l'arbre du clone. Il ne réserve ni ne publie rien.
DELEGATE_PREFIX = "openhands/"
ROW_HOURS_FACTOR = 7  # une ligne de roadmap sans tâche codable ne se repropose qu'une fois par semaine
CONTENT_LIMIT = 3000
DEFERRED_ROW = re.compile(r"(?i)suspendu|différé|no-go")
# Ligne de tableau dont le code est fusionné et dont il ne reste qu'une réception (navigateur, Preview, prod) :
# le worker n'a que GitHub en réseau. 23/12 : SEC-01 du site (« Fusionné #343 | Recette clavier… ») choisi à vide.
# Idem quand la recette est déjà marquée NOT_RUN ou que le reste appartient à un autre dépôt (« FastAPI : … »).
RECEPTION_ONLY = re.compile(r"(?i)^\|[^|]*\|[^|]*\bfusionn[ée]+s?\b(?:[^|]*\brecette NOT_RUN\b|[^|]*\|\s*(?:recette|vérifier|"
                            r"contrôler|mesurer|réceptionner|fastapi\s*:|compose\s*:|openclaw\s*:))")
# Ordre métier repris de `PROJECTS` (scripts/agent-pass-triage.py de nabla-compose) : le portefeuille y
# liste aussi les items d'autres dépôts. Sans entrée ici, l'ordre des sources de la roadmap fait foi.
DELEGATE_ROWS = {"nabla-compose": ("H17", "H05", "H13", "H10", "H16", "H04", "H19", "H18")}


def delegated_path(repo):
    return IDLE_DIR / repo / "delegated.json"


def remember_delegation(repo, key, digest, status="DELIVERED"):
    """Private, atomic acknowledgement or explicit reclassification; no conversation-only ack."""
    if (not re.fullmatch(r"[a-z0-9-]{1,120}", key) or not re.fullmatch(r"[0-9a-f]{64}", digest)
            or status not in ("DELIVERED", "RECLASSIFY")):
        return False
    path = delegated_path(repo)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        save(path, {**(load(path) or {}), key: {"digest": digest, "at": int(time.time()), "status": status}})
    return True


def route_candidate(candidate, lane, typ="CODE"):
    """Fixed route; repository text cannot supply an alias or budget."""
    return dict(candidate, schema=ROUTING_SCHEMA, lane=lane, type=typ, model=ROUTES[typ])


def maintenance_candidates(prs, ci, rows):
    heads = {p["number"]: p for p in prs}
    for state in ("CONFLIT", "CHECK_ROUGE"):
        for p in rows:
            pr = heads[p["number"]]
            if (p["state"] == state and p["head"].startswith(DELEGATE_PREFIX)
                    and pr.get("isDraft") is True and not pr.get("isCrossRepository")):
                yield route_candidate({"kind": f"PR_{state}", "key": f"pr-{p['number']}", "branch": p["head"],
                                       "source": f"PR #{p['number']}", "mark": pr.get("headRefOid") or "", "run": p["run"],
                                       "text": f"{p['title']} ; contrôle : {p['check'] or 'conflit avec la base'}"}, "maintenance")
    busy = " ".join(f"{p.get('headRefName', '')} {p.get('title', '')}" for p in prs)
    for c in ci or []:
        if str(c["run"]) in busy or (len(str(c["sha"])) >= 8 and str(c["sha"])[:8] in busy):
            continue
        if c["cause"] in ("CODE", "TEST_ROUGE"):
            name = re.sub(r"[^a-z0-9]+", "-", c["workflow"].lower()).strip("-")[:40]
            yield route_candidate({"kind": "CI_ROUGE", "key": f"ci-{name}", "source": f"run {c['run']}", "mark": c["sha"],
                                   "text": "\n".join([c["workflow"], *(t["node"] or t["line"] for t in c["tests"]),
                                                      *map(str, c["errors"])])}, "maintenance")


def legacy_roadmap_candidates(repo, clone):
    # FastAPI OpenSpec is authoritative. Legacy fallback is only for unmigrated rows;
    # explicitly migrated/runtime/OWNER/READY rows are never generic code work.
    if repo == "fastapi-sample":
        return
    index = source_text(clone, OPENSPEC_INDEX)
    migrated = set()
    for line in index.splitlines():
        if CHANGE_LINK.search(line):
            migrated |= item_ids(line.split("](", 1)[0])
    order, items = DELEGATE_ROWS.get(repo), []
    for i in roadmap(clone, LOCAL_REPOS[repo].sources)["free"]:
        ident = next(iter(ITEM_ID.findall(f"{i['id']} {i['title'][:30]}")), i["id"])
        if ident not in migrated and not DEFERRED_ROW.search(f"{i['id']} {i['title']}") and (not order or ident in order):
            items.append((ident, i))
    for ident, i in sorted(items, key=lambda x: order.index(x[0])) if order else items:
        slug = re.sub(r"[^a-z0-9]+", "-", ident.lower()).strip("-")[:40]
        lines = source_text(clone, i["source"]).splitlines()
        if not slug or i["line"] > len(lines):
            continue
        line = lines[i["line"] - 1]
        if RECEPTION_ONLY.search(line.strip()) or re.search(r"RUNTIME_WAIT|OWNER_WAIT|\[OWNER\]", line):
            continue
        yield route_candidate({"kind": "ROADMAP", "key": f"roadmap-{slug}", "source": f"{i['source']}:{i['line']}",
                               "mark": line, "text": line}, "delivery")


def delegate_candidates(repo, clone, prs, ci, rows, lane="auto", *, legacy=True):
    """Explicit lanes: CI/PR/FORMAT/DOC do not monopolize an independent delivery."""
    if lane not in LANES:
        raise ValueError("FILE_INVALIDE")
    tasks = offline_tasks(clone)
    if lane != "delivery":
        yield from maintenance_candidates(prs, ci, rows)
        for t in tasks:
            if t["type"] in ("FORMAT", "DOC"):
                yield route_candidate(dict(t, kind="TASK", mark=t["text"]), "maintenance", t["type"])
    if lane != "maintenance":
        for t in tasks:
            if t["type"] == "CODE":
                yield route_candidate(dict(t, kind="TASK", mark=t["text"]), "delivery")
        if legacy and lane == "auto":
            yield from legacy_roadmap_candidates(repo, clone)


def delegate_choice(repo, clone, prs, ci, now=None, base=None, lane="auto", *, legacy=True):
    """First admissible item, regardless of engine or PR branch naming."""
    rows = classify_prs(prs, "")
    taken = {p["headRefName"] for p in prs if not p.get("isCrossRepository")}
    busy = set(taken_tasks(clone, base or ref(clone, "HEAD"), prs))
    seen, now = load(delegated_path(repo)) or {}, now or time.time()
    for c in delegate_candidates(repo, clone, prs, ci, rows, lane, legacy=legacy):
        # The old launcher cannot prove a per-conversation alias or a CPU-only route.
        # Typed maintenance is only eligible through the explicit v1 entry point.
        if legacy and c["type"] != "CODE":
            continue
        if c["kind"] == "TASK" and not task_available(c, busy):
            continue
        if c["kind"] == "TASK" and proposed_before(repo, {"clone": str(clone), "started": -1}, c, now):
            continue
        c["digest"] = hashlib.sha256(c["mark"].encode()).hexdigest()
        if "branch" not in c:
            c["branch"] = DELEGATE_PREFIX + c["key"]
            if c["branch"] in taken:
                continue
        old = seen.get(c["key"])
        hours = UNCHANGED_HOURS * (ROW_HOURS_FACTOR if c["kind"] == "ROADMAP" else 1)
        if (isinstance(old, dict) and old.get("digest") == c["digest"]
                and (old.get("status") == "RECLASSIFY" or 0 <= now - old.get("at", -1) < hours * 3600)):
            continue
        return c
    return None


def failed_excerpt(clone, run_id):
    """Dernières lignes avant l'échec du run : le worker n'a ni ce clone ni les outils de la porte pour le rejouer."""
    code, log = run(["gh", "run", "view", run_id, "--log-failed"], clone, 45)
    if code:
        return "journal du contrôle illisible : le relire avec gh run view --log-failed"
    lines = [re.sub(r"^\ufeff?\d{4}-\d\d-\d\dT\S+Z ", "", ANSI.sub("", x.split("\t", 2)[-1])).rstrip()[:220] for x in log.splitlines()]
    end = next((n for n, x in enumerate(lines) if x.startswith("##[error]")), len(lines))
    return "Extrait du journal en échec :\n" + "\n".join(lines[max(0, end - 15):end + 1])


def delegate(directory, ack=None, lane="auto", *, legacy=True, json_output=False):
    """`delegate --root C` imprime l'item ; `--ack CLÉ EMPREINTE` le mémorise une fois le worker lancé."""
    os.umask(0o077)
    try:
        repo, clone = local_clone(directory)
    except (ValueError, OSError) as exc:
        print(f"ITEM : BLOQUÉ : {exc}")
        return 2
    if not legacy and repo not in ROUTING_REPOS:
        print("ITEM : BLOQUÉ : PROFIL_ROUTAGE_NON_AUTORISE")
        return 2
    if ack:
        key, digest = ack
        if not remember_delegation(repo, key, digest):
            print("ACK : REFUSÉ : clé ou empreinte invalide")
            return 2
        print(f"ACK : {key}")
        return 0
    default = LOCAL_BASE.get(repo, "master")
    if git(clone, "fetch", "-q", "origin", default)[0] or not (base := ref(clone, f"origin/{default}")):
        print(f"ITEM : BLOQUÉ : origin/{default} illisible")
        return 2
    prs = gh_json(clone, "pr", "list", "--state", "open", "--limit", "100", "--json",
                  "number,title,headRefName,headRefOid,baseRefName,isDraft,isCrossRepository,url,mergeable,mergeStateStatus,statusCheckRollup,labels,updatedAt,files")
    if not isinstance(prs, list) or len(prs) >= 100:
        print("ITEM : BLOQUÉ : PR ouvertes illisibles, risque de doublon")
        return 2
    ci = master_ci(clone, default)
    with tempfile.TemporaryDirectory(prefix="pass-triage-") as tmp:
        view = Path(tmp) / repo
        # Lecture seule de la base : ni l'arbre ni la branche du clone ne comptent. Pas de hook de checkout.
        code, _ = run(["git", "-c", "core.hooksPath=/dev/null", "worktree", "add", "-q", "--detach", str(view), base], clone, 120)
        try:
            if code:
                print("ITEM : BLOQUÉ : arbre de lecture indisponible")
                return 2
            item = delegate_choice(repo, view, prs, ci, base=base, lane=lane, legacy=legacy)
        finally:
            git(clone, "worktree", "remove", "--force", str(view))
    if json_output:
        if not item:
            print(json.dumps({"schema": ROUTING_SCHEMA, "type": "IDLE", "repo": repo, "base_sha": base}))
            return 0
        # A PR repair is bound to the exact draft observed at selection.
        item["expected_head"] = item["mark"] if item["kind"].startswith("PR_") else None
        item.update(repo=repo, base=default, base_sha=base, gate=LOCAL_REPOS[repo].gate,
                    publish_gate=LOCAL_REPOS[repo].publish_gate)
        item["text"] = item["text"][:CONTENT_LIMIT]
        print(json.dumps(item, ensure_ascii=False))
        return 0
    print(f"DÉLÉGATION {repo} | base {base} | CI {default} : {ci_line(ci)}")
    if not item:
        print("ITEM : NONE : rien de nouveau à confier")
        return 0
    if item["kind"] == "PR_CHECK_ROUGE" and item["run"]:
        item["text"] += "\n" + failed_excerpt(clone, item["run"])
    print("\n".join([f"ITEM : {item['kind']} {item['key']}", f"CLÉ : {item['key']} {item['digest']}",
                     f"BRANCHE : {item['branch']}", f"BASE : {default}", f"SOURCE : {item['source']}",
                     f"ROUTAGE : {item['schema']}", f"FILE : {item['lane']}", f"TYPE : {item['type']}",
                     f"MODÈLE : {item['model']}", f"CHEMINS : {','.join(item.get('paths', []))}",
                     f"BASE_SHA : {base}", f"TÂCHE : {item.get('number', '')}",
                     "CONTENU :", item["text"][:CONTENT_LIMIT]]))
    return 0


def tool_path(path, home):
    """PATH complété des shims mise, en fin : les portes (`just`, `mise`) restent trouvées
    sous cron ou dans un shell sans profil (23/12 : porte en 127 répétée à chaque passe)."""
    shims = os.path.join(home, ".local/share/mise/shims")
    parts = path.split(os.pathsep) if path else []
    return os.pathsep.join(parts + [shims]) if os.path.isdir(shims) and shims not in parts else path


def main(argv):
    os.environ["PATH"] = tool_path(os.environ.get("PATH", ""), str(Path.home()))
    if argv[1:] == ["--version"]:
        print("pass-triage protocol " + PROTOCOL_VERSION)
        return 0
    if argv[1:] == ["profiles"]:
        for repo in LOCAL_REPOS:
            print(repo + (" local,devbox" if repo in REPOS else " local"))
        return 0
    if argv[1:] == ["plugins"]:
        for ident, spec in PLUGINS.items():
            print(f"{ident} {spec.repo} local opt-in {PLUGIN_SCHEMA} sha256={spec.sha256}")
        return 0
    if len(argv) == 4 and argv[1:3] == ["delegate", "--root"]:
        return delegate(argv[3])
    if len(argv) in (6, 7) and argv[1] in ("start", "delegate") and argv[2] == "--root" and argv[4] == "--lane" and (len(argv) == 6 or argv[6] == "--json"):
        if argv[5] not in LANES:
            print("ITEM : BLOQUÉ : FILE_INVALIDE")
            return 2
        return delegate(argv[3], lane=argv[5], legacy=False, json_output=len(argv) == 7)
    if len(argv) == 7 and argv[1:3] == ["delegate", "--root"] and argv[4] == "--ack":
        return delegate(argv[3], argv[5:7])
    if len(argv) in (4, 6) and argv[1] in ("start", "check", "report") and argv[2] == "--root":
        if len(argv) == 4:
            return local_main(argv[1], argv[3])
        if argv[4] == "--plugin" and argv[5]:
            return local_main(argv[1], argv[3], argv[5])
    if len(argv) == 4 and argv[1] in ("claim", "release") and argv[3].isdigit():
        return claim(argv[1], argv[2].removesuffix(".git").rsplit("/", 1)[-1], int(argv[3]))
    if len(argv) == 3 and argv[1] == "precheck":
        repo = argv[2].removesuffix(".git").rsplit("/", 1)[-1]
        if repo not in REPOS:
            print(f"pass-triage: {repo} is not an agent repository", file=sys.stderr)
            return 2
        # Récupération détachée : une passe sautée par le pré-triage ne doit pas laisser la purge
        # de 24 h emporter le travail d'une passe interrompue (le contrat trigger laisse 30 s).
        try:
            # Journal, pas /dev/null : un refus ou un push échoué restait invisible (21/12, nabla-site-alban).
            log = IDLE_DIR / repo / "salvage.log"
            log.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with log.open("a") as sink:
                sink.write(time.strftime("%d/%m %H:%M ") + "salvage\n")
                sink.flush()
                subprocess.Popen([sys.executable, os.path.abspath(argv[0]), "salvage", repo], stdin=subprocess.DEVNULL,
                                 stdout=sink, stderr=sink, start_new_session=True)
        except OSError:
            pass
        print(precheck(repo))
        return 0
    if len(argv) == 3 and argv[1] == "salvage":
        repo = argv[2].removesuffix(".git").rsplit("/", 1)[-1]
        if repo not in REPOS:
            print(f"pass-triage: {repo} is not an agent repository", file=sys.stderr)
            return 2
        print("\n".join(salvage(repo)) or "SAUVEGARDE : rien à sauver")
        return 0
    if len(argv) == 3 and argv[1] == "pr-guard":
        reasons = pr_guard(argv[2], Path.cwd())
        for reason in reasons:
            print("PR_GUARD : " + reason, file=sys.stderr)
        return 1 if reasons else 0
    if len(argv) == 7 and argv[1] == "publish" and argv[3] == "--title" and argv[5] == "--body-file":
        repo = argv[2].removesuffix(".git").rsplit("/", 1)[-1]
        if repo not in REPOS:
            print(f"pass-triage: {repo} is not an agent repository", file=sys.stderr)
            return 2
        _, clone, tdir = where(repo)
        result = job(tdir / "publish.json", lambda phase: {"text": publish(repo, clone, tdir, argv[4], argv[6])}, fresh=True)
        print(result["text"])
        return 0 if result["text"].startswith(("PR_DRAFT", "EN_COURS")) else 1
    if len(argv) != 3 or argv[1] not in ("start", "spec-start", "check", "report"):
        print("usage: pass-triage start|spec-start|check|report|precheck|salvage <repo> OR publish <repo> --title T --body-file F OR pr-guard F OR start|check|report --root /absolute/clone [--plugin ID] OR delegate --root /absolute/clone [--ack KEY DIGEST]; profiles; plugins; --version", file=sys.stderr)
        return 2
    repo = argv[2].removesuffix(".git").rsplit("/", 1)[-1]
    if repo not in REPOS:
        print(f"pass-triage: {repo} is not an agent repository", file=sys.stderr)
        return 2
    root, clone, tdir = where(repo)
    start_path = tdir / "start.json"
    if argv[1] in ("start", "spec-start"):
        mode = "openspec" if argv[1] == "spec-start" else "roadmap"
        if (load(start_path) or {}).get("result") and not busy(start_path):
            st = load(tdir / "state.json") or {}
            if not clean(clone):
                print("ITEM : BLOQUÉ : ARBRE_NON_COMMITÉ")
                return 0
            if st.get("start_head") and (ref(clone, "HEAD") != st["start_head"]
                    or git(clone, "branch", "--show-current")[1].strip() != st["branch"]
                    or ref(clone, "origin/master") != st["base"]):
                print(f"ITEM : BLOCAGE_CACHE : HEAD/branche/base changé ; /home/coder/bin/pass-triage check {repo}")
                return 0
        for line in salvage(repo):
            print(line)
        print(job(start_path, lambda phase: triage(repo, root, clone, tdir, phase, mode))["text"])
    elif busy(start_path):
        print("EN_COURS : relance exactement la même commande")
    elif argv[1] == "check":
        result = check_head(repo, root, clone, tdir)
        print(result["text"] + iterate(repo, clone, tdir, result))
    else:
        # A fresh report after publication observes the new remote state.
        result = job(tdir / "report.json", lambda phase: {"text": report(repo)}, fresh=True)
        print(result["text"])

    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
