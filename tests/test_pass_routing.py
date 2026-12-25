"""Contrat PT-01/R2 : aucune dépendance réseau, modèle ou hôte."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/coder/devbox-pass-triage.py"
SPEC = importlib.util.spec_from_file_location("pass_routing_engine", SCRIPT)
engine = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(engine)


class Routing(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.change = self.root / "openspec/changes/test-routing"
        self.change.mkdir(parents=True)
        (self.root / "openspec/README.md").write_text("[task](changes/test-routing/tasks.md)\n")
        (self.root / "docs").mkdir()
        (self.root / "docs/report.md").write_text("report\n")
        self.tasks = self.change / "tasks.md"
        self.tasks.write_text(
            "- [ ] 1.1 Recette LAN\n"
            "  - [ ] 1.2a [CODE] HP-07 code\n"
            "- [ ] 1.3 [CODE] [AFTER:1.2a] suite\n"
            "- [ ] 1.4 [OWNER] matériel\n"
            "- [ ] 1.5 [DOC] [PATHS:docs/report.md] réconciliation\n"
            "- [ ] 1.6 [FORMAT] [PATHS:docs/report.md] formatter\n"
            "- [ ] 1.7 [DOC] [PATHS:AGENTS.md] politique\n"
            "- [x] 1.8 [CODE] livré\n"
        )
        self.addCleanup(patch.stopall)
        patch.object(engine, "IDLE_DIR", self.root / "state").start()

    def candidates(self, lane="auto", repo="fastapi-sample", prs=None, rows=None):
        return list(engine.delegate_candidates(repo, self.root, prs or [], [], rows or [], lane=lane))

    def test_shared_parser_indentation_dependency_and_scope(self):
        tasks = engine.offline_tasks(self.root)
        self.assertEqual([x["key"] for x in tasks], ["test-routing-1-2a", "test-routing-1-5", "test-routing-1-6"])
        st = {"clone": str(self.root), "taken": []}
        self.assertEqual(engine.code_task("fastapi-sample", st, [])["key"], tasks[0]["key"])
        self.assertEqual([x["key"] for x in self.candidates("delivery")], [tasks[0]["key"]])
        self.assertEqual([x["key"] for x in self.candidates("maintenance")], [tasks[1]["key"], tasks[2]["key"]])
        self.tasks.write_text(self.tasks.read_text().replace("[ ] 1.2a", "[x] 1.2a"))
        self.assertEqual(engine.code_task("fastapi-sample", st, [])["key"], "test-routing-1-3")

    def test_explicit_route_and_no_doc_fallback(self):
        items = self.candidates()
        self.assertEqual([(i["type"], i["model"]) for i in items],
                         [("DOC", "litellm_proxy/gpt-4.1-code"), ("FORMAT", "NONE"),
                          ("CODE", "litellm_proxy/gpt-6-astra")])
        self.assertTrue(all(i["schema"] == "pass-routing/v1" for i in items))

    def test_ready_is_read_only_even_when_red(self):
        pr = {"number": 7, "headRefName": "openhands/pr-ready", "headRefOid": "a" * 40,
              "isDraft": False, "statusCheckRollup": [{"conclusion": "FAILURE"}]}
        rows = engine.classify_prs([pr], "")
        self.assertEqual(rows[0]["state"], "READ_ONLY")
        items = self.candidates(prs=[pr], rows=rows)
        self.assertFalse(any(i["kind"].startswith("PR_") for i in items))

    def test_recipe_only_never_falls_back_to_fastapi_row(self):
        self.tasks.write_text("- [ ] 1.1 [OWNER] recette\n")
        (self.root / "docs/engineering-roadmap.md").write_text("| H05 | Recette LAN | OPEN |\n")
        self.assertEqual(self.candidates(), [])

    def test_compose_and_fastapi_profiles_share_typed_selection_and_gates(self):
        for repo, gate, publication in (
            ("fastapi-sample", "just test-local-first", "bash scripts/agent-publish.sh"),
            ("nabla-compose", "export AGENT_EXECUTION_MODE=offline && just offline", "mise run agent-pre-push"),
        ):
            with self.subTest(repo=repo):
                self.assertEqual(engine.LOCAL_REPOS[repo].gate, gate)
                self.assertEqual(engine.LOCAL_REPOS[repo].publish_gate, publication)
                self.assertEqual([x["type"] for x in self.candidates(repo=repo)], ["DOC", "FORMAT", "CODE"])
                self.assertEqual([x["type"] for x in self.candidates("delivery", repo)], ["CODE"])
                self.assertEqual([x["type"] for x in self.candidates("maintenance", repo)], ["DOC", "FORMAT"])
        compose = engine.PLUGINS["compose-roadmap-v1"]
        self.assertEqual(compose.repo, "nabla-compose")
        self.assertEqual(compose.sha256, "61ff40be4b152ef7e859ed2cd8aee57aab861b292e14ee5b19b62b2603a7312d")
        self.assertEqual(compose.candidates, ("H17", "H05", "H13", "H10", "H16", "H04", "H19", "H18"))

    def test_reject_duplicate_task_ids_and_unsafe_scope(self):
        self.tasks.write_text("- [ ] 1.1 [CODE] x\n- [x] 1.1 [CODE] y\n"
                              "- [ ] 1.2 [DOC] [PATHS:docs/../AGENTS.md] x\n"
                              "- [ ] 1.3 [DOC] sans périmètre\n")
        self.assertEqual(engine.offline_tasks(self.root), [])


if __name__ == "__main__":
    unittest.main()
