"""A single defect at a time, in a circuit that passes all of robustness: the lab must see it."""
import unittest

from helpers import out_dir
from test_actions import case, state
from test_contents import STONE, item_filter
from test_shake import LAMP, LEVER, observer

from redkit import lab, robust


def pull(at: int) -> dict:
    return {"at": at, "do": "pull", "port": "lever"}


def delayed_lamp(new_id: str = "delay", facing: str = "west", delay: int = 2) -> dict:
    """Lever, repeater set to 2, lamp: 4 ticks to turn on, 4 more than the lamp alone to turn off."""
    return case(new_id, [3, 2, 1], [
        ([0, 0, 0], STONE), ([1, 0, 0], STONE), ([0, 1, 0], LEVER),
        ([1, 1, 0], f"minecraft:repeater[facing={facing},delay={delay}]"), ([2, 1, 0], LAMP)],
        {"lever": [0, 1, 0], "lamp": [2, 1, 0]}, [
            pull(5), state(8, "lamp", lit="false"), state(9, "lamp", lit="true"),
            pull(20), state(27, "lamp", lit="true"), state(28, "lamp", lit="false"),
            {"at": 28, "by": 40, "expect": "rest"}])


def still_piston(new_id: str = "piston-still", x: int = 3) -> dict:
    """The wire runs above the piston without powering it; one block closer, quasi-connectivity comes into play."""
    return case(new_id, [5, 2, 1], [
        ([0, 0, 0], STONE), ([0, 1, 0], LEVER), ([1, 0, 0], "minecraft:glass"),
        ([1, 1, 0], "minecraft:redstone_wire[east=side,west=side]"),
        ([x, 0, 0], "minecraft:piston[facing=east,extended=false]")],
        {"lever": [0, 1, 0], "wire": [1, 1, 0], "piston": [x, 0, 0]}, [
            pull(5), state(5, "wire", power="15"),
            {"at": 6, "until": 15, "expect": "state", "port": "piston", "props": {"extended": "false"}},
            pull(20), {"at": 20, "by": 40, "expect": "rest"}])


# The bottom hopper locks again before letting go of the last stone: it always keeps one.
FILTER_SCENARIO = {"max_ticks": 200, "steps": [
    {"at": 5, "do": "insert", "port": "in", "item": STONE, "count": 3},
    {"at": 5, "by": 60, "expect": "items", "port": "chest", "item": STONE, "count": 2},
    {"at": 60, "until": 100, "expect": "items", "port": "chest", "item": STONE, "count": 2},
    {"at": 100, "expect": "items", "port": "lock", "item": STONE, "count": 1},
    {"at": 100, "expect": "items", "port": "in", "item": STONE, "count": 41}]}


def settled_filter(test_class, new_id: str, stones: int) -> dict:
    result = item_filter()
    result["id"] = new_id
    result["circuit"]["blocks"][9]["items"][0]["count"] = stones
    result["circuit"] = lab.settle(result["circuit"], out_dir(test_class))
    result["scenario"] = FILTER_SCENARIO
    return result


class Broken(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        looping = delayed_lamp("observers")
        looping["circuit"]["size"] = [6, 2, 1]
        looping["circuit"]["blocks"] += [{"pos": [4, 0, 0], "state": observer("east")},
                                         {"pos": [5, 0, 0], "state": observer("west")}]
        result = lab.run_cases([
            delayed_lamp("repeater-turned", facing="east"), delayed_lamp("delay-wrong", delay=3),
            still_piston("quasi-connectivity", x=2), settled_filter(cls, "filter-40", 40), looping,
        ], out_dir(cls))
        cls.cases = {c["id"]: c for c in result["cases"]}

    def assert_failure(self, name, kind, step):
        c = self.cases[name]
        self.assertFalse(c["ok"], c)
        self.assertEqual((c["failure"]["kind"], c["failure"]["step"]), (kind, step), c)

    def test_reversed_repeater(self):
        self.assert_failure("repeater-turned", "expect", 2)

    def test_wrong_delay(self):
        self.assert_failure("delay-wrong", "expect", 2)

    def test_quasi_connectivity(self):
        self.assert_failure("quasi-connectivity", "expect", 2)

    def test_incomplete_filter(self):
        self.assert_failure("filter-40", "expect", 1)

    def test_observers(self):
        self.assert_failure("observers", "shake", None)


class Healthy(unittest.TestCase):
    """The same circuits without a defect pass all of robustness, otherwise the failures prove nothing."""

    def check(self, healthy, **options):
        report = robust.check(healthy, out_dir(type(self)), **options)
        self.assertTrue(report.ok, report.summary())

    def test_delay(self):
        self.check(delayed_lamp(), spam={"port": "lever", "do": "pull", "wait": 40})

    def test_still_piston(self):
        self.check(still_piston(), spam={"port": "lever", "do": "pull", "wait": 40})

    def test_filter(self):
        # The sorted stone stays in the chest: this circuit does not come back to its starting state.
        self.check(settled_filter(type(self), "filter-41", 41), cycles=0)


if __name__ == "__main__":
    unittest.main()
