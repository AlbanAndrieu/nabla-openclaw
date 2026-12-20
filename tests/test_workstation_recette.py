"""Agent de recette Workstation : liste des fiches en attente et reçu expurgé."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("recette", ROOT / "scripts/recette/workstation-recette.py")
recette = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recette)

FICHE = """# Recette H05

## Item
H05

## Préconditions
- ControlMaster `truenas` ouvert.

## Commandes
```bash
just h05-receipt
```

## Critères d'acceptation
- `STATE=PASS`.

## Reçu
NOT_RUN
"""


class Recette(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.fiche = self.root / "nabla-compose/docs/recettes/h05.md"
        self.fiche.parent.mkdir(parents=True)
        self.fiche.write_text(FICHE)

    def tearDown(self):
        self.tmp.cleanup()

    def test_pending_lists_until_accepted(self):
        self.assertEqual(recette.pending(self.root), [("nabla-compose", "docs/recettes/h05.md", "NOT_RUN")])
        recette.receipt(self.fiche, "ACCEPTED", "02e7dd1", "STATE=PASS, 3/3 routes")
        self.assertEqual(recette.pending(self.root), [])
        text = self.fiche.read_text()
        self.assertEqual(text.count("## Reçu"), 1)
        self.assertIn("ACCEPTED — ", text)
        self.assertIn("SHA `02e7dd1`", text)

    def test_receipt_refuses_secret_like_evidence_bad_sha_and_status(self):
        with self.assertRaisesRegex(ValueError, "secret"):
            recette.receipt(self.fiche, "ACCEPTED", "02e7dd1", "token=abc")
        with self.assertRaisesRegex(ValueError, "SHA"):
            recette.receipt(self.fiche, "ACCEPTED", "HEAD", "ok")
        with self.assertRaisesRegex(ValueError, "statut"):
            recette.receipt(self.fiche, "PASS", "02e7dd1", "ok")
        self.assertIn("NOT_RUN", self.fiche.read_text())  # fiche intacte après refus

    def test_failed_recette_stays_pending(self):
        recette.receipt(self.fiche, "FAIL", "02e7dd1", "readyz 503")
        self.assertEqual(recette.pending(self.root)[0][2], "FAIL")


if __name__ == "__main__":
    unittest.main()
