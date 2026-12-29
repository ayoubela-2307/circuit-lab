"""Joining two ports: the path, its delay, and no contact with what is already there."""
import random
import sys
import unittest
from itertools import zip_longest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from pushing import name, played, random_machine, read, written

from redkit import blocks
from redkit.circuit import AIR, OPPOSITE, SIDES, Circuit, CircuitError, Port, Pos
from redkit.route import RouteError

FLAT = ("north", "south", "west", "east")
# A wire goes through the rest: glass, piston, observer, components.
CONDUCTORS = {"stone", "smooth_stone", "redstone_lamp", "dispenser"}


def ends(target: Pos, leaves: str = "east", enters: str = "west") -> Circuit:
    c = Circuit()
    c.set((0, 0, 0), "redstone_lamp")
    c.port("start", (0, 0, 0), leaves)
    c.set(target, "redstone_lamp")
    c.port("arrival", target, enters)
    return c


def slowest(c: Circuit) -> int:
    """The slowest of the repeaters, from 1 to 4."""
    return max(int(blocks.split(block.state)[1]["delay"]) for block in c.blocks.values() if "repeater" in block.state)


def near(pos: Pos, side: str, count: int = 1) -> Pos:
    return tuple(a + b * count for a, b in zip(pos, SIDES[side]))


class Reading:
    """Reads a line back from the placed blocks alone, following the rules of the game, and looks for a forbidden contact."""

    def __init__(self, before: dict, after: dict):
        self.before = {pos: self._split(block) for pos, block in before.items()}
        self.after = {pos: self._split(block) for pos, block in after.items()}
        self.added = {pos: found for pos, found in self.after.items() if pos not in before}
        self.errors = [f"{pos} changed" for pos in before if before[pos] != after.get(pos)]

    @staticmethod
    def _split(block) -> tuple[str, dict]:
        name, props = blocks.split(block.state)
        return name.removeprefix("minecraft:"), props

    def name(self, pos: Pos) -> str:
        return self.after.get(pos, ("air", {}))[0]

    def conducts(self, pos: Pos) -> bool:
        return self.name(pos) in CONDUCTORS

    def fed(self, wire: Pos) -> dict[Pos, bool]:
        """The wires connected to this one, and whether they receive its power."""
        found = {}
        for side in FLAT:
            beside = near(wire, side)
            if self.name(beside) == "redstone_wire":
                found[beside] = True
            above, below = near(beside, "up"), near(beside, "down")
            if self.name(above) == "redstone_wire" and not self.conducts(near(wire, "up")):
                found[above] = True
            if self.name(below) == "redstone_wire" and not self.conducts(beside):
                found[below] = self.conducts(near(wire, "down"))
        return found

    def follow(self, source: Port, target: Port) -> tuple[int, set[Pos]]:
        """The delay from one port to the other, and the cells of the line. Each departure from a plain chain is noted."""
        pos, flow, delay, seen = near(source.pos, source.side), source.side, 0, set()
        while True:
            name, props = self.after.get(pos, ("air", {}))
            if name != "repeater" or props["facing"] != OPPOSITE[flow] or pos in seen:
                self.errors.append(f"{pos}: a repeater towards {flow} was expected, not {name}")
                return delay, seen
            seen.add(pos)
            delay += 2 * int(props["delay"])
            pos = near(pos, flow)
            if pos == target.pos:
                if flow != OPPOSITE[target.side]:
                    self.errors.append("the target is entered from the wrong side")
                break
            if self.name(pos) == "redstone_wire":
                pos, flow = self._along(pos, seen)
        return delay, seen

    def _along(self, pos: Pos, seen: set) -> tuple[Pos, str]:
        """Follows the wires to the next repeater."""
        for power in range(15, 0, -1):
            seen.add(pos)
            following = {near(pos, side): side for side in FLAT if self.name(near(pos, side)) == "repeater"
                         and self.after[near(pos, side)][1]["facing"] == OPPOSITE[side]}
            wires = {other: feeds for other, feeds in self.fed(pos).items() if other not in seen}
            if len(following) + len(wires) != 1:
                self.errors.append(f"{pos} leads to {[*following, *wires]}")
                return pos, "north"
            if following:
                return following.popitem()
            pos, feeds = wires.popitem()
            if not feeds:
                self.errors.append(f"{pos} receives nothing from the wire above")
        self.errors.append(f"{pos}: more than 15 wires in a row")
        return pos, "north"

    def contacts(self, lines: frozenset[Pos] = frozenset()) -> None:
        """``lines``: the cells of the other lines. The side of their repeaters has nothing to fear from a wire."""
        guarded, waiting = {}, []
        for pos, (name, props) in self.before.items():
            if name in ("piston", "sticky_piston", "dispenser", "dropper"):
                guarded.update({near(pos, "up"): name, near(pos, props["facing"]): name})
                waiting.append(pos)
            elif name == "observer":
                guarded[near(pos, props["facing"])] = name
        for pos, (name, props) in self.added.items():
            if pos in guarded:
                self.errors.append(f"{pos}: {name} in the cell of a {guarded[pos]}")
            # A piston powered through a higher cell fires at the first update, which a wire sends two cells away.
            if name == "redstone_wire" and any(sum(abs(a - b) for a, b in zip(pos, other)) == 2 for other in waiting):
                self.errors.append(f"{pos}: {name} wakes a piston or a dispenser")
            for side in SIDES:
                other = near(pos, side)
                touched, turned = self.before.get(other, ("air", {}))
                flank = other in lines and touched == "repeater" and side not in (turned["facing"],
                                                                                  OPPOSITE[turned["facing"]])
                if name in ("redstone_wire", "smooth_stone") and not flank and (touched not in ("air", "glass")
                                                                                or other in guarded):
                    self.errors.append(f"{pos}: {name} touches {touched} at {other}")
                if (name == "repeater" and touched in ("repeater", "comparator") and turned["facing"] == side
                        and side not in (props["facing"], OPPOSITE[props["facing"]])):
                    self.errors.append(f"{pos}: {touched} locks the repeater")
            if name in ("redstone_wire", "repeater") and self.name(near(pos, "down")) not in ("glass", "smooth_stone"):
                self.errors.append(f"{pos}: {name} without support")


