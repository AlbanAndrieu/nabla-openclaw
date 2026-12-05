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

start and check are idempotent: called again while running, they wait up to 110 s for the result,
so an exec that OpenClaw sent to the background resumes by running the same command again.
"""
from datetime import datetime
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import urllib.request

# Offline gate and roadmap sources (by priority) of each agent repository.
REPOS = {
    "nabla-compose": ("export AGENT_EXECUTION_MODE=offline && uv sync --frozen && just offline",
                      ["docs/roadmap-portfolio.md", "docs/roadmap.md"]),
    "fastapi-sample": ("uv sync --frozen && just test-local-first",
                       ["docs/engineering-roadmap.md", "docs/homelab-security-roadmap.md"]),
    "nabla-site-alban": ("npm ci --no-fund && npm run lint && npm run typecheck && npm run test:unit",
                         ["docs/quality-roadmap.md", "docs/homelab-roadmap.md", "docs/stripe-hardening-roadmap.md"]),
    # 28/11, TS2304 PageProps: `next typegen` generates types a fresh clone lacks.
    "nabla-site-bababou": ("npm ci --no-fund && npx next typegen && npm run lint && npm run typecheck && npm run test:unit",
                           ["docs/roadmap.md", "docs/engineering-roadmap.md"]),
    "nabla-yubikey": ("export AGENT_EXECUTION_MODE=offline && just test",
                      ["docs/roadmap.md", "docs/roadmap-workstation-yubikey.md", "docs/roadmap-vault-pki.md",
                       "docs/workstation-yubikey-gpg-vault-roadmap.md"]),
}
WAIT = float(os.environ.get("PASS_TRIAGE_WAIT", "110"))  # below exec's 120 s yieldMs
GATE_TIMEOUT = 900
TEST_TIMEOUT = 110
CLONE_REPO = os.environ.get("CLONE_REPO", "/home/coder/bin/clone-repo")
PROMETHEUS = os.environ.get("PASS_TRIAGE_PROMETHEUS", "http://172.17.0.24:9090")
RED_CI = {"failure", "startup_failure", "timed_out"}
RED_CHECK = {"FAILURE", "ERROR", "TIMED_OUT", "STARTUP_FAILURE"}
TO_FIX = ("CONFLIT", "CHECK_ROUGE", "BEHIND")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
# Roadmap tables: an item identifier (H05, BB-02, A1), a row already done, a section that is not backlog.
ITEM_ID = re.compile(r"\b[A-Z]{1,3}-?\d{1,3}[a-z]?\b")
DONE_ROW = re.compile(r"(?i)\*\*(?:fait|done|accepted|terminé|réceptionné|retiré)\b|\b(?:DONE|ACCEPTED)\b|✅")
CLOSED_SECTION = re.compile(r"(?i)termin|réceptionn|historique|décisions|sources|contrat|autorités|jalons|convention|référence|intégrés|état")
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
MONTHS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()


def run(args, cwd, timeout=120, log=None):
    """Runs args in its own process group, killed whole on timeout (code 124)."""
    try:
        p = subprocess.Popen(args, cwd=cwd, stdout=log or subprocess.PIPE, stderr=subprocess.STDOUT,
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
    return run(["git", *args], clone)


def gh_json(clone, *args):
    code, out = run(["gh", *args], clone, 90)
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


def alive(pid):
    try:
        return b"pass-triage" in Path(f"/proc/{pid}/cmdline").read_bytes()
    except (OSError, TypeError):
        return False


def job(path, work):
    """Runs work once per job file; a caller arriving while it runs waits up to WAIT seconds."""
    st = load(path) or {}
    if "result" in st:
        return st["result"]
    if alive(st.get("pid")):
        end = time.time() + WAIT
        while alive(st.get("pid")) and time.time() < end:
            time.sleep(min(5, WAIT))
            st = load(path) or {}
            if "result" in st:
                return st["result"]
        if alive(st.get("pid")):
            waits = path.with_name(path.name + ".waits")
            with waits.open("a") as f:
                f.write("x")
            return {"text": f"EN_COURS : {st.get('phase', '?')} tourne encore (attente {waits.stat().st_size}). "
                            "Relance exactement la même commande, avec exec et yieldMs: 120000 : "
                            "ce n'est ni un échec ni un résultat."}

    def phase(name):
        save(path, {"pid": os.getpid(), "phase": name})

    phase("début")
    result = work(phase)
    save(path, {"pid": os.getpid(), "result": result})
    return result


def where(repo):
    cwd = Path.cwd()
    root = cwd.parent if cwd.name == repo and (cwd / ".git").exists() else cwd
    (root / "triage").mkdir(exist_ok=True)
    return root, root / repo, root / "triage"


def parse_failed_log(log):
    """Red tests and error lines of `gh run view --log-failed` (job, step, timestamped text)."""
    tests, errors = [], []
    for line in log.splitlines():
        msg = ANSI.sub("", line.split("\t", 2)[-1])
        msg = re.sub(r"^\d{4}-\d\d-\d\dT\S+Z ", "", msg).strip()
        if msg.startswith(("FAILED ", "not ok ")):
            node = re.match(r"FAILED (\S+::\S+)", msg)
            item = {"line": msg[:220], "node": node[1] if node else None}
            if item not in tests:
                tests.append(item)
        elif re.search(r"##\[error\]|[Ee]rror:|command not found|not accessible|SC\d{4}", msg) and 'echo "' not in msg:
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


def classify_prs(prs, branch):
    fixing = {m[1] for p in prs if (m := re.match(r"openclaw/fix-pr-(\d+)-", p["headRefName"]))}
    rows = []
    for p in prs:
        if p.get("isCrossRepository"):
            continue
        red = [c for c in p.get("statusCheckRollup") or []
               if (c.get("conclusion") or c.get("state") or "").upper() in RED_CHECK]
        if str(p["number"]) in fixing:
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


def prepare_branch(clone, today):
    """Step 0: resume the open roadmap-pass PR branch with master merged, or start a new one."""
    prs = gh_json(clone, "pr", "list", "--state", "open", "--limit", "50", "--json", "number,headRefName,url") or []
    own = [p for p in prs if p["headRefName"].startswith("openclaw/roadmap-pass")]
    git(clone, "fetch", "-q", "origin", "master")
    if not own:
        branch = f"openclaw/roadmap-pass-{today}"
        # A merged pass PR leaves its branch behind: never stack on it (05/12 15:19: #494 squash-merged
        # mid-pass, the pass reopened its commits as duplicate PR #497).
        if git(clone, "rev-parse", "-q", "--verify", f"refs/remotes/origin/{branch}")[0] == 0:
            branch += time.strftime("-%H%M")
        if git(clone, "switch", "-q", "-c", branch, "origin/master")[0]:
            return {"error": f"impossible de créer {branch}"}
        return {"branch": branch, "pr": None, "merge": "nouvelle branche depuis master"}
    branch = own[0]["headRefName"]
    git(clone, "fetch", "-q", "origin", branch)
    if git(clone, "switch", "-q", branch)[0]:
        return {"error": f"impossible de reprendre {branch}"}
    before = git(clone, "rev-parse", "HEAD")[1]
    if git(clone, "merge", "-q", "--no-edit", "origin/master")[0]:
        git(clone, "merge", "--abort")
        merge = "CONFLIT"
    else:
        merge = "déjà à jour" if git(clone, "rev-parse", "HEAD")[1] == before else "master fusionné (à pousser)"
    return {"branch": branch, "pr": own[0]["url"], "merge": merge}


def master_ci(clone):
    runs = gh_json(clone, "run", "list", "--branch", "master", "--limit", "30",
                   "--json", "workflowName,conclusion,databaseId,headSha")
    if runs is None:
        return None
    latest = {}
    for r in runs:
        latest.setdefault(r["workflowName"], r)
    red = []
    for r in latest.values():
        if r.get("conclusion") in RED_CI:
            log = run(["gh", "run", "view", str(r["databaseId"]), "--log-failed"], clone, 90)[1]
            tests, errors = parse_failed_log(log)
            red.append({"workflow": r["workflowName"], "run": r["databaseId"], "sha": r["headSha"][:7],
                        "cause": ci_cause(r["workflowName"], errors, tests), "tests": tests, "errors": errors})
    return red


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
    return {"status": "déjà du jour" if done else "à faire", "sources": present,
            "line": lines[0][:160] if lines else "aucun en-tête de réconciliation"}


def open_items(text):
    """Open rows of the roadmap tables: header, done rows and closed sections left out."""
    items, heading, in_table = [], "", False
    for line in text.splitlines():
        if line.startswith("#"):
            heading, in_table = line, False
            continue
        row = line.startswith("|")
        header, in_table = row and not in_table, row
        if (not row or header or re.fullmatch(r"\|[\s:|-]+\|", line.strip()) or CLOSED_SECTION.search(heading)
                or DONE_ROW.search(line)):
            continue
        cells = [LINK.sub(r"\1", c).replace("**", "").replace("`", "").strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 3:
            items.append({"id": cells[0][:50], "title": next((c for c in cells[1:] if len(c) > 3), cells[1])[:90]})
    return items


def item_ids(text):
    return {i for i in ITEM_ID.findall(text) if not re.fullmatch(r"P\d", i)}  # P0, P1: priorities, not items


def roadmap(clone, sources):
    """Open items by source priority, minus those the last pass runbook parked as RUNTIME or DÉCISION.
    The identifier may sit in the title column (nabla-compose ranks: `| 1 | H17 — Backstage V2 |`)."""
    items = [dict(i, source=s) for s in sources if (clone / s).is_file()
             for i in open_items((clone / s).read_text(encoding="utf-8", errors="replace"))]
    books = sorted(clone.glob("docs/runbooks/*roadmap*.md"))
    parked = set()
    for line in books[-1].read_text(encoding="utf-8", errors="replace").splitlines() if books else []:
        if line.startswith("|") and re.search(r"RUNTIME|DÉCISION", line):
            parked |= item_ids(line.split("|")[1])
    todo = git(clone, "grep", "-nE", r"\b(TODO|FIXME)\b", "--", "*.py", "*.ts", "*.tsx", "*.mjs", "*.js", "*.sh")[1]
    return {"open": items, "next": next((i for i in items if not item_ids(f"{i['id']} {i['title'][:30]}") & parked), None),
            "parked": sorted(parked), "runbook": str(books[-1].relative_to(clone)) if books else None,
            "todo": [line[:160] for line in todo.splitlines()[:3]]}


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


def test_status(clone, node):
    if not node or not (clone / "uv.lock").exists() or not (clone / node.split("::")[0]).exists():
        return "NON_VÉRIFIÉ"
    code, _ = run(["uv", "run", "--frozen", "pytest", "-q", node], clone, TEST_TIMEOUT)
    return "VERT" if code == 0 else "NOT_RUN (délai)" if code == 124 else "ROUGE"


def gate(repo, root, clone, tdir, sha, phase):
    cmd = REPOS[repo][0]
    log = root / "gate.log"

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
    if code and venv.is_symlink() and "Failed to spawn" in log.read_text(encoding="utf-8", errors="replace"):
        venv.unlink()  # the persistent env is broken, not the code: uv builds a local one
        notes.append("ENV_CASSÉ : lien .venv retiré, porte relancée une fois")
        code = once()
    if code == 124:
        notes.append(f"délai de {GATE_TIMEOUT} s dépassé")
    out = log.read_text(encoding="utf-8", errors="replace")
    lines = [line for line in out.splitlines() if line.strip() and not line.startswith(("gate_start=", "gate_exit="))]
    status = "PASS" if code == 0 else "FAIL"
    if code == 0 and re.search(r"\bfiles=0\b", out):
        status = "NOT_RUN"  # nabla-compose `just offline` before any change: nothing checked
    result = {"status": status, "exit": code, "line": lines[-1][:200] if lines else "", "notes": notes, "tests": {}}
    text = [f"Porte : {status} (`{cmd}`, HEAD {sha[:7]}) : {result['line']}", *notes]
    if status == "FAIL":
        first = next((line for line in lines if re.search(r"(?i)\berror\b|\bfailed\b|not ok|✖", line)), "")
        text.append(f"ERREUR : {first[:220] or 'voir gate.log'} (journal complet : gate.log)")
    st = load(tdir / "state.json") or {}
    if git(clone, "branch", "--show-current")[1].strip() == st.get("branch"):
        for t in [t for c in st.get("ci") or [] for t in c["tests"]][:3]:
            phase(f"test rouge de master {t['node'] or t['line']}")
            key = t["node"] or t["line"]
            result["tests"][key] = test_status(clone, t["node"])
            text.append(f"TEST_ROUGE `{key}` : {result['tests'][key]} sur la branche")
    result["text"] = "\n".join(text)
    return result


def check_head(repo, root, clone, tdir):
    dirty = git(clone, "status", "--porcelain", "--untracked-files=no")[1].strip()
    if dirty:
        return {"status": "NOT_RUN", "text": "ARBRE_NON_COMMITÉ : commit d'abord tes changements, puis relance "
                                             f"`/home/coder/bin/pass-triage check {repo}`.\n{dirty}"}
    sha = git(clone, "rev-parse", "HEAD")[1].strip()
    return job(tdir / f"check-{sha}.json", lambda phase: gate(repo, root, clone, tdir, sha, phase))


def pr_fix(repo, p, today, branch):
    """Commands that move to the branch fixing PR p and publish the fix, never on p's own branch."""
    if p["head"].startswith("openclaw/"):
        switch = f"git fetch origin {p['head']} {p['base']} && git switch {p['head']}"
        publish = "git push origin HEAD"
    else:
        switch = (f"git fetch origin {p['head']} {p['base']} && "
                  f"git switch -c openclaw/fix-pr-{p['number']}-{today} origin/{p['head']}")
        publish = (f"git push -u origin HEAD && gh pr create --draft --base {p['head']} "
                   f"--title \"fix(pr-{p['number']}): <correction>\" --body \"<cause et correctif>\"")
    after = (f"commit, `/home/coder/bin/pass-triage check {repo}` jusqu'à PASS, `cd {repo} && {publish}`, "
             f"puis reviens sur ta branche : `cd {repo} && git switch {branch}`.")
    return switch, after


