import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from redkit import circuit, lab
from redkit.circuit import Block, Circuit, CircuitError, Port, differences


def relay() -> Circuit:
    """One delay stage: enters from the west, leaves to the east."""
    c = Circuit()
    c.set((0, 0, 0), "stone")
    c.set((1, 0, 0), "stone")
    c.set((0, 1, 0), "redstone_wire")
    c.set((1, 1, 0), "repeater[facing=west]")
    c.port("in", (0, 1, 0), "west")
    c.port("out", (1, 1, 0), "east")
    return c


def two_relays() -> Circuit:
    c = Circuit()
    c.add(relay(), "a")
    # Turned the wrong way on purpose: attach must set it right.
    c.attach(relay().rotated(180), "in", to="a.out", prefix="b")
    return c


class Describe(unittest.TestCase):
    def assert_refused(self, call, *cited):
        with self.assertRaises(CircuitError) as caught:
            call()
        for text in cited:
            self.assertIn(str(text), str(caught.exception))

    def test_full_state_and_normalised_contents(self):
        c = Circuit()
        c.set((0, 0, 0), "hopper", nbt=" { TransferCooldown : 0 , Items : [] } ")
        self.assertEqual(c.blocks[0, 0, 0], Block("minecraft:hopper[enabled=true,facing=down]", None,
                                                  "{Items:[],TransferCooldown:0}", ""))

    def test_refusals_with_the_position(self):
        c = relay()
        self.assert_refused(lambda: c.set((0, 0, 0), "glass"), (0, 0, 0), "minecraft:stone", "minecraft:glass")
        self.assert_refused(lambda: c.set((5, 0, 0), "levver"), (5, 0, 0), "minecraft:lever")
        self.assert_refused(lambda: c.set((5, 0, 0), "stone", nbt="{a:1}"), (5, 0, 0), "contents")
        self.assert_refused(lambda: c.set((5, 0, 0), "chest", nbt="{a:"), (5, 0, 0), "position 3")
        self.assert_refused(lambda: c.set((5, 0, 0), "chest", nbt="[]"), (5, 0, 0))
        self.assert_refused(lambda: c.set((5, 0, 0), "chest", nbt=""), (5, 0, 0))
        self.assert_refused(lambda: c.set((5, 0, 0), "stone", items=[]), (5, 0, 0), "contents")
        self.assert_refused(lambda: c.set((5, 0, 0), "chest", items=[], nbt="{}"), (5, 0, 0))
        self.assert_refused(lambda: c.set((5, 0.5, 0), "stone"), 0.5)

    def test_refused_ports(self):
        c = relay()
        self.assert_refused(lambda: c.port("in", (1, 1, 0)), "in")
        self.assert_refused(lambda: c.port("a.b", (1, 1, 0)), "a.b")
        self.assert_refused(lambda: c.port("x", (1, 1, 0), "left"), "left", "north")
        self.assert_refused(lambda: c.port("x", (1, 1, 0), ""), "side")

    def test_size(self):
        c = relay()
        self.assertEqual(c.size, (2, 2, 1))
        c.set((2, 1, 0), "air")
        c.port("far", (0, 1, 4))
        self.assertEqual(c.size, (3, 2, 5))


