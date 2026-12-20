"""Score de confiance et d'efficacité des PR de l'agent (scripts/coder/pr-scorecard.py)."""
import importlib.util
import json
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
        self.assertIn("key_alias = 'openclaw-coder'", sc.spend_query([{"repo": "r", "number": 1, "createdAt": "2026-12-20T01:00:00Z"}]))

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


if __name__ == "__main__":
    unittest.main()