def choose_item(repo, st, chk):
    """The one item the pass treats first, in the owner's order: gate, red master test, PRs, CI, roadmap."""
    check_cmd = f"`/home/coder/bin/pass-triage check {repo}`"
    if st["merge"] == "CONFLIT":
        return (f"CONFLIT_BRANCHE : `cd {repo} && git merge origin/master`, résous chaque conflit, "
                f"`git add <fichiers>` et `git commit --no-edit`, puis {check_cmd}.")
    if chk.get("status") == "FAIL":
        return ("PORTE : la porte hors ligne est rouge. Lis la ligne ERREUR (sinon `gate.log`), fais le plus petit "
                f"changement qui la corrige, commit, puis {check_cmd} jusqu'à PASS.")
    red = [k for k, v in chk.get("tests", {}).items() if v != "VERT"]
    if red:
        repro = (f"`cd {repo} && timeout 110 uv run --frozen pytest -q {red[0]}`" if "::" in red[0]
                 else "le journal du job CI rouge")
        return (f"TEST_ROUGE : `{red[0]}` échoue sur master. Reproduis-le avec {repro}, corrige-le (jamais de "
                f"skip ni de test retiré), commit, puis {check_cmd} jusqu'à VERT. Il va dans Commits, "
                "jamais dans Propositions.")
    prs = st.get("prs") or []
    for state in ("CONFLIT", "CHECK_ROUGE", "BEHIND"):
        for p in prs:
            if p["state"] != state:
                continue
            if p["head"] == st["branch"]:
                return (f"PR_CHECK_ROUGE #{p['number']} (ta PR de passe) : `cd {repo} && gh run view {p['run']} "
                        f"--log-failed | tail -n 60`, corrige sur ta branche, commit, puis {check_cmd}.")
            switch, after = pr_fix(repo, p, st["today"], st["branch"])
            if state == "CONFLIT":
                return (f"PR_CONFLIT #{p['number']} ({p['title']}) : `cd {repo} && {switch} && git merge "
                        f"origin/{p['base']}`, résous chaque conflit, {after}")
            if state == "CHECK_ROUGE":
                return (f"PR_CHECK_ROUGE #{p['number']} ({p['title']}, check {p['check']}) : `cd {repo} && "
                        f"{switch}`, lis `gh run view {p['run']} --log-failed | tail -n 60`, corrige, {after}")
            return (f"PR_BEHIND #{p['number']} ({p['title']}) : `cd {repo} && {switch} && git merge --no-edit "
                    f"origin/{p['base']}`, {after}")
    for c in st.get("ci") or []:
        if c["cause"] == "CODE":
            return (f"CI_ROUGE : `{c['workflow']}` est rouge sur master (run {c['run']}) : "
                    f"{(c['errors'] or ['voir gh run view --log-failed'])[0]}. Corrige la cause sur ta branche, avec "
                    f"un test qui l'empêche de revenir, commit, puis {check_cmd}.")
    rec = st["reconciliation"]
    if rec["status"] == "FAIL":
        return "ROADMAP : aucune source de roadmap dans le clone : étape 4 en FAIL, note-le au compte rendu."
    first = f"réconcilie d'abord `{rec['sources'][0]}` avec master (étape 4), puis " if rec["status"] == "à faire" else ""
    rm = st.get("roadmap") or {}
    if rm.get("next"):
        target = f"traite l'item `{rm['next']['id']}` ({rm['next']['title']}, `{rm['next']['source']}`)"
    elif rm.get("todo"):
        target = f"traite le `TODO` `{rm['todo'][0]}`"
    else:
        target = f"implémente le premier item CODE de {', '.join(rec['sources'])}"
    # 05/12 14:47: gpt-4.1 picked H05 itself, "verified" it and committed nothing.
    return (f"ROADMAP : {first}{target}. Classe-le (étape 4) : `CODE`, implémente-le ; `RUNTIME` ou `DÉCISION`, "
            "implémente sa part code (test de contrat, script de réception, validation hors ligne) et parque le "
            f"reste. Le but est un commit de code (script, test, correctif) : une doc seule ne compte pas. Commit, puis {check_cmd}.")


