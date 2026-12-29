import sys
import unittest

from helpers import ROOT, out_dir
from test_broken import FILTER_SCENARIO
from test_delivery import stone_filter

sys.path.insert(0, str(ROOT / "tests"))

import sabotage

from redkit import lab
from redkit.circuit import Circuit, settle_all


class Sabotage(unittest.TestCase):
    def test_the_fault_makes_it_fail(self):
        """The original succeeds, the returned circuit fails, and it too is at rest, like a saved schematic."""
        folder = out_dir(type(self))
        whole, = settle_all([stone_filter(41)], folder)
        case = {"id": "filter", "circuit": whole.to_json(), "scenario": FILTER_SCENARIO}
        broken, changed = sabotage.broken(case, 1, folder)
        self.assertEqual(len(changed.splitlines()), 1)
        rest, = lab.settle_all([broken.to_json()], folder)
        self.assertEqual(Circuit.from_json(rest).to_json()["blocks"], broken.to_json()["blocks"], changed)
        result, = lab.run_cases([{**case, "circuit": broken.to_json()}], folder)["cases"]
        self.assertFalse(result["ok"], changed)


if __name__ == "__main__":
    unittest.main()
