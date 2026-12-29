"""The values tried, the expected results, and a coverage that tells the truth."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from redkit import calc
from redkit.calc import CalcError, Values


def bits(name: str, count: int) -> list[str]:
    return [f"{name}{n}" for n in range(count)]


def added(a: int, b: int) -> dict:
    return {"s": a + b}


ADDER = {"a": bits("a", 2), "b": bits("b", 2)}, {"s": bits("s", 3)}


def replayed(scenario: dict, inputs: dict, outputs: dict, prop: str = "lit") -> list[tuple]:
    """Replays the scenario without looking at how it is made: (tick, inputs, expected outputs, end of the wait)."""
    on, found, changed = set(), [], 0
    number = lambda ports, lit: sum(1 << n for n, port in enumerate(ports) if port in lit)
    for at in sorted({step["at"] for step in scenario["steps"]}):
        steps = [step for step in scenario["steps"] if step["at"] == at]
        for step in steps:
            if step.get("do"):
                changed = at
                on ^= {step["port"]}
        checks = [step for step in steps if step.get("expect") == "state"]
        if checks:
            lit = {step["port"] for step in checks if step["props"] == {prop: "true"}}
            assert {step["port"] for step in checks} == {port for ports in outputs.values() for port in ports}
            found.append((at, tuple(number(ports, on) for ports in inputs.values()),
                          tuple(number(ports, lit) for ports in outputs.values()), {step["until"] for step in checks}))
    return found


class Choice(unittest.TestCase):
    def test_exhaustive(self):
        found = calc.values([2, 2])
        self.assertEqual(found.listed, [(a, b) for a in range(4) for b in range(4)])
        self.assertEqual(found.coverage, "all 16 combinations")
        self.assertEqual(len(calc.values([5, 5]).listed), 1024)

    def test_edge_cases_and_draws(self):
        found = calc.values([8, 8])
        self.assertEqual((len(found.listed), len(set(found.listed))), (57, 57))
        for pair in ((0, 0), (255, 1), (255, 255), (85, 170), (170, 85)):
            self.assertIn(pair, found.listed)
        self.assertEqual(found.coverage, "57 combinations out of 65,536: edge cases and 32 random draws, seed 1")
        self.assertEqual(calc.values([8, 8]), found)
        other = calc.values([8, 8], draws=10, seed=2)
        self.assertEqual(other.coverage, "35 combinations out of 65,536: edge cases and 10 random draws, seed 2")
        self.assertNotEqual(other.listed[25:], found.listed[25:35])

    def test_small_input_beside_a_large_one(self):
        """A single bit has only two values: no duplicate among the edge cases."""
        found = calc.values([16, 1], draws=0)
        self.assertEqual((len(found.listed), len(set(found.listed))), (10, 10))
        self.assertEqual(found.coverage, "10 combinations out of 131,072: edge cases")

    def test_refusals(self):
        for widths, why in (([0, 2], "0 bits"), ([], "no input"), ([20] * 9, "at a time")):
            with self.subTest(widths), self.assertRaisesRegex(CalcError, why):
                calc.values(widths)


class Scenario(unittest.TestCase):
    def test_each_sum_at_the_right_time(self):
        made = calc.table(*ADDER, added, calc.values([2, 2]), settle=10, hold=5)
        rounds = replayed(made.scenario, *ADDER)
        self.assertEqual([(given, expected) for _, given, expected, _ in rounds],
                         [((a, b), (a + b,)) for a in range(4) for b in range(4)])
        # Input at tick 5, expected from 15 to 20, then the next one at tick 21.
        self.assertEqual([(at, ends) for at, _, _, ends in rounds], [(15 + 16 * n, {20 + 16 * n}) for n in range(16)])
        last = made.scenario["steps"][-1]
        self.assertEqual((last["expect"], last["at"]), ("rest", 5 + 16 * 16))
        self.assertEqual(made.scenario["max_ticks"], last["by"] + 1)
        self.assertEqual(made.coverage, "all 16 combinations")
        pulls = [step for step in made.scenario["steps"] if step.get("do")]
        self.assertTrue(all(step["do"] == "pull" for step in pulls))
        self.assertEqual([port for port in ADDER[0]["a"] + ADDER[0]["b"]
                          if sum(step["port"] == port for step in pulls) % 2], [], "a lever stays on")

    def test_coverage_counts_what_is_in_the_scenario(self):
        for listed, said in (([(0, 0), (1, 2), (0, 0)], "2 combinations out of 16"),
                             (calc.values([2, 2]).listed[:-1], "15 combinations out of 16")):
            made = calc.table(*ADDER, added, Values(listed, "all 16 combinations"), settle=4)
            self.assertEqual(made.coverage, said)
            self.assertEqual(len({given for _, given, _, _ in replayed(made.scenario, *ADDER)}), int(said.split()[0]))
        tried = calc.values([8, 8])
        ports = {"a": bits("a", 8), "b": bits("b", 8)}, {"s": bits("s", 8)}
        made = calc.table(*ports, added, tried, settle=4)
        self.assertEqual(made.coverage, tried.coverage)
        self.assertEqual({given for _, given, _, _ in replayed(made.scenario, *ports)}, set(tried.listed))
        self.assertIn((255, 1), {given for _, given, expected, _ in replayed(made.scenario, *ports) if expected == (0,)})

    def test_the_reason_is_kept_only_if_it_stays_true(self):
        """The edge cases of 7 bits are not those of 8, and a shortened list may have lost them."""
        ports, short = ({"a": bits("a", 8), "b": bits("b", 8)}, {"s": bits("s", 8)}), calc.values([8, 8])
        for tried, said in ((calc.values([7, 7]), "57 combinations out of 65,536"),
                            (Values(short.listed[20:], short.coverage), "37 combinations out of 65,536"),
                            (Values([(1, 2), (3, 4)], "2 combinations out of 65,536: the example"),
                             "2 combinations out of 65,536: the example")):
            with self.subTest(said):
                self.assertEqual(calc.table(*ports, added, tried, settle=4).coverage, said)

    def test_placed_block_and_another_property(self):
        made = calc.table({"a": ["in"]}, {"s": ["out"]}, lambda a: {"s": 1 - a}, calc.values([1]), settle=4,
                          block="redstone_block", reads="powered")
        self.assertEqual(replayed(made.scenario, {"a": ["in"]}, {"s": ["out"]}, "powered")[1][1:3], ((1,), (0,)))
        self.assertEqual([(step["do"], step.get("state")) for step in made.scenario["steps"] if step.get("do")],
                         [("set", "redstone_block"), ("remove", None)])

    def test_outputs_over_their_width(self):
        made = calc.table(ADDER[0], {"d": bits("d", 2)}, lambda a, b: {"d": a - b}, Values([(1, 2)], ""), settle=4)
        self.assertEqual(replayed(made.scenario, ADDER[0], {"d": bits("d", 2)})[0][2], (3,))

    def test_refusals(self):
        tried = calc.values([2, 2])
        for inputs, outputs, function, wanted, settle, why in (
                ({"a": [], "b": bits("b", 2)}, ADDER[1], added, tried, 4, "a.*0 bits"),
                ({"a": bits("a", 2), "b": ["a1", "b1"]}, ADDER[1], added, tried, 4, "a1.*twice"),
                (ADDER[0], {"s": ["s0", "a0", "s2"]}, added, tried, 4, "a0.*twice"),
                (*ADDER, added, tried, 100_000, "1,000,000"),
                (*ADDER, added, Values([(4, 0)], ""), 4, "a = 4.*2 bits"),
                (*ADDER, added, Values([(1,)], ""), 4, "2 inputs"),
                (*ADDER, added, Values([], ""), 4, "no value"),
                (ADDER[0], {}, added, tried, 4, "no output"),
                (*ADDER, lambda a, b: {"sum": a + b}, tried, 4, "sum.*expected.*s")):
            with self.subTest(why), self.assertRaisesRegex(CalcError, why):
                calc.table(inputs, outputs, function, wanted, settle)


if __name__ == "__main__":
    unittest.main()
