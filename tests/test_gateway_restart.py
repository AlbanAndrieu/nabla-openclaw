"""Offline tests for the between-passes Gateway restart (stubbed ssh, no Gateway)."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/coder/restart-gateway-truenas.sh"


class GatewayRestart(unittest.TestCase):
    def run_script(self, jobs, *args):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "jobs.json").write_text("Config warnings\n" + json.dumps({"jobs": jobs}))
        ssh = tmp / "ssh"
        # Plays the remote Gateway: cron list from the fixture, healthy at once, records commands.
        ssh.write_text(f'#!/usr/bin/env bash\necho "${{@: -1}}" >> {tmp}/calls\n'
                       'case "${@: -1}" in\n'
                       f'  *"cron list"*) cat {tmp}/jobs.json ;;\n'
                       '  *inspect*) echo healthy ;;\n'
                       'esac\n')
        ssh.chmod(0o755)
        result = subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True, timeout=30,
                                env={**os.environ, "PATH": f"{tmp}:{os.environ['PATH']}"})
        calls = (tmp / "calls").read_text() if (tmp / "calls").exists() else ""
        return result, "docker restart" in calls

    @staticmethod
    def job(name, next_in_s, running=False):
        state = {"nextRunAtMs": int((time.time() + next_in_s) * 1000)}
        if running:
            state["runningAtMs"] = int(time.time() * 1000)
        return {"name": name, "enabled": True, "state": state}

    def test_running_pass_refuses_even_apply(self):
        result, restarted = self.run_script([self.job("nabla-compose-roadmap-pass", 3000, running=True)], "apply")
        self.assertEqual((result.returncode, restarted), (3, False))
        self.assertIn("pass_window=busy running=nabla-compose-roadmap-pass", result.stdout)

    def test_pass_starting_within_five_minutes_refuses(self):
        result, restarted = self.run_script([self.job("fastapi-sample-roadmap-pass", 120)], "apply")
        self.assertEqual((result.returncode, restarted), (3, False))

    def test_check_between_passes_changes_nothing(self):
        result, restarted = self.run_script([self.job("nabla-yubikey-roadmap-pass", 900)])
        self.assertEqual((result.returncode, restarted), (0, False))
        self.assertIn("pass_window=free next=nabla-yubikey-roadmap-pass", result.stdout)

    def test_apply_between_passes_restarts_and_waits_for_health(self):
        result, restarted = self.run_script([self.job("nabla-yubikey-roadmap-pass", 900)], "apply")
        self.assertEqual((result.returncode, restarted), (0, True), result.stderr)
        self.assertIn("gateway_health=healthy", result.stdout)


if __name__ == "__main__":
    unittest.main()
