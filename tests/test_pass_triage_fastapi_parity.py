"""Cross-repo receipt comparison, opt-in with a clean FastAPI clone.

FASTAPI_PARITY_ROOT=/absolute/clone python3 -m unittest discover -s tests \
    -p test_pass_triage_fastapi_parity.py -v

Uses the actual committed plugin and native CLI, but fake gh/just, local
Git origin and stub L2/L3: never claims execution of real FastAPI gates.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

import test_pass_triage_local as fixtures

ROOT = os.environ.get("FASTAPI_PARITY_ROOT")
ADAPTER = "scripts/agent_plugins/fastapi_roadmap.py"
NATIVE = "scripts/agent-pass-triage.py"
CLAIMS = "scripts/agent_pass_claims.py"
ROADMAP = "docs/engineering-roadmap.md"
PLUGIN = "fastapi-roadmap-v1"


@unittest.skipUnless(ROOT, "FASTAPI_PARITY_ROOT not provided")
class CrossRepoParity(unittest.TestCase):
    def setUp(self):
        source = Path(ROOT)
        self.assertTrue(source.is_absolute())
        def git_read(*args):
            return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=source)
        self.assertEqual(Path(git_read("rev-parse", "--show-toplevel").decode().strip()), source.resolve())
        self.assertEqual(git_read("status", "--porcelain"), b"")
        self.f = f = fixtures.LocalFlow("test_explicit_root_main_profile_and_private_cache")
        f.setUp()
        self.addCleanup(f.doCleanups)
        f.url.write_text("https://github.com/AlbanAndrieu/fastapi-sample.git")
        # Le CLI natif écarte 24 h un item déjà proposé : chaque test le relit plusieurs fois.
        f.env["AGENT_PASS_UNCHANGED_HOURS"] = "0"
        f.env["AGENT_PASS_CLAIM_DIR"] = str(f.root / "claims")
        f.env["AGENT_PASS_OWNER"] = "parity-fixture"
        for path in (ADAPTER, NATIVE, CLAIMS, ROADMAP):
            dest = f.clone / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(git_read("show", "HEAD:" + path))
        for name in ("agent-quality-gate.sh", "agent-publish.sh"):
            (f.clone / "scripts" / name).write_text("exit 0\n")
        (f.clone / "docs/homelab-security-roadmap.md").write_text("# Fixture\n")
        f.write_bin("just", "#!/bin/sh\necho PASS fixture\n")
        f.write_bin("gh", """#!/usr/bin/env python3
