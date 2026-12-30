"""Offline local worktree tests: Git and fake GH, no LAN or HOME access."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/coder/devbox-pass-triage.py"


class LocalFlow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.src = self.root / "source"
        self.src.mkdir()
        self.origin = self.root / "origin.git"
        self.clone = self.root / "explicit-worktree"
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.data = self.root / "gh.json"
        self.url = self.root / "url"
        self.url.write_text("https://github.com/AlbanAndrieu/dotfiles.git")
        config = self.root / "gitconfig"
        config.touch()
        self.env = {**os.environ, "PASS_TRIAGE_STATE": str(self.root / "state"), "GIT_CONFIG_GLOBAL": str(config), "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_AUTHOR_NAME": "fixture", "GIT_AUTHOR_EMAIL": "test@example.invalid",
                    "GIT_COMMITTER_NAME": "fixture", "GIT_COMMITTER_EMAIL": "test@example.invalid",
                    "PASS_TRIAGE_WAIT": "0.2", "FAKE_GH": str(self.data), "FAKE_URL": str(self.url),
                    "REAL_GIT": shutil.which("git"), "PATH": str(self.bin) + ":" + os.environ["PATH"],
                    "PASS_TRIAGE_PROMETHEUS": "http://127.0.0.1:9", "PASS_TRIAGE_GATUS": "http://127.0.0.1:9"}
        self.write_bin("git", '#!/bin/sh\nif [ "$*" = "remote get-url origin" ]; then cat "$FAKE_URL"; else exec "$REAL_GIT" "$@"; fi\n')
        self.write_bin("gh", """#!/usr/bin/env python3
