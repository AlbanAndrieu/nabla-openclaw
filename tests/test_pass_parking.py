"""Parquage des passes (20/12) : DÉCISION réservée au propriétaire, RUNTIME adossé à une fiche de recette."""
import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("triage", ROOT / "scripts/coder/devbox-pass-triage.py")
triage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(triage)

RECETTE = """# Recette H05

## Item
H05 — snapshot d'audit, `docs/roadmap.md`

## Préconditions
- YubiKey branchée, ControlMaster `truenas` ouvert.

## Commandes
```bash
just h05-receipt
```

## Critères d'acceptation
- `STATE=PASS` et SHA déployé cité.

## Reçu
NOT_RUN
"""
BOOK = "docs/runbooks/20261220-openclaw-roadmap-pass.md"
HEADER = "| item | classe | blocage | réception |\n|---|---|---|---|\n"


class Parking(unittest.TestCase):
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
        self.commit({"docs/roadmap.md": "# Roadmap\n\n## Items\n- [ ] H05\n", BOOK: HEADER}, "init")
        self.start = self.git("rev-parse", "HEAD").strip()

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=self.repo,
                              env=self.env, check=True, capture_output=True, text=True).stdout

    def commit(self, files, message="pass"):
        for name, text in files.items():
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / name).write_text(text)
        self.git("add", *files)
        self.git("commit", "-q", "-m", message)

    def violations(self):
        return triage.parking_violations(self.repo, self.start, ["docs/roadmap.md"])

    def test_owner_decision_without_reserved_category_is_refused(self):
        self.commit({BOOK: HEADER + "| BB-04 | DÉCISION | GO non accordé | Autoriser ? |\n"})
        self.assertTrue(any(r.startswith("DÉCISION_NON_RÉSERVÉE : `BB-04`") for r in self.violations()))

    def test_reserved_decision_is_accepted(self):
        self.commit({BOOK: HEADER + "| 0b | DÉCISION (suppression) | copie NAS du fichier clé | Supprimer ? |\n"})
        self.assertEqual(self.violations(), [])

    def test_runtime_without_recette_is_refused(self):
        self.commit({BOOK: HEADER + "| H05 | RUNTIME | recette TrueNAS | à faire |\n"})
        self.assertTrue(any(r.startswith("RECETTE_ABSENTE : `H05`") for r in self.violations()))

    def test_runtime_with_indexed_recette_linked_first_is_accepted(self):
        self.commit({BOOK: HEADER + "| H05 | RUNTIME | recette TrueNAS | docs/recettes/h05.md |\n",
                     "docs/recettes/h05.md": RECETTE,
                     "docs/roadmap-recettage.md": "| fiche | état |\n|---|---|\n| docs/recettes/h05.md | NOT_RUN |\n",
                     "docs/roadmap.md": "# Roadmap\n\nRecettes en attente : [roadmap de recettage](roadmap-recettage.md)\n\n- [ ] H05\n"})
        self.assertEqual(self.violations(), [])

    def test_recette_must_be_well_formed_indexed_and_linked_first(self):
        broken = RECETTE.replace("## Commandes\n```bash\njust h05-receipt\n```\n", "## Commandes\nà écrire\n")
        self.commit({BOOK: HEADER + "| H05 | RUNTIME | recette | docs/recettes/h05.md |\n",
                     "docs/recettes/h05.md": broken})
        reasons = self.violations()
        self.assertIn("RECETTE_FORMAT : docs/recettes/h05.md : aucun bloc de commande dans ## Commandes", reasons)
        self.assertTrue(any(r.startswith("RECETTE_NON_INDEXÉE : docs/recettes/h05.md") for r in reasons), reasons)
        self.assertTrue(any(r.startswith("RECETTES_EN_TÊTE") for r in reasons), reasons)

    def test_recette_sections_out_of_order_are_refused(self):
        swapped = RECETTE.replace("## Item", "## TMP").replace("## Reçu", "## Item").replace("## TMP", "## Reçu")
        self.assertTrue(any("hors de l'ordre" in e for e in triage.recette_errors("f.md", swapped)))
        self.assertEqual(triage.recette_errors("f.md", RECETTE), [])


    def test_roadmap_lists_runtime_rows_without_recette(self):
        self.commit({BOOK: HEADER + "| H05 | RUNTIME | recette | à faire |\n| H06 | RUNTIME | r | docs/recettes/h06.md |\n"
                           "| 0b | DÉCISION (suppression) | copie NAS | ? |\n"})
        self.assertEqual(triage.roadmap(self.repo, ["docs/roadmap.md"])["unfiled"], ["H05"])


if __name__ == "__main__":
    unittest.main()