import json, os, sys
d = json.load(open(os.environ["FAKE_GH"]))
a = sys.argv[1:3]
if a == ["pr", "list"]: print(json.dumps(d["prs"]))
elif a == ["run", "list"]: print(json.dumps(d["runs"]))
elif a == ["pr", "checks"]: print(json.dumps(d["checks"]))
else: sys.exit(1)
""")

    def commit_base(self):
        f = self.f
        f.git(f.clone, "add", ".")
        f.git(f.clone, "commit", "-qm", "parity baseline")
        f.git(f.clone, "push", "-q", "origin", "HEAD:master")
        f.git(f.clone, "fetch", "-q", "origin", "master")
        f.sha = f.git(f.clone, "rev-parse", "HEAD")

    def evidence(self, *, workflows=("Master red remediation",), conclusion="success", pr=False, red=False):
        f = self.f
        prs = []
        if pr:
            f.git(f.clone, "commit", "--allow-empty", "-qm", "parity Draft")
            f.git(f.clone, "push", "-q", "origin", "HEAD:feat/fixture")
            prs = [{"number": 42, "headRefName": "feat/fixture",
                    "headRefOid": f.git(f.clone, "rev-parse", "HEAD"),
                    "baseRefName": "master", "isDraft": True,
                    "url": "https://example.invalid/pr/42",
                    "statusCheckRollup": [{"conclusion": "FAILURE" if red else "SUCCESS"}]}]
        f.data.write_text(json.dumps({"prs": prs, "runs": [
            {"workflowName": name, "status": "completed", "conclusion": conclusion,
             "databaseId": i + 1, "headSha": f.sha} for i, name in enumerate(workflows)],
            "checks": [{"name": "tests", "bucket": "fail" if red else "pass"}]}))

    def native(self, *args):
        f = self.f
        return subprocess.run([sys.executable, str(f.clone / NATIVE), *args],
                              cwd=f.clone, env=f.env, text=True, capture_output=True, timeout=20).stdout

    def common(self, action):
        f = self.f
        p = subprocess.run([sys.executable, str(fixtures.SCRIPT), action, "--root", str(f.clone), "--plugin", PLUGIN],
                           cwd=f.root, env=f.env, text=True, capture_output=True, timeout=20)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def assert_selection(self, native, common):
        self.assertIn("ITEM=" + native, self.native("start"))
        result = self.common("start")
        self.assertIn("ITEM : " + common, result)
        self.assertEqual(sum(line.startswith("ITEM :") for line in result.splitlines()), 1)
        self.assertIn("NO_REPLY : interdit", self.common("report"))

    def test_actual_roadmap(self):
        # Reproduire le backlog réellement committé, y compris les sous-tâches.
        source = Path(ROOT)
        tasks = subprocess.check_output(
            ["git", "ls-files", "openspec/changes/*/tasks.md"], cwd=source, text=True,
        ).splitlines()
        for path in ["openspec/README.md", *tasks]:
            dest = self.f.clone / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(subprocess.check_output(["git", "show", "HEAD:" + path], cwd=source))
        self.commit_base()
        self.evidence()
        output = self.native("start")
        item = next(line for line in output.splitlines() if line.startswith("ITEM="))[5:]
        if item == "CODE":
            task = next(line for line in output.splitlines() if line.startswith("TACHE="))
            path, label = task.removeprefix("TACHE=").split(" : ", 1)
            change = Path(path).parent.name
            number = label.split(" ", 1)[0]
            self.assert_selection("CODE", f"CODE : `{change} {number}`")
        else:
            self.assertEqual(item, "IMPROVEMENT")
            self.assert_selection("IMPROVEMENT", "AMÉLIORATION : aucune tâche OpenSpec")

    def test_free_openspec_code_task_comes_first(self):
        change = self.f.clone / "openspec/changes/auth-h16"
        change.mkdir(parents=True)
        (change / "tasks.md").write_text(
            "- [x] 1.1 [CODE] Fait\n- [ ] 1.2 Recette runtime\n"
            "  - [ ] 1.2a [OWNER] Attendre\n  - [ ] 1.2b [CODE] Tester le refus\n",
        )
        (self.f.clone / "openspec/README.md").write_text("| H16 | [b](changes/auth-h16/tasks.md) |\n")
        self.commit_base()
        self.evidence()
        self.assertIn("TACHE=openspec/changes/auth-h16/tasks.md : 1.2b Tester le refus", self.native("start"))
        self.assert_selection("CODE", "CODE : `auth-h16 1.2b`")

    def test_accepted_h05_does_not_schedule_h17_runtime(self):
        (self.f.clone / ROADMAP).write_text("## P0 — Priorités\n| H05 | ACCEPTED | preuve |\n| H17 | CODED | preuve |\n")
        self.commit_base()
        self.evidence()
        self.assert_selection("IMPROVEMENT", "AMÉLIORATION : aucune tâche OpenSpec")

    def test_negated_acceptance_does_not_schedule_h05_runtime(self):
        (self.f.clone / ROADMAP).write_text("## P0 — Priorités\n| H05 | NOT ACCEPTED | preuve |\n| H17 | CODED | preuve |\n")
        self.commit_base()
        self.evidence()
        self.assert_selection("IMPROVEMENT", "AMÉLIORATION : aucune tâche OpenSpec")

    def test_missing_required_master(self):
        self.commit_base()
        self.evidence(workflows=("Semantic Release",))
        self.assert_selection("MASTER_EVIDENCE", "CI_NON_VÉRIFIÉE")
        self.assertNotIn("CI master : verte", self.common("report"))

    def test_red_master(self):
        self.commit_base()
        self.evidence(conclusion="failure")
        self.assert_selection("MASTER_RED", "CI_ROUGE")

    def test_current_draft(self):
        self.commit_base()
        self.evidence(pr=True)
        self.assert_selection("PR_GATE", "PR_GATE #42")
        for gate in ("l1", "l2", "l3"):
            self.assertIn("STATE=PASS", self.native("check", "--gate", gate, "--wait", "5"))
        self.assertIn("TESTED=TESTED", self.native("report"))
        report = self.common("report")
        self.assertIn("État tests : TESTED", report)
        self.assertIn("Qualité L2 : PASS", report)
        self.assertIn("Publication L3 : PASS", report)

    def test_red_draft(self):
        self.commit_base()
        self.evidence(pr=True, red=True)
        self.assert_selection("PR_CI_RED", "PR_CHECK_ROUGE #42")
        self.assertNotIn("✅", self.native("report"))
        self.assertIn("Icône : ⚠️", self.common("report"))