import json, os, sys
d = json.load(open(os.environ["FAKE_GH"]))
a = sys.argv[1:]
if a[:2] == ["pr", "list"]: print(json.dumps(d["prs"]))
elif a[:2] == ["run", "list"]: print(json.dumps(d["runs"]))
else: sys.exit(1)
""")
        self.git(self.src, "init", "-q", "-b", "main")
        (self.src / "docs").mkdir()
        (self.src / "docs/roadmap-workstation.md").write_text(
            "| ID | Travail | Statut |\n|---|---|---|\n| W1 | Improve tests | CODED |\n")
        (self.src / "scripts").mkdir()
        (self.src / "scripts/check-agent-instructions.py").write_text("print('PASS fixture')\n")
        (self.src / ".claude/hooks").mkdir(parents=True)
        (self.src / ".claude/hooks/test-guards.sh").write_text("exit 0\n")
        self.git(self.src, "add", ".")
        self.git(self.src, "commit", "-qm", "fixture")
        self.sha = self.git(self.src, "rev-parse", "HEAD")
        self.git(self.root, "clone", "-q", "--bare", str(self.src), str(self.origin))
        self.git(self.root, "clone", "-q", str(self.origin), str(self.clone))
        self.git(self.clone, "switch", "-q", "-c", "feat/fixture")
        self.gh()

    def write_bin(self, name, content):
        path = self.bin / name
        path.write_text(content)
        path.chmod(0o755)

    def git(self, cwd, *args):
        return subprocess.check_output([self.env["REAL_GIT"], *args], cwd=cwd,
                                       env=self.env, text=True, stderr=subprocess.PIPE).strip()

    def gh(self, prs=(), conclusion="success"):
        self.data.write_text(json.dumps({"prs": list(prs), "runs": [{"workflowName": "CI",
            "status": "completed", "conclusion": conclusion, "databaseId": 1, "headSha": self.sha}]}))

    def tool(self, action, root=None):
        p = subprocess.run([sys.executable, str(SCRIPT), action, "--root", str(root or self.clone)],
                           cwd=self.root, env=self.env, text=True, capture_output=True, timeout=20)
        return p.stdout + p.stderr

    def test_explicit_root_main_profile_and_private_cache(self):
        start = self.tool("start")
        self.assertIn("TRIAGE dotfiles local", start)
        self.assertIn("Runtime : NOT_RUN", start)
        self.assertIn("Porte : PASS", start)
        self.assertIn(str(self.clone), start)
        self.assertEqual(self.git(self.clone, "branch", "--show-current"), "feat/fixture")
        self.assertEqual(self.git(self.clone, "status", "--porcelain"), "")
        cache = list((self.clone / ".git/pass-triage-local").glob("*/check-*.json"))
        self.assertEqual(len(cache), 1)
        self.assertEqual(cache[0].stat().st_mode & 0o777, 0o600)
        self.assertIn("CI main : verte", self.tool("report"))
        report = self.tool("report")
        self.assertIn("NO_REPLY : interdit", report)
        self.assertNotIn("PUBLICATION_AUTORISÉE", report)
        self.assertIn("DEPLOYED : NOT_RUN", report)

    def test_home_and_unapproved_origin_are_not_scanned_or_echoed(self):
        self.assertIn("ROOT_ABSOLUE_REQUISE", self.tool("start", "relative"))
        self.env["HOME"] = str(self.root)
        self.assertIn("HOME_LIVE_INTERDIT", self.tool("start", self.root))
        self.url.write_text("https://secret-marker@enterprise.example/org/job.git")
        out = self.tool("start")
        self.assertIn("ORIGIN_PERSONNEL_NON_AUTORISE", out)
        self.assertNotIn("secret-marker", out)
        self.assertFalse((self.clone / ".git/pass-triage-local").exists())

    def test_dirty_and_default_branch_refused(self):
        self.git(self.clone, "switch", "-q", "main")
        self.assertIn("BRANCHE_PROTEGEE", self.tool("start"))
        self.git(self.clone, "switch", "-q", "feat/fixture")
        (self.clone / "untracked").write_text("local")
        self.assertIn("ARBRE_NON_COMMITÉ", self.tool("start"))

    def test_existing_unrelated_pr_does_not_block_the_pass(self):
        # 23/12 (propriétaire) : une décision ne bloque plus ; la PR reste dans l'inventaire du triage.
        self.gh([{"number": 12, "headRefName": "feat/other", "isDraft": True}])
        self.assertNotIn("PR_SELECTION", self.tool("start"))
        self.assertEqual(self.git(self.clone, "branch", "--show-current"), "feat/fixture")

    def test_collect_local_workstation_without_granting_devbox_scope(self):
        self.url.write_text("git@github.com:AlbanAndrieu/ansible-workstation.git")
        self.write_bin("mise", '#!/bin/sh\n[ "$AGENT_EXECUTION_MODE" = offline ] || exit 3\necho PASS\n')
        self.git(self.src, "branch", "master")
        self.git(self.src, "push", str(self.origin), "master")
        self.git(self.clone, "fetch", "-q", "origin", "master:refs/remotes/origin/master")
        self.assertIn("TRIAGE ansible-workstation local", self.tool("start"))
        p = subprocess.run([sys.executable, str(SCRIPT), "start", "ansible-workstation"],
                           cwd=self.root, env=self.env, capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)
        self.assertIn("not an agent repository", p.stderr)

    def test_skipped_secret_scanner_is_not_full_gate_pass(self):
        (self.clone / ".claude/hooks/test-guards.sh").write_text(
            "echo 'SKIP scan-output-for-secrets.sh: betterleaks not installed'\n")
        self.git(self.clone, "commit", "-qam", "fixture skip scanner")
        self.git(self.clone, "push", "origin", "HEAD:main")
        self.git(self.clone, "fetch", "-q", "origin", "main")
        self.sha = self.git(self.clone, "rev-parse", "HEAD")
        self.gh()
        self.assertIn("Porte : NOT_RUN", self.tool("start"))
        self.assertIn("État tests : NOT_RUN", self.tool("report"))

    def test_local_red_ci_is_not_silent(self):
        self.gh(conclusion="failure")
        self.assertIn("ITEM : CI_ROUGE", self.tool("start"))
        report = self.tool("report")
        self.assertIn("Icône : ⚠️", report)
        self.assertIn("NO_REPLY : interdit", report)

    def test_check_new_committed_sha_without_mutating_home(self):
        self.assertIn("Porte : PASS", self.tool("start"))
        (self.clone / "scripts/check-agent-instructions.py").write_text("print('PASS new')\n")
        self.git(self.clone, "commit", "-qam", "test update")
        self.assertIn("BLOCAGE_CACHE", self.tool("start"))
        self.assertIn("Porte : PASS", self.tool("check"))
        report = self.tool("report")
        self.assertIn("État tests : TESTED", report)
        self.assertIn("État code : CODED", report)
        self.assertNotIn("PUBLICATION_AUTORISÉE", report)

    def test_push_opt_in_publishes_without_runtime_acceptance(self):
        # PASS_TRIAGE_PUSH=1 (opt-in) : porte verte sur le SHA commité, runtime NOT_RUN.
        self.env["PASS_TRIAGE_PUSH"] = "1"
        self.tool("start")
        (self.clone / "scripts/check-agent-instructions.py").write_text("print('PASS new')\n")
        self.git(self.clone, "commit", "-qam", "test update")
        self.assertIn("Porte : PASS", self.tool("check"))
        report = self.tool("report")
        self.assertIn("DEPLOYED : NOT_RUN", report)
        self.assertIn(f"PUBLICATION_AUTORISÉE : cd {self.clone} && git-agent-push -u origin feat/fixture", report)
        self.assertNotIn("aucun push automatique", report)


if __name__ == "__main__":
    unittest.main()
