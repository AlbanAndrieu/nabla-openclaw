"""Hermetic checks for the post-cutover Google access operator paths."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
APPLY = ROOT / "scripts/heartbeat/apply-google-truenas.sh"
CHECK = ROOT / "scripts/workstation/check-google-truenas.sh"


class GoogleWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.bin = Path(self.temp.name)
        self.log = self.bin / "calls"
        self.env = {**os.environ, "PATH": str(self.bin) + ":" + os.environ["PATH"],
                    "CALL_LOG": str(self.log), "NABLA_RUNTIME_CHANGE_APPROVED": ""}
        self.fake("ssh", 'printf "%s\\n" "$@" >> "$CALL_LOG"; cat >/dev/null; exit "${SSH_RC:-0}"')

    def fake(self, name, body):
        path = self.bin / name
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o700)

    def invoke(self, script):
        return subprocess.run([str(script)], capture_output=True, text=True,
                              env=self.env, cwd=ROOT, stdin=subprocess.DEVNULL, timeout=8)

    def test_apply_requires_approval_and_never_ssh_before_git_gate(self):
        self.assertEqual(self.invoke(APPLY).returncode, 2)
        self.assertFalse(self.log.exists())
        self.env["NABLA_RUNTIME_CHANGE_APPROVED"] = "yes"
        self.fake("git", "exit 1")
        self.assertEqual(self.invoke(APPLY).returncode, 2)
        self.assertFalse(self.log.exists())

    def test_apply_only_installs_reader_and_main_skill_as_gateway_uid(self):
        self.env["NABLA_RUNTIME_CHANGE_APPROVED"] = "yes"
        self.fake("git", "exit 0")
        result = self.invoke(APPLY)
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.log.read_text()
        self.assertEqual(calls.count("sudo -n docker exec -i --user 1000 openclaw-gateway"), 2)
        self.assertIn("/workspace/scripts/google-workspace.mjs", calls)
        self.assertIn("/workspace/skills/nabla-google-workspace/SKILL.md", calls)
        self.assertNotIn("workspace-coder", calls)
        self.assertNotIn("keyring-password", calls)
        self.assertNotIn("cron ", calls)

    def test_upload_is_idempotent_and_refuses_divergent_file(self):
        self.env["NABLA_RUNTIME_CHANGE_APPROVED"] = "yes"
        self.fake("git", "exit 0")
        # Simulate the remote shell inside an isolated fake container HOME.
        fake_home = self.bin / "fake-home"
        self.env["FAKE_HOME"] = str(fake_home)
        path = self.bin / "ssh"
        path.write_text("""#!/usr/bin/env python3
import os, shlex, subprocess, sys
argv = shlex.split(sys.argv[-1])
if argv[:8] != ["sudo", "-n", "docker", "exec", "-i", "--user", "1000", "openclaw-gateway"]:
    sys.exit(99)
argv = [a.replace("/home/node", os.environ["FAKE_HOME"], 1) if a.startswith("/home/node") else a for a in argv]
sys.exit(subprocess.run(argv[8:], check=False).returncode)
""")
        path.chmod(0o700)
        reader = fake_home / ".openclaw/workspace/scripts/google-workspace.mjs"
        skill = fake_home / ".openclaw/workspace/skills/nabla-google-workspace/SKILL.md"
        for _ in range(2):
            result = self.invoke(APPLY)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(reader.read_bytes(), (ROOT / "scripts/heartbeat/google-workspace.mjs").read_bytes())
        self.assertEqual(skill.stat().st_mode & 0o777, 0o400)
        reader.chmod(0o600)
        reader.write_text("operator divergence")
        self.assertNotEqual(self.invoke(APPLY).returncode, 0)
        self.assertEqual(reader.read_text(), "operator divergence")
        # 06/12: a reviewed earlier reader (pinned SHA-256) is replaced, nothing else.
        script = APPLY.read_text()
        previous = script.split("reader_previous=", 1)[1].split()[0]
        self.fake("sha256sum", f'read -r sum path; test "$sum" = "{previous}" && test -f "$path"')
        result = self.invoke(APPLY)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(reader.read_bytes(), (ROOT / "scripts/heartbeat/google-workspace.mjs").read_bytes())
        self.assertEqual(sorted(p.name for p in reader.parent.iterdir()), ["google-workspace.mjs"])

    def test_check_pins_remote_command_and_propagates_error(self):
        self.env["SSH_RC"] = "2"
        result = self.invoke(CHECK)
        self.assertEqual(result.returncode, 2)
        calls = self.log.read_text()
        self.assertIn("StrictHostKeyChecking=yes", calls)
        self.assertIn("sudo -n docker exec --user 1000 openclaw-gateway node "
                      "/home/node/.openclaw/workspace/scripts/google-workspace.mjs check", calls)
        self.assertEqual(calls.count("docker exec"), 1)
        self.assertIn("UNVERIFIED", result.stderr)

    def test_client_template_is_remote_only_and_coder_not_granted_skill(self):
        config = json.loads((ROOT / "deploy/workstation/remote-client.json").read_text())
        self.assertEqual(config["gateway"]["mode"], "remote")
        remote = config["gateway"]["remote"]
        self.assertEqual(remote["url"], "ws://127.0.0.1:18789")
        self.assertEqual(remote["token"], {"source": "env", "provider": "default",
                                           "id": "OPENCLAW_GATEWAY_TOKEN"})
        seed = json.loads((ROOT / "deploy/truenas/openclaw.json").read_text())
        coder = seed["agents"]["entries"]["coder"]
        self.assertNotIn("nabla-google-workspace", coder["skills"])
        self.assertEqual(coder["sandbox"]["mode"], "all")


if __name__ == "__main__":
    unittest.main()
