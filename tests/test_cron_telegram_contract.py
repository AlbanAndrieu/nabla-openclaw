"""Regression of the raw Telegram final response contract (offline)."""
import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class TelegramContract(unittest.TestCase):
    def test_prompts_require_plain_text(self):
        for name in ("roadmap-pass", "fastapi-sample-daily-improvement", "openspec-pass"):
            message = (ROOT / f"policies/cron/{name}.message.md").read_text()
            with self.subTest(name=name):
                self.assertIn("UTF-8 brut", message)
                self.assertIn("text_markup", message)
                self.assertIn("JSON", message)
                self.assertIn("1 600 caractères", message)
                self.assertIn("planificateur", message)
                self.assertNotIn("```text\n🟢", message)
                self.assertNotIn("**Sondes de fastapi-sample**", message)

    def test_triage_title_is_plain_and_contains_raw_url(self):
        # Exercise only the pure title instructions, not git, SSH or provider APIs.
        module = ast.parse((ROOT / "scripts/coder/devbox-pass-triage.py").read_text())
        report = next(n for n in module.body if isinstance(n, ast.FunctionDef) and n.name == "report")
        assignments = [
            n for n in report.body
            if isinstance(n, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id in {"link", "telegram"} for t in n.targets)
        ]
        self.assertEqual(len(assignments), 2)
        scope = {
            "current": [{"number": 793, "url": "https://github.com/AlbanAndrieu/nabla-compose/pull/793"}],
            "icon": "⚠️", "repo": "nabla-compose", "result": "réserves à lever", "local": False,
        }
        exec(compile(ast.Module(body=assignments, type_ignores=[]), "<title>", "exec"), scope)
        self.assertEqual(scope["telegram"], [
            "Titre Telegram : ⚠️ nabla-compose : réserves à lever · https://github.com/AlbanAndrieu/nabla-compose/pull/793"
        ])
        scope["local"] = True
        exec(compile(ast.Module(body=assignments, type_ignores=[]), "<title>", "exec"), scope)
        self.assertEqual(scope["telegram"], [])


if __name__ == "__main__":
    unittest.main()