class Link(unittest.TestCase):
    def linked(self, c: Circuit, delay: int | None = None, names=("start", "arrival")) -> int:
        """Joins, reads the placed line back, and returns its delay."""
        before, (source, target) = dict(c.blocks), names
        found = c.link(source, target, delay)
        reading = Reading(before, c.blocks)
        delay_read, cells = reading.follow(c.ports[source], c.ports[target])
        reading.contacts()
        self.assertEqual((reading.errors, delay_read), ([], found))
        self.assertEqual({pos for pos, (name, _) in reading.added.items() if name in ("redstone_wire", "repeater")}, cells)
        self.assertEqual({c.blocks[pos].owner for pos in reading.added}, {""})
        return found

    def refused(self, c: Circuit, *cited, delay: int | None = None) -> None:
        before, ports = dict(c.blocks), dict(c.ports)
        with self.assertRaises(RouteError) as caught:
            c.link("start", "arrival", delay)
        for text in ("start", "arrival", *cited):
            self.assertIn(str(text), str(caught.exception))
        self.assertEqual((c.blocks, c.ports), (before, ports))

    def row(self, c: Circuit, count: int) -> str:
        """One letter per cell in front of the start: R for a repeater, f for a wire, a dot otherwise."""
        letters = {"repeater": "R", "redstone_wire": "f"}
        return "".join(letters.get(blocks.split(c.blocks[x, 0, 0].state)[0][10:], ".") if (x, 0, 0) in c.blocks else "."
                       for x in range(1, count + 1))

    def test_the_shortest_way(self):
        for cells, expected, delay in ((3, "RfR", 4), (2, "RR", 4), (1, "R", 2)):
            c = ends((cells + 1, 0, 0))
            self.assertEqual((self.linked(c), self.row(c, cells)), (delay, expected))

    def test_ports_already_face_to_face(self):
        self.refused(ends((1, 0, 0)), "already touch")

    def test_forty_cells_straight_ahead(self):
        c = ends((41, 0, 0))
        self.assertEqual(self.linked(c), 8)
        row = self.row(c, 40)
        self.assertEqual(row.count("."), 0, row)
        self.assertLessEqual(max(map(len, row.split("R"))), 15)

    def test_up_and_down(self):
        for height, name in ((8, "glass"), (-8, "smooth_stone")):
            c = ends((20, height, 0))
            self.linked(c)
            wires = [pos for pos, block in c.blocks.items() if "redstone_wire" in block.state]
            steps = [c.blocks[near(pos, "down")].state for pos in wires
                     if any(near(near(pos, side), "down") in wires for side in FLAT)]
            self.assertGreaterEqual(len(steps), 8)
            self.assertEqual(set(steps), {f"minecraft:{name}"})

    def test_turns(self):
        """A line that leaves to the west and arrives from the east must go around its two lamps."""
        for leaves in FLAT:
            for enters in FLAT:
                with self.subTest(f"{leaves} towards {enters}"):
                    self.linked(ends((7, 1, 5), leaves, enters))

    def test_crossing(self):
        c = ends((20, 0, 0))
        self.linked(c)
        for name, z, side in (("a", -10, "south"), ("b", 10, "north")):
            c.set((10, 0, z), "redstone_lamp")
            c.port(name, (10, 0, z), side)
        self.linked(c, names=("a", "b"))

    def test_goes_around_what_reacts(self):
        """Placed on the shortest path. The piston is two blocks below the wire, the observer looks at the cell."""
        for state, pos in (("redstone_torch", (10, 0, 1)), ("redstone_wire", (10, 1, 1)), ("stone", (10, 0, 0)),
                           ("piston[facing=north]", (10, -2, 0)), ("observer[facing=north]", (10, 0, 1)),
                           ("air", (10, 0, 0))):
            with self.subTest(state):
                c = ends((20, 0, 0))
                c.set(pos, state)
                self.linked(c)

    def test_goes_around_the_frame_of_a_module(self):
        """Two blocks are enough to make a frame: the room between them may serve a piston."""
        module, c = Circuit(), ends((20, 0, 0))
        module.set((0, 0, 0), "stone")
        module.set((4, 4, 6), "stone")
        c.add(module, "m", (8, -2, -3))
        self.linked(c)
        for (x, y, z), block in c.blocks.items():
            self.assertFalse(block.owner == "" and 8 <= x <= 12 and -2 <= y <= 2 and -3 <= z <= 3, (x, y, z))

    def test_leaves_a_module_straight_ahead(self):
        """A lamp at the end of a corridor: a wire would touch the walls, a repeater can do it."""
        module, c = Circuit(), Circuit()
        module.set((0, 0, 1), "redstone_lamp")
        for x in range(4):
            module.set((x, 0, 0), "stone")
            module.set((x, 0, 2), "stone")
        module.port("out", (0, 0, 1), "east")
        c.add(module, "m")
        c.set((12, 0, 1), "redstone_lamp")
        c.port("arrival", (12, 0, 1), "west")
        self.linked(c, names=("m.out", "arrival"))
        self.assertTrue(all("repeater" in c.blocks[x, 0, 1].state for x in (1, 2, 3)))
        self.assertEqual(c.problems(), [])

    def test_surrounded_port(self):
        c = ends((20, 0, 0))
        for pos in ((18, 0, 0), (19, 1, 0), (19, 0, -1), (19, 0, 1)):
            c.set(pos, "stone")
        self.refused(c, "minecraft:stone", (18, 0, 0))
        c = ends((20, 0, 0))
        c.set((1, 0, 0), "stone")
        self.refused(c, "minecraft:stone", (1, 0, 0))

    def test_port_facing_a_piston_or_another_module(self):
        c = ends((20, 0, 0))
        c.set((1, 0, 1), "piston[facing=north]")
        self.refused(c, "piston", (1, 0, 0))
        module, c = Circuit(), ends((20, 0, 0))
        module.set((0, 0, 0), "stone")
        module.set((4, 4, 4), "stone")
        c.add(module, "m", (1, -1, -2))
        self.refused(c, "of module m", (1, 0, 0))

    def test_does_not_wall_in_another_port(self):
        """A line drawn later will need the cell in front of it, and that of its support."""
        for height in (0, 1):
            with self.subTest(height):
                c = ends((20, 0, 0))
                c.set((10, height, 1), "redstone_lamp")
                c.port("other", (10, height, 1), "north")
                self.linked(c)
                self.assertFalse({(10, height, 0), (10, height - 1, 0)} & c.blocks.keys())

    def test_two_ports_facing_the_same_cell(self):
        """It serves the first line drawn."""
        c = ends((20, 0, 0))
        c.set((1, 0, 1), "redstone_lamp")
        c.port("other", (1, 0, 1), "north")
        self.linked(c)

    def test_first_or_last_repeater_locked(self):
        for x in (1, 19):
            c = ends((20, 0, 0))
            c.set((x, 0, 1), "repeater[facing=south]")
            self.refused(c, "locked", (x, 0, 0))

    def test_same_cell_in_front_of_both_ports(self):
        self.refused(ends((1, 0, 1), "east", "north"), (1, 0, 0))

    def test_vertical_port(self):
        self.refused(ends((20, 0, 0), "up"), "above")

    def test_missing_port(self):
        with self.assertRaisesRegex(CircuitError, "missing port: nowhere"):
            ends((20, 0, 0)).link("start", "nowhere")

    def test_requested_delay(self):
        self.assertEqual(self.linked(ends((11, 0, 0)), 20), 20)
        self.assertEqual(self.linked(ends((11, 0, 0)), 80), 80)
        self.refused(ends((11, 0, 0)), "multiple of 2", delay=3)
        self.refused(ends((11, 0, 0)), "from 4 to 80", delay=2)
        self.refused(ends((11, 0, 0)), "from 4 to 80", delay=82)

    def test_spread_delay(self):
        """A repeater erases a gap shorter than its delay, and two adjacent repeaters a gap of 2 ticks: they stay fast and
        apart as long as the line has room."""
        for delay, row in ((4, "RffffffffR"), (8, "RfRfRffffR"), (10, "RfRfRfRffR"), (20, "RRRRRRRRRR")):
            c = ends((11, 0, 0))
            self.linked(c, delay)
            self.assertEqual((self.row(c, 10), slowest(c)), (row, 1), delay)
        for delay, expected in ((22, 2), (40, 2), (42, 3), (80, 4)):
            c = ends((11, 0, 0))
            self.linked(c, delay)
            self.assertEqual(slowest(c), expected, delay)

    def test_random_scenes(self):
        """Two lines per scene, through random blocks. A refusal is allowed, a contact never."""
        dice, traced = random.Random(5), 0
        states = ["stone", "glass", "redstone_wire", "redstone_torch", "redstone_lamp", "air", "hopper"]
        states += [f"{name}[facing={side}]" for name in ("repeater", "comparator", "piston", "observer", "dispenser")
                   for side in FLAT]
        states += ["observer[facing=up]", "observer[facing=down]", "piston[facing=up]"]
        for scene in range(200):
            c = Circuit()
            for name, pos in (("a", (0, 0, 0)), ("b", (14, dice.randint(-4, 4), dice.randint(-6, 6))),
                              ("c", (7, dice.randint(-4, 4), -9)), ("d", (7, dice.randint(-4, 4), 9))):
                c.set(pos, "redstone_lamp")
                c.port(name, pos, dice.choice(FLAT))
            fronts = {near(port.pos, port.side) for port in c.ports.values()}
            for _ in range(30):
                pos = (dice.randint(1, 13), dice.randint(-3, 3), dice.randint(-6, 6))
                if pos not in c.blocks and pos not in fronts:
                    c.set(pos, dice.choice(states))
            for names in (("a", "b"), ("c", "d")):
                with self.subTest(f"scene {scene}, {names}"):
                    before, slower = dict(c.blocks), c.moved(0, 0, 0)
                    try:
                        delay = self.linked(c, names=names)
                        traced += 1
                    except RouteError:
                        self.assertEqual(c.blocks, before)
                        continue
                    try:
                        self.linked(slower, delay + 2 * dice.randint(1, 12), names)
                    except RouteError as e:
                        self.assertIn("out of reach", str(e))
        self.assertGreater(traced, 320)


