"""The drawing of faults. That a fault makes the circuit fail is seen in game, in tests/lab/test_sabotage.py."""
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "scripts")]

import sabotage

from redkit.circuit import Circuit, differences

ONE_EACH = {
    (0, 0, 0): ("repeater[facing=west,delay=2]", None),
    (1, 0, 0): ("comparator[facing=east,mode=compare]", None),
    (2, 0, 0): ("observer[facing=up]", None),
    (3, 0, 0): ("sticky_piston[facing=north]", None),
    (4, 0, 0): ("hopper[facing=down]", '{Items:[{Slot:0b,count:41,id:"minecraft:stone"},{Slot:1b,count:1,id:"minecraft:stick"}]}'),
    (5, 0, 0): ("redstone_wire", None),
    (6, 0, 0): ("redstone_torch", None),
    (7, 0, 0): ("stone", None)}


def one_each() -> Circuit:
    circuit = Circuit()
    for pos, (state, nbt) in ONE_EACH.items():
        circuit.set(pos, state, nbt=nbt)
    return circuit


class Draw(unittest.TestCase):
    def drawn(self, circuit: Circuit, seeds: int = 1000) -> list[list[str]]:
        return [differences(circuit, sabotage.draw(circuit, random.Random(seed))) for seed in range(seeds)]

    def test_same_seed_same_fault(self):
        first, again = (self.drawn(one_each(), 30) for _ in range(2))
        self.assertEqual(first, again)
        self.assertGreater(len({line for lines in first for line in lines}), 5)

    def test_a_single_block_changes(self):
        circuit = one_each()
        before = circuit.to_json(unchecked=True)
        for lines in self.drawn(circuit):
            self.assertEqual(len(lines), 1, lines)
        self.assertEqual(circuit.to_json(unchecked=True), before)

    def test_every_fault_of_the_plan(self):
        said = "\n".join(sorted({line for lines in self.drawn(one_each()) for line in lines}))
        for expected in ("(0, 0, 0): repeater, delay 2 → 4", "(0, 0, 0): repeater, facing west → east",
                         "(1, 0, 0): comparator, facing east → north", "(1, 0, 0): comparator, mode compare → subtract",
                         "(2, 0, 0): observer, facing up → down", "(3, 0, 0): sticky_piston, facing north → up",
                         "(4, 0, 0): hopper, facing down → west", "(4, 0, 0): hopper, contents changed",
                         "(5, 0, 0): redstone_wire → empty", "(6, 0, 0): redstone_torch → empty"):
            self.assertIn(expected, said)
        self.assertNotIn("stone →", said.replace("redstone", ""))

    def test_touches_no_port(self):
        """The player points at these cells: the fault would be in the request."""
        circuit = one_each()
        for x in range(6):
            circuit.port(f"p{x}", (x, 0, 0))
        self.assertEqual({line for lines in self.drawn(circuit, 30) for line in lines}, {"(6, 0, 0): redstone_torch → empty"})

    def test_nothing_to_break(self):
        circuit = Circuit()
        circuit.set((0, 0, 0), "stone")
        with self.assertRaisesRegex(ValueError, "nothing to break"):
            sabotage.draw(circuit, random.Random(1))


if __name__ == "__main__":
    unittest.main()
