import sys
import unittest

from helpers import ROOT, out_dir

sys.path.insert(0, str(ROOT / "tests"))

import evaluation

from redkit.circuit import Circuit

RELAY = {"start": (0, 1, 0), "arrival": (0, 0, 1)}


class Judge(unittest.TestCase):
    def test_count_and_possible_endings(self):
        """The judge reads the exact number of items that arrived, and accepts either ending, never neither."""
        circuit = Circuit()
        circuit.set((0, 1, 0), "chest[facing=north]")
        circuit.set((0, 0, 0), "hopper[facing=south]")
        circuit.set((0, 0, 1), "chest[facing=south]")
        for name, pos in RELAY.items():
            circuit.port(name, pos)
        gives = [evaluation.act(5, "insert", "start", item="coal", count=7)]
        seen = []
        count = evaluation.Count(gives, 200, {"coal": ("arrival", "coal"), "iron": ("arrival", "raw_iron")}, lambda read: seen.append(read) or [])
        here = evaluation.scenario([evaluation.block(0, 5, "arrival", "chest")])
        gone = evaluation.scenario([evaluation.block(0, 5, "arrival", "air")])
        trials, faults = evaluation.played(circuit, evaluation.Request(RELAY, [[gone, here]], [count]), out_dir(type(self)))
        self.assertEqual(faults, [])
        self.assertEqual(seen, [{"coal": 7, "iron": 0}] * 4)
        self.assertGreater(trials, 4)
        _, faults = evaluation.played(circuit, evaluation.Request(RELAY, [[gone]]), out_dir(type(self)))
        self.assertTrue(faults)


if __name__ == "__main__":
    unittest.main()
