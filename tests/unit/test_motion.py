import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from redkit import blocks, bricks, motion
from redkit.circuit import AIR, Circuit, CircuitError


def names(circuit: Circuit) -> list[str]:
    return [blocks.split(block.state)[0].removeprefix("minecraft:") for block in circuit.blocks.values()]


class Machines(unittest.TestCase):
    def test_without_problems_and_at_the_origin(self):
        built = {"door": motion.door(), **{f"stairs {n}": motion.stairs(n) for n in range(1, 13)},
                 **{f"cane {n}": motion.cane(n) for n in range(1, 9)}}
        for name, machine in built.items():
            with self.subTest(name):
                self.assertEqual(machine.problems(), [])
                self.assertEqual(machine.corners()[0], (0, 0, 0))

    def test_ports(self):
        self.assertEqual(set(motion.door().ports), {"command", *(f"passage-{x}-{y}" for x in (1, 2) for y in (1, 2))})
        self.assertEqual(set(motion.stairs(3).ports), {"command", "step-1", "step-2", "step-3"})
        self.assertEqual(set(motion.cane(2).ports), {"harvest", "cane-1", "cane-2"})
        for machine, port in ((motion.door(), "command"), (motion.stairs(1), "command"), (motion.cane(1), "harvest")):
            self.assertIsNotNone(machine.ports[port].side)

    def test_passage_free_in_front_and_behind(self):
        """The facade cell, the door cell and the one behind: only the door cell has a block."""
        door = motion.door()
        for name, port in door.ports.items():
            if name.startswith("passage-"):
                x, y, z = port.pos
                self.assertEqual(blocks.split(door.blocks[port.pos].state)[0], "minecraft:smooth_stone")
                self.assertEqual([cell for cell in ((x, y, z - 1), (x, y, z + 1)) if cell in door.blocks], [])

    def test_steps_on_a_diagonal(self):
        """Each one a notch higher and further than the previous one, in the same plane."""
        ports = motion.stairs(5).ports
        cells = [ports[f"step-{n}"].pos for n in range(1, 6)]
        self.assertEqual([tuple(b - a for a, b in zip(one, two)) for one, two in zip(cells, cells[1:])], [(1, 1, 0)] * 4)

    def test_chosen_block(self):
        """The chosen block shows everywhere, and only it."""
        for machine in (motion.door("oak_planks"), motion.stairs(2, "oak_planks")):
            self.assertIn("oak_planks", names(machine))
        self.assertNotIn("smooth_stone", {blocks.split(block.state)[0].removeprefix("minecraft:")
                                          for (_, _, z), block in motion.door("oak_planks").blocks.items() if z < 2})
        self.assertIn("minecraft:oak_log[axis=x]", {b.state for b in motion.door("oak_log[axis=x]").blocks.values()})

    def test_refused_blocks(self):
        """Not pushed, not pulled, or that falls, sticks, gives power or can be seen through."""
        for block, why in (("obsidian", "piston"), ("chest", "piston"), ("white_glazed_terracotta", "piston"),
                           ("sand", "piston"), ("white_concrete_powder", "piston"), ("slime_block", "piston"),
                           ("redstone_block", "piston"), ("observer", "piston"), ("glass", "piston"),
                           ("oak_slab", "piston"), ("torch", "piston"), ("air", "piston"), ("piston", "piston"),
                           ("stonne", "unknown")):
            for build in (motion.door, lambda block: motion.stairs(2, block)):
                with self.subTest(block):
                    with self.assertRaises(CircuitError) as caught:
                        build(block)
                    self.assertIn(why, str(caught.exception))

    def test_refused_sizes(self):
        for build, wrong, hint in ((motion.stairs, (0, 13, -1, 2.0, True), "from 1 to 12"),
                                   (motion.cane, (0, 9, "3"), "from 1 to 8")):
            for value in wrong:
                with self.subTest(f"{build.__name__}({value!r})"):
                    with self.assertRaises(CircuitError) as caught:
                        build(value)
                    self.assertIn(hint, str(caught.exception))


def machine() -> Circuit:
    """A stone driven by a lever, and a repeater behind it."""
    c = Circuit()
    for x in (1, 2):
        c.set((x, 0, 0), "stone")
    c.set((1, 1, 0), "smooth_stone")
    c.set((0, 1, 0), "lever[face=wall,facing=west]")
    c.set((2, 1, 0), "repeater[facing=west]")
    c.set((1, 2, 0), "lever[face=floor]")
    c.set((4, 1, 0), "lever[face=floor]")
    c.set((4, 0, 0), "stone")
    c.port("command", (0, 1, 0))
    c.port("in", (1, 1, 0), "north")
    c.port("out", (2, 1, 0), "east")
    c.port("other", (4, 1, 0))
    c.credits = ["Trial machine, by Nobody"]
    return c


