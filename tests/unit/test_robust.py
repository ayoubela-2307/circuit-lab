import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from redkit import robust

LAMP = json.loads((ROOT / "tests" / "lab" / "data" / "lever-lamp.json").read_text(encoding="utf-8"))


def sized(x: int, z: int) -> dict:
    case = copy.deepcopy(LAMP)
    case["circuit"]["size"] = [x, 2, z]
    return case


def crosses(start: int, size: int) -> bool:
    return start < 16 < start + size


class Variants(unittest.TestCase):
    def test_sixteen_placements(self):
        placed = [v for v in robust.variants(sized(6, 3), cycles=0)]
        self.assertEqual(len(placed), 16)
        self.assertEqual(len({v["id"] for v in placed}), 16)
        for rotation in (0, 90, 180, 270):
            width, depth = (6, 3) if rotation % 180 == 0 else (3, 6)
            chunks = [v["placement"]["chunk"] for v in placed if v["placement"]["rotation"] == rotation]
            self.assertEqual({(crosses(x, width), crosses(z, depth)) for x, z in chunks},
                             {(False, False), (True, False), (False, True), (True, True)})

    def test_one_block_wide_does_not_straddle(self):
        self.assertEqual(len(robust.variants(sized(6, 1), cycles=0)), 8)
        self.assertEqual(len(robust.variants(sized(1, 1), cycles=0)), 4)

    def test_large_circuit(self):
        for size in (17, 34, 40, 100):
            placed = robust.variants(sized(size, 3), cycles=0)
            for v in placed:
                x, z = v["placement"]["chunk"]
                width = size if v["placement"]["rotation"] % 180 == 0 else 3
                self.assertTrue(0 <= x < 16 and 0 <= z < 16, v["placement"])
                self.assertEqual("x" in v["id"].rsplit("-", 1)[1], crosses(x, width), v["id"])
            self.assertEqual(len(placed), 8)

    def test_adjustable_return_delay(self):
        cycle = next(v for v in robust.variants(LAMP, rest_wait=500) if v["id"].endswith("-cycles"))
        self.assertIn({"at": 19, "by": 519, "expect": "rest"}, cycle["scenario"]["steps"])

    def test_cycles(self):
        cycle = next(v for v in robust.variants(LAMP, cycles=3) if v["id"].endswith("-cycles"))
        steps = cycle["scenario"]["steps"]
        self.assertEqual(sum(s.get("do") == "pull" for s in steps), 6)
        self.assertEqual(sum(s.get("expect") == "rest" for s in steps), 3)
        self.assertGreaterEqual(cycle["scenario"]["max_ticks"], max(s.get("by", s["at"]) for s in steps))

    def test_commands_too_fast(self):
        spam = {"port": "lever", "do": "pull", "wait": 30}
        fast = next(v for v in robust.variants(LAMP, spam=spam) if v["id"].endswith("-fast"))
        steps = fast["scenario"]["steps"]
        ticks = [s["at"] for s in steps if s.get("do") == "pull"][:20]
        self.assertEqual({b - a for a, b in zip(ticks, ticks[1:])}, set(range(1, 8)))
        self.assertTrue(any(s.get("expect") == "rest" for s in steps))
        # Then the original scenario, to prove that the command still answers.
        self.assertEqual(sum(s.get("do") == "pull" for s in steps), 22)

    def test_fast_toggle_without_a_return(self):
        spam = {"port": "lever", "do": "pull", "wait": 30, "rest": False}
        fast = next(v for v in robust.variants(LAMP, spam=spam) if v["id"].endswith("-fast"))
        checks = [s["expect"] for s in fast["scenario"]["steps"] if "expect" in s]
        self.assertEqual(checks, ["calm"])

    def test_fast_toggle_then_proof_of_response(self):
        spam = {"port": "lever", "do": "pull", "wait": 30, "rest": False,
                "then": [{"at": 5, "do": "pull", "port": "lever"},
                         {"at": 5, "expect": "state", "port": "lamp", "props": {"lit": "true"}}]}
        fast = next(v for v in robust.variants(LAMP, spam=spam) if v["id"].endswith("-fast"))
        calm, action, proof = fast["scenario"]["steps"][-3:]
        self.assertEqual((action["do"], proof["expect"]), ("pull", "state"))
        self.assertGreater(action["at"], calm["until"])

    def test_clock_without_a_resting_state(self):
        clock = copy.deepcopy(LAMP)
        clock["scenario"]["rest"] = False
        self.assertFalse([v for v in robust.variants(clock) if v["id"].endswith("-cycles")])

    def test_variants_share_the_circuit(self):
        spam = {"port": "lever", "do": "pull", "wait": 40}
        for variant in robust.variants(LAMP, spam):
            self.assertIs(variant["circuit"], LAMP["circuit"], variant["id"])

    def test_the_original_case_is_intact(self):
        before = copy.deepcopy(LAMP)
        robust.variants(LAMP, spam={"port": "lever", "do": "pull", "wait": 30})
        self.assertEqual(LAMP, before)


class Reports(unittest.TestCase):
    def check(self, accepts, case=LAMP, **options):
        def run(cases, out_dir, **_):
            return {"cases": [{"id": c["id"], "ok": accepts(c), "ticks": 1, "seen": {}, "origin": [0, 0, 0],
                               "failure": None if accepts(c) else {
                                   "kind": "expect", "tick": 5, "step": 1, "pos": [0, 0, 0],
                                   "expected": "lit=true", "actual": "lit=false"}} for c in cases]}
        with patch.object(robust.lab, "run_cases", side_effect=run):
            return robust.check(case, Path("useless"), **options)

    def test_everything_passes(self):
        report = self.check(lambda c: True, sized(6, 3))
        self.assertTrue(report.ok)
        self.assertIn("4 orientations", report.summary())

    def test_a_single_orientation(self):
        report = self.check(lambda c: c.get("placement", {}).get("rotation", 0) == 0, sized(6, 3))
        self.assertFalse(report.ok)
        self.assertIn("only works at 0°", report.summary())

    def test_failure_when_straddling(self):
        report = self.check(lambda c: not c["id"].endswith("-xz"), sized(6, 3))
        self.assertIn("straddling", report.summary())

    def test_states_what_is_not_tested(self):
        self.assertIn("straddling", self.check(lambda c: True).summary())
        self.assertIn("commands too fast: not tested", self.check(lambda c: True).summary())

    def test_a_single_pass_is_not_a_repetition(self):
        for cycles, said in ((0, True), (1, True), (2, False), (3, False)):
            with self.subTest(cycles):
                self.assertEqual("repeated cycles: not tested" in self.check(lambda c: True, cycles=cycles).summary(), said)

    def test_id_that_looks_like_a_variant(self):
        report = self.check(lambda c: not c["id"].endswith("-cycles"), dict(sized(6, 3), id="door-r3"))
        self.assertIn("4 orientations", report.summary())
        self.assertNotIn("only works", report.summary())

    def test_states_that_the_response_is_not_checked(self):
        spam = {"port": "lever", "do": "pull", "wait": 30, "rest": False}
        self.assertIn("response after commands too fast: not checked",
                      self.check(lambda c: True, spam=spam).summary())

    def test_states_that_a_large_circuit_always_straddles(self):
        self.assertIn("in a single chunk: not tested", self.check(lambda c: True, sized(20, 3)).summary())

    def test_failure_everywhere(self):
        summary = self.check(lambda c: False).summary()
        self.assertIn("lit=true", summary)
        self.assertNotIn("only works", summary)


if __name__ == "__main__":
    unittest.main()
