"""Score de confiance et d'efficacité des PR de l'agent (scripts/coder/pr-scorecard.py)."""
import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("scorecard", ROOT / "scripts/coder/pr-scorecard.py")
sc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sc)
spec = importlib.util.spec_from_file_location("triage", ROOT / "scripts/coder/devbox-pass-triage.py")
triage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(triage)


def pr(title, files, state="MERGED", ci="SUCCESS", add=40, body=""):
    return {"title": title, "files": [{"path": f} for f in files], "state": state, "additions": add, "deletions": 0,
            "statusCheckRollup": [{"conclusion": ci}], "body": body}


class Scorecard(unittest.TestCase):
    def test_code_with_tests_beats_docs_only(self):
        code = sc.score(pr("feat(h05): collecteur", ["scripts/a.py", "tests/test_a.py"]))
        docs = sc.score(pr("docs(roadmap): H05 parqué", ["docs/roadmap.md"]))
        self.assertEqual((code["confidence"], code["efficiency"]), (10, 9))
        self.assertTrue(docs["docs_only"])
        self.assertLessEqual(docs["efficiency"], 3)  # le homelab ne gagne rien à une PR de docs seules
        self.assertEqual(docs["confidence"], 10)

    def test_red_closed_or_taken_over_pr_loses_confidence(self):
        self.assertEqual(sc.score(pr("fix: x", ["a.py"], state="CLOSED", ci="FAILURE"))["confidence"], 2)
        taken = sc.score(pr("fix: x", ["a.py"], body="🤖 Generated with [Claude Code](https://claude.com/claude-code)"))
        self.assertEqual(taken["confidence"], 9)
        # Notre propre pied ne compte pas comme une reprise humaine.
        own = sc.score(pr("fix: x", ["a.py"], body="corps\n\n" + sc.MARK + "\nClaude Code\n" + sc.END))
        self.assertFalse(own["takeover"])

    def test_footer_is_replaced_not_duplicated(self):
        row = {"confidence": 8, "efficiency": 7, "model": "gpt-6-astra", "requests": 23,
               "tokens_in": 705707, "tokens_out": 2300, "usd": 1.98}
        once = sc.with_footer("Résumé", sc.footer(row))
        twice = sc.with_footer(once, sc.footer(row | {"confidence": 10}))
        self.assertEqual(twice.count(sc.MARK), 1)
        self.assertIn("| 10/10 | 7/10 | gpt-6-astra | 23 |", twice)
        self.assertIn("0.283 USD", once)  # coût par point d'efficacité
        self.assertTrue(twice.startswith("Résumé"))

    def test_spend_keeps_the_dominant_model_and_sums(self):
        out = "nabla-compose#1|gpt-6-astra|20|700|20|1.5\nnabla-compose#1|gpt-4.1|3|100|5|0.1\nbad line\n"
        self.assertEqual(sc.parse_spend(out)["nabla-compose#1"],
                         {"model": "gpt-6-astra", "requests": 23, "tokens_in": 800, "tokens_out": 25, "usd": 1.6})

    def test_each_pr_is_charged_to_its_executor_key_only(self):
        at = "2026-12-20T01:00:00Z"
        sql = sc.spend_query([{"repo": "r", "number": 1, "createdAt": at, "headRefName": "openclaw/roadmap-pass-1"},
                              {"repo": "r", "number": 2, "createdAt": at, "headRefName": "openhands/roadmap-pass-1"}])
        self.assertIn(f"('r#1', timestamptz '{at}', 'openclaw-pass')", sql)
        self.assertIn(f"('r#2', timestamptz '{at}', 'openhands')", sql)
        self.assertIn("v.key_alias = w.k ", sql)
        self.assertNotIn("key_alias = '", sql)  # aucune clé commune à toutes les PR
        row = {"confidence": 5, "efficiency": 5, "executor": "openhands"}
        self.assertIn("(clé `openhands`)", sc.footer(row))

    def test_unmeasured_prs_do_not_lower_the_average_cost(self):
        base = {"created": "2026-12-22T10:00:00Z", "job": "j", "confidence": 5, "efficiency": 5}
        data = sc.trend([base | {"pr": "r#1", "usd": 2.0}, base | {"pr": "r#2"},
                         base | {"pr": "r#3", "executor": "openhands"}], datetime(2026, 12, 23, tzinfo=timezone.utc))
        line = sc.qualification_line(data)
        self.assertIn("devbox 2 PR 5.0/5.0 2.00 USD/PR (1 mesurées)", line)
        self.assertIn("openhands 1 PR 5.0/5.0 coût non mesuré", line)

    def test_openhands_prs_are_scored_apart_from_the_devbox(self):
        self.assertEqual(sc.executor_of("openhands/roadmap-pass-20261223"), "openhands")
        self.assertEqual(sc.executor_of("openclaw/openhands-x"), "openhands")
        self.assertEqual(sc.executor_of("openclaw/roadmap-pass-1"), "devbox")
        self.assertEqual(sc.job_of("nabla-compose", "openhands/roadmap-pass-1"), "nabla-compose-roadmap-pass")
        now = datetime(2026, 12, 23, tzinfo=timezone.utc)
        base = {"created": "2026-12-22T10:00:00Z", "job": "j", "efficiency": 5}
        data = sc.trend([base | {"pr": "r#1", "confidence": 9},  # ancien relevé sans exécutant : devbox
                         base | {"pr": "r#2", "confidence": 3, "executor": "openhands"}], now)
        self.assertEqual(data["last7"]["exécutant:devbox"]["confidence"], 9.0)
        self.assertEqual(data["last7"]["exécutant:openhands"]["confidence"], 3.0)

    def test_sf04_qualification_needs_volume_and_parity(self):
        dev = {"prs": 15, "confidence": 8.9, "efficiency": 6.3}
        line = lambda oh: sc.qualification_line({"last7": {"exécutant:openhands": oh, "exécutant:devbox": dev}})  # noqa: E731
        self.assertIn("QUALIFIÉE", line({"prs": 6, "confidence": 9.0, "efficiency": 6.3}))
        low = line({"prs": 4, "confidence": 7.2, "efficiency": 4.5})
        self.assertIn("non qualifiée (4/5 PR OpenHands, confidence 7.2 < 8.9, efficiency 4.5 < 6.3)", low)
        self.assertIn("non qualifiée (confidence", line({"prs": 9, "confidence": 8.0, "efficiency": 7.0}))
        self.assertIn("NOT_RUN", sc.qualification_line({"last7": {"exécutant:devbox": dev}}))
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "s.json"
            self.assertIsNone(triage.qualification_line(f))
            f.write_text(json.dumps({"lines": {"tout": "x"}}))
            self.assertIsNone(triage.qualification_line(f))
            f.write_text(json.dumps({"lines": {"qualification": low}}))
            self.assertEqual(triage.qualification_line(f), low)

    def test_collect_keeps_exact_prefixes_without_duplicates(self):
        pages = {"openclaw/": [{"number": 1, "headRefName": "openclaw/roadmap-pass-1"},
                               {"number": 2, "headRefName": "feat/openclaw/x"}],
                 "openhands/": [{"number": 3, "headRefName": "openhands/roadmap-pass-1"},
                                {"number": 3, "headRefName": "openhands/roadmap-pass-1"}]}

        def fake_run(cmd, **_):
            prefix = cmd[cmd.index("--search") + 1].split()[0].removeprefix("head:")
            return subprocess.CompletedProcess(cmd, 0, json.dumps(pages[prefix] if "nabla-compose" in cmd[4] else []))

        orig, sc.subprocess.run = sc.subprocess.run, fake_run
        try:
            got = sorted(p["number"] for p in sc.collect("2026-12-01"))
        finally:
            sc.subprocess.run = orig
        self.assertEqual(got, [1, 3])

    def test_trend_compares_last_week_with_the_previous_one(self):
        now = datetime(2026, 12, 20, tzinfo=timezone.utc)
        rows = [{"pr": "r#1", "created": "2026-12-18T10:00:00Z", "job": "r-roadmap-pass", "model": "gpt-6-astra",
                 "confidence": 9, "efficiency": 8, "usd": 2.0},
                {"pr": "r#2", "created": "2026-12-10T10:00:00Z", "job": "r-roadmap-pass", "model": "gpt-4.1",
                 "confidence": 6, "efficiency": 3, "usd": 1.0}]
        data = sc.trend(rows + [rows[0] | {"confidence": 10}], now)  # dernier relevé d'une PR retenu
        self.assertEqual(data["last7"]["tout"]["confidence"], 10.0)
        line = sc.trend_line(data, "job:r-roadmap-pass")
        self.assertIn("confiance 10.0 (+4.0)", line)
        self.assertIn("efficacité 8.0 (+5.0)", line)

    def test_pass_report_prints_the_precomputed_trend_or_not_run(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "s.json"
            self.assertIn("NOT_RUN", triage.scorecard_line("r", f))
            f.write_text(json.dumps({"lines": {"job:r-roadmap-pass": "Tendance 7 j (job:r-roadmap-pass) : 2 PR"}}))
            self.assertEqual(triage.scorecard_line("r", f), "Tendance 7 j (job:r-roadmap-pass) : 2 PR")
            f.write_text("{")
            self.assertIn("NOT_RUN", triage.scorecard_line("r", f))


    def test_low_efficiency_job_gets_a_code_only_instruction(self):
        low = "Tendance 7 j (job:r-roadmap-pass) : 3 PR, confiance 9.0, efficacité 0.7, coût 1.97 USD"
        self.assertIn("EFFICACITÉ_BASSE", triage.efficiency_note(low))
        self.assertIsNone(triage.efficiency_note(low.replace("efficacité 0.7", "efficacité 8.1")))
        self.assertIsNone(triage.efficiency_note(low.replace("3 PR", "2 PR")))  # trop peu de PR pour juger
        self.assertIsNone(triage.efficiency_note("Tendance : NOT_RUN (aucun relevé pr-scorecard)"))


class DocChurn(unittest.TestCase):
    """nabla-yubikey#25 : commits « revérifier » sur des lots inchangés et runbook verbeux."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "r"
        self.repo.mkdir()
        # Le gabarit git global appelle pre-commit : un faux, neutre, pour ce dépôt jetable.
        fake = Path(self.tmp.name) / "bin"
        fake.mkdir()
        (fake / "pre-commit").write_text("#!/bin/sh\nexit 0\n")
        (fake / "pre-commit").chmod(0o755)
        self.env = dict(os.environ, PATH=f"{fake}:{os.environ['PATH']}")
        self.git("init", "-q", "-b", "master")
        self.commit({"scripts/a.py": "x = 1\n"}, "init")
        self.start = self.git("rev-parse", "HEAD").strip()

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=self.repo,
                              env=self.env, check=True, capture_output=True, text=True).stdout

    def commit(self, files, message):
        for name, text in files.items():
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / name).write_text(text)
        self.git("add", *files)
        self.git("commit", "-q", "-m", message)

    def test_code_pass_with_two_doc_commits_is_accepted(self):
        self.commit({"scripts/a.py": "x = 2\n", "docs/roadmap.md": "lot 5\n"}, "fix: lot 5")
        self.commit({"docs/roadmap.md": "lot 5 preuve\n"}, "docs: preuve")
        self.commit({"README.md": "x\n"}, "docs: lien")
        self.assertEqual(triage.doc_churn(self.repo, self.start), [])

    def test_reverify_commits_and_long_runbook_are_refused(self):
        for i in range(3):
            self.commit({"docs/roadmap.md": f"lot {i} revérifié\n"}, f"docs: revérifier {i}")
        self.commit({"docs/runbooks/pass.md": "constat\n" * 121}, "docs: runbook")
        reasons = triage.doc_churn(self.repo, self.start)
        self.assertTrue(any(r.startswith("COMMITS_DOCUMENTAIRES : 4 commits") for r in reasons), reasons)
        self.assertTrue(any(r.startswith("RUNBOOK_VERBEUX : +121") for r in reasons), reasons)
        self.assertIn(f"git reset --soft {self.start[:12]}", reasons[0])

    def test_unreadable_history_blocks(self):
        self.assertEqual(triage.doc_churn(self.repo, "0" * 40), ["journal documentaire de la passe non vérifié"])


if __name__ == "__main__":
    unittest.main()