class Machines(unittest.TestCase):
    """Pistons beside the line: each makes the same moves with and without it, without ever touching it."""

    def linked(self, c: Circuit) -> None:
        before = {pos: read(block.state) for pos, block in c.blocks.items()}
        c.link("start", "arrival")
        line = {pos: read(block.state) for pos, block in c.blocks.items() if pos not in before}
        for alone, beside in zip_longest(played(before), played({**before, **line})):
            self.assertEqual({**alone, **line}, beside)
            for pos in alone:
                if alone[pos] != before.get(pos):
                    touched = {name(line, near(pos, side)) for side in SIDES} & {"redstone_wire", "smooth_stone"}
                    self.assertEqual(touched, set(), f"{alone[pos][0]} arrives at {pos}")
                    self.assertFalse(alone[pos][0] == "observer" and near(pos, alone[pos][1]["facing"]) in line, pos)

    def test_what_a_piston_moves(self):
        """On the shortest path: the stone arrives there, the power stops beside it, the slime would take its glass."""
        south, up = "sticky_piston[facing=south]", "sticky_piston[facing=up]"
        for why, placed in {"pushed stone": {(10, 0, -2): south, (10, 0, -1): "stone"},
                            "redstone block": {(10, 0, -3): south, (10, 0, -2): "redstone_block"},
                            "head alone": {(10, -3, 0): up},
                            "slime": {(10, -4, 0): up, (10, -3, 0): "slime_block"},
                            "honey beside": {(10, -1, -3): south, (10, -1, -2): "honey_block"},
                            "two pistons": {(10, 0, -4): south, (10, 0, -3): south, (10, 0, -2): "stone"},
                            "extended piston": {(10, -1, 2): "sticky_piston[facing=north,extended=true]",
                                             (10, -1, 1): "piston_head[facing=north,type=sticky]"}}.items():
            with self.subTest(why):
                c = ends((20, 0, 0))
                for pos, state in placed.items():
                    c.set(pos, state)
                self.linked(c)

    def test_at_random(self):
        """A random machine between the two ports, placed as it is or added as a module."""
        dice, traced = random.Random(7), 0
        for scene in range(120):
            machine, c = Circuit(), ends((14, dice.randint(-2, 2), dice.randint(-3, 3)))
            for pos, block in random_machine(dice, density=.2).items():
                machine.set(pos, written(block))
            if scene % 2:
                c.add(machine, "m", (7, 0, 0))
            else:
                c.blocks.update(machine.moved(7, 0, 0).blocks)
            with self.subTest(f"scene {scene}"):
                try:
                    self.linked(c)
                    traced += 1
                except RouteError:
                    pass
        self.assertGreater(traced, 90)

    def test_at_a_distance_from_a_moving_module(self):
        """A long run of moves can take a block anywhere in its frame: no wire against it, except when leaving."""
        for state, gap in (("piston[facing=up]", 2), ("redstone_lamp", 1)):
            with self.subTest(state):
                module, c = Circuit(), ends((20, 0, 0))
                module.set((0, 0, 0), state)
                module.set((4, 4, 6), "glass")
                c.add(module, "m", (8, -2, -3))
                c.link("start", "arrival")
                wires = [pos for pos, block in c.blocks.items() if "redstone_wire" in block.state]
                apart = [sum(max(low - value, 0, value - high) for low, value, high in zip((8, -2, -3), pos, (12, 2, 3)))
                         for pos in wires]
                self.assertEqual(min(apart), gap)


