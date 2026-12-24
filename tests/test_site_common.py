"""Contrat de la source commune des hooks des deux sites."""

import copy
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("site_common", ROOT / "scripts/sites/check_common.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

CONFIG = {
    "repos": [
        {"repo": "https://github.com/a/b.git", "rev": "v2",
         "hooks": [{"id": "x", "name": "libellé libre", "exclude": "propre au site", "args": ["-i"]}]},
        {"repo": "local", "hooks": [{"id": "propre", "entry": "true"}]},
    ]
}


class SiteCommonTest(unittest.TestCase):
    def test_labels_and_exclusions_stay_free(self):
        hooks = MODULE.hooks_of(CONFIG)
        self.assertEqual(hooks["a/b#x"], {"rev": "v2", "args": ["-i"]})

    def test_drift_reports_version_option_and_missing_hook(self):
        common = {"a/b#x": {"rev": "v2", "args": ["-i"]}}
        self.assertEqual(MODULE.hook_drift(common, MODULE.hooks_of(CONFIG)), [])
        for change in ({"rev": "v1"}, {"args": []}):
            config = copy.deepcopy(CONFIG)
            if "rev" in change:
                config["repos"][0]["rev"] = change["rev"]
            else:
                config["repos"][0]["hooks"][0]["args"] = change["args"]
            self.assertEqual(len(MODULE.hook_drift(common, MODULE.hooks_of(config))), 1)
        self.assertEqual(MODULE.hook_drift(common, {}), ["hook absent : a/b#x"])

    def test_first_allowlist_must_match(self):
        common = {"paths": ["a"], "regexes": ["b"]}
        text = "[[allowlists]]\npaths = ['a']\nregexes = ['b']\n[[allowlists]]\npaths = ['site']\n"
        self.assertEqual(MODULE.allowlist_drift(common, text), [])
        self.assertEqual(len(MODULE.allowlist_drift(common, text.replace("'a'", "'z'"))), 1)
        self.assertEqual(len(MODULE.allowlist_drift(common, "title = 'vide'\n")), 2)

    def test_reference_keeps_the_reviewed_guards(self):
        common = json.loads((ROOT / "policies/sites/common.json").read_text(encoding="utf-8"))
        self.assertEqual(common["hooks"]["betterleaks/betterleaks#betterleaks"]["entry"],
                         "betterleaks dir --redact --config .betterleaks.toml")
        self.assertNotIn("nda-guard", json.dumps(common))
        self.assertIn("scripts/security/zap-rate-limit-hook.py", common["files"])
        for path, sha in common["files"].items():
            self.assertRegex(sha, r"^[0-9a-f]{64}$", path)
        for path in common["betterleaks"]["paths"]:
            self.assertFalse(path.startswith("."), path)


if __name__ == "__main__":
    unittest.main()
