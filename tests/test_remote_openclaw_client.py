"""Remote client safety, using fake HOME / CLI / SSH only."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/workstation/openclaw-remote-client.py"
sys.path.insert(0, str(SCRIPT.parent))
spec = importlib.util.spec_from_file_location("remote_openclaw_client", SCRIPT)
client = importlib.util.module_from_spec(spec)
spec.loader.exec_module(client)


class RemoteClientTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.env = {"HOME": str(self.home), "PATH": "/usr/bin", client.TOKEN: "synthetic-token",
                    "OPENCLAW_GATEWAY_URL": "ws://wronghost:18789", "OPENCLAW_CONFIG_PATH": "/wrong",
                    "OPENCLAW_GATEWAY_PASSWORD": "stale", "OPENCLAW_PROFILE": "old",
                    "BW_SESSION": "synthetic-vault", "NODE_OPTIONS": "--require /wrong"}

    def test_setup_private_idempotent_and_does_not_touch_legacy(self):
        legacy = self.home / ".openclaw"
        legacy.mkdir()
        (legacy / "openclaw.json").write_text("legacy unchanged")
        target = client.profile(self.home, setup=True)
        self.assertEqual(target.parent.stat().st_mode & 0o777, 0o700)
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)
        self.assertEqual(client.profile(self.home, setup=True), target)
        self.assertEqual(client.profile(self.home, setup=False), target)
        self.assertEqual((legacy / "openclaw.json").read_text(), "legacy unchanged")

    def test_existing_divergent_config_or_link_is_never_overwritten(self):
        target = client.profile(self.home, setup=True)
        target.write_text("other config")
        with self.assertRaises(client.Blocked):
            client.profile(self.home, setup=True)
        self.assertEqual(target.read_text(), "other config")
        target.unlink()
        target.symlink_to(self.home / "missing")
        with self.assertRaises((client.Blocked, client.UnsafePath)):
            client.profile(self.home, setup=True)
        self.assertTrue(target.is_symlink())

    def test_setup_check_fails_if_profile_missing_or_directory_shared(self):
        with self.assertRaisesRegex(client.Blocked, "remote_profile_missing"):
            client.profile(self.home, setup=False)
        directory = self.home / client.PROFILE
        directory.mkdir()
        directory.chmod(0o755)  # mkdir's mode is masked by the umask (0007 leaves no "other" bit)
        with self.assertRaisesRegex(client.Blocked, "unsafe_remote_profile_directory"):
            client.profile(self.home, setup=True)

    def test_pinned_cli_requires_exact_manifest_and_safe_files(self):
        install = client.load_contract().install(self.home)
        for file in (install.node, install.entry):
            file.parent.mkdir(parents=True, exist_ok=True)
            file.touch()
            file.chmod(0o700)
        install.manifest.write_text(json.dumps({"name": "openclaw", "version": "0.0.0"}))
        install.manifest.chmod(0o600)  # write_text follows the umask: 0007 would leave it group-writable
        with self.assertRaisesRegex(client.Blocked, "pinned_cli_version_mismatch"):
            client.verified_cli(self.home)
        install.manifest.write_text(json.dumps({"name": "openclaw", "version": client.load_contract().openclaw_version}))
        self.assertEqual(client.verified_cli(self.home), [str(install.node), str(install.entry)])
        install.entry.chmod(0o777)
        with self.assertRaisesRegex(client.Blocked, "pinned_cli_unverified"):
            client.verified_cli(self.home)

    def test_local_guard_never_accepts_active_or_unknown_gateway(self):
        (self.home / ".openclaw").mkdir()
        (self.home / ".openclaw/openclaw.json").touch()
        def fake(state):
            def run(args):
                if "LoadState" in args:
                    return "loaded"
                if "ActiveState" in args:
                    return state
                return ""
            return run
        client.local_guard(self.home, fake("inactive"))
        for state in ("active", "activating", ""):
            with self.assertRaisesRegex(client.Blocked, "legacy_gateway_not_confirmed_stopped"):
                client.local_guard(self.home, fake(state))
        with self.assertRaisesRegex(client.Blocked, "workstation_unverified"):
            client.local_guard(self.home, lambda args: "")

    def test_client_env_explicit_profile_only_gateway_credential(self):
        target = client.profile(self.home, setup=True)
        env = client.client_environment(target, self.env)
        self.assertEqual(env["OPENCLAW_STATE_DIR"], str(target.parent))
        self.assertEqual(env["OPENCLAW_CONFIG_PATH"], str(target))
        self.assertEqual(env["OPENCLAW_PROFILE"], "truenas")
        self.assertEqual(env[client.TOKEN], "synthetic-token")
        for key in ("OPENCLAW_GATEWAY_URL", "OPENCLAW_GATEWAY_PASSWORD", "BW_SESSION", "NODE_OPTIONS"):
            self.assertNotIn(key, env)
        with self.assertRaisesRegex(client.Blocked, "gateway_token_not_provided"):
            client.client_environment(target, {})

    def fake_runner(self, *, start_rc=0, cli_rc=0, cleanup_rc=0):
        calls = []
        def run(args, **kw):
            calls.append((args, kw))
            if args[0] == "ssh":
                self.assertNotIn(client.TOKEN, kw["env"])
                self.assertNotIn("BW_SESSION", kw["env"])
                if "-f" in args:
                    if start_rc == 0:
                        Path(args[args.index("-S")+1]).touch()
                    return subprocess.CompletedProcess(args, start_rc)
                if "exit" in args:
                    return subprocess.CompletedProcess(args, cleanup_rc)
                return subprocess.CompletedProcess(args, 0)
            self.assertEqual(kw["env"][client.TOKEN], "synthetic-token")
            self.assertNotIn("synthetic-token", args)
            return subprocess.CompletedProcess(args, cli_rc)
        return calls, run

    def test_managed_tunnel_requires_success_before_client_and_cleans_up(self):
        target = client.profile(self.home, setup=True)
        cli = ["/fake/node", "/fake/openclaw.mjs"]
        calls, runner = self.fake_runner()
        self.assertEqual(client.run_client("health", target, cli, self.env, runner), 0)
        self.assertEqual(len(calls), 4)
        self.assertIn("ExitOnForwardFailure=yes", calls[0][0])
        self.assertIn("StrictHostKeyChecking=yes", calls[0][0])
        self.assertIn("Ciphers=-3des-cbc,*-cbc,arcfour*,none", calls[0][0])
        self.assertIn("MACs=-hmac-md5*,hmac-sha1-96*,umac-64*,none", calls[0][0])
        self.assertIn("HostKeyAlgorithms=-ssh-dss*,ssh-rsa,ssh-rsa-cert-v01@openssh.com", calls[0][0])
        self.assertIn(client.FORWARD, calls[0][0])
        self.assertEqual(calls[2][0], cli + ["--profile", "truenas", "health"])
        self.assertEqual(calls[3][0][-3:], ["-O", "exit", "truenas"])

    def test_tunnel_conflict_never_enters_local_cli(self):
        target = client.profile(self.home, setup=True)
        calls, runner = self.fake_runner(start_rc=255)
        with self.assertRaisesRegex(client.Blocked, "ssh_tunnel_unverified_or_port_busy"):
            client.run_client("tui", target, ["/fake/node", "/fake/cli"], self.env, runner)
        self.assertEqual(len(calls), 1)

    def test_tui_uses_distinct_main_session_no_delivery_and_cleanup_on_cli_failure(self):
        target = client.profile(self.home, setup=True)
        calls, runner = self.fake_runner(cli_rc=1)
        self.assertEqual(client.run_client("tui", target, ["/fake/node", "/fake/cli"], self.env, runner), 1)
        self.assertEqual(calls[2][0][-3:], ["tui", "--session", "agent:main:workstation-google"])
        self.assertNotIn("--local", calls[2][0])
        self.assertNotIn("--deliver", calls[2][0])
        self.assertEqual(calls[-1][0][-3:], ["-O", "exit", "truenas"])

    def test_cleanup_failure_is_not_false_success(self):
        target = client.profile(self.home, setup=True)
        _, runner = self.fake_runner(cleanup_rc=1)
        with self.assertRaisesRegex(client.Blocked, "tunnel_cleanup_failed"):
            client.run_client("health", target, ["/fake/node", "/fake/cli"], self.env, runner)


if __name__ == "__main__":
    unittest.main()