class OnDust(unittest.TestCase):
    """A port placed on a wire. The repeater connected to it attracts this wire, which may stop powering something else."""

    def dust(self, extra: dict[Pos, str], side: str = "north", pos: Pos = (1, 1, 0), wire: str = "redstone_wire") -> Circuit:
        """A source to the west, the wire, and what is added around."""
        c = Circuit()
        for x in range(2):
            c.set((x, 0, 0), "stone")
        c.set((1, 1, 0), wire)
        for where, state in ({(0, 1, 0): "redstone_torch"} | extra).items():
            c.set(where, state)
        c.port("wire", pos, side)
        c.set((1, 1, -8), "redstone_lamp")
        c.port("lamp", (1, 1, -8), "south")
        return c

    def test_diverted_power(self):
        """The wire powered this block opposite its source. True for a line leaving it as for one arriving."""
        beyond = {"a stone and its repeater": {(2, 1, 0): "stone", (3, 0, 0): "stone", (3, 1, 0): "repeater[facing=west]"},
                  "a lamp": {(2, 1, 0): "redstone_lamp"}, "a hopper": {(2, 1, 0): "hopper"},
                  "the cell above a piston": {(2, 0, 0): "piston[facing=east]"},
                  "a stone against this cell": {(2, 1, 0): "stone", (3, 0, 0): "piston[facing=down]"}}
        for why, extra in beyond.items():
            for source, target in (("wire", "lamp"), ("lamp", "wire")):
                with self.subTest(why, source=source):
                    c = self.dust(extra)
                    before = dict(c.blocks)
                    with self.assertRaises(RouteError) as caught:
                        c.link(source, target)
                    for text in (source, target, "(2, 1, 0)", "at the end of the wire", "the block that holds"):
                        self.assertIn(text, str(caught.exception))
                    self.assertEqual(c.blocks, before)

    def test_other_port_on_this_block(self):
        """Another line may leave from it."""
        c = self.dust({(2, 1, 0): "stone"})
        c.link("wire", "lamp")
        c = self.dust({(2, 1, 0): "stone"})
        c.port("out", (2, 1, 0), "east")
        with self.assertRaisesRegex(RouteError, r"\(2, 1, 0\)"):
            c.link("wire", "lamp")

    def test_cross(self):
        """Alone, a cross wire powers its four sides, and a dot none."""
        lamp = {(0, 1, 0): "redstone_lamp"}
        self.dust(lamp).link("wire", "lamp")
        with self.assertRaisesRegex(RouteError, r"\(0, 1, 0\)"):
            self.dust(lamp, wire="redstone_wire[east=side,north=side,south=side,west=side]").link("wire", "lamp")

    def test_nothing_to_lose(self):
        stone = {(2, 1, 0): "stone", (3, 0, 0): "stone", (3, 1, 0): "repeater[facing=west]"}
        cases = {"under the wire": self.dust(stone, pos=(1, 0, 0)), "at the end of the wire": self.dust({}, "east"),
                 "nothing opposite": self.dust({}), "glass": self.dust({(2, 1, 0): "glass"}),
                 "a wall": self.dust({(2, y, z): "stone" for y in range(3) for z in range(3)}),
                 "already turned": self.dust({(2, 1, 0): "redstone_lamp", (1, 0, 1): "stone", (1, 1, 1): "redstone_wire"}),
                 "attracted too": self.dust({(2, 0, 0): "stone", (2, 1, 0): "repeater[facing=west]"}),
                 "a higher wire": self.dust({(2, 1, 0): "stone", (2, 2, 0): "redstone_wire"}),
                 "a lower wire": self.dust({(2, 0, 0): "redstone_wire"})}
        for why, c in cases.items():
            with self.subTest(why):
                before = dict(c.blocks)
                c.link("wire", "lamp")
                reading = Reading(before, c.blocks)
                reading.follow(c.ports["wire"], c.ports["lamp"])
                self.assertEqual(reading.errors, [])


