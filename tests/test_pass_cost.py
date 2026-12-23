"""scripts/coder/pass-cost.py : résumé d'un journal stream-json (tours, outils, coût, répétitions)."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

COST = Path(__file__).resolve().parents[1] / "scripts/coder/pass-cost.py"


def tool_use(i, cmd):
    return {"type": "assistant", "message": {
        "usage": {"input_tokens": 10, "cache_read_input_tokens": 1000 * i},
        "content": [{"type": "tool_use", "id": f"t{i}", "name": "Bash", "input": {"command": cmd}}]}}


def tool_result(i, size):
    return {"type": "user", "message": {"content": [
        {"type": "tool_result", "tool_use_id": f"t{i}", "content": "x" * size}]}}


class PassCost(unittest.TestCase):
    def test_summary_counts_tools_repeats_and_heavy_outputs(self):
        events = [tool_use(1, "git status"), tool_result(1, 10),
                  tool_use(2, "git status"), tool_result(2, 5000),
                  {"type": "result", "subtype": "success", "duration_ms": 4000,
                   "total_cost_usd": 0.1234, "usage": {"output_tokens": 7}, "result": "ICONE : ⚠️"}]
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "pass.jsonl"
            log.write_text("non-json\n" + "\n".join(json.dumps(e) for e in events) + "\n")
            out = subprocess.run([sys.executable, str(COST), str(log)], capture_output=True,
                                 text=True, check=True).stdout
        self.assertIn("TOURS=2 APPELS=2 CONTEXTE_MAX=2010", out)
        self.assertIn("COUT=$0.12", out)
        self.assertIn("x2  git status", out)
        self.assertLess(out.index("5002"), out.index("  12  "))  # la plus lourde en premier
        self.assertTrue(out.rstrip().endswith("ICONE : ⚠️"))

    def test_codex_exec_json_is_summarised(self):
        def cmd(c, size):
            return {"type": "item.completed", "item": {"type": "command_execution", "command": c,
                                                        "aggregated_output": "x" * size, "exit_code": 0}}
        events = [{"type": "thread.started"}, cmd("npm test", 9000), cmd("npm test", 20),
                  {"type": "item.completed", "item": {"type": "agent_message", "text": "Icône : ✅"}},
                  {"type": "turn.completed", "usage": {"input_tokens": 500, "cached_input_tokens": 400,
                                                       "output_tokens": 30, "reasoning_output_tokens": 5}}]
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "pass.jsonl"
            log.write_text("\n".join(json.dumps(e) for e in events) + "\n")
            out = subprocess.run([sys.executable, str(COST), str(log)], capture_output=True,
                                 text=True, check=True).stdout
        self.assertIn("RESULTAT=success TOKENS in=500 cache_read=400 out=30 reasoning=5", out)
        self.assertIn("x2  npm test", out)
        self.assertIn("9000  command_execution: npm test", out)
        self.assertTrue(out.rstrip().endswith("Icône : ✅"))


if __name__ == "__main__":
    unittest.main()
