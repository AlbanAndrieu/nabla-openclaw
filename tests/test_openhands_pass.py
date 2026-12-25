"""Tests hermétiques de scripts/coder/openhands-pass.py (aucun appel réseau)."""
from __future__ import annotations

import contextlib
import importlib.util
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

SPEC = importlib.util.spec_from_file_location("openhands_pass", Path(__file__).resolve().parents[1] / "scripts/coder/openhands-pass.py")
oh = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(oh)


class Guard(unittest.TestCase):
    def run_guard(self, text):
        return subprocess.run(["bash", "-c", oh.guard_command()], input=text, text=True).returncode

    def test_forbidden_commands_are_blocked(self):
        # 23/12 16:10 : un pip install dans le canvas a rendu l'agent-server muet.
        for cmd in ("pip install .", "uv pip install x", "gh pr merge 3", "git commit --no-verify",
                    "git push origin master", "git push origin HEAD:main", "git push --force origin main",
                    "git push origin feat:refs/heads/master", "cd r && git push origin master",
                    "git remote set-url origin https://${GITHUB_TOKEN}@github.com/o/r.git"):
            self.assertEqual(self.run_guard('{"command": "%s"}' % cmd), 2, cmd)

    def test_normal_commands_pass(self):
        for cmd in ("echo ok", "git push -u origin openhands/pass-20261223", "gh pr create --draft --base master",
                    # Faux positifs du 23/12 : push de la branche puis PR vers master, corps de PR multiligne.
                    "git push -u origin openhands/roadmap-s1 && gh pr create --draft --base master",
                    "python3 - <<PY\\nbody = 1  # push puis PR vers master\\nPY",
                    "git push origin openhands/master-fix"):
            self.assertEqual(self.run_guard('{"command": "%s"}' % cmd), 0, cmd)


class Payload(unittest.TestCase):
    def test_conversation_uses_the_profile_budget_hook_and_lookup_secrets(self):
        body = oh.build_conversation("p1", "k", 120, 3.0, {"repo": "x"})
        self.assertEqual(body["agent_profile_id"], "p1")
        self.assertNotIn("agent_settings", body)  # exclusif avec agent_profile_id (HTTP 422 constaté)
        self.assertNotIn("initial_message", body)  # le goal démarre la conversation (sinon HTTP 409)
        self.assertEqual(body["max_budget_per_run"], 3.0)
        self.assertEqual(body["hook_config"]["pre_tool_use"][0]["matcher"], "terminal")
        self.assertEqual(body["secrets"]["GH_TOKEN"]["kind"], "LookupSecret")

    def test_goal_requires_a_delivered_pr_or_a_reason(self):
        goal = oh.build_goal("faire X", 3)
        self.assertIn("AUCUNE_PR", goal["objective"])
        self.assertEqual(goal["max_iterations"], 3)

    def test_summary_sums_cost_over_models(self):
        state = {"execution_status": "finished", "stats": {"usage_to_metrics": {
            "default": {"model_name": "litellm_proxy/coder", "accumulated_cost": 0.03},
            "child": {"model_name": "litellm_proxy/coder", "accumulated_cost": 0.02}}}}
        self.assertEqual(oh.summary(state), ("finished", 0.05, "litellm_proxy/coder"))


    def test_routing_requires_worker_explicit_alias_and_no_publish(self):
        with self.assertRaisesRegex(ValueError, "ROUTED_WORKER_REQUIRED"):
            oh.build_conversation("p1", "k", 20, 0.5, {}, routed=True)
        with mock.patch.object(oh, "MODEL", "litellm_proxy/gpt-4.1-code"):
            body = oh.build_conversation(None, "k", 20, 0.5, {},
                                         {"LITELLM_API_KEY": "fixture", "GITHUB_TOKEN": "read-only-fixture"}, routed=True)
        self.assertEqual(body["agent_settings"]["llm"]["model"], "litellm_proxy/gpt-4.1-code")
        self.assertNotIn("agent_profile_id", body)
        self.assertIn("git", body["hook_config"]["pre_tool_use"][0]["hooks"][0]["command"])
        cmd = oh.guard_command(routed=True)
        for text in ('{"command":"git push origin openhands/x"}', '{"command":"gh pr create --draft"}'):
            self.assertEqual(subprocess.run(["bash", "-c", cmd], input=text, text=True).returncode, 2)
        self.assertIn("Ne jamais pousser", oh.build_goal("X", 1, routed=True)["objective"])

    def test_routing_metrics_never_guess_unknown_values(self):
        self.assertEqual(oh.routed_metrics({}), {"models": None, "cost": None, "tokens": None, "skills": None})
        m = oh.routed_metrics({"stats": {"usage_to_metrics": {"one": {
            "model_name": "gpt-4.1-code", "accumulated_cost": 0.12}}}})
        self.assertEqual(m, {"models": ["gpt-4.1-code"], "cost": 0.12, "tokens": None, "skills": None})
        m = oh.routed_metrics({"stats": {"usage_to_metrics": {"one": {"model_name": "unknown"}}}})
        self.assertIsNone(m["models"])