class Move(unittest.TestCase):
    def test_move(self):
        c = relay().moved(3, 0, -1)
        self.assertEqual(c.blocks[4, 1, -1].state, relay().blocks[1, 1, 0].state)
        self.assertEqual(c.ports["in"], Port((3, 1, -1), "west", True))

    def test_turn_by_a_quarter(self):
        c = relay().rotated(90)
        self.assertIn("facing=north", c.blocks[0, 1, 1].state)
        self.assertEqual(c.ports["out"], Port((0, 1, 1), "south", True))
        self.assertEqual(c.ports["in"], Port((0, 1, 0), "north", True))

    def test_the_corner_does_not_move(self):
        c = relay().moved(5, 0, 7)
        for degrees in (90, 180, 270):
            turned = c.rotated(degrees)
            self.assertEqual((min(x for x, _, _ in turned.blocks), min(z for _, _, z in turned.blocks)), (5, 7))

    def test_a_full_turn(self):
        c = original = two_relays()
        for _ in range(4):
            c = c.rotated(90)
        self.assertEqual((c.blocks, c.ports), (original.blocks, original.ports))
        self.assertEqual(original.rotated(270).blocks, original.rotated(180).rotated(90).blocks)

    def test_a_rotation_always_returns_a_copy(self):
        """Otherwise, a loop over the four sides changes the original module on the first pass."""
        for degrees in (0, 90, 360, -360):
            original = relay()
            original.rotated(degrees).set((9, 9, 9), "stone")
            self.assertEqual(original.blocks, relay().blocks, degrees)

    def test_impossible_angle(self):
        with self.assertRaises(ValueError):
            relay().rotated(45)


class Assemble(unittest.TestCase):
    def test_overlap(self):
        c = Circuit()
        c.add(relay(), "a")
        before = dict(c.blocks), dict(c.ports)
        with self.assertRaises(CircuitError) as caught:
            c.add(relay(), "b", at=(1, 0, 0))
        self.assertIn("(1, 0, 0)", str(caught.exception))
        self.assertIn("(1, 1, 0)", str(caught.exception))
        self.assertEqual((c.blocks, c.ports), before)

    def test_reserved_cell(self):
        c = relay()
        c.set((2, 1, 0), "air")
        with self.assertRaises(CircuitError):
            c.set((2, 1, 0), "stone")
        with self.assertRaises(CircuitError):
            c.add(relay(), "b", at=(2, 0, 0))

    def test_prefix_already_taken(self):
        c = Circuit()
        c.add(relay(), "a")
        for prefix in ("a", "", "a.b"):
            with self.subTest(prefix), self.assertRaises(CircuitError):
                c.add(relay(), prefix, at=(10, 0, 0))

    def test_attach(self):
        c = two_relays()
        self.assertEqual(c.ports["b.in"], Port((2, 1, 0), "west", False))
        self.assertEqual(c.ports["b.out"], Port((3, 1, 0), "east", False))
        self.assertIn("facing=west", c.blocks[3, 1, 0].state)
        self.assertEqual(c.size, (4, 2, 1))

    def test_attach_in_every_direction(self):
        for degrees in (0, 90, 180, 270):
            c = Circuit()
            c.add(relay().rotated(degrees), "a", at=(10, 0, 10))
            c.attach(relay(), "in", to="a.out", prefix="b")
            self.assertEqual([p for p in c.problems() if "a.out" in p or "b.in" in p], [], degrees)

    def test_attach_at_a_distance(self):
        """Face to face, with room for a line between the two."""
        for degrees in (0, 90, 180, 270):
            with self.subTest(degrees):
                c = Circuit()
                c.add(relay().rotated(degrees), "a", at=(10, 0, 10))
                c.attach(relay(), "in", to="a.out", prefix="b", gap=3)
                before = len(c.blocks)
                self.assertEqual(c.link("a.out", "b.in"), 4)
                self.assertEqual(len(c.blocks), before + 6)

    def test_attach_vertically(self):
        c = Circuit()
        c.set((0, 0, 0), "hopper")
        c.port("top", (0, 0, 0), "up")
        module = Circuit()
        module.set((0, 0, 0), "hopper")
        module.port("bottom", (0, 0, 0), "down")
        module.port("side", (0, 0, 0), "east")
        c.attach(module, "bottom", to="top", prefix="m")
        self.assertIn((0, 1, 0), c.blocks)
        with self.assertRaises(CircuitError):
            c.attach(module, "side", to="top", prefix="n")

    def test_missing_port_or_without_a_side(self):
        c = relay()
        c.port("mark", (0, 0, 0))
        for port, to in (("in", "missing"), ("missing", "out"), ("in", "mark")):
            with self.subTest((port, to)), self.assertRaises(CircuitError) as caught:
                c.attach(relay(), port, to=to, prefix="b")
            self.assertIn("missing" if "missing" in (port, to) else "mark", str(caught.exception))