def ci_line(ci, tests=None):
    if ci is None:
        return "UNVERIFIED (gh run list a échoué)"
    if not ci:
        return "verte"
    parts = []
    for c in ci:
        state = ", ".join(f"{t['node'] or 'test'} {tests.get(t['node'] or t['line'], '?')} sur la branche"
                          for t in c["tests"]) if tests else ""
        parts.append(f"{c['workflow']} ({c['cause']}{', ' + state if state else ''}, run {c['run']})")
    return "rouge : " + " ; ".join(parts)


def triage(repo, root, clone, tdir, phase):
    phase("clone")
    if not (clone / ".git").exists():
        code, out = run([CLONE_REPO, repo], root, 600)
        if code or not (clone / ".git").exists():
            return {"text": f"AUTOMATION_FAILED : clone-repo {repo} a échoué (code {code}) : {out.strip()[-300:]}"}
    st = {"repo": repo, "started": int(time.time()), "today": time.strftime("%Y%m%d")}
    phase("branche de passe")
    st.update(prepare_branch(clone, st["today"]))
    if "error" in st:
        return {"text": f"AUTOMATION_FAILED : {st['error']}"}
    phase("PR ouvertes et CI de master")
    prs = gh_json(clone, "pr", "list", "--state", "open", "--limit", "30", "--json",
                  "number,title,headRefName,baseRefName,isCrossRepository,mergeable,mergeStateStatus,statusCheckRollup")
    st["prs"] = None if prs is None else classify_prs(prs, st["branch"])
    st["ci"] = master_ci(clone)
    st["reconciliation"] = reconciliation(clone, REPOS[repo][1])
    st["roadmap"] = roadmap(clone, REPOS[repo][1])
    st["services"] = services(root)
    save(tdir / "state.json", st)
    phase("porte hors ligne (gate.log)")
    chk = check_head(repo, root, clone, tdir)
    svc = st["services"]
    alerts = "UNVERIFIED" if svc["alerts"] is None else ", ".join(svc["alerts"]) or "aucune"
    prs_line = ("UNVERIFIED" if st["prs"] is None else
                " ; ".join(f"#{p['number']} {p['state']}" for p in st["prs"]) or "aucune")
    rec = st["reconciliation"]
    return {"text": "\n".join([
        f"TRIAGE {repo} {time.strftime('%F %R')}",
        f"Branche : {st['branch']} ({st['pr'] or 'pas encore de PR'}) ; {st['merge']}",
        f"Services : {svc['health']} ; alertes firing : {alerts} ; budget : {svc['budget']}",
        chk["text"],
        f"CI master : {ci_line(st['ci'], chk.get('tests'))}",
        f"PR ouvertes : {prs_line}",
        f"Réconciliation : {rec['status']} ({rec['line']})",
        "Roadmap : {} items ouverts ; suivants : {}{}".format(
            len(st["roadmap"]["open"]), " ; ".join(f"{i['id']} ({i['title'][:40]})" for i in st["roadmap"]["open"][:5]) or "aucun",
            f" ; parqués dans {st['roadmap']['runbook']} : {', '.join(st['roadmap']['parked'])}" if st["roadmap"]["parked"] else ""),
        "Cibles code (TODO/FIXME) : " + (" ; ".join(st["roadmap"]["todo"]) or "aucune"),
        f"ITEM : {choose_item(repo, st, chk)}",
        f"Ensuite : étapes 3 et 4 de la skill si le temps le permet, puis `/home/coder/bin/pass-triage report {repo}`.",
    ])}


