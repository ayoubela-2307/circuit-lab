"""The installed skill works without the project: its lab starts, and the example of the guide delivers a circuit."""
import re
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

from helpers import ROOT

sys.path.insert(0, str(ROOT))

import install

# Kept from one launch to the next: preparing the game for a new copy takes up to a quarter of an hour.
COPY = ROOT / "out" / "installed copy" / "redstone"


class Installed(unittest.TestCase):
    def test_installed_copy_delivers(self):
        # During development, the repository is not always committed.
        with patch.object(install, "_uncommitted", return_value=""):
            self.assertEqual(install.main([str(COPY)]), 0)
        shutil.rmtree(COPY / "out", ignore_errors=True)
        example = re.search(r"```python\n(.*?)```", (COPY / "docs/redkit.md").read_text(encoding="utf-8"), re.S)[1]
        done = subprocess.run([sys.executable, "-X", "utf8", "-c", example], cwd=COPY, capture_output=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Circuit delivered in", done.stdout)
        self.assertTrue((COPY / "out/example/two-relays/two-relays.litematic").exists())


if __name__ == "__main__":
    unittest.main()