class Rework(unittest.TestCase):
    """Preparing a module for the room it will have."""

    def test_remove(self):
        c = relay()
        c.remove((1, 1, 0))
        self.assertEqual((len(c.blocks), set(c.ports)), (3, {"in"}))
        with self.assertRaisesRegex(CircuitError, r"\(1, 1, 0\)"):
            c.remove((0, 0, 0), (1, 1, 0))
        self.assertIn((0, 0, 0), c.blocks)

    def test_remove_a_reserve(self):
        c = relay()
        c.set((2, 1, 0), "air")
        c.remove((2, 1, 0))
        self.assertEqual(c.blocks, relay().blocks)

    def test_side_of_a_port(self):
        c = relay()
        c.port("bare", (0, 0, 0))
        c.side("bare", "north")
        c.side("out", "south")
        turned = c.rotated(90)
        self.assertEqual((turned.ports["bare"].side, turned.ports["out"].side), ("east", "west"))
        with self.assertRaisesRegex(CircuitError, "missing port: other"):
            c.side("other", "north")
        with self.assertRaisesRegex(CircuitError, "“up north”"):
            c.side("bare", "up north")

    def test_keep_only_a_frame(self):
        """The second relay is cut in two, the first stays whole."""
        whole = two_relays()
        whole.credits = ["Relay, by Alice"]
        half = whole.part((0, 0, 0), (2, 1, 0))
        self.assertEqual(half.blocks, {pos: block for pos, block in whole.blocks.items() if pos[0] < 3})
        self.assertEqual(set(half.ports), {"a.in", "a.out", "b.in"})
        self.assertEqual((half.credits, len(whole.blocks)), (whole.credits, 8))
        half.credits.append("Carl")
        self.assertEqual(whole.credits, ["Relay, by Alice"])
        for low, high in (((9, 9, 9), (12, 12, 12)), ((2, 1, 0), (0, 0, 0))):
            with self.assertRaisesRegex(CircuitError, "empty"):
                whole.part(low, high)


class Problems(unittest.TestCase):
    def test_module_alone(self):
        # Its own ports are its interface: they do not have to be joined.
        self.assertEqual(relay().problems(), [])

    def test_forgotten_then_exposed_ports(self):
        c = two_relays()
        problems = c.problems()
        self.assertEqual(len(problems), 2, problems)
        self.assertIn("a.in", problems[0])
        self.assertIn("(0, 1, 0)", problems[0])
        self.assertIn("b.out", problems[1])
        c.expose("a.in", "in")
        c.expose("b.out", "out")
        self.assertEqual(c.problems(), [])
        self.assertEqual(c.ports["out"], Port((3, 1, 0), "east", True))
        with self.assertRaises(CircuitError):
            c.expose("a.in", "other")

    def gap(self) -> Circuit:
        c = Circuit()
        c.add(relay(), "a")
        c.add(relay(), "b", at=(3, 0, 0))
        c.expose("a.in", "in")
        c.expose("b.out", "out")
        return c

    def test_one_cell_too_many_between_two_modules(self):
        c = self.gap()
        problems = c.problems()
        self.assertEqual(len(problems), 2, problems)
        self.assertTrue("a.out" in problems[0] and "b.in" in problems[1], problems)
        c.set((2, 0, 0), "stone")
        c.set((2, 1, 0), "redstone_wire")
        self.assertEqual(c.problems(), [])

    def test_module_touched_elsewhere_than_through_a_port(self):
        c = Circuit()
        c.add(relay(), "a")
        wall = Circuit()
        wall.set((0, 0, 0), "stone")
        c.add(wall, "wall", at=(2, 1, 0))
        c.expose("a.in", "in")
        self.assertEqual(len(c.problems()), 1)
        self.assertIn("wall", c.problems()[0])

    def test_compound_module(self):
        inner = two_relays()
        inner.expose("a.in", "in")
        inner.expose("b.out", "out")
        c = Circuit()
        c.add(inner, "block")
        # The inner joints stay good; only the interface of the block is to be joined.
        self.assertEqual([p.split()[1] for p in c.problems()], ["block.in", "block.out"])

    def test_missing_supports(self):
        c = Circuit()
        c.set((1, 1, 0), "lever[face=wall,facing=east]")
        c.set((3, 1, 0), "redstone_wire")
        c.set((5, 1, 0), "stone_button[face=ceiling]")
        c.set((5, 2, 0), "air")
        c.set((7, 1, 0), "redstone_wall_torch[facing=north]")
        problems = c.problems()
        self.assertEqual(len(problems), 4, problems)
        for pos, problem in zip(((1, 1, 0), (3, 1, 0), (5, 1, 0), (7, 1, 0)), problems):
            self.assertIn(str(pos), problem)
        for pos in ((0, 1, 0), (3, 0, 0), (7, 1, 1)):
            c.set(pos, "stone")
        self.assertEqual(len(c.problems()), 1)