def report(repo):
    root, clone, tdir = where(repo)
    st = load(tdir / "state.json")
    if not st:
        return f"AUTOMATION_FAILED : aucun triage, lance d'abord `/home/coder/bin/pass-triage start {repo}`."
    branch, start_cmd = st["branch"], f"/home/coder/bin/pass-triage check {repo}"
    since = time.strftime("%Y-%m-%d %H:%M:%S %z", time.localtime(st["started"]))
    log = git(clone, "log", "--no-merges", f"--since={since}", "--format=%h %s", "--branches=openclaw/*")[1]
    commits = [line for line in log.splitlines() if line]
    code_commits = [c for c in commits if not c.partition(" ")[2].startswith("docs(roadmap)")]
    reconciled = any(c.partition(" ")[2].startswith("docs(roadmap)") and "reconcil" in c for c in commits)
    local = git(clone, "for-each-ref", "--format=%(refname:short)", "refs/heads/openclaw/")[1].split()
    touched = [b for b in local if git(clone, "log", "-1", "--no-merges", f"--since={since}", "--format=%h", b)[1].strip()]
    gates, unpushed = {}, []
    for b in dict.fromkeys([branch, *touched]):
        sha = git(clone, "rev-parse", b)[1].strip()
        gates[b] = (load(tdir / f"check-{sha}.json") or {}).get("result") or {}
        upstream = f"origin/{b}" if git(clone, "rev-parse", "-q", "--verify", f"refs/remotes/origin/{b}")[0] == 0 else "origin/master"
        ahead = git(clone, "rev-list", "--count", f"{upstream}..{b}")[1].strip()
        if ahead.isdigit() and int(ahead):
            unpushed.append(b)
    main = gates[branch]
    tests = main.get("tests", {})
    icon_why = [] if code_commits else ["aucun commit de code dans cette passe"]
    for b in touched:
        if gates[b].get("status") != "PASS":
            icon_why.append(f"porte {gates[b].get('status') or 'non relancée après le dernier commit'} sur {b} "
                            f"(lance `{start_cmd}` sur cette branche)")
    icon_why += [f"test rouge de master non corrigé sur la branche : {k}" for k, v in tests.items() if v != "VERT"]
    if st["merge"] == "CONFLIT" and git(clone, "merge-base", "--is-ancestor", "origin/master", branch)[0]:
        icon_why.append("conflit avec master non résolu")
    reply_why = [f"{len(commits)} commit(s) dans cette passe"] if commits else []
    reply_why += [f"commits non poussés sur {b}" for b in unpushed]
    if main.get("status") == "FAIL":
        reply_why.append("porte rouge")
    if st["ci"] is None or st["ci"]:
        reply_why.append("CI de master rouge ou non vérifiée")
    if st["prs"] is None:
        reply_why.append("PR ouvertes non vérifiées")
    reply_why += [f"PR #{p['number']} {p['state']}" for p in st["prs"] or [] if p["state"] in TO_FIX]
    if st["reconciliation"]["status"] == "à faire" and not reconciled:
        reply_why.append("réconciliation du jour non faite")
    if st["reconciliation"]["status"] == "FAIL":
        reply_why.append("aucune source de roadmap")
    icon = "⚠️" if icon_why else "✅"
    pr = gh_json(clone, "pr", "list", "--head", branch, "--state", "open", "--json", "url") or []
    pr_line = (pr[0]["url"] if pr else "aucun commit, aucune PR" if not unpushed and branch not in touched
               else f"à créer : `cd {repo} && gh pr create --draft --base master --title \"<type>(<portée>): "
                    "<changement principal>\" --body-file ../pr-body.md`")
    blockers = [f"{c['cause']} : {c['workflow']} : " + (c["errors"][0] if c["errors"] else f"run {c['run']}")
                for c in st["ci"] or [] if c["cause"] in ("RUNTIME", "DÉCISION_PERMISSION", "DÉCISION_WORKFLOW")]
    out = [f"Icône : {icon}" + (f" ({' ; '.join(icon_why)})" if icon_why else ""),
           "NO_REPLY : " + (f"interdit ({' ; '.join(reply_why)})" if reply_why
                            else "permis : ta réponse finale est exactement NO_REPLY, sans autre texte")]
    if not commits and not unpushed:
        out.append("PUBLICATION : aucune, ni push, ni `gh pr create`, ni `gh pr edit` (aucun commit dans cette passe).")
    if unpushed:
        out.append("AVANT LE COMPTE RENDU : pousse " + " et ".join(f"`cd {repo} && git push -u origin {b}`" for b in unpushed)
                   + ", crée ou mets à jour la PR (`--body-file ../pr-body.md`), puis relance cette commande.")
    out += ["--- compte rendu : recopie ces lignes, remplace les <…>, retire les lignes sans objet ---",
            f"{icon} {repo} : <ce que la passe a livré, en une phrase>",
            f"PR : {pr_line}",
            f"Porte : {main.get('status') or 'NOT_RUN'} (`{REPOS[repo][0]}`) : {main.get('line', '')}",
            f"CI master : {ci_line(st['ci'], tests)}",
            "Commits : " + (" ; ".join(commits) or "aucun"),
            "PR ouvertes : " + (" ; ".join(f"#{p['number']} {p['state']} → <action>" for p in st["prs"] or []
                                           if p["state"] != "OK") or "<sans objet : retire la ligne>"),
            f"Roadmap : {len((st.get('roadmap') or {}).get('open', []))} items ouverts ; traités : <identifiants> ; réconciliation "
            + ("faite" if reconciled else "déjà du jour" if st["reconciliation"]["status"] == "déjà du jour" else "NOT_RUN"),
            "Propositions :", "1. <fichier:ligne> : <amélioration> (<preuve de cette passe>, <effort>)", "2. …", "3. …",
            "Blocages : " + (" ; ".join(blockers + main.get("notes", [])) or "<n> RUNTIME, <n> DÉCISION ; principal : <…>"),
            "Questions :", "1. <arbitrage d'un item DÉCISION>"]
    return "\n".join(out)


def main(argv):
    if len(argv) != 3 or argv[1] not in ("start", "check", "report"):
        print("usage: pass-triage start|check|report <repo>", file=sys.stderr)
        return 2
    repo = argv[2].removesuffix(".git").rsplit("/", 1)[-1]
    if repo not in REPOS:
        print(f"pass-triage: {repo} is not an agent repository", file=sys.stderr)
        return 2
    root, clone, tdir = where(repo)
    if argv[1] == "start":
        print(job(tdir / "start.json", lambda phase: triage(repo, root, clone, tdir, phase))["text"])
    elif argv[1] == "check":
        print(check_head(repo, root, clone, tdir)["text"])
    else:
        print(report(repo))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
