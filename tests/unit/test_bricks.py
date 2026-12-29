import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from redkit import blocks, bricks
from redkit.circuit import Circuit, CircuitError

GATES = ("not", "and", "or", "nand", "nor", "xor")
ALL = {**{kind: lambda kind=kind: bricks.gate(kind) for kind in GATES}, "toggle": bricks.toggle,
       **{f"clock {n}": lambda n=n: bricks.clock(n) for n in (8, 12, 20, 40, 400)},
       **{f"extend {n}": lambda n=n: bricks.extend(n) for n in range(2, 82, 2)},
       **{f"shorten {n}": lambda n=n: bricks.shorten(n) for n in (2, 4, 6, 8)},
       **{f"debounce {n}": lambda n=n: bricks.debounce(n) for n in range(2, 82, 2)}}


def delays(circuit) -> int:
    """The sum of the repeater delays, in game ticks."""
    return sum(2 * int(blocks.split(block.state)[1]["delay"]) for block in circuit.blocks.values()
               if block.state.startswith("minecraft:repeater"))


class Shape(unittest.TestCase):
    def test_without_problems(self):
        for name, build in ALL.items():
            with self.subTest(name):
                self.assertEqual(build().problems(), [])

    def test_ports(self):
        """Inputs to the west, output to the east, each on a component that gives 15."""
        inputs = {"not": ["a"], "toggle": ["in"], **{kind: ["a", "b"] for kind in GATES[1:]}}
        for name, build in ALL.items():
            with self.subTest(name):
                brick = build()
                known = inputs.get(name, ["run"] if name.startswith("clock") else ["in"])
                self.assertEqual(sorted(brick.ports), sorted([*known, "out"]))
                last = brick.size[0] - 1
                for port, (pos, side) in {n: (p.pos, p.side) for n, p in brick.ports.items()}.items():
                    x, kinds = (last, ("repeater", "comparator")) if port == "out" else (0, ("repeater",))
                    self.assertEqual((pos[0], side), (x, "east" if port == "out" else "west"))
                    state, props = blocks.split(brick.blocks[pos].state)
                    self.assertIn(state.removeprefix("minecraft:"), kinds)
                    self.assertEqual(props["facing"], "west")

    def test_first_and_last_columns_kept_for_ports(self):
        """Two bricks placed back to back, or a line along the facade, only touch ports."""
        for name, build in ALL.items():
            with self.subTest(name):
                brick = build()
                ports = {port.pos for port in brick.ports.values()}
                edges = {pos for pos in brick.blocks if pos[0] in (0, brick.size[0] - 1) and pos[1] > 0}
                self.assertEqual(edges, ports)

    def test_a_single_layer_on_a_floor(self):
        for name, build in ALL.items():
            with self.subTest(name):
                brick = build()
                self.assertEqual(brick.size[1], 2)
                self.assertEqual(brick.corners()[0], (0, 0, 0))

    def test_each_call_returns_a_new_circuit(self):
        first = bricks.gate("and")
        first.remove((0, 0, 0))
        self.assertIn((0, 0, 0), bricks.gate("and").blocks)


class Settings(unittest.TestCase):
    def test_refused_settings(self):
        for build, wrong, hint in (
                (bricks.gate, ("exclusive-or", "", "NOT", None), "xor"),
                (bricks.clock, (0, 4, 10, 404, -8, 20.0, True, "20"), "from 8 to 400, in steps of 4"),
                (bricks.extend, (0, 3, 82, -2, 20.0, None), "from 2 to 80, in steps of 2"),
                (bricks.shorten, (0, 1, 10, 2.0), "from 2 to 8, in steps of 2"),
                (bricks.debounce, (0, 17, 82, "48"), "from 2 to 80, in steps of 2")):
            for value in wrong:
                with self.subTest(f"{build.__name__}({value!r})"):
                    with self.assertRaises(CircuitError) as caught:
                        build(value)
                    self.assertIn(hint, str(caught.exception))

    def test_length_of_a_clock(self):
        """A half-period goes round the loop: its repeaters, and 2 ticks of comparator."""
        for period in (*range(8, 84, 4), 200, 400):
            with self.subTest(period):
                ports = 4  # The input and output repeaters.
                self.assertEqual(delays(bricks.clock(period)) - ports, period // 2 - 2)

    def test_relays_of_an_extender(self):
        """Two branches can take over from each other in the same tick. The repeater that reads their joint must not delay
        more than what is then left of the pulse: it would note a turn-off, and turn off too early."""
        for ticks in range(8, 82, 2):
            brick = bricks.extend(ticks)
            branches, current = [], []
            for x in range(1, brick.size[0]):  # The bottom row: a delayed branch between two joints.
                block = brick.blocks.get((x, 1, 1))
                state, props = blocks.split(block.state) if block else ("", {})
                if state == "minecraft:repeater":
                    current.append(2 * int(props["delay"]))
                elif current:
                    branches.append(current)
                    current = []
            with self.subTest(ticks):
                left = 2
                for branch in branches:
                    self.assertLessEqual(branch[0], left)
                    left = sum(branch) - 2  # The last repeater makes up for that of the direct branch.
                # The longest path lasts ``ticks``; beside each branch, there is a direct repeater.
                self.assertEqual(delays(brick), ticks + 2 * len(branches))

    def test_small_debouncer(self):
        """A repeater keeps each state at least as long as its delay: up to 8 ticks, it is enough."""
        for ticks in (2, 4, 6, 8):
            with self.subTest(ticks):
                brick = bricks.debounce(ticks)
                self.assertEqual((len(brick.blocks), delays(brick)), (2, ticks))

    def test_late_copy_of_a_debouncer(self):
        """The lock drops 6 ticks after the copy, and the locked repeater takes 8 more to change."""
        for ticks in range(10, 82, 2):
            with self.subTest(ticks):
                others = 18  # Input, output, lock, locked repeater, and the two of the comparison.
                self.assertEqual(delays(bricks.debounce(ticks)) - others, max(ticks - 14, 10))


class Together(unittest.TestCase):
    def test_two_joined_bricks(self):
        whole = Circuit()
        whole.add(bricks.shorten(4), "front")
        whole.add(bricks.toggle(), "toggle", (12, 0, 3))
        whole.expose("front.in", "in")
        whole.expose("toggle.out", "out")
        self.assertGreater(whole.link("front.out", "toggle.in"), 0)
        self.assertEqual(whole.problems(), [])

    def test_face_to_face(self):
        """Adjacent, the output of one into the input of the other, without a line between them."""
        whole = Circuit()
        whole.add(bricks.gate("xor"), "gate")
        whole.attach(bricks.extend(20), "in", "gate.out", "next")
        for old, new in (("gate.a", "a"), ("gate.b", "b"), ("next.out", "out")):
            whole.expose(old, new)
        self.assertEqual(whole.problems(), [])


if __name__ == "__main__":
    unittest.main()
