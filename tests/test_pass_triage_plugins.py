"""Contrats du pilote v1 : Git local, faux gh/just, aucun réseau ni HOME réel."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import test_pass_triage_local as fixtures

SPEC = importlib.util.spec_from_file_location("pass_triage_plugins", fixtures.SCRIPT)
ENGINE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ENGINE)
PLUGIN = "fastapi-roadmap-v1"
PATH = "scripts/agent_plugins/fastapi_roadmap.py"
SOURCE = "docs/engineering-roadmap.md"
ROADMAP = "## P0 — Priorités\n| ID | Travail | Étape |\n|---|---|---|\n| H05 | CODED | preuve |\n| H17 | CODED | preuve |\n"
ADAPTER = b'''import json, os, sys
assert "TEST_SECRET_NOT_FOR_PLUGIN" not in os.environ
assert os.environ["AGENT_EXECUTION_MODE"] == "offline"
r = json.load(sys.stdin)
fact = {k: r[k] for k in ("schema", "plugin", "repo", "phase", "head", "base")}
fact.update(status="PASS", candidates=[], checks=[])
source = "docs/engineering-roadmap.md"
if r["phase"] == "collect":
    fact["candidates"] = [{"id":"H05","source":source,"line":4,"command_id":"inspect-roadmap"}]
else:
    fact["checks"] = [{"id":"priority-order" if r["phase"] == "validate" else "roadmap-source",
                       "status":"PASS","source":source,"line":4}]
print(json.dumps(fact))
'''


class PluginFlow(unittest.TestCase):
    def setUp(self):
        f = fixtures.LocalFlow("test_explicit_root_main_profile_and_private_cache")
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.f = f
        self.clone = f.clone
        f.url.write_text("https://github.com/AlbanAndrieu/fastapi-sample.git")
        f.write_bin("just", "#!/bin/sh\necho PASS\n")
        (self.clone / "scripts/agent_plugins").mkdir()
        (self.clone / PATH).write_bytes(ADAPTER)
        (self.clone / SOURCE).write_text(ROADMAP)
        (self.clone / "docs/homelab-security-roadmap.md").write_text("# Roadmap\n")
        (self.clone / "scripts/agent-publish.sh").write_text("exit 0\n")
        f.git(self.clone, "add", "scripts/agent_plugins", SOURCE, "docs/homelab-security-roadmap.md", "scripts/agent-publish.sh")
        f.git(self.clone, "commit", "-qm", "plugin fixture")
        self.base()
        registry = ENGINE.PLUGINS[PLUGIN]._replace(sha256=hashlib.sha256(ADAPTER).hexdigest())
        mock = patch.dict(ENGINE.PLUGINS, {PLUGIN: registry})
        mock.start()
        self.addCleanup(mock.stop)
        home = f.root / "fixture-home"
        home.mkdir()
        env = patch.dict(os.environ, {**f.env, "HOME": str(home), "TEST_SECRET_NOT_FOR_PLUGIN": "never-echo"}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        old_umask = os.umask(0o077)
        self.addCleanup(os.umask, old_umask)

    def base(self):
        self.f.git(self.clone, "push", "-q", "origin", "HEAD:master")
        self.f.git(self.clone, "fetch", "-q", "origin", "master")
        self.f.sha = self.f.git(self.clone, "rev-parse", "HEAD")
        self.f.gh()

    def tool(self, action, ident=PLUGIN):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = ENGINE.local_main(action, str(self.clone), ident)
        return rc, out.getvalue()

    def cache(self):
        return list((self.clone / ".git/pass-triage-local").glob("*/check-*.json"))

    def test_single_item_local_pilot_and_cache(self):
        rc, start = self.tool("start")
        self.assertEqual(rc, 0)
        self.assertEqual(sum(line.startswith("ITEM :") for line in start.splitlines()), 1)
        self.assertIn("ITEM : ROADMAP : traite l'item `H05`", start)
        self.assertIn("--plugin fastapi-roadmap-v1", start)
        self.assertIn("Extension : PASS", start)
        self.assertEqual(len(self.cache()), 1)
        self.assertEqual(self.tool("check"), self.tool("check"))
        self.assertEqual(len(self.cache()), 1)
        result = self.tool("report")[1]
        self.assertIn("État tests : TESTED", result)
        self.assertIn("NO_REPLY : interdit", result)
        self.assertNotIn("PUBLICATION_AUTORISÉE", result)
        self.assertNotIn("never-echo", result + start)
        rc, text = self.tool("report", None)
        self.assertEqual(rc, 2)
        self.assertIn("PLUGIN_SESSION_CHANGED", text)

    def test_existing_red_ci_takes_precedence(self):
        self.f.gh(conclusion="failure")
        start = self.tool("start")[1]
        self.assertIn("Extension : PASS", start)
        self.assertIn("ITEM : CI_ROUGE", start)
        report = self.tool("report")[1]
        self.assertIn("Icône : ⚠️", report)
        self.assertIn("NO_REPLY : interdit", report)

    def test_native_gate_fail_not_overridden(self):
        self.f.write_bin("just", "#!/bin/sh\nexit 9\n")
        start = self.tool("start")[1]
        self.assertIn("Extension : PASS", start)
        self.assertIn("ITEM : PORTE : FAIL", start)
        self.assertIn("État tests : NOT_RUN", self.tool("report")[1])

    def test_unreviewed_bytes_never_executed(self):
        modified = b'raise RuntimeError("unapproved source must not run")\n'
        (self.clone / PATH).write_bytes(modified)
        self.f.git(self.clone, "commit", "-qam", "changed plugin")
        self.base()
        start = self.tool("start")[1]
        self.assertIn("PLUGIN_DIGEST_MISMATCH", start)
        self.assertIn("ITEM : PLUGIN_BLOQUÉ", start)
        report = self.tool("report")[1]
        self.assertIn("État tests : NOT_RUN", report)
        self.assertIn("Icône : ⚠️", report)
        self.assertNotIn("unapproved source", start + report)

    def test_symlink_blob_refused(self):
        (self.clone / PATH).unlink()
        (self.clone / PATH).symlink_to(self.clone / SOURCE)
        self.f.git(self.clone, "commit", "-qam", "symlink plugin")
        self.base()
        start = self.tool("start")[1]
        self.assertIn("PLUGIN_BLOB_MISSING", start)
        self.assertIn("ITEM : PLUGIN_BLOQUÉ", start)

    def test_missing_blob_and_unregistered_plugin(self):
        rc, out = self.tool("start", "unknown")
        self.assertEqual(rc, 2)
        self.assertIn("PLUGIN_NON_AUTORISE", out)
        self.f.git(self.clone, "rm", PATH)
        self.f.git(self.clone, "commit", "-qm", "remove plugin")
        self.base()
        self.assertIn("PLUGIN_BLOB_MISSING", self.tool("start")[1])
        self.assertIn("État tests : NOT_RUN", self.tool("report")[1])

    def test_new_sha_requires_fresh_proof(self):
        self.tool("start")
        (self.clone / SOURCE).write_text(ROADMAP + "\n# New commit\n")
        self.f.git(self.clone, "commit", "-qam", "new sha")
        self.assertIn("État tests : NOT_RUN", self.tool("report")[1])
        self.assertIn("Extension : PASS", self.tool("check")[1])
        self.assertEqual(len(self.cache()), 2)
        self.assertIn("État tests : TESTED", self.tool("report")[1])

    def test_cache_identity_change_refused(self):
        self.tool("start")
        alternate = ENGINE.PLUGINS[PLUGIN]._replace(sha256="0" * 64)
        with patch.dict(ENGINE.PLUGINS, {PLUGIN: alternate}):
            rc, text = self.tool("report")
            self.assertEqual(rc, 2)
            self.assertIn("PLUGIN_SESSION_CHANGED", text)

    def test_missing_required_cached_fact_is_not_green(self):
        self.tool("start")
        path = self.cache()[0]
        cached = json.loads(path.read_text())
        cached["result"]["plugin"]["facts"]["validate"]["checks"] = []
        path.write_text(json.dumps(cached))
        self.assertIn("État tests : NOT_RUN", self.tool("report")[1])

    def test_plugin_not_activated_by_default(self):
        start = self.tool("start", None)[1]
        self.assertNotIn("Extension :", start)
        self.assertIn("Porte : PASS", start)
        self.assertIn("PLUGIN_SESSION_CHANGED", self.tool("report")[1])


class PluginSchema(unittest.TestCase):
    def setUp(self):
        self.spec = ENGINE.PLUGINS[PLUGIN]
        self.request = {"schema": ENGINE.PLUGIN_SCHEMA, "repo": "fastapi-sample", "plugin": PLUGIN,
                        "phase": "collect", "head": "a" * 40, "base": "b" * 40,
                        "mode": "offline", "sources": {SOURCE: ROADMAP}}
        self.fact = {k: self.request[k] for k in ("schema", "plugin", "repo", "phase", "head", "base")}
        self.fact.update(status="PASS", candidates=[
            {"id": "H05", "source": SOURCE, "line": 4, "command_id": "inspect-roadmap"}], checks=[])

    def test_invalid_result_never_executes_or_proves_success(self):
        for changed in (
            dict(self.fact, head="0" * 40), dict(self.fact, schema="v99"),
            dict(self.fact, icon="✅"), dict(self.fact, candidates=[]),
            dict(self.fact, candidates=[dict(self.fact["candidates"][0], command_id="git push")]),
            dict(self.fact, candidates=[dict(self.fact["candidates"][0], line=True)]),
            dict(self.fact, candidates=[dict(self.fact["candidates"][0], id="H17")]),
        ):
            with self.subTest(changed=changed), self.assertRaises(ENGINE.PluginError):
                ENGINE.plugin_response(json.dumps(changed).encode(), self.request, self.spec)
        with self.assertRaises(ENGINE.PluginError):
            ENGINE.plugin_response(b'{"schema":"v1","schema":"v2"}', self.request, self.spec)
        self.assertEqual(ENGINE.plugin_response(json.dumps(self.fact).encode(), self.request, self.spec)["status"], "PASS")

    def test_missing_validation_check(self):
        request = dict(self.request, phase="validate")
        fact = dict(self.fact, phase="validate", candidates=[])
        with self.assertRaisesRegex(ENGINE.PluginError, "PLUGIN_CHECK_MISSING"):
            ENGINE.plugin_response(json.dumps(fact).encode(), request, self.spec)

    def test_timeout_and_output_limit(self):
        root = Path(__file__).parent
        with self.assertRaisesRegex(ENGINE.PluginError, "PLUGIN_TIMEOUT"):
            ENGINE.bounded_process([sys.executable, "-c", "import time; time.sleep(3)"], root, timeout=.1)
        with self.assertRaisesRegex(ENGINE.PluginError, "PLUGIN_OUTPUT_LIMIT"):
            ENGINE.bounded_process([sys.executable, "-c", "print('x'*20000)"], root, limit=32)
        with self.assertRaisesRegex(ENGINE.PluginError, "PLUGIN_PROCESS_FAILED"):
            ENGINE.bounded_process([sys.executable, "-c", "import sys; sys.exit(7)"], root)


if __name__ == "__main__":
    unittest.main()
