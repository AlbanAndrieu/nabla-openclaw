"""`pass-triage delegate` : choix d'un item pour OpenHands, sans modèle ni écriture dans le clone."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/coder/devbox-pass-triage.py"
TASKS = """# Tâches
- [x] 2.0 [hors-ligne] déjà livrée
- [ ] 2.1 [hors-ligne] règle Suricata
- [ ] 2.2 recette sur TrueNAS
- [ ] 2.3 [CODE] modèle Slack
"""
PORTFOLIO = """| ID | Dépôt | Statut |
|---|---|---|
| Suspendus/différés | H07/H08 | plus tard |
| H06 | fastapi-sample | OPEN |
| H18 | nabla-compose | OPEN |
| H04 | nabla-compose | OPEN |
"""
GH = """#!/usr/bin/env python3
import json, os, sys
d = json.load(open(os.environ["FAKE_GH"]))
a = sys.argv[1:]
if a[:2] == ["pr", "list"] and d["prs"] is not None: print(json.dumps(d["prs"]))
elif a[:2] == ["run", "list"] and d["runs"]: print(json.dumps(d["runs"]))
elif a[:2] == ["run", "view"] and d.get("log"): print(d["log"])
else: sys.exit(1)
"""


class Delegate(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        (self.root / "gitconfig").touch()
        self.real = shutil.which("git")
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": str(self.root / "gitconfig"), "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_AUTHOR_NAME": "f", "GIT_AUTHOR_EMAIL": "f@example.invalid", "GIT_COMMITTER_NAME": "f",
                    "GIT_COMMITTER_EMAIL": "f@example.invalid", "REAL_GIT": self.real,
                    "PATH": f"{self.bin}:{os.environ['PATH']}", "FAKE_GH": str(self.root / "gh.json"),
                    "PASS_TRIAGE_STATE": str(self.root / "state")}
        self.write_bin("git", '#!/bin/sh\n[ "$*" = "remote get-url origin" ] && { echo https://github.com/AlbanAndrieu/nabla-compose.git; exit; }\nexec "$REAL_GIT" "$@"\n')
        self.write_bin("gh", GH)
        src = self.root / "src"
        (src / "openspec/changes/alerting").mkdir(parents=True)
        (src / "docs").mkdir()
        (src / "openspec/README.md").write_text("[t](changes/alerting/tasks.md)\n[x](changes/absent/tasks.md)\n")
        (src / "openspec/changes/alerting/tasks.md").write_text(TASKS)
        (src / "docs/roadmap-portfolio.md").write_text(PORTFOLIO)
        self.git(src, "init", "-q", "-b", "master")
        self.git(src, "add", ".")
        self.git(src, "commit", "-qm", "fixture")
        self.sha = self.git(src, "rev-parse", "HEAD")
        self.clone = self.root / "nabla-compose"
        self.git(self.root, "clone", "-q", str(src), str(self.clone))
        self.gh()

    def write_bin(self, name, text):
        (self.bin / name).write_text(text)
        (self.bin / name).chmod(0o755)

    def git(self, cwd, *args):
        return subprocess.check_output([self.real, *args], cwd=cwd, env=self.env, text=True).strip()

    def gh(self, prs=(), conclusion="success"):
        runs = [{"workflowName": "Quality Gate", "status": "completed", "conclusion": conclusion, "databaseId": 7,
                 "headSha": self.sha}] if conclusion else []
        Path(self.env["FAKE_GH"]).write_text(json.dumps({"prs": None if prs is None else list(prs), "runs": runs}))

    def pr(self, number, head, **kw):
        return {"number": number, "title": "t", "headRefName": head, "headRefOid": "a" * 40, "baseRefName": "master",
                "isDraft": True, "isCrossRepository": False, "mergeable": "MERGEABLE", "mergeStateStatus": "CLEAN",
                "statusCheckRollup": [], "labels": [], "updatedAt": "2026-12-23T00:00:00Z", **kw}

    def tool(self, *extra):
        p = subprocess.run([sys.executable, str(SCRIPT), "delegate", "--root", str(self.clone), *extra],
                           env=self.env, text=True, capture_output=True, timeout=30)
        return p.stdout + p.stderr

    def item(self):
        return next((x for x in self.tool().splitlines() if x.startswith("ITEM : ")), "")

    def ack(self):
        key = next(x for x in self.tool().splitlines() if x.startswith("CLÉ : ")).split()
        self.assertIn("ACK : " + key[2], self.tool("--ack", key[2], key[3]))

    def test_first_offline_task_on_the_base_even_from_a_dirty_default_branch(self):
        (self.clone / "local.txt").write_text("travail en cours")
        out = self.tool()
        self.assertIn("ITEM : TASK alerting-2-1", out)
        self.assertIn("BRANCHE : openhands/alerting-2-1", out)
        self.assertIn("règle Suricata", out)
        # Lecture seule : ni branche, ni arbre, ni worktree résiduel, ni mémoire sans ack.
        self.assertEqual(self.git(self.clone, "status", "--porcelain"), "?? local.txt")
        self.assertEqual(self.git(self.clone, "branch", "--show-current"), "master")
        self.assertEqual(len(self.git(self.clone, "worktree", "list").splitlines()), 1)
        self.assertEqual(self.item(), "ITEM : TASK alerting-2-1")

    def test_explicit_delivery_lane_and_start_share_the_same_plan(self):
        self.gh([self.pr(7, "openhands/ready", isDraft=False, statusCheckRollup=[{"conclusion": "FAILURE"}])],
                conclusion="failure")
        args = ["--lane", "delivery", "--json"]
        plan = json.loads(self.tool(*args))
        self.assertEqual((plan["key"], plan["type"], plan["model"], plan["lane"]),
                         ("alerting-2-1", "CODE", "litellm_proxy/gpt-6-astra", "delivery"))
        other = subprocess.run([sys.executable, str(SCRIPT), "start", "--root", str(self.clone), *args],
                               env=self.env, text=True, capture_output=True, timeout=30)
        self.assertEqual(other.returncode, 0)
        self.assertEqual(json.loads(other.stdout), plan)
        maintenance = json.loads(self.tool("--lane", "maintenance", "--json"))
        self.assertEqual(maintenance["kind"], "CI_ROUGE")
        self.assertEqual(self.git(self.clone, "branch", "--show-current"), "master")

    def test_fastapi_nested_dast_and_runtime_rows_with_ready_claim(self):
        self.write_bin("git", '#!/bin/sh\n[ "$*" = "remote get-url origin" ] && { echo https://github.com/AlbanAndrieu/fastapi-sample.git; exit; }\nexec "$REAL_GIT" "$@"\n')
        src = self.root / "src"
        tasks = src / "openspec/changes/alerting/tasks.md"
        tasks.write_text("- [ ] 1.1 H05/H17 runtime\n"
                         "  - [ ] 1.2a [CODE] HP-07 code\n"
                         "  - [ ] 1.2b [CODE] DAST code\n"
                         "- [ ] 1.3 [OWNER] LAN\n")
        self.git(src, "commit", "-qam", "fixture fastapi")
        self.sha = self.git(src, "rev-parse", "HEAD")
        self.gh([self.pr(8, "openhands/alerting-1-2a", isDraft=False,
                         statusCheckRollup=[{"conclusion": "FAILURE"}])])
        plan = json.loads(self.tool("--lane", "delivery", "--json"))
        self.assertEqual((plan["repo"], plan["key"], plan["type"], plan["model"]),
                         ("fastapi-sample", "alerting-1-2b", "CODE", "litellm_proxy/gpt-6-astra"))
        self.assertEqual(plan["base_sha"], self.sha)
        self.assertEqual(plan["gate"], "just test-local-first")
        self.assertEqual(plan["publish_gate"], "bash scripts/agent-publish.sh")
        self.assertEqual(json.loads(self.tool("--lane", "maintenance", "--json"))["type"], "IDLE")

    def test_red_pass_pr_carries_the_failure_excerpt(self):
        red = [{"name": "pre-commit", "conclusion": "FAILURE", "detailsUrl": "https://github.com/o/r/actions/runs/12/job/3"}]
        self.gh([self.pr(5, "openhands/x", statusCheckRollup=red)])
        self.assertIn("journal du contrôle illisible", self.tool())
        path = Path(self.env["FAKE_GH"])
        stamp = "pre-commit\tGate\t2026-12-23T17:18:58.25Z "
        noise = "".join(f"{stamp}bruit-{n}\n" for n in range(40))
        path.write_text(json.dumps({**json.loads(path.read_text()), "log": noise + stamp + "formatter changed path: docs/x.md\n"
                                    + stamp + "##[error]Process completed with exit code 1.\n" + stamp + "Post job cleanup."}))
        out = self.tool()
        self.assertIn("ITEM : PR_CHECK_ROUGE pr-5", out)
        self.assertIn("\nformatter changed path: docs/x.md\n", out)
        self.assertNotIn("bruit-1\n", out)
        self.assertNotIn("Post job", out)

    def test_open_pass_pr_and_recent_ack_leave_the_next_items(self):
        self.gh([self.pr(5, "openhands/alerting-2-1"), self.pr(6, "feat/autre")])
        self.assertEqual(self.item(), "ITEM : TASK alerting-2-3")
        self.ack()
        # Ordre métier de Compose : H04 avant H18 ; ni l'item d'un autre dépôt, ni un différé.
        self.assertEqual(self.item(), "ITEM : ROADMAP roadmap-h04")
        self.ack()
        self.assertEqual(self.item(), "ITEM : ROADMAP roadmap-h18")
        self.ack()
        self.assertIn("ITEM : NONE", self.item())
        self.env["PASS_TRIAGE_UNCHANGED_HOURS"] = "0"
        self.assertEqual(self.item(), "ITEM : TASK alerting-2-3")

    def test_task_carried_by_another_engine_is_not_paid_twice(self):
        # PR devbox : la branche ne nomme pas la tâche, la ligne cochée la désigne.
        path, src = "openspec/changes/alerting/tasks.md", self.root / "src"
        self.git(src, "switch", "-qc", "openclaw/roadmap-pass-20261223")
        (src / path).write_text(TASKS.replace("[ ] 2.1", "[x] 2.1"))
        self.git(src, "commit", "-qam", "livre 2.1")
        head = self.git(src, "rev-parse", "HEAD")
        self.git(src, "switch", "-q", "master")
        pr = self.pr(7, "openclaw/roadmap-pass-20261223", headRefOid=head, files=[{"path": path}])
        self.gh([pr])
        self.assertEqual(self.item(), "ITEM : TASK alerting-2-3")
        # Tête illisible : aucune tâche de ce changement, mais la passe continue ailleurs.
        self.gh([{**pr, "headRefName": "openclaw/absente"}])
        self.assertEqual(self.item(), "ITEM : ROADMAP roadmap-h04")
        # Un fork ne peut pas réserver une tâche.
        self.gh([{**pr, "isCrossRepository": True}])
        self.assertEqual(self.item(), "ITEM : TASK alerting-2-1")

    def test_only_the_worker_own_red_pr_is_repaired_and_once_per_head(self):
        red = {"statusCheckRollup": [{"name": "pre-commit", "conclusion": "FAILURE"}]}
        self.gh([self.pr(8, "feat/humain", **red), self.pr(9, "openhands/x", isCrossRepository=True, **red)])
        self.assertEqual(self.item(), "ITEM : TASK alerting-2-1")
        self.gh([self.pr(9, "openhands/x", **red)])
        out = self.tool()
        self.assertIn("ITEM : PR_CHECK_ROUGE pr-9", out)
        self.assertIn("BRANCHE : openhands/x", out)
        self.ack()
        self.assertEqual(self.item(), "ITEM : TASK alerting-2-1")
        self.gh([self.pr(9, "openhands/x", headRefOid="b" * 40, **red)])
        self.assertEqual(self.item(), "ITEM : PR_CHECK_ROUGE pr-9")

    def test_red_master_comes_first_and_unknown_ci_does_not_block(self):
        self.gh(conclusion="failure")
        self.assertEqual(self.item(), "ITEM : CI_ROUGE ci-quality-gate")
        self.gh(conclusion=None)
        out = self.tool()
        self.assertIn("UNVERIFIED", out)
        self.assertIn("ITEM : TASK alerting-2-1", out)

    def test_red_master_already_taken_by_an_open_pr_is_not_delegated_twice(self):
        spec = importlib.util.spec_from_file_location("delegate_engine", SCRIPT)
        engine = importlib.util.module_from_spec(spec)
        sys.modules["delegate_engine"] = engine
        self.addCleanup(sys.modules.pop, "delegate_engine")
        spec.loader.exec_module(engine)
        ci = [{"workflow": "CI", "run": 51398853836, "sha": "d94348ec47f3", "cause": "CODE", "tests": [], "errors": ["❌ QG_X"]}]
        first = lambda prs: next(iter(engine.delegate_candidates("nabla-compose", Path("/nonexistent"), [dict(p, number=1) for p in prs], ci, [])), {})
        self.assertEqual(first([])["kind"], "CI_ROUGE")
        red_test = [dict(ci[0], cause="TEST_ROUGE", tests=[{"line": "✖ contrat", "node": None}])]
        test_item = next(iter(engine.delegate_candidates("nabla-compose", Path("/nonexistent"), [], red_test, [])))
        self.assertEqual((test_item["kind"], "✖ contrat" in test_item["text"]), ("CI_ROUGE", True))
        for pr in ({"headRefName": "automation/quality-remediation-51398853836-1", "title": "fix"},
                   {"headRefName": "fix/x", "title": "formatage (remédiation d94348ec)"}):
            self.assertNotEqual(first([pr]).get("kind"), "CI_ROUGE")

    def test_merged_rows_left_with_reception_only_are_not_delegated(self):
        spec = importlib.util.spec_from_file_location("delegate_engine2", SCRIPT)
        engine = importlib.util.module_from_spec(spec)
        sys.modules["delegate_engine2"] = engine
        self.addCleanup(sys.modules.pop, "delegate_engine2")
        spec.loader.exec_module(engine)
        skip = "| SEC-01 | Fusionné #343 ; amélioration CODED des grilles | Recette clavier, mobile ; destinations |"
        keep = ("| SEC-08 | Fusionné #341 côté Site | Ajouter le filtre KEV au widget |",
                "| A3 | à coder : extraire le module | Vérifier en Preview |")
        for row in (skip, "| SEC-05 | Fusionnés #343 ; couverture CODED, recette NOT_RUN | Tri global CTID |",
                    "| SEC-06 | Fusionné #341 côté Site | FastAPI : avis MSRC, KEV/EPSS |"):
            self.assertTrue(engine.RECEPTION_ONLY.search(row), row)
        for row in keep:
            self.assertFalse(engine.RECEPTION_ONLY.search(row), row)

    def test_unreadable_prs_fail_closed(self):
        self.gh(None)
        self.assertIn("ITEM : BLOQUÉ", self.item())

    def test_ack_refuses_foreign_values(self):
        self.assertIn("REFUSÉ", self.tool("--ack", "../x", "a" * 64))
        self.assertFalse((self.root / "state").exists())

    @unittest.skipUnless(os.environ.get("COMPOSE_PARITY_ROOT"), "COMPOSE_PARITY_ROOT absent")
    def test_parity_with_the_native_compose_triage(self):
        clone = Path(os.environ["COMPOSE_PARITY_ROOT"])
        loaded = []
        for name, path in (("engine", SCRIPT), ("native", clone / "scripts/agent-pass-triage.py")):
            spec = importlib.util.spec_from_file_location(name, path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            self.addCleanup(sys.modules.pop, name)
            spec.loader.exec_module(module)
            loaded.append(module)
        engine, native = loaded
        ours = [(t["key"], t["text"], t["source"]) for t in engine.offline_tasks(clone)]
        self.assertTrue(ours)
        self.assertEqual(ours, [(k, *v) for k, v in native.offline_tasks(clone).items()])
        self.assertEqual(engine.DELEGATE_ROWS["nabla-compose"], native.PROJECTS["nabla-compose"]["priorities"])
        # Le moteur ne propose jamais une ligne que le triage natif tient pour close.
        rows = {k.removeprefix("roadmap-").upper() for k in
                (c["key"] for c in engine.delegate_candidates("nabla-compose", clone, [], [], []) if c["kind"] == "ROADMAP")}
        self.assertLessEqual(rows, set(native.roadmap_rows(clone, "nabla-compose")))


if __name__ == "__main__":
    unittest.main()
