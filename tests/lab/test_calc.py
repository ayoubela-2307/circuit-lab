"""The computing scenarios, on real circuits: right to the end, and wrong from the first wrong value."""
import unittest

from helpers import out_dir

from redkit import calc, lab
from redkit.circuit import Circuit, settle_all

HOLD = 5


def lever(c: Circuit, name: str, pos: tuple) -> None:
    """A lever on its stone. Two lines leave it: one to the east, one to the south."""
    x, y, z = pos
    c.set(pos, "stone")
    c.set((x, y + 1, z), "lever[face=floor]")
    c.port(name, (x, y + 1, z))
    c.port(f"{name}-east", pos, "east")
    c.port(f"{name}-south", pos, "south")


def minus(c: Circuit, name: str, pos: tuple) -> None:
    """A comparator in subtract mode: 15 if the back is on and the side off."""
    x, y, z = pos
    c.set((x, y - 1, z), "stone")
    c.set(pos, "comparator[facing=west,mode=subtract]")
    c.port(f"{name}-back", pos, "west")
    c.port(f"{name}-side", pos, "north")
    c.port(f"{name}-out", pos, "east")


def lamp(c: Circuit, name: str, pos: tuple) -> None:
    c.set(pos, "redstone_lamp")
    c.port(name, pos, "west")


def exclusive() -> tuple[Circuit, dict[str, str]]:
    """“a and not b” or “b and not a”: the two halves meet in a stone. And the lines to draw."""
    c = Circuit()
    lever(c, "a", (0, 5, 0))
    lever(c, "b", (0, 5, 12))
    minus(c, "left", (12, 5, 0))
    minus(c, "right", (12, 5, 12))
    c.set((24, 5, 6), "stone")
    for side in ("north", "south", "east", "west"):
        c.port(f"sum-{side}", (24, 5, 6), side)
    lamp(c, "s0", (32, 5, 6))
    return c, {"a-east": "left-back", "b-east": "right-back", "a-south": "right-side", "b-south": "left-side",
               "left-out": "sum-north", "right-out": "sum-south", "sum-east": "s0"}


def adder() -> tuple[Circuit, dict[str, str]]:
    """The carry is “a minus the sum”: nothing is left if only one of the two is on."""
    c, links = exclusive()
    minus(c, "carry", (24, 5, 24))
    c.set((0, 4, -1), "stone")
    c.set((0, 5, -1), "redstone_wire")
    c.port("a-north", (0, 5, -1), "north")
    lamp(c, "s1", (32, 5, 24))
    return c, links | {"a-north": "carry-back", "sum-west": "carry-side", "carry-out": "s1"}


def wired(made: tuple[Circuit, dict[str, str]]) -> tuple[Circuit, int]:
    """The joined setup, and the wait: four lines and two comparators in a row, then a lamp turning off."""
    c, links = made
    delay = c.bus(links)
    return c.moved(*(-low for low in c.corners()[0])), 4 * delay + 2 * 2 + 4


def added(a: int, b: int) -> dict:
    return {"s": a + b}


class Tables(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out, tried = out_dir(cls), calc.values([1, 1])
        inputs, one, two = {"a": ["a"], "b": ["b"]}, {"s": ["s0"]}, {"s": ["s0", "s1"]}
        (xor, short), (both, cls.settle) = wired(exclusive()), wired(adder())
        built = {"xor": (xor, calc.table(inputs, one, lambda a, b: {"s": a ^ b}, tried, short, HOLD)),
                 "adder": (both, calc.table(inputs, two, added, tried, cls.settle, HOLD)),
                 # An “or” gives the same sums, except for 1 + 1, the last one.
                 "wrong": (both, calc.table(inputs, two, lambda a, b: {"s": a | b}, tried, cls.settle, HOLD))}
        settled = settle_all([c for c, _ in built.values()], out)
        cases = [{"id": name, "circuit": c.to_json(), "scenario": table.scenario}
                 for (name, (_, table)), c in zip(built.items(), settled)]
        cls.results = {result["id"]: result for result in lab.run_cases(cases, out)["cases"]}

    def test_exhaustive_tables(self):
        for name in ("xor", "adder"):
            with self.subTest(name):
                self.assertTrue(self.results[name]["ok"], self.results[name]["failure"])

    def test_wrong_function(self):
        failure = self.results["wrong"]["failure"]
        self.assertEqual((failure["kind"], failure["tick"]), ("expect", 5 + 3 * (self.settle + HOLD + 1) + self.settle))


if __name__ == "__main__":
    unittest.main()
