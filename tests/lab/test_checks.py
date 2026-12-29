import unittest

from helpers import out_dir
from test_actions import INSERT, case, reader, state
from test_contents import CHEST, STONE
from test_shake import LAMP, LEVER, flip_flop
from test_verdicts import ten_tick_clock

from redkit import lab

PULL_ON = {"at": 5, "do": "pull", "port": "lever"}
PULL_OFF = {"at": 15, "do": "pull", "port": "lever"}


def lamp(new_id: str, *steps: dict) -> dict:
    """Lever on a lamp; “empty” is an air cell next to it."""
    return case(new_id, [2, 2, 1], [([0, 0, 0], LAMP), ([0, 1, 0], LEVER)],
                {"lamp": [0, 0, 0], "lever": [0, 1, 0], "empty": [1, 0, 0]}, list(steps))


def expect(kind: str, at: int, **keys) -> dict:
    return {"at": at, "expect": kind, **keys}


def lit(at: int, value: str, **window) -> dict:
    return expect("state", at, port="lamp", props={"lit": value}, **window)


def clock(new_id: str, at: int, until: int, ticks: int) -> dict:
    result = ten_tick_clock()
    result["id"] = new_id
    result["scenario"] = {"rest": False, "max_ticks": 200, "steps": [
        expect("period", at, until=until, port="repeater", props={"powered": "true"}, ticks=ticks)]}
    return result


def dying_clock() -> dict:
    """The clock is cut at tick 32: three regular starts, then nothing."""
    result = clock("dying-clock", 0, 100, 10)
    result["circuit"]["ports"]["cut"] = [3, 1, 1]
    result["scenario"]["steps"].append({"at": 32, "do": "set", "port": "cut", "state": STONE})
    return result


def leftover(new_id: str, *steps: dict) -> dict:
    """An empty cell of the circuit receives a block that nothing removes."""
    return lamp(new_id, {"at": 5, "do": "set", "port": "empty", "state": STONE}, *steps)


def flipped() -> dict:
    """Toggle set off once: the redstone block is no longer in its place."""
    result = flip_flop()
    result["id"] = "toggle-flipped"
    result["circuit"]["ports"]["seen"] = [0, 0, 0]
    result["scenario"]["max_ticks"] = 100
    result["scenario"]["steps"] = [
        {"at": 5, "do": "set", "port": "seen", "state": "minecraft:dirt"},
        {"at": 10, "do": "set", "port": "seen", "state": STONE},
        {"at": 12, "do": "remove", "port": "seen"},
        {"at": 20, "do": "set", "port": "seen", "state": STONE},
        expect("rest", 60)]
    return result


GOOD = [
    lamp("empty-cell", expect("block", 0, port="empty", **{"is": "minecraft:air"})),
    lamp("short-name", expect("block", 0, port="empty", **{"is": "air"})),
    lamp("signal-15", PULL_ON, expect("signal", 5, port="lamp", power=15)),
    lamp("back-to-rest", PULL_ON, PULL_OFF, expect("rest", 19)),
    leftover("block-removed", {"at": 10, "do": "remove", "port": "empty"}, expect("rest", 20)),
    lamp("hold", PULL_ON, lit(5, "true", until=15), PULL_OFF),
    lamp("before", PULL_ON, PULL_OFF, lit(15, "false", by=30)),
    lamp("calm", PULL_ON, expect("calm", 6, until=30)),
    reader("items", [dict(INSERT, count=70), expect("items", 5, port="chest", item=STONE, count=70)]),
    reader("none-item", [expect("items", 0, port="chest", item=STONE, count=0)]),
    clock("period", 0, 45, 10),
]
# For each one: the faulty step and the tick of the failure.
BAD = [
    (lamp("cell-not-empty", expect("block", 0, port="lamp", **{"is": "minecraft:air"})), 0, 0),
    (lamp("short-name-wrong", expect("block", 0, port="lamp", **{"is": "air"})), 0, 0),
    (lamp("signal-14", PULL_ON, expect("signal", 5, port="lamp", power=14)), 1, 5),
    (lamp("not-at-rest", PULL_ON, expect("rest", 19)), 1, 19),
    (lamp("does-not-hold", PULL_ON, PULL_OFF, lit(5, "true", until=30)), 2, 19),
    (lamp("too-late", PULL_ON, PULL_OFF, lit(15, "false", by=18)), 2, 18),
    (lamp("not-calm", PULL_ON, PULL_OFF, expect("calm", 6, until=30)), 2, 15),
    (reader("bad-count", [INSERT, expect("items", 5, port="chest", item=STONE, count=2)]), 1, 5),
    (reader("items-without-container", [expect("items", 0, port="empty", item=STONE, count=0)]), 0, 0),
    (clock("bad-period", 0, 45, 8), 0, 45),
    (clock("two-starts", 0, 25, 10), 0, 25),
    (dying_clock(), 0, 100),
    (leftover("extra-block", expect("rest", 20)), 1, 20),
    (leftover("extra-block-expected", expect("rest", 5, by=30)), 1, 30),
    (flipped(), 4, 60),
]
OUTSIDE = lamp("port-outside-the-circuit", expect("block", 0, port="outside", **{"is": "minecraft:air"}))
OUTSIDE["circuit"]["ports"]["outside"] = [2, 0, 0]
INVALID = [
    (OUTSIDE, None),
    (lamp("until-equals-at", lit(5, "false", until=5)), 0),
    (lamp("by-and-until", lit(5, "false", until=9, by=9)), 0),
    (lamp("power-16", expect("signal", 5, port="lamp", power=16)), 0),
    (lamp("unknown-block", expect("block", 5, port="lamp", **{"is": "minecraft:lamp"})), 0),
    (lamp("short-name-unknown", expect("block", 5, port="lamp", **{"is": "lamp"})), 0),
    (lamp("port-unknown", lit(0, "false"), expect("signal", 5, port="streetlight", power=1)), 1),
    (lamp("rest-with-port", expect("rest", 5, port="lamp")), 0),
    (lamp("period-without-end", expect("period", 5, port="lamp", props={"lit": "true"}, ticks=4)), 0),
    (lamp("props-empty", expect("state", 5, port="lamp", props={})), 0),
    (lamp("verification-unknown", expect("light", 5, port="lamp")), 0),
]


class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        result = lab.run_cases(GOOD + [c for c, *_ in BAD + INVALID], out_dir(cls))
        cls.cases = {c["id"]: c for c in result["cases"]}

    def test_true(self):
        for good in GOOD:
            with self.subTest(good["id"]):
                self.assertTrue(self.cases[good["id"]]["ok"], self.cases[good["id"]])

    def test_false(self):
        for bad, step, tick in BAD:
            with self.subTest(bad["id"]):
                c = self.cases[bad["id"]]
                self.assertFalse(c["ok"], c)
                self.assertEqual((c["failure"]["kind"], c["failure"]["step"], c["failure"]["tick"]),
                                 ("expect", step, tick), c)

    def test_badly_written(self):
        for wrong, step in INVALID:
            with self.subTest(wrong["id"]):
                c = self.cases[wrong["id"]]
                self.assertFalse(c["ok"], c)
                self.assertEqual((c["failure"]["kind"], c["failure"]["step"]), ("invalid", step), c)

    def test_real_tick_returned(self):
        self.assertEqual(self.cases["before"]["seen"], {"2": 19})


if __name__ == "__main__":
    unittest.main()