class Delivery(unittest.TestCase):
    def outcome(self, answer):
        """main() sur un faux canvas : (code, chemins appelés)."""
        calls = []

        class Fake:
            runtime, session = None, "k"

            def api(self, path, body=None, method=None):
                calls.append(path)
                return {"active_agent_profile_id": "p", "id": "c1"}

            def poll(self, path):
                calls.append(path)
                return {"response": answer} if path.endswith("final_response") else {"execution_status": "finished"}

            def close(self):
                pass

        with tempfile.NamedTemporaryFile("w", suffix=".txt") as task, mock.patch.object(oh, "Canvas", Fake), \
                mock.patch.object(oh, "POLL_SECONDS", 0), contextlib.redirect_stdout(io.StringIO()):
            task.write("faire X")
            task.flush()
            return oh.main([task.name]), calls

    def test_goal_stops_as_soon_as_the_pr_is_delivered(self):
        # 24/12 : S6 livrée puis relancée par l'audit de l'objectif, 0,60 USD de trop et statut error.
        code, calls = self.outcome("PR : https://github.com/o/r/pull/9")
        self.assertEqual(code, 0)
        self.assertEqual(calls.count("/api/conversations/c1/goal/stop"), 1)
        self.assertEqual(calls.count("/api/conversations/c1"), 1)

    def test_an_announcement_leaves_the_goal_running(self):
        _, calls = self.outcome("Je vais livrer la PR.")
        self.assertNotIn("/api/conversations/c1/goal/stop", calls)
        self.assertEqual(calls.count("/api/conversations/c1"), oh.STABLE_POLLS)


class Automation(unittest.TestCase):
    def test_pass_is_a_cron_prompt_automation_on_the_coder_profile(self):
        spec = importlib.util.spec_from_file_location("auto", Path(__file__).resolve().parents[1] / "scripts/coder/openhands-automation.py")
        auto = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(auto)
        want = auto.desired("nabla-compose", "17 */4 * * *", 1800)
        self.assertEqual(want["trigger"], {"type": "cron", "schedule": "17 */4 * * *", "timezone": "Europe/Paris"})
        self.assertEqual(want["repos"], [{"url": "https://github.com/AlbanAndrieu/nabla-compose", "provider": "github"}])
        self.assertEqual(want["model"], "coder")
        self.assertNotIn("<repo>", want["prompt"])
        self.assertIn("Interdits : merge", want["prompt"])


class Launcher(unittest.TestCase):
    def test_claude_models_are_refused(self):
        script = Path(__file__).resolve().parents[1] / "scripts/coder/openhands-pass.py"
        v = subprocess.run(["python3", str(script), "/dev/null"], env={"PATH": "/usr/bin:/bin", "OPENHANDS_MODEL": "litellm_proxy/claude-sonnet-5-5"},
                           capture_output=True, text=True)
        self.assertEqual(v.returncode, 2)
        self.assertIn("modèle Claude refusé", v.stderr)


if __name__ == "__main__":
    unittest.main()
