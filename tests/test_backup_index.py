import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("backup_index", ROOT / "scripts/coder/backup-index.py")
bi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bi)


def row(branch, date, files, ahead=1, item="fix: x"):
    return {"repo": "r", "branch": branch, "sha": "0" * 40, "date": date, "ahead": ahead, "behind": 0,
            "item": item, "files": files}


class BackupIndexTest(unittest.TestCase):
    def test_actions_for_the_22_12_recovery(self):
        # 22/12 : 37 branches de sauvegarde pour une dizaine d'états, comparées à la main.
        rows = bi.classify([
            row("old-copy", "2026-12-21T10:00:00Z", {"a.py": "1"}),
            row("new", "2026-12-21T12:00:00Z", {"a.py": "1"}),
            row("merged", "2026-12-21T13:00:00Z", {}, ahead=0),
            row("pr-overlap", "2026-12-21T09:00:00Z", {"b.py": "2"}),
            row("unique", "2026-12-21T08:00:00Z", {"c.py": "3"}),
        ], [{"number": 27, "files": {"b.py"}}])
        actions = {r["branch"]: r["action"] for r in rows}
        self.assertEqual(actions, {"new": "À_REPRENDRE", "old-copy": "DOUBLON new", "merged": "INTÉGRÉE",
                                   "pr-overlap": "CHEVAUCHE #27", "unique": "À_REPRENDRE"})
        self.assertEqual([r["branch"] for r in rows][0], "merged")  # plus récente d'abord

    def test_recovered_content_is_integrated_or_flagged(self):
        # 22/12 : la #348 bababou a repris les sauvegardes en les réécrivant ; elles restaient « à reprendre ».
        same = dict(row("same", "2026-12-21T08:00:00Z", {"a.py": "1", "gone.py": None}), master={"a.py": "1"})
        moved = dict(row("moved", "2026-12-21T09:00:00Z", {"a.py": "2"}), master={"a.py": "3"}, since={"a.py", "z"})
        partial = dict(row("partial", "2026-12-21T10:00:00Z", {"a.py": "4", "b.py": "5"}), master={}, since={"a.py"})
        unknown = dict(row("big-repo", "2026-12-21T11:00:00Z", {"a.py": "1"}), master=None)
        actions = {r["branch"]: r["action"] for r in bi.classify([same, moved, partial, unknown], [])}
        self.assertEqual(actions, {"same": "INTÉGRÉE", "moved": "REPRISE_PROBABLE", "partial": "À_REPRENDRE",
                                   "big-repo": "À_REPRENDRE"})

    def test_documentation_only_backups_are_rerun_not_recovered(self):
        # 23/12 : 80 % des lignes sauvegardées étaient de la doc, 28 % reprises ; relancer coûte ~3 USD.
        rows = bi.classify([row("doc", "2026-12-21T08:00:00Z", {"docs/recettes/bb02.md": "1", "openspec/specs/x/spec.md": "2"}),
                            row("code", "2026-12-21T09:00:00Z", {"app/main.py": "3", "docs/a.md": "4"})], [])
        self.assertEqual({r["branch"]: r["action"] for r in rows}, {"doc": "DOC_SEULE", "code": "À_REPRENDRE"})
        # Fiche de reprise : porte rouge, la reprise referait le travail de la passe ; sans fiche, inconnu.
        red = dict(row("red", "2026-12-23T08:00:00Z", {"app/x.py": "5"}), gate="FAIL (exit 1)")
        green = dict(row("green", "2026-12-23T09:00:00Z", {"app/y.py": "6"}), gate="PASS (exit 0)")
        self.assertEqual({r["branch"]: r["action"] for r in bi.classify([red, green], [])},
                         {"red": "RELANCER", "green": "À_REPRENDRE"})

    def test_recovery_trailers_win_over_the_subject(self):
        msg = ("chore(openclaw): fiche de reprise d'une publication bloquée\n\nOpenclaw-Item: ROADMAP : A1 Node 24\n"
               "Openclaw-Gate: FAIL (exit 1)\nOpenclaw-Blocker: porte FAIL; L3: proxy 403 nodejs.org")
        self.assertEqual(bi.fiche(msg), {"Item": "ROADMAP : A1 Node 24", "Gate": "FAIL (exit 1)",
                                         "Blocker": "porte FAIL; L3: proxy 403 nodejs.org"})
        self.assertEqual(bi.fiche("fix: x\n\ncorps"), {"Item": "fix: x"})
        self.assertEqual(bi.fiche(""), {"Item": ""})

    def test_render_escapes_pipes_and_refuses_foreign_repos(self):
        out = bi.render([dict(row("b", "2026-12-21T08:00:00Z", {"a|b": "1"}, item="x | y"), action="À_REPRENDRE")])
        self.assertIn("| a/b | x / y | ? | À_REPRENDRE |", out)
        self.assertEqual(bi.main(["backup-index", "autre-depot"]), 2)


if __name__ == "__main__":
    unittest.main()
