"""What a piston can reach: compared with a piston replayed block by block."""
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from pushing import GLUE, name, played, random_machine, step, written

from redkit import blocks, pistons
from redkit.circuit import SIDES

EAST = "sticky_piston[facing=east]"


def reach(*row: str, **others: str) -> tuple[set, set]:
    """A row of blocks to the east, “.” for an empty cell. ``others``: p1_2_3 for cell (1, 2, 3).

    Returns the cells empty at rest where something arrives, then those from which a block would be carried away.
    """
    states = {(x, 0, 0): blocks.full(state) for x, state in enumerate(row) if state != "."}
    states |= {tuple(map(int, place[1:].split("_"))): blocks.full(state) for place, state in others.items()}
    filled, taken = pistons.reach(states)
    return filled - states.keys(), taken - states.keys()


def line(*xs: int) -> set:
    return {(x, 0, 0) for x in xs}


class Reach(unittest.TestCase):
    def test_piston_alone(self):
        """The cell of its head. A sticky piston would also bring back what is placed in front of it."""
        self.assertEqual(reach("piston[facing=east]"), (line(1), set()))
        self.assertEqual(reach(EAST), (line(1), line(2)))

    def test_row_of_blocks(self):
        for count, expected in ((1, line(2)), (12, line(13)), (13, set())):
            with self.subTest(count):
                self.assertEqual(reach(EAST, *["stone"] * count)[0], expected)

    def test_does_not_push_what_is_fixed_or_fragile(self):
        for state in ("obsidian", "chest", "repeater[facing=west]", "redstone_wire", "piston[facing=up,extended=true]"):
            with self.subTest(state):
                self.assertNotIn((2, 0, 0), reach("piston[facing=east]", state)[0])

    def test_slime_and_honey(self):
        """Slime carries the stone placed on it, not the honey beside it. Nothing must touch the slime, before or after."""
        filled, taken = reach(EAST, "slime_block", p1_1_0="stone", p1_0_1="honey_block")
        self.assertEqual(filled, line(2) | {(2, 1, 0)})
        occupied = line(0, 1) | {(1, 1, 0), (1, 0, 1)}
        self.assertEqual(taken, {step((x, 0, 0), side) for x in (1, 2) for side in SIDES} - occupied)

    def test_stuck_on_the_way(self):
        """A stone the slime only touches once extended: it brings it back."""
        self.assertIn((1, 1, 0), reach(EAST, "slime_block", p2_1_0="stone")[0])

    def test_extended_piston(self):
        """Sticky, it brings back the block it holds, and what sticks to that block. Otherwise, it retracts alone."""
        head, out = "piston_head[facing=east]", "piston[facing=east,extended=true]"
        self.assertEqual(reach("sticky_" + out, head, "stone", "stone"), (set(), set()))
        self.assertEqual(reach("sticky_" + out, head, "slime_block", p2_1_0="stone")[0], {(1, 1, 0)})
        self.assertEqual(reach(out, head, "slime_block", p2_1_0="stone"), (set(), set()))

    def test_two_pistons_in_a_row(self):
        """The second extends from the cell where the first took it, and power one cell higher would set it off there."""
        self.assertEqual(reach(EAST, EAST, "stone")[0], line(3, 4) | {(1, 1, 0), (2, 1, 0)})

    def test_block_brought_in_front_of_another_piston(self):
        """The first pushes the stone in front of the second, which pushes it in turn."""
        self.assertIn((2, 0, -1), reach(EAST, "stone", p2_0_1="piston[facing=north]")[0])

    def test_observer_carried_away(self):
        """The cell it will look at."""
        self.assertIn((2, 0, 1), reach(EAST, "observer[facing=south]")[0])

    def test_without_a_piston(self):
        self.assertEqual(reach("slime_block", "stone"), (set(), set()))

    def test_random_machines(self):
        """Each piston extends then retracts, and so do those it affects: nothing arrives in an unannounced cell."""
        dice, moved = random.Random(3), 0
        for number in range(150):
            cells = random_machine(dice)
            filled, taken = pistons.reach({pos: blocks.full(written(block)) for pos, block in cells.items()})
            for found in played(cells):
                moved += 1
                came = {pos for pos, block in found.items() if cells.get(pos) != block}
                beside = {step(pos, side) for pos in came if name(found, pos) in GLUE for side in SIDES}
                missed = came - filled - cells.keys(), beside - taken - cells.keys()
                self.assertEqual(missed, (set(), set()), f"machine {number}")
        self.assertGreater(moved, 2000)


if __name__ == "__main__":
    unittest.main()
