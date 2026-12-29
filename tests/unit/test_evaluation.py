import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

import evaluation

from redkit.circuit import Circuit


def sign(text: str) -> str:
    return f'{{front_text:{{messages:["{text}","","",""]}}}}'


class Look(unittest.TestCase):
    """What the judge sees without launching the game."""

    def test_size_both_ways(self):
        self.assertEqual(evaluation.too_big((7, 3, 12), (12, 10, 7)), [])
        self.assertEqual(len(evaluation.too_big((8, 3, 12), (12, 10, 7))), 1)
        self.assertEqual(len(evaluation.too_big((12, 11, 7), (12, 10, 7))), 1)

    def test_room_left(self):
        circuit = Circuit()
        circuit.set((0, 0, 0), "hopper", items=[{"slot": 0, "item": "coal", "count": 41}, {"slot": 1, "item": "stick", "count": 1}])
        circuit.set((1, 0, 0), "chest[type=left]")
        circuit.set((2, 0, 0), "chest[type=right]", items=[{"slot": 3, "item": "coal", "count": 4}])
        self.assertEqual(evaluation.room(circuit, [(0, 0, 0)], "coal"), 23 + 3 * 64)
        self.assertEqual(evaluation.room(circuit, [(1, 0, 0), (2, 0, 0)], "coal"), 54 * 64 - 4)

    def test_placed_on_the_ground(self):
        circuit = Circuit()
        circuit.set((0, 0, 0), "repeater")
        circuit.set((1, 0, 0), "stone")
        circuit.set((2, 1, 0), "redstone_wire")
        evaluation.ground(circuit)
        self.assertEqual(circuit.blocks[0, -1, 0].state, "minecraft:smooth_stone")
        self.assertEqual(len(circuit.blocks), 4)  # Neither under the stone nor under the wire in the air: that defect stays.
        self.assertEqual(len(circuit.problems()), 1)

    def test_also_counts_in_a_wide_machine(self):
        circuit = Circuit()
        circuit.set((0, 0, 0), "chest")
        circuit.set((16, 0, 0), "chest")  # 17 wide: straddling two chunks wherever it is placed.
        circuit.port("here", (0, 0, 0))
        circuit.port("there", (16, 0, 0))
        seen = []
        count = evaluation.Count([], 9, {"coal": ("here", "coal"), "iron": ("there", "raw_iron")}, lambda read: seen.append(read) or [])
        answer = lambda cases, out: {"cases": [{"id": case["id"], "failure": {"kind": "expect", "actual": "7 × coal"}} for case in cases]}
        with mock.patch.object(evaluation.lab, "run_cases", answer):
            evaluation.played(circuit, evaluation.Request({}, [], [count]), Path("useless"))
        self.assertEqual(seen, [{"coal": 7, "iron": 7}] * 4)

    def test_signs(self):
        circuit = Circuit()
        circuit.set((0, 1, 0), "oak_sign", nbt=sign("Trop PETIT"))
        circuit.set((9, 1, 0), "oak_sign", nbt=sign("worth 12"))
        ports = {"small": (1, 0, 0), "far": (5, 0, 0), "l2": (8, 0, 0)}
        self.assertEqual(evaluation.unlabelled(circuit, ports, {"small": "petit"}), [])
        self.assertEqual(len(evaluation.unlabelled(circuit, ports, {"far": "petit"})), 1)
        self.assertEqual(len(evaluation.unlabelled(circuit, ports, {"l2": "2"})), 1)

    def test_chest_that_cannot_be_opened(self):
        circuit = Circuit()
        chests = {name: (n, 0, 0) for n, name in enumerate(("arrival", "coal", "iron", "redstone", "misc"))}
        for pos in chests.values():
            circuit.set(pos, "chest")
        circuit.set((2, 1, 0), "stone")
        circuit.set((3, 1, 0), "glass")
        request = evaluation.sorter(**chests, circuit=circuit, coal_chest=[(1, 0, 0)], coal_hopper=[])
        self.assertEqual(len(request.faults), 1)
        self.assertIn("iron", request.faults[0])

    def test_right_or_mixed_sorting(self):
        circuit = Circuit()
        chests = {name: (n, 0, 0) for n, name in enumerate(("arrival", "coal", "iron", "redstone", "misc"))}
        for pos in chests.values():
            circuit.set(pos, "chest")
        first, second = evaluation.sorter(**chests, circuit=circuit, coal_chest=[(1, 0, 0)], coal_hopper=[]).counts
        right = dict.fromkeys(first.reads, 0) | {"coal in coal": 9, "raw_iron in iron": 9, "redstone in redstone": 10,
                                                 "cobblestone in misc": 10, "iron_pickaxe in misc": 1}
        self.assertEqual(first.faults(right), [])
        self.assertEqual(len(first.faults(right | {"coal in coal": 8})), 1)
        self.assertEqual(first.faults(right | {"coal in iron": 1}), ["1 coal in iron"])
        good = {"iron in the right place": 10, "extra coal": 30, "coal with the iron": 0, "coal with the redstone": 0}
        self.assertEqual(second.faults(good), [])
        self.assertEqual(len(second.faults(good | {"extra coal": 0, "coal with the iron": 2})), 2)

    def test_words_of_the_signs(self):
        """The players of the trial asked in French: their signs are in French."""
        at = [(n, 0, 0) for n in range(20)]
        sorter = evaluation.sorter(*at[:5], Circuit(), [], [])
        self.assertEqual(sorter.labels, {"arrival": "", "coal": "charbon", "iron": "fer", "redstone": "redstone", "misc": "divers"})
        mystery = evaluation.mystery(*at[:9], at[9:14])
        self.assertEqual({name: word for name, word in mystery.labels.items() if name[0] != "l"},
                         {"hide": "cacher", "guess": "essayer", "small": "petit", "big": "grand", "won": "gagn"})

    def test_mystery_follows_the_five_guess_lamps(self):
        at = [(n, 0, 0) for n in range(14)]
        request = evaluation.mystery(*at[:9], at[9:])
        steps = request.scenarios[0][0]["steps"]
        self.assertEqual(request.faults, [])
        lamps = [f"guess-{n}" for n in range(1, 6)]
        self.assertEqual([request.ports[name] for name in lamps], at[9:])
        last = {step["port"]: step["props"]["lit"] for step in steps if step.get("expect") == "state"}
        self.assertEqual([last[name] for name in lamps], ["true"] * 5)
        self.assertEqual([last[name] for name in ("small", "big", "won")], ["false", "false", "true"])


if __name__ == "__main__":
    unittest.main()