class Guarded(unittest.TestCase):
    def test_only_input(self):
        """The levers placed on the input are removed: they would bypass the protection. The others stay."""
        before = machine()
        after = motion.guarded(before, "in", 48)
        self.assertEqual(set(after.ports), {"command", "out", "other"})
        self.assertEqual(names(after).count("lever"), 1)
        self.assertEqual(after.blocks[after.ports["other"].pos].state.split("[")[0], "minecraft:lever")
        self.assertEqual(after.problems(), [])
        self.assertEqual(after.corners()[0], (0, 0, 0))
        self.assertEqual(after.credits, ["Trial machine, by Nobody, modified: behind a debouncer of 48 ticks"])
        self.assertEqual(before.credits, ["Trial machine, by Nobody"])
        self.assertEqual(set(before.ports), {"command", "in", "out", "other"})
        self.assertIn((0, 1, 0), before.blocks)

    def test_nothing_touches_the_machine(self):
        """Only the line reaches the port. The debouncer stays at least one cell away from all the rest."""
        after = motion.guarded(machine(), "in", 80)
        guard = [pos for pos, block in after.blocks.items() if block.owner == "guard"]
        own = [pos for pos, block in after.blocks.items() if block.owner != "guard" and block.state != AIR
               and not block.state.startswith(("minecraft:glass", "minecraft:repeater", "minecraft:redstone_wire"))]
        self.assertEqual(len(guard), len(bricks.debounce(80).blocks))
        self.assertGreater(min(max(abs(a - b) for a, b in zip(one, two)) for one in guard for two in own), 1)

    def test_short_length(self):
        """Up to 8 ticks, a single repeater protects."""
        self.assertLess(len(motion.guarded(machine(), "in", 8).blocks), len(machine().blocks) + 12)

    def test_short_length_does_not_cut_a_wire(self):
        """The floor of the repeater falls just above a wire that climbs a step: a full block would cut it."""
        c = Circuit()
        for pos, state in (((0, 0, 0), "stone"), ((0, 1, 0), "redstone_wire"), ((1, 1, 0), "stone"),
                           ((1, 2, 0), "redstone_wire"), ((1, 3, 0), "redstone_lamp")):
            c.set(pos, state)
        c.port("in", (1, 3, 0), "west")
        after = motion.guarded(c, "in", 8)
        x, y, z = after.ports["command"].pos
        self.assertIn("repeater", after.blocks[x, y, z].state)
        ground = blocks.split(after.blocks[x, y - 1, z].state)[0]
        self.assertNotIn(ground, blocks.named("conductors"))

    def test_badly_placed_short_length(self):
        """A repeater right against the input can disturb as much as a line: same refusal, at 8 ticks as at 48."""
        dust = {(0, 1, 0): "redstone_wire", (0, 0, 0): "stone", (0, 1, 1): "redstone_torch", (0, 0, 1): "stone",
                (0, 1, -1): "redstone_lamp"}
        piston = {(0, 1, 0): "redstone_lamp", (-1, 1, 2): "sticky_piston[facing=north]", (-1, 1, 1): "stone"}
        for placed, why in ((dust, "would attract this wire"), (piston, "piston")):
            for ticks in (8, 48):
                with self.subTest(why, ticks=ticks):
                    c = Circuit()
                    for pos, state in placed.items():
                        c.set(pos, state)
                    c.port("in", (0, 1, 0), "west")
                    with self.assertRaisesRegex(CircuitError, why):
                        motion.guarded(c, "in", ticks)

    def test_refusals(self):
        for port, ticks, why in (("missing", 48, "missing port"), ("other", 48, "without a side"), ("in", 7, "impossible")):
            with self.subTest(port):
                with self.assertRaises(CircuitError) as caught:
                    motion.guarded(machine(), port, ticks)
                self.assertIn(why, str(caught.exception))

    def test_without_room(self):
        """A wall against the input, or one cell further: the machine is not damaged, and the refusal says why."""
        for nearest, why in ((-1, r"front of in, cell \(1, 1, -1\) is taken by minecraft:obsidian"),
                             (-2, "no room for a debouncer in front of in")):
            with self.subTest(nearest):
                c = machine()
                for z in range(-17, nearest + 1):
                    for x in range(-12, 14):
                        for y in range(0, 4):
                            c.set((x, y, z), "obsidian")
                before = dict(c.blocks)
                with self.assertRaisesRegex(CircuitError, why):
                    motion.guarded(c, "in", 48)
                self.assertEqual(c.blocks, before)


if __name__ == "__main__":
    unittest.main()
