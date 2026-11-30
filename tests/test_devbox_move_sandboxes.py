"""Stale sandboxes leave OpenClaw's prune path by rename; anything else stays."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/coder/devbox-move-sandboxes.sh"


class MoveSandboxes(unittest.TestCase):
    def test_moves_only_named_sandboxes(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(subprocess.run, ["rm", "-rf", str(tmp)])
        root, trash = tmp / "sandboxes", tmp / "trash"
        for name in ("openclaw-ssh-workspace-old", "openclaw-ssh-workspace-new", "other"):
            (root / name / "f").mkdir(parents=True)
        out = subprocess.run(["sh", str(SCRIPT), "openclaw-ssh-workspace-old", "other", "openclaw-ssh-workspace-gone"],
                             env=dict(os.environ, SANDBOX_ROOT=str(root), SANDBOX_TRASH=str(trash)),
                             capture_output=True, text=True, check=True).stdout
        self.assertEqual(out.strip(), "moved=1")
        self.assertEqual(sorted(p.name for p in root.iterdir()), ["openclaw-ssh-workspace-new", "other"])
        self.assertTrue((trash / "openclaw-ssh-workspace-old" / "f").is_dir())


if __name__ == "__main__":
    unittest.main()
