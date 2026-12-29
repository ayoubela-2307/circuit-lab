import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from redkit import disk


class RequireFree(unittest.TestCase):
    def test_refuses_below_the_threshold(self):
        with patch("shutil.disk_usage", return_value=(0, 0, int(1.9 * 1024**3))):
            with self.assertRaises(disk.DiskFull) as e:
                disk.require_free("C:\\", 2)
        self.assertIn("1.9", str(e.exception))

    def test_returns_the_free_gigabytes(self):
        with patch("shutil.disk_usage", return_value=(0, 0, 5 * 1024**3)):
            self.assertEqual(disk.require_free("C:\\", 2), 5.0)


if __name__ == "__main__":
    unittest.main()
