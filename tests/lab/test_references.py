"""The rules of the guides, each one in the real game and in the four orientations."""
import sys
import unittest

from helpers import ROOT, out_dir

sys.path.append(str(ROOT / "tests"))
from rules import RULES

from redkit import lab, robust
from redkit.circuit import settle_all


class References(unittest.TestCase):
    def test_rules(self):
        out = out_dir(type(self))
        settled = settle_all([case["circuit"] for case in RULES.values()], out)
        cases = [{**case, "id": f"{name}-r{angle}", "circuit": found.to_json(),
                  "placement": {"rotation": angle, "chunk": [1, 1]}}
                 for (name, case), found in zip(RULES.items(), settled) for angle in robust.ROTATIONS]
        for result in lab.run_cases(cases, out)["cases"]:
            with self.subTest(result["id"]):
                self.assertTrue(result["ok"], result["failure"])


if __name__ == "__main__":
    unittest.main()
