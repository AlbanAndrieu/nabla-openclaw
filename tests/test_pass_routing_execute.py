"""Hermetic PT-01/R2 publisher/worker evidence tests; no real service or token."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/coder/pass-routing-execute.py"
SPEC = importlib.util.spec_from_file_location("pass_route_execute", SCRIPT)
route = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(route)


class Evidence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "-q", "-b", "master")
        self.git("config", "user.name", "fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.tasks = "openspec/changes/routing/tasks.md"
        self.write(self.tasks, "- [ ] 1.1 [DOC] [PATHS:docs/report.md] entretien\n- [ ] 1.2 recette\n")
        self.write("docs/report.md", "old wording  \n")
        self.write("app.py", "x = 1\n")
        self.write("AGENTS.md", "policy\n")
        self.base = self.commit("base")
        self.plan = {"repo": "nabla-openclaw", "type": "DOC", "lane": "maintenance", "kind": "TASK",
                     "key": "routing-1-1", "number": "1.1", "source": self.tasks,
                     "paths": ["docs/report.md"], "base_sha": self.base, "base": "master",
                     "branch": "openhands/routing-1-1", "model": "litellm_proxy/gpt-4.1-code"}

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args], text=True).strip()

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data)

    def commit(self, msg):
        self.git("add", ".")
        self.git("commit", "-qm", msg)
        return self.git("rev-parse", "HEAD")

    def close_task(self):
        p = self.root / self.tasks
        p.write_text(p.read_text().replace("[ ] 1.1", "[x] 1.1"))

    def test_doc_diff_is_narrow_and_never_functional_delivery(self):
        self.close_task()
        self.write("docs/report.md", "better wording\n")
        head = self.commit("docs")
        self.assertFalse(route.verify_diff(self.root, self.plan, head))
        self.write("app.py", "x = 2\n")
        with self.assertRaisesRegex(route.Refused, "DOC_DIFF_HORS_SCOPE"):
            route.verify_diff(self.root, self.plan, self.commit("outside"))

    def test_doc_cannot_modify_evidence_or_unrelated_checkbox(self):
        self.close_task()
        self.write("docs/report.md", "ACCEPTED\n")
        with self.assertRaisesRegex(route.Refused, "DOC_PREUVE_A_VERIFIER"):
            route.verify_diff(self.root, self.plan, self.commit("false evidence"))
        self.write("docs/report.md", "better wording\n")
        self.write(self.tasks, (self.root / self.tasks).read_text().replace("[ ] 1.2", "[x] 1.2"))
        with self.assertRaisesRegex(route.Refused, "DOC_TACHE_NON_PROUVEE"):
            route.verify_diff(self.root, self.plan, self.commit("extra closure"))

    def test_code_docs_only_cannot_count_and_task_must_close(self):
        p = dict(self.plan, type="CODE", lane="delivery", model="litellm_proxy/gpt-6-astra")
        self.write("docs/report.md", "better wording\n")
        with self.assertRaisesRegex(route.Refused, "CODE_DIFF_ABSENT"):
            route.verify_diff(self.root, p, self.commit("only docs"))
        self.write("app.py", "x = 2\n")
        with self.assertRaisesRegex(route.Refused, "CODE_TACHE_NON_CLOSE"):
            route.verify_diff(self.root, p, self.commit("code"))
        self.close_task()
        self.assertTrue(route.verify_diff(self.root, p, self.commit("proof")))

    def test_format_uses_cpu_and_is_idempotent(self):
        p = dict(self.plan, type="FORMAT", model="NONE")
        route.format_task(self.root, p)
        self.assertEqual((self.root / "docs/report.md").read_bytes(), b"old wording\n")
        self.assertFalse(route.verify_diff(self.root, p, self.git("rev-parse", "HEAD")))
        self.assertEqual(route.format_bytes(b"x  \r\n\n"), b"x\n")
        with self.assertRaisesRegex(route.Refused, "AUCUN_CHANGEMENT"):
            route.format_task(self.root, p)

    def test_model_mismatch_or_missing_metrics_never_proven(self):
        self.assertFalse(route.metric_ok(self.plan, {"models": ["gpt-6-astra"]}))
        self.assertFalse(route.metric_ok(self.plan, {}))
        self.assertTrue(route.metric_ok(self.plan, {"models": ["gpt-4.1-code"]}))
        self.assertFalse(route.metric_ok(dict(self.plan, type="CODE"), {"models": ["gpt-4.1-code"]}))

    def test_shared_lock_is_non_reentrant(self):
        with route.shared_lock(self.root, "repo-fixture"):
            with self.assertRaisesRegex(route.Refused, "PASSE_DEJA_ADMISE"):
                with route.shared_lock(self.root, "repo-fixture"):
                    self.fail("double writer")

    def test_receipt_metrics_missing_and_no_false_delivery(self):
        with patch.object(route.engine, "publish_pass") as pub:
            route.receipt(self.plan, int(time.time()), self.base, None, "PASS", True,
                          {"cost": None, "models": ["not-a-validated-alias"]})
        row = pub.call_args.args[1]["items"][0]
        self.assertEqual(row["models_observed"], "NOT_RUN")
        self.assertEqual(row["cost"], "NOT_RUN")
        self.assertFalse(row["functional_delivery"])
        self.assertEqual(row["outcome"], "NOT_RUN")

    def test_budget_unknown_and_privacy_fail_before_worker(self):
        with patch.object(route.urllib.request, "urlopen", side_effect=OSError):
            with self.assertRaisesRegex(route.Refused, "BUDGET_NOT_RUN"):
                route.budget_available(1)
        with patch.object(route, "budget_available") as budget, patch.object(route, "command") as command:
            with self.assertRaisesRegex(route.Refused, "PRIVACY_ADMISSION_NOT_RUN"):
                route.worker(self.root, dict(self.plan, repo="nabla-site-bababou"), self.root, 120)
            budget.assert_not_called()
            command.assert_not_called()


    def test_scheduler_inventory_refuses_double_writer_or_missing_evidence(self):
        inv = {"repo": "nabla-openclaw", "observed_at": 100,
               "writers": {"gateway": "INACTIVE", "canvas": "INACTIVE", "gate": "ACTIVE"},
               "shared_lock": str(self.root)}
        route.scheduler_admission(inv, "nabla-openclaw", self.root, now=101)
        with self.assertRaisesRegex(route.Refused, "SCHEDULER_CONFLICT"):
            route.scheduler_admission(dict(inv, writers=dict(inv["writers"], canvas="ACTIVE")),
                                      "nabla-openclaw", self.root, now=101)
        with self.assertRaisesRegex(route.Refused, "SCHEDULER_STALE"):
            route.scheduler_admission(inv, "nabla-openclaw", self.root, now=401)
        with self.assertRaisesRegex(route.Refused, "SCHEDULER_NOT_RUN"):
            route.scheduler_admission(dict(inv, writers={"gate": "ACTIVE"}), "nabla-openclaw", self.root, now=101)

    def test_cpu_format_publication_is_independent_and_requires_gate(self):
        remote = self.root.parent / (self.root.name + "-remote.git")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "master", str(remote)], check=True)
        self.addCleanup(__import__("shutil").rmtree, remote)
        self.git("remote", "add", "origin", str(remote))
        self.git("push", "-q", "origin", "master")
        p = dict(self.plan, type="FORMAT", model="NONE", digest="a" * 64, change="routing")
        real_command = route.command
        pushes = []

        def command(args, cwd, *extra):
            if args[:3] == ["gh", "pr", "create"]:
                pushes.append(args)
                return 0, "fake draft"
            return real_command(args, cwd, *extra)

        def gh_json(root, *args):
            if args[:2] == ("pr", "list"):
                return []
            head = subprocess.check_output(["git", "--git-dir", str(remote), "rev-parse", p["branch"]], text=True).strip()
            return {"number": 9, "isDraft": True, "headRefOid": head, "baseRefName": "master"}

        with patch.object(route, "command", side_effect=command), patch.object(route.engine, "gh_json", side_effect=gh_json), \
                patch.object(route.engine, "remember_delegation") as ack, patch.object(route.engine, "publish_pass") as pub, \
                patch.dict(os.environ, {"GIT_AUTHOR_NAME": "fixture", "GIT_AUTHOR_EMAIL": "f@example.invalid",
                                        "GIT_COMMITTER_NAME": "fixture", "GIT_COMMITTER_EMAIL": "f@example.invalid"}):
            profile = route.engine.Profile("false", [], None)
            with patch.dict(route.engine.LOCAL_REPOS, {"nabla-openclaw": profile}):
                with tempfile.TemporaryDirectory() as work, self.assertRaisesRegex(route.Refused, "GATE_OR_SHA_NOT_PROVEN"):
                    route.execute(self.root, p, Path(work), time.monotonic() + 300, int(time.time()))
                ack.assert_not_called()
                self.assertEqual(pushes, [])
            with patch.dict(route.engine.LOCAL_REPOS, {"nabla-openclaw": profile._replace(gate="true")}):
                with tempfile.TemporaryDirectory() as work:
                    route.execute(self.root, p, Path(work), time.monotonic() + 300, int(time.time()))
            self.assertEqual(len(pushes), 1)
            self.assertIn("--draft", pushes[0])
            self.assertEqual(self.git("rev-parse", "HEAD"), self.base)
            self.assertFalse(pub.call_args.args[1]["items"][0]["functional_delivery"])
            ack.assert_called_once()


if __name__ == "__main__":
    unittest.main()
