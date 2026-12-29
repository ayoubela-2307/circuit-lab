import json
import unittest

from helpers import out_dir
from test_shake import circuit, facing_observers, flip_flop

from redkit import blocks, lab

STONE = "minecraft:stone"
FILLER = 'minecraft:stick[custom_name="filter"]'


def item_filter() -> dict:
    """Classic stone filter, written without caring about the wires or the strength of the comparator."""
    result = circuit("filter", [5, 4, 1], [
        ([0, 0, 0], STONE), ([3, 0, 0], STONE), ([2, 1, 0], STONE), ([4, 1, 0], STONE),
        ([1, 2, 0], STONE), ([2, 2, 0], STONE), ([3, 2, 0], STONE),
        ([0, 1, 0], "minecraft:chest[facing=north]"),
        ([0, 2, 0], "minecraft:hopper[facing=down]"),
        ([0, 3, 0], "minecraft:hopper[facing=east]"),
        ([1, 3, 0], "minecraft:comparator[facing=west]"),
        ([2, 3, 0], "minecraft:redstone_wire"), ([3, 3, 0], "minecraft:redstone_wire"),
        ([4, 2, 0], "minecraft:redstone_wire"),
        ([3, 1, 0], "minecraft:repeater[facing=east]"),
        ([1, 1, 0], "minecraft:redstone_wall_torch[facing=west]"),
    ], {"in": [0, 3, 0], "chest": [0, 1, 0], "lock": [0, 2, 0], "torch": [1, 1, 0]})
    result["circuit"]["blocks"][9]["items"] = (
        [{"slot": 0, "item": STONE, "count": 41}]
        + [{"slot": i, "item": FILLER, "count": 1} for i in range(1, 5)])
    result["scenario"] = {"max_ticks": 100, "steps": [
        {"at": 0, "expect": "state", "port": "torch", "props": {"lit": "true"}},
        {"at": 40, "expect": "state", "port": "lock", "props": {"enabled": "false"}}]}
    return result


def container(new_id: str, state: str, **contents) -> dict:
    result = circuit(new_id, [1, 1, 1], [([0, 0, 0], state)], {"block": [0, 0, 0]})
    result["circuit"]["blocks"][0].update(contents)
    result["scenario"]["steps"] = [
        {"at": 0, "expect": "state", "port": "block", "props": {"facing": "north"}}]
    return result


def comparator(new_id: str, **contents) -> dict:
    """A comparator reading a chest where 1 stone gives a strength of 1."""
    result = circuit(new_id, [3, 2, 1], [
        ([0, 0, 0], STONE), ([1, 0, 0], STONE), ([2, 0, 0], STONE),
        ([0, 1, 0], "minecraft:chest[facing=north]"),
        ([1, 1, 0], "minecraft:comparator[facing=west,powered=true]"),
        ([2, 1, 0], "minecraft:redstone_wire[east=side,west=side,power=1]")], {"comparator": [1, 1, 0]})
    result["circuit"]["blocks"][3]["items"] = [{"slot": 0, "item": STONE, "count": 1}]
    result["circuit"]["blocks"][4].update(contents)
    result["scenario"]["steps"] = [
        {"at": 0, "expect": "state", "port": "comparator", "props": {"powered": "true"}}]
    return result


def leaking_hopper() -> dict:
    result = circuit("flowing-hopper", [1, 2, 1], [
        ([0, 0, 0], "minecraft:chest[facing=north]"), ([0, 1, 0], "minecraft:hopper[facing=down]")],
        {"chest": [0, 0, 0]})
    result["circuit"]["blocks"][1]["items"] = [{"slot": 0, "item": STONE, "count": 64}]
    result["scenario"]["steps"] = [
        {"at": 0, "expect": "state", "port": "chest", "props": {"facing": "north"}}]
    return result


CHEST = "minecraft:chest[facing=north]"
ONE_STONE = [{"slot": 0, "item": STONE, "count": 1}]


