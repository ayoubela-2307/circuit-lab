"""The piston replayed outside the game by the routing tests does what the game's does, on random machines."""
import random
import sys
import unittest

from helpers import ROOT, out_dir

sys.path.append(str(ROOT / "tests" / "unit"))
from pushing import GLUE, PISTONS, Cells, gesture, name, random_machine, read, step, written

from redkit.circuit import OPPOSITE, Circuit, Pos, settle_all

CENTER = (0, 0, 0)
POWER = ("redstone_block", {})


def driven(dice: random.Random) -> tuple[Cells, Pos] | None:
    """A machine where only the centre piston is powered, by a redstone block at its back. None if others are."""
    machine = random_machine(dice)
    power = step(CENTER, OPPOSITE[machine[CENTER][1]["facing"]])

    def alone(cells: Cells) -> Cells:
        """Without the pistons this block would also set off: two cells away, that is through the cell above them."""
        return {pos: block for pos, block in cells.items() if block[0] not in PISTONS or pos == CENTER
                or sum(abs(a - b) for a, b in zip(pos, power)) > 2}

    cells = {pos: block for pos, block in alone(machine).items() if block[0] not in ("observer", "redstone_block")}
    cells[power] = POWER
    after = gesture(cells, CENTER)
    return (cells, power) if alone(after) == after and after.get(power) == POWER else None


def circuit(cells: Cells) -> Circuit:
    """In the middle of a frame large enough for the moved blocks."""
    c = Circuit()
    for corner in ((-3, -3, -3), (3, 3, 3)):
        c.set(corner, "air")
    for pos, block in cells.items():
        c.set(pos, written(block))
    return c.moved(3, 3, 3)


def seen(cells: Cells) -> dict:
    return {pos: "piston_head" if block[0] == "piston_head" else block for pos, block in cells.items() if block[0] != "air"}


def sorted_out(cells: Cells, power: Pos) -> tuple[str, list[tuple[Cells, Cells]]]:
    """What this machine puts to the test, and its cases: before, then after the move."""
    out = gesture(cells, CENTER)
    if out is cells:
        return "blocked", [(cells, out)]
    alone = {pos: block for pos, block in out.items() if pos != power}
    back = gesture(alone, CENTER)
    moved = {name(out, pos) for pos in out if cells.get(pos) != out[pos] and pos != CENTER} - {"piston_head"}
    kind = "brought back" if back.keys() - alone.keys() else "stuck" if moved & {*GLUE} else "pushed" if moved else "alone"
    return kind, [(cells, out), (alone, back)]


class Gesture(unittest.TestCase):
    def test_like_the_game(self):
        """Powered, the piston extends. Placed extended and unpowered, it retracts."""
        dice, cases = random.Random(11), {kind: [] for kind in ("blocked", "brought back", "stuck", "pushed", "alone")}
        while min(map(len, cases.values())) < 25:
            made = driven(dice)
            if made:
                kind, found = sorted_out(*made)
                cases[kind] += found if len(cases[kind]) < 25 else []
        tried = [(kind, *case) for kind, found in cases.items() for case in found]
        settled = settle_all([circuit(before) for _, before, _ in tried], out_dir(type(self)), unchecked=True)
        for number, ((kind, _, expected), rest) in enumerate(zip(tried, settled, strict=True)):
            with self.subTest(f"{kind}, case {number}"):
                self.assertIsInstance(rest, Circuit, rest)
                found = {pos: read(block.state) for pos, block in rest.moved(-3, -3, -3).blocks.items()}
                self.assertEqual(seen(found), seen(expected))


if __name__ == "__main__":
    unittest.main()