class Json(unittest.TestCase):
    def test_lab_format(self):
        c = relay()
        c.set((2, 1, 0), "air")
        c.set((0, 1, 1), "chest", items=[{"slot": 0, "item": "stone", "count": 3}])
        data = c.to_json()
        self.assertEqual(data["size"], [3, 2, 2])
        self.assertEqual(data["ports"], {"in": [0, 1, 0], "out": [1, 1, 0]})
        # A reserved cell is not a block for the lab.
        self.assertNotIn([2, 1, 0], [b["pos"] for b in data["blocks"]])
        self.assertIn({"pos": [0, 1, 1], "state": "minecraft:chest[facing=north,type=single,waterlogged=false]",
                       "items": [{"slot": 0, "item": "stone", "count": 3}]}, data["blocks"])
        again = Circuit.from_json(data)
        self.assertEqual(again.to_json(), {**data, "size": [2, 2, 2]})

    def test_refuses_a_circuit_with_a_problem(self):
        with self.assertRaises(CircuitError) as caught:
            two_relays().to_json()
        self.assertIn("a.in", str(caught.exception))
        self.assertEqual(len(two_relays().to_json(unchecked=True)["blocks"]), 8)

    def test_many_problems(self):
        """A forgotten floor must not drown the message: ten examples, then the count."""
        c = Circuit()
        for i in range(1600):
            c.set((i % 40, 1, i // 40), "redstone_wire")
        self.assertEqual(len(c.problems()), 1600)
        with self.assertRaises(CircuitError) as caught:
            c.to_json()
        self.assertEqual(str(caught.exception).count("at ("), 10)
        self.assertIn("1590 more", str(caught.exception))

    def test_negative_coordinates(self):
        with self.assertRaises(CircuitError) as caught:
            relay().moved(-2, 0, 1).to_json(unchecked=True)
        self.assertIn("moved(2, 0, 0)", str(caught.exception))

    def test_oversized_frame(self):
        with self.assertRaises(CircuitError) as caught:
            relay().moved(1200, 64, 300).to_json()
        self.assertIn("moved(-1200, -64, -300)", str(caught.exception))
        wide = Circuit()
        wide.set((0, 0, 0), "stone")
        wide.set((900, 0, 900), "stone")
        with self.assertRaises(CircuitError) as caught:
            wide.to_json(unchecked=True)
        self.assertNotIn("moved", str(caught.exception))

    def test_empty(self):
        with self.assertRaises(CircuitError):
            Circuit().to_json()

    def test_reading_keeps_ports_modules_and_reserves(self):
        c = two_relays()
        c.expose("a.in", "in")
        c.expose("b.out", "out")
        c.set((4, 1, 0), "air")
        c.set((4, 0, 0), "air")
        found = c.to_json()
        found["blocks"][-1]["nbt"] = None
        found["blocks"] = [{k: v for k, v in b.items() if v is not None} for b in found["blocks"]]
        found["blocks"].append({"pos": [4, 0, 0], "state": "minecraft:stone"})
        with patch.object(lab, "settle_all", return_value=[found]) as settle:
            result = c.settled(Path("out"), timeout_s=5)
        self.assertEqual(settle.call_args.kwargs, {"timeout_s": 5})
        self.assertEqual(result.ports, c.ports)
        self.assertEqual(result.blocks[4, 1, 0].state, "minecraft:air")
        # A block that arrived in a reserved cell wins: that is what the game shows.
        self.assertEqual(result.blocks[4, 0, 0].state, "minecraft:stone")
        self.assertEqual(result.blocks[0, 0, 0].owner, "a")

    def settled(self, c: Circuit, blocks: dict) -> Circuit:
        """The reading of a circuit the game changed: position → new state, or None."""
        found = c.to_json()
        found["blocks"] = [b for b in found["blocks"] if tuple(b["pos"]) not in blocks]
        found["blocks"] += [{"pos": list(pos), "state": state} for pos, state in blocks.items() if state]
        with patch.object(lab, "settle_all", return_value=[found]):
            return c.settled(Path("out"))

    def test_component_lost_at_rest(self):
        """Water or a piston can make it fall. Returning the rest would deliver a maimed circuit."""
        c = Circuit()
        for x in range(3):
            c.set((x, 0, 0), "stone")
            c.set((x, 1, 0), "repeater[facing=west]")
        for now in (None, "minecraft:water[level=1]"):
            with self.subTest(now), self.assertRaises(lab.NoRest) as caught:
                self.settled(c, {(1, 1, 0): now})
            failure = caught.exception.failure
            self.assertEqual((failure["kind"], failure["pos"]), ("rest", [1, 1, 0]))
            self.assertIn("minecraft:repeater[", failure["expected"])
            self.assertIn(now or "minecraft:air", failure["actual"])

    def test_block_pushed_at_rest(self):
        """A piston extended at rest moves a block: nothing is lost."""
        c = Circuit()
        c.set((0, 0, 0), "piston[facing=east]")
        c.set((1, 0, 0), "stone")
        c.set((2, 0, 0), "air")
        result = self.settled(c, {(0, 0, 0): "minecraft:piston[extended=true,facing=east]",
                                  (1, 0, 0): "minecraft:piston_head[facing=east,short=false,type=normal]",
                                  (2, 0, 0): "minecraft:stone"})
        self.assertEqual(result.blocks[2, 0, 0].state, "minecraft:stone")

    def box_over_hopper(self, block: str, held: list[str]) -> Circuit:
        """At rest, ``block`` is gone from its cell, and the hopper holds these items."""
        c = Circuit()
        c.set((0, 0, 0), "hopper", items=[{"slot": 0, "item": "red_shulker_box", "count": 1}])
        c.set((0, 1, 0), block)
        c.set((1, 0, 0), "stone")
        items = ",".join(f'{{Slot:{slot}b,count:1,id:"minecraft:{name}"}}' for slot, name in enumerate(held))
        found = {"blocks": [{"pos": [0, 0, 0], "state": "minecraft:hopper", "nbt": f"{{Items:[{items}]}}"},
                            {"pos": [1, 0, 0], "state": "minecraft:stone"}], "ports": {}}
        with patch.object(lab, "settle_all", return_value=[found]):
            return c.settled(Path("out"))

    def test_shulker_box_stored_at_rest(self):
        """A machine saved in the middle of a cycle stores its box: it is not lost."""
        result = self.box_over_hopper("red_shulker_box", ["red_shulker_box", "red_shulker_box"])
        self.assertNotIn((0, 1, 0), result.blocks)

    def test_shulker_box_really_lost(self):
        for held in (["red_shulker_box"], ["red_shulker_box", "blue_shulker_box"]):
            with self.subTest(held), self.assertRaises(lab.NoRest) as caught:
                self.box_over_hopper("red_shulker_box", held)
            self.assertEqual(caught.exception.failure["pos"], [0, 1, 0])

    def test_other_component_stored_at_rest(self):
        with self.assertRaises(lab.NoRest):
            self.box_over_hopper("repeater", ["red_shulker_box", "repeater"])

    def test_nameless_item_ignored(self):
        """An old schematic may keep an empty slot: the game forgets it, and nothing must stop because of it."""
        hopper = Block("minecraft:hopper", nbt='{Items:[{Slot:0b,count:1},{Slot:1b,count:2,id:"minecraft:stick"}]}')
        self.assertEqual(hopper.stacks(), [(1, 2, "stick")])

    def test_several_readings_in_one_launch(self):
        """A failure of one does not prevent reading the others."""
        first, lost, last = relay(), relay(), relay().rotated(90)
        failure = {"kind": "shake", "tick": 0, "step": None, "pos": [0, 0, 0], "expected": "calm", "actual": "active"}
        cut = {**lost.to_json(), "blocks": lost.to_json()["blocks"][:-1]}
        answers = [first.to_json(), lab.NoRest(failure), cut, last.to_json()]
        with patch.object(lab, "settle_all", return_value=answers) as settle:
            found = circuit.settle_all([first, first, lost, last], Path("out"), unchecked=True, timeout_s=5)
        settle.assert_called_once()
        self.assertEqual([type(one) for one in found], [Circuit, lab.NoRest, lab.NoRest, Circuit])
        self.assertEqual(found[1].failure, failure)
        self.assertIn("repeater", found[2].failure["expected"])
        self.assertEqual(found[3].blocks, last.blocks)


class Credits(unittest.TestCase):
    def test_they_follow_the_module_everywhere(self):
        module, other = relay(), relay()
        module.credits, other.credits = ["Relay, by Alice"], ["Other, by Bob", "Relay, by Alice"]
        c = Circuit()
        c.add(module.rotated(90).moved(0, 0, 0), "a")
        c.add(module, "b", (5, 0, 0))
        c.attach(other, "in", to="b.out", prefix="c")
        self.assertEqual(c.credits, ["Relay, by Alice", "Other, by Bob"])
        self.assertEqual(c.credit_line(), "Credits: Relay, by Alice; Other, by Bob")
        with patch.object(lab, "settle_all", return_value=[c.to_json(unchecked=True)]):
            c.ports = {}
            self.assertEqual(c.settled(Path("out")).credits, c.credits)
        # A copy does not share the list of the original.
        module.moved(1, 0, 0).credits.append("Carl")
        self.assertEqual(module.credits, ["Relay, by Alice"])

    def test_without_credit(self):
        self.assertEqual((relay().credits, relay().credit_line()), ([], ""))


class Differences(unittest.TestCase):
    """The list of repaired blocks: everything the user must redo in their world, and nothing else."""

    def compared(self, before: dict, after: dict) -> list[str]:
        built = []
        for cells in (before, after):
            c = Circuit()
            for pos, (state, *contents) in cells.items():
                c.set(pos, state, *contents)
            built.append(c)
        return differences(*built)

    def test_differences_cell_by_cell(self):
        one, many = ([{"slot": 0, "item": "stone", "count": count}] for count in (1, 41))
        self.assertEqual(self.compared(
            {(0, 1, 0): ["repeater[facing=west,delay=1]"], (1, 0, 0): ["stone"], (2, 0, 0): ["hopper", one]},
            {(0, 1, 0): ["repeater[facing=west,delay=4]"], (2, 0, 0): ["hopper", many]}),
            ["(1, 0, 0): stone → empty",
             "(2, 0, 0): hopper, contents changed",
             "(0, 1, 0): repeater, delay 1 → 4"])

    def test_a_new_block_states_its_direction(self):
        """Even if it has the default direction: by hand, one has to know it."""
        self.assertEqual(self.compared({(1, 0, 0): ["stone"]}, {
            (0, 0, 0): ["comparator[facing=north,mode=subtract]"],
            (1, 0, 0): ["hopper[facing=east]", [{"slot": 0, "item": "stone", "count": 1}]]}),
            ["(0, 0, 0): empty → comparator[facing=north,mode=subtract]",
             "(1, 0, 0): stone → hopper[facing=east], with contents"])

    def test_what_the_game_sets_by_itself_is_not_a_change(self):
        self.assertEqual(self.compared(
            {(0, 0, 0): ["redstone_wire[power=15,east=side]"], (1, 0, 0): ["repeater[powered=true]"],
             (2, 0, 0): ["comparator", None, "{OutputSignal:9}"], (3, 0, 0): ["redstone_torch[lit=false]"],
             (4, 0, 0): ["hopper[enabled=false]", None, "{TransferCooldown:3,Items:[]}"], (5, 0, 0): ["air"]},
            {(0, 0, 0): ["redstone_wire"], (1, 0, 0): ["repeater"], (2, 0, 0): ["comparator"],
             (3, 0, 0): ["redstone_torch"], (4, 0, 0): ["hopper"]}), [])

    def test_a_lever_changing_position_counts(self):
        self.assertEqual(self.compared({(0, 0, 0): ["lever[face=floor]"]}, {(0, 0, 0): ["lever[face=floor,powered=true]"]}),
                         ["(0, 0, 0): lever, powered false → true"])

    def test_items_and_nbt_can_be_compared(self):
        """The given file has its contents in NBT, the repaired version may write them as items."""
        self.assertEqual(self.compared(
            {(0, 0, 0): ["chest", None, '{Items:[{Slot:0b,count:3,id:"minecraft:stone"}]}']},
            {(0, 0, 0): ["chest", [{"slot": 0, "item": "minecraft:stone", "count": 3}]]}), [])

    def test_a_renamed_item_is_a_change(self):
        """A filter often fails for that alone: its filler items are not renamed."""
        named = [{"slot": 1, "item": 'stick[custom_name="filter"]', "count": 1}]
        for given in ([{"slot": 1, "item": "stick", "count": 1}], '{Items:[{Slot:1b,count:1,id:"minecraft:stick"}]}',
                      [{"slot": 1, "item": 'stick[custom_name="other"]', "count": 1}]):
            before = ["hopper", None, given] if isinstance(given, str) else ["hopper", given]
            with self.subTest(given):
                self.assertEqual(self.compared({(0, 0, 0): before}, {(0, 0, 0): ["hopper", named]}),
                                 ["(0, 0, 0): hopper, contents changed"])
        self.assertEqual(self.compared({(0, 0, 0): ["hopper", named]}, {(0, 0, 0): ["hopper", named]}), [])


class Written(unittest.TestCase):
    """Without the lab, plain items are written all the same."""

    def test_plain_items_written_without_the_game(self):
        c = Circuit()
        c.set((0, 0, 0), "hopper", items=[{"slot": 1, "item": "stick", "count": 1}, {"slot": 0, "item": "minecraft:stone", "count": 41}])
        c.set((1, 0, 0), "stone")
        written = c.written()
        self.assertEqual(written.blocks[0, 0, 0].nbt,
                         '{Items:[{Slot:0b,count:41,id:"minecraft:stone"},{Slot:1b,count:1,id:"minecraft:stick"}]}')
        self.assertIsNone(written.blocks[0, 0, 0].items)
        self.assertEqual(written.blocks[1, 0, 0], c.blocks[1, 0, 0])

    def test_refuses_what_only_the_game_can_write(self):
        for state, item in (("hopper", 'stick[custom_name="filter"]'), ("jukebox", "music_disc_cat")):
            c = Circuit()
            c.set((0, 0, 0), state, items=[{"slot": 0, "item": item, "count": 1}])
            with self.subTest(state), self.assertRaisesRegex(CircuitError, "nbt"):
                c.written()


if __name__ == "__main__":
    unittest.main()
