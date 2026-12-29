"""What Python assembles, turns and refuses is what the real game does."""
import unittest

from helpers import ROOT, out_dir

import sys
# At the end: modules of the two folders share names.
sys.path.append(str(ROOT / "tests" / "unit"))
from test_circuit import relay

from redkit import lab, nbt
from redkit.circuit import SIDES, Circuit, settle_all

SUPPORTED = [f"{name}[face={face},facing=east]" for name in ("lever", "stone_button")
             for face in ("floor", "ceiling", "wall")] + [
    "redstone_wall_torch[facing=east]", "tripwire_hook[facing=east]", "redstone_wire", "repeater", "comparator",
    "redstone_torch", "rail", "powered_rail", "detector_rail", "activator_rail", "stone_pressure_plate"]


def chain() -> Circuit:
    """Lever, two joined relays, lamp: 2 ticks per relay."""
    c = Circuit()
    c.set((0, 0, 0), "stone")
    c.set((0, 1, 0), "lever[face=floor]")
    c.port("lever", (0, 1, 0), "east")
    c.attach(relay(), "in", to="lever", prefix="a")
    c.attach(relay(), "in", to="a.out", prefix="b")
    c.set((5, 1, 0), "redstone_lamp")
    c.port("lamp", (5, 1, 0))
    return c


def lamp(at: int, lit: bool) -> dict:
    return {"at": at, "expect": "state", "port": "lamp", "props": {"lit": str(lit).lower()}}


CHAIN_STEPS = [{"at": 5, "do": "pull", "port": "lever"}, lamp(8, False), lamp(9, True),
               {"at": 20, "do": "pull", "port": "lever"}, lamp(27, True), lamp(28, False),
               {"at": 28, "by": 40, "expect": "rest"}]


def alone(state: str, sides) -> Circuit:
    """The component alone, with a stone on each of the given sides."""
    c = Circuit()
    c.set((1, 1, 1), state)
    c.port("block", (1, 1, 1))
    for side in sides:
        c.set(tuple(1 + step for step in SIDES[side]), "stone")
    return c


class Assembly(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = out_dir(cls)
        cases = []
        at_rest = chain().settled(cls.out)
        for degrees in (0, 90, 180, 270):
            cases.append({"id": f"chain-{degrees}", "circuit": at_rest.rotated(degrees).to_json(),
                          "scenario": {"max_ticks": 60, "steps": CHAIN_STEPS}})
        cls.wanted = {}
        for i, state in enumerate(SUPPORTED):
            cls.wanted[state] = [side for side in SIDES if not alone(state, [side]).problems()]
            check = {"max_ticks": 20, "steps": [
                {"at": 0, "expect": "block", "port": "block", "is": "minecraft:" + state.split("[")[0]}]}
            others = [side for side in SIDES if side not in cls.wanted[state]]
            cases.append({"id": f"held-{i}", "circuit": alone(state, cls.wanted[state]).to_json(), "scenario": check})
            cases.append({"id": f"bare-{i}", "circuit": alone(state, others).to_json(unchecked=True),
                          "scenario": check})
        # The support is there, but holds nothing: problems() does not see it, the reading must refuse it.
        for new_id, state, under in (("slab", "repeater", "oak_slab[type=bottom]"), ("chest", "redstone_wire", "chest")):
            c = Circuit()
            c.set((0, 0, 0), under)
            c.set((0, 1, 0), state)
            cases.append({"id": f"reading-{new_id}", "circuit": c.to_json(), "settle": True})
        cls.cases = {c["id"]: c for c in lab.run_cases(cases, cls.out)["cases"]}

    def test_modules_joined_then_turned_by_python(self):
        for degrees in (0, 90, 180, 270):
            c = self.cases[f"chain-{degrees}"]
            self.assertTrue(c["ok"], c)

    def test_a_single_support_is_asked_for(self):
        for state, sides in self.wanted.items():
            self.assertEqual(len(sides), 1, state)

    def test_the_game_asks_for_the_same_support(self):
        for i, state in enumerate(SUPPORTED):
            with self.subTest(state):
                self.assertTrue(self.cases[f"held-{i}"]["ok"], self.cases[f"held-{i}"])
                refused = self.cases[f"bare-{i}"]
                self.assertFalse(refused["ok"], refused)
                self.assertEqual((refused["failure"]["kind"], refused["failure"]["pos"]), ("rest", [1, 1, 1]), refused)
                self.assertIn("support", refused["failure"]["expected"])

    def test_reading_refuses_an_unfit_support(self):
        """Otherwise the component drops by itself, and the circuit read forgets it."""
        for new_id in ("reading-slab", "reading-chest"):
            with self.subTest(new_id):
                refused = self.cases[new_id]
                self.assertFalse(refused["ok"], refused)
                self.assertEqual((refused["failure"]["kind"], refused["failure"]["pos"]), ("rest", [0, 1, 0]), refused)
                self.assertIn("support", refused["failure"]["expected"])


def broken_over_hopper(block: str) -> Circuit:
    """A powered piston, saved before it acts: on first waking, it breaks ``block`` above the hopper."""
    c = Circuit()
    c.set((1, 0, 1), "hopper")
    c.set((1, 1, 1), block)
    c.set((1, 2, 1), "piston[facing=down]")
    c.set((1, 3, 1), "redstone_block")
    # Walls, so that the item does not land beside it.
    for x, z in ((0, 1), (2, 1), (1, 0), (1, 2)):
        c.set((x, 1, z), "glass")
    return c


def endless_clock() -> Circuit:
    c = Circuit()
    c.set((0, 0, 0), "observer[facing=east]")
    c.set((1, 0, 0), "observer[facing=west]")
    return c


class Rest(unittest.TestCase):
    """Circuits saved in the middle of a cycle, read together."""

    @classmethod
    def setUpClass(cls):
        cls.found = settle_all([broken_over_hopper("red_shulker_box"), broken_over_hopper("repeater"), endless_clock(),
                                chain()], out_dir(cls))

    def test_stored_shulker_box(self):
        box = self.found[0]
        self.assertIsInstance(box, Circuit, box)
        self.assertEqual(box.blocks[1, 1, 1].state, "minecraft:piston_head[facing=down,short=false,type=normal]")
        self.assertEqual([item["id"] for item in nbt.parse(box.blocks[1, 0, 1].nbt)["Items"]],
                         ["minecraft:red_shulker_box"])

    def test_stored_component_is_still_a_loss(self):
        self.assertIsInstance(self.found[1], lab.NoRest)
        self.assertEqual(self.found[1].failure["pos"], [1, 1, 1])
        self.assertIn("repeater", self.found[1].failure["expected"])

    def test_a_clock_does_not_disturb_the_others(self):
        self.assertIsInstance(self.found[2], lab.NoRest)
        self.assertEqual(self.found[2].failure["kind"], "shake")
        self.assertIsInstance(self.found[3], Circuit)
        self.assertEqual(self.found[3].ports, chain().ports)


if __name__ == "__main__":
    unittest.main()
