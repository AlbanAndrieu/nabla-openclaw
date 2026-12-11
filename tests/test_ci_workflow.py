"""La CI rejoue exactement `just test` : une recette ajoutée sans la CI serait invisible sur master."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class CiWorkflow(unittest.TestCase):
    def test_ci_runs_every_just_test_command(self):
        recipe = re.search(r"^test:\n((?:    .+\n)+)", (ROOT / "justfile").read_text(encoding="utf-8"), re.M)
        commands = [line.strip().replace(" -v", "") for line in recipe[1].splitlines()]
        workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        runs = [line.split("- run: ", 1)[1].strip() for line in workflow.splitlines() if "- run: " in line]
        self.assertEqual(commands, runs)
        self.assertIn("permissions:\n  contents: read", workflow)
        self.assertNotIn("secrets.", workflow)


if __name__ == "__main__":
    unittest.main()
