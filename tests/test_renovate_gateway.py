import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("sync", ROOT / "scripts/sync-gateway-image.py")
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)


class RenovateGateway(unittest.TestCase):
    def test_renovate_contract(self):
        config = json.loads((ROOT / "renovate.json").read_text())
        rule = next(rule for rule in config["packageRules"] if "postUpgradeTasks" in rule)
        self.assertEqual(rule["postUpgradeTasks"]["fileFilters"], [sync.CONTRACT])
        self.assertFalse(rule["automerge"])
        self.assertTrue(sync.sync(check=True))

    def test_upgrade_is_atomic_and_does_not_inherit_attestation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in (sync.COMPOSE, sync.CONTRACT):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(ROOT / name, root / name)
            path = root / sync.COMPOSE
            before = json.loads((root / sync.CONTRACT).read_text())
            target = before["target"]
            new = "ghcr.io/openclaw/openclaw:2027.1.1@sha256:" + "a" * 64
            path.write_text(path.read_text().replace(target["image"] + "@" + target["image_digest"], new))
            self.assertFalse(sync.sync(root, check=True))
            self.assertTrue(sync.sync(root))
            after = json.loads((root / sync.CONTRACT).read_text())
            self.assertEqual(after["target"]["image"] + "@" + after["target"]["image_digest"], new)
            self.assertEqual(after["target"]["image_provenance"], "ghcr_official_digest_pinned_unverified")
            self.assertEqual(before["gates"], after["gates"])
            self.assertTrue(sync.sync(root, check=True))
            self.assertTrue(sync.sync(root))
            path.write_text(path.read_text().replace(new, "ghcr.io/openclaw/openclaw:latest"))
            with self.assertRaises(ValueError):
                sync.sync(root)


if __name__ == "__main__":
    unittest.main()
