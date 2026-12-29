import unittest

from helpers import out_dir
from test_contents import CHEST, FILLER, STONE
from test_shake import LAMP, LEVER, circuit, observer

from redkit import lab


def case(new_id: str, size: list[int], blocks: list, ports: dict, steps: list[dict]) -> dict:
    result = circuit(new_id, size, blocks, ports)
    result["scenario"] = {"max_ticks": 100, "steps": steps}
    return result


def state(at: int, port: str, **props) -> dict:
    return {"at": at, "expect": "state", "port": port, "props": props}


def button(new_id: str, kind: str, steps: list[dict]) -> dict:
    return case(new_id, [1, 2, 1], [
        ([0, 0, 0], LAMP), ([0, 1, 0], f"minecraft:{kind}[face=floor,facing=north,powered=false]")],
        {"lamp": [0, 0, 0], "button": [0, 1, 0]}, steps)


def reader(new_id: str, steps: list[dict]) -> dict:
    """A comparator that is off and reads an empty chest."""
    return case(new_id, [2, 2, 1], [
        ([0, 0, 0], STONE), ([1, 0, 0], STONE), ([0, 1, 0], CHEST),
        ([1, 1, 0], "minecraft:comparator[facing=west]")],
        {"chest": [0, 1, 0], "comparator": [1, 1, 0], "empty": [0, 0, 0]}, steps)


def cane() -> dict:
    """Sugar cane by the water; an observer sees the growth and lights a lamp."""
    blocks = [([x, 0, z], STONE) for x in range(4) for z in range(5)]
    blocks += [([x, 1, z], STONE) for x in range(4) for z in range(5) if (x, z) not in ((1, 3), (2, 3))]
    blocks += [([1, 1, 3], "minecraft:sand"), ([2, 1, 3], "minecraft:water"),
               ([1, 2, 3], "minecraft:sugar_cane"), ([1, 3, 2], observer("south")), ([1, 3, 1], LAMP)]
    return case("pushed", [4, 4, 5], blocks, {"cane": [1, 2, 3], "lamp": [1, 3, 1]}, [
        {"at": 5, "do": "grow", "port": "cane"}, state(5, "lamp", lit="false"), state(8, "lamp", lit="true")])


PRESS = {"at": 5, "do": "press", "port": "button"}
INSERT = {"at": 5, "do": "insert", "port": "chest", "item": STONE, "count": 1}


class Actions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        full = case("container-full", [1, 1, 1], [([0, 0, 0], "minecraft:hopper[facing=down]")],
                    {"chest": [0, 0, 0]}, [INSERT, state(6, "chest", enabled="true")])
        full["circuit"]["blocks"][0]["items"] = [{"slot": i, "item": FILLER, "count": 1} for i in range(5)]
        spot = {"lamp": [0, 0, 0], "case": [1, 0, 0]}
        result = lab.run_cases([
            button("button-stone", "stone_button", [
                PRESS, dict(PRESS, at=6), state(24, "button", powered="true"), state(25, "button", powered="false")]),
            button("button-wood", "oak_button", [
                PRESS, state(34, "button", powered="true"), state(35, "button", powered="false")]),
            case("place-remove", [2, 1, 1], [([0, 0, 0], LAMP)], spot, [
                {"at": 5, "do": "set", "port": "case", "state": "minecraft:redstone_block"},
                state(5, "lamp", lit="true"), {"at": 10, "do": "remove", "port": "case"},
                state(13, "lamp", lit="true"), state(14, "lamp", lit="false")]),
            reader("insert-item", [INSERT, state(5, "comparator", powered="false"),
                               state(8, "comparator", powered="true")]),
            cane(),
            case("wart", [1, 2, 1], [([0, 0, 0], "minecraft:soul_sand"), ([0, 1, 0], "minecraft:nether_wart")],
                 {"wart": [0, 1, 0]}, [{"at": 5, "do": "grow", "port": "wart"}, state(5, "wart", age="3")]),
            button("no-lever", "stone_button", [dict(PRESS, do="pull"), state(6, "lamp", lit="false")]),
            case("no-button", [1, 2, 1], [([0, 0, 0], LAMP), ([0, 1, 0], LEVER)], {"button": [0, 1, 0]},
                 [PRESS, state(6, "button", powered="false")]),
            case("already-empty", [2, 1, 1], [([0, 0, 0], LAMP)], spot,
                 [{"at": 5, "do": "remove", "port": "case"}, state(6, "lamp", lit="false")]),
            reader("no-container", [dict(INSERT, port="empty"), state(6, "comparator", powered="false")]),
            full,
            case("nothing-grows", [2, 1, 1], [([0, 0, 0], LAMP)], spot,
                 [{"at": 5, "do": "grow", "port": "lamp"}, state(6, "lamp", lit="false")]),
            case("unknown-state", [2, 1, 1], [([0, 0, 0], LAMP)], spot, [
                {"at": 5, "do": "set", "port": "case", "state": "minecraft:redstone_blok"},
                state(6, "lamp", lit="false")]),
            reader("unknown-item", [dict(INSERT, item="minecraft:stonne"), state(6, "comparator", powered="true")]),
            reader("insert-without-number", [{k: v for k, v in INSERT.items() if k != "count"},
                                             state(6, "comparator", powered="true")]),
        ], out_dir(cls))
        cls.cases = {c["id"]: c for c in result["cases"]}

    def test_successful_actions(self):
        for name in ("button-stone", "button-wood", "place-remove", "insert-item", "pushed", "wart"):
            with self.subTest(name):
                self.assertTrue(self.cases[name]["ok"], self.cases[name])

    def test_impossible_actions(self):
        for name in ("no-lever", "no-button", "already-empty", "no-container", "container-full",
                     "nothing-grows"):
            with self.subTest(name):
                failure = self.cases[name]["failure"]
                self.assertFalse(self.cases[name]["ok"])
                self.assertEqual((failure["kind"], failure["tick"], failure["step"]), ("action", 5, 0), failure)

    def test_badly_written_actions(self):
        for name in ("unknown-state", "unknown-item", "insert-without-number"):
            with self.subTest(name):
                failure = self.cases[name]["failure"]
                self.assertEqual((failure["kind"], failure["step"]), ("invalid", 0), failure)


if __name__ == "__main__":
    unittest.main()