class Contents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        result = lab.run_cases([
            container("chest", CHEST, items=ONE_STONE),
            container("unknown-item", CHEST, items=[{"slot": 0, "item": "minecraft:stonne", "count": 1}]),
            container("slot-out-of-range", CHEST, items=[{"slot": 27, "item": STONE, "count": 1}]),
            container("too-many-items", CHEST, items=[{"slot": 0, "item": STONE, "count": 65}]),
            container("not-a-container", STONE, items=ONE_STONE),
            container("items-and-nbt", CHEST, items=ONE_STONE, nbt="{}"),
            container("nbt-unreadable", CHEST, nbt="{Items:"),
            container("nbt-unknown-item", CHEST, nbt='{Items:[{Slot:0b,id:"minecraft:stonne",count:1}]}'),
            container("nbt-key-lost", CHEST, nbt='{items:[{Slot:0b,id:"minecraft:stone",count:1}]}'),
            container("nbt-slot-out-of-range", CHEST, nbt='{Items:[{Slot:30b,id:"minecraft:stone",count:1}]}'),
            container("nbt-right", CHEST, nbt='{Items:[{Slot:3b,id:"minecraft:stone",count:1}]}'),
            leaking_hopper(),
            comparator("comparator-right", nbt="{OutputSignal:1}"),
        ], out_dir(cls))
        cls.cases = {c["id"]: c for c in result["cases"]}

    def test_accepted_contents(self):
        for name in ("chest", "comparator-right", "nbt-right"):
            self.assertTrue(self.cases[name]["ok"], self.cases[name])

    def test_refused_contents(self):
        for name in ("unknown-item", "slot-out-of-range", "too-many-items", "not-a-container",
                     "items-and-nbt", "nbt-unreadable", "nbt-unknown-item", "nbt-key-lost", "nbt-slot-out-of-range"):
            c = self.cases[name]
            self.assertFalse(c["ok"], c)
            self.assertEqual((c["failure"]["kind"], c["failure"]["pos"]), ("invalid", [0, 0, 0]), c)

    def test_contents_moving_at_rest(self):
        c = self.cases["flowing-hopper"]
        self.assertFalse(c["ok"], c)
        self.assertEqual(c["failure"]["kind"], "rest")
        self.assertIn("empty", c["failure"]["expected"])
        self.assertIn("minecraft:stone", c["failure"]["actual"])


def wall() -> dict:
    """A wall described without its connections. Each middle wall loses its post after the one above."""
    return circuit("wall", [3, 3, 1], [([x, y, 0], "minecraft:cobblestone_wall") for x in range(3) for y in range(3)], {})


class Settle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case = item_filter()
        cls.out = out_dir(cls)
        cls.settled, cls.pushed, cls.wall, cls.wild = lab.settle_all(
            [one["circuit"] for one in (cls.case, flip_flop(), wall(), facing_observers())], cls.out)

    def test_real_state_accepted_and_stable(self):
        found = {tuple(b["pos"]): b for b in self.settled["blocks"]}
        self.assertEqual(self.settled["ports"], self.case["circuit"]["ports"])
        self.assertIn("powered=true", found[1, 3, 0]["state"])
        self.assertIn("OutputSignal:2", found[1, 3, 0]["nbt"].replace(" ", ""))
        self.assertIn("count:41", found[0, 3, 0]["nbt"].replace(" ", ""))
        self.assertIn("filter", found[0, 3, 0]["nbt"])
        for pos, west, power in (((2, 3, 0), "side", 2), ((3, 3, 0), "side", 1), ((4, 2, 0), "up", 0)):
            self.assertEqual(found[pos]["state"],
                             f"minecraft:redstone_wire[east=side,north=none,power={power},south=none,west={west}]")

        again = dict(self.case, id="again", circuit=self.settled, settle=True)
        del again["scenario"]
        result = lab.run_cases([dict(self.case, circuit=self.settled), again], self.out)
        for c in result["cases"]:
            self.assertTrue(c["ok"], c)
        second = json.loads((self.out / "again.settled.json").read_text(encoding="utf-8"))
        self.assertEqual(second["blocks"], self.settled["blocks"])

    def test_observer_read_without_setting_it_off(self):
        """Shaken, it pushes the redstone block and leaves it there: the reading comes before."""
        self.assertEqual({tuple(b["pos"]): b["state"] for b in self.pushed["blocks"]},
                         {tuple(b["pos"]): blocks.full(b["state"]) for b in flip_flop()["circuit"]["blocks"]})

    def test_shapes_joined_step_by_step(self):
        states = {tuple(b["pos"]): b["state"] for b in self.wall["blocks"]}
        for y in range(3):
            self.assertIn("up=false", states[1, y, 0])

    def test_calm_but_runs_away_when_shaken(self):
        self.assertIsInstance(self.wild, lab.NoRest)
        self.assertEqual(self.wild.failure["kind"], "shake")


if __name__ == "__main__":
    unittest.main()
