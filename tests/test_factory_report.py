"""SF-03 : rendu du compte rendu Telegram, sans envoi."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


r = load("factory_report", "scripts/factory/report.py")
SECRET = load("report_triage", "scripts/coder/devbox-pass-triage.py").SECRET_LINE
SHA = "c" * 40
RECEIPT = {"repository": "nabla-compose", "pr": 7, "candidate_sha": SHA}
ROADMAP = "# Lot\n- [ ] 1.2 [H05] Réparer la sauvegarde ZFS\n- [ ] 1.3 [H06] Autre\n"
OK = ("Porte locale", "PASS", "")


def render(checks=(OK,), pending=(), publication="PUBLISHED_DRAFT", item="H05"):
    return r.render(RECEIPT, publication, item=item, roadmap=ROADMAP, checks=checks, pending=pending, secret=SECRET)


class Render(unittest.TestCase):
    def test_complete_report(self):
        self.assertEqual(render(pending=[("Découper le module", "coder", "hors périmètre")]).splitlines(), [
            "✅ nabla-compose · H05 : vérifié",
            "Pourquoi : Réparer la sauvegarde ZFS",
            "Résultat : commit cccccccccccc publié sur la PR Draft",
            "https://github.com/AlbanAndrieu/nabla-compose/pull/7",
            "Vérifications :", "✅ Porte locale : PASS",
            "Reste :", "• Découper le module → coder (hors périmètre)"])

    def test_not_run_and_fail_are_distinct_and_never_a_success(self):
        absent = ("Réception réelle", "NOT_RUN", "SSH indisponible")
        failed = ("Tests", "FAIL", "code 1")
        self.assertTrue(render([OK, absent]).startswith("⏸️"))
        text = render([OK, absent, failed])
        self.assertTrue(text.startswith("❌"))
        self.assertIn("⏸️ Réception réelle : NOT_RUN (SSH indisponible)", text)
        self.assertIn("❌ Tests : FAIL (code 1)", text)

    def test_unpublished_candidate_is_never_reported_as_done(self):
        for publication, words in (("REFUSED", "non publié"), ("AMBIGUOUS_REVIEW_REQUIRED", "non confirmée")):
            text = render(publication=publication)
            self.assertTrue(text.startswith("⏸️"))
            self.assertIn(words, text)

    def test_missing_evidence_is_refused(self):
        for bad in ({"checks": []}, {"checks": [("Tests", "NOT_RUN", "")]}, {"checks": [("Tests", "OK", "x")]},
                    {"pending": [("Suite", "", "motif")]}, {"item": "H99"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                render(**bad)

    def test_secrets_are_masked_everywhere(self):
        # Assemblés ici pour ne pas ressembler à de vrais jetons dans le dépôt.
        for token in ("gh" + "p_" + "a" * 36, "s" + "k-" + "b" * 24, "123456789" + ":AA" + "c" * 33):
            text = render([("Tests", "FAIL", f"sortie {token}")], [(f"Voir {token}", "coder", "motif")])
            self.assertNotIn(token, text)
            self.assertEqual(text.count("[masqué]"), 2)


if __name__ == "__main__":
    unittest.main()