def bits(sources: list[Pos], targets: list[Pos], leaves: str = "east", enters: str = "west") -> tuple[Circuit, dict]:
    """One port per bit on each side, and the bus to draw."""
    c = Circuit()
    for n, pair in enumerate(zip(sources, targets)):
        for name, pos, side in zip(("a", "b"), pair, (leaves, enters)):
            c.set(pos, "redstone_lamp")
            c.port(f"{name}{n}", pos, side)
    return c, {f"a{n}": f"b{n}" for n in range(len(sources))}


STACKED = [(0, 2 * n, 0) for n in range(8)]


class Bus(unittest.TestCase):
    def traced(self, c: Circuit, links: dict[str, str], delay: int | None = None) -> int:
        """Draws the bus, then reads each line back as if all the others were already there."""
        before = dict(c.blocks)
        found = c.bus(links, delay)
        lines = []
        for source, target in links.items():
            reading = Reading(before, c.blocks)
            delay_read, cells = reading.follow(c.ports[source], c.ports[target])
            self.assertEqual((reading.errors, delay_read), ([], found), source)
            lines.append(cells)
        for own in lines:
            others = frozenset().union(*(cells for cells in lines if cells is not own))
            mine = own | {near(pos, "down") for pos in own}
            reading = Reading({pos: block for pos, block in c.blocks.items() if pos not in mine}, c.blocks)
            reading.contacts(others)
            self.assertEqual(reading.errors, [])
        added = {pos for pos, block in c.blocks.items() if pos not in before and "stone" not in block.state.split("[")[0]
                 or "redstone_wire" in block.state}
        self.assertEqual({pos for pos in added if "glass" not in c.blocks[pos].state}, set().union(*lines))
        return found

    def refused(self, c: Circuit, links: dict[str, str], *cited, delay: int | None = None) -> None:
        before = dict(c.blocks)
        with self.assertRaises(RouteError) as caught:
            c.bus(links, delay)
        for text in cited:
            self.assertIn(text, str(caught.exception))
        self.assertEqual(c.blocks, before)

    def test_eight_stacked_bits_straight_ahead(self):
        c, links = bits(STACKED, [(7, 2 * n, 0) for n in range(8)])
        self.assertEqual(self.traced(c, links), 4)
        self.assertEqual(c.corners(), ((0, -1, 0), (7, 14, 0)))

    def test_eight_stacked_bits_to_eight_side_by_side(self):
        c, links = bits(STACKED, [(24, 0, 2 * n) for n in range(8)])
        self.traced(c, links)

    def test_all_at_the_delay_of_the_slowest(self):
        c, links = bits([(0, 0, 0), (0, 0, 4)], [(4, 0, 0), (41, 0, 4)])
        self.assertEqual(self.traced(c, links), 8)
        c, links = bits(STACKED, [(7, 2 * n, 0) for n in range(8)])
        self.assertEqual(self.traced(c, links, 20), 20)

    def test_short_lines_just_as_fast(self):
        """Waiting for the slowest must not distort the pulses of the others."""
        c, links = bits([(0, 0, 0), (0, 0, 4)], [(8, 0, 0), (41, 0, 4)])
        self.assertEqual((self.traced(c, links), slowest(c)), (8, 1))

    def test_line_shut_in_by_another(self):
        """The first, drawn the shortest way, passes right in front of the port of the second."""
        def scene() -> tuple[Circuit, dict]:
            c = Circuit()
            for name, pos, side in (("a0", (0, 0, 0), "east"), ("b0", (12, 0, 0), "west"),
                                    ("a1", (5, 0, 2), "north"), ("b1", (5, 0, -8), "south")):
                c.set(pos, "redstone_lamp")
                c.port(name, pos, side)
            return c, {"a0": "b0", "a1": "b1"}
        c, links = scene()
        c.link("a0", "b0")
        with self.assertRaisesRegex(RouteError, "a1"):
            c.link("a1", "b1")
        self.traced(*scene())

    def test_unreachable_target(self):
        c, links = bits(STACKED, [(9, 2 * n, 0) for n in range(8)])
        c.set((7, 6, 0), "stone")
        self.refused(c, links, "a3", "b3", "(7, 6, 0)")

    def test_line_too_short_for_the_delay(self):
        c, links = bits([(0, 0, 0), (0, 0, 4)], [(2, 0, 0), (100, 0, 4)])
        self.refused(c, links, "a0", "b0", "from 2 to 8")

    def test_empty_bus(self):
        self.refused(ends((20, 0, 0)), {}, "empty")


if __name__ == "__main__":
    unittest.main()
