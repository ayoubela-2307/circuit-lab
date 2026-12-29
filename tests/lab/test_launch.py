import json
import subprocess
import sys
import unittest

from helpers import ROOT, case, out_dir
from test_verdicts import ten_tick_clock

from redkit import lab

LAUNCH = """
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from redkit import lab
lab.run_cases([json.loads(sys.argv[2])], Path(sys.argv[3]))
"""


class TwoSessions(unittest.TestCase):
    """Two sessions launch the same job together, one of them in a folder with a tricky name."""

    @classmethod
    def setUpClass(cls):
        outs = [out_dir(cls), out_dir(cls).parent / "a&b"]
        sessions = [subprocess.Popen([sys.executable, "-c", LAUNCH, str(ROOT / "scripts"),
                                      json.dumps(case("lever-lamp")), str(out)],
                                     stderr=subprocess.PIPE, text=True) for out in outs]
        cls.errors = [session.communicate()[1] for session in sessions]
        cls.codes = [session.returncode for session in sessions]
        cls.outs = outs

    def test_both_succeed(self):
        self.assertEqual(self.codes, [0, 0], self.errors)

    def test_same_job_same_result(self):
        first, second = (json.loads((out / "result.json").read_text(encoding="utf-8"))["cases"]
                         for out in self.outs)
        self.assertTrue(first[0]["ok"], first)
        self.assertEqual(len(first[0]["origin"]), 3)
        self.assertEqual(first, second)


class SameFolder(unittest.TestCase):
    def test_two_sessions_in_the_same_folder(self):
        out = out_dir(type(self))
        cases = [dict(case("lever-lamp"), id=name) for name in ("one", "two")]
        sessions = [subprocess.Popen([sys.executable, "-c", LAUNCH, str(ROOT / "scripts"), json.dumps(c), str(out)],
                                     stderr=subprocess.PIPE, text=True) for c in cases]
        errors = [session.communicate()[1] for session in sessions]
        self.assertEqual([session.returncode for session in sessions], [0, 0], errors)


class Crowd(unittest.TestCase):
    def test_three_hundred_circuits_in_one_launch(self):
        """With their shaken copies, far more than 1 GB of memory can hold at once."""
        cases = [dict(case("lever-lamp"), id=f"case-{number}") for number in range(300)]
        results = lab.run_cases(cases, out_dir(type(self)), timeout_s=240)["cases"]
        self.assertEqual([result["id"] for result in results if not result["ok"]], [])
        self.assertEqual(len({tuple(result["origin"]) for result in results}), 300)


class InterruptedTrace(unittest.TestCase):
    def test_record_kept_after_a_forced_stop(self):
        clock = ten_tick_clock()
        # A billion ticks: even a fast computer does not finish before the limit. One played 60,000 in under 15 s.
        clock["scenario"] = {"rest": False, "max_ticks": 1_000_000_001, "steps": [
            {"at": 1_000_000_000, "expect": "state", "port": "repeater", "props": {"powered": "true"}}]}
        out = out_dir(type(self))
        with self.assertRaises(lab.LabError):
            lab.run_cases([clock], out, trace=True, timeout_s=15)
        lines = (out / "clock.trace.jsonl").read_text(encoding="utf-8").splitlines()
        ticks = {json.loads(line)["t"] for line in lines[:-1]}
        self.assertGreater(len(ticks), 100)
        self.assertLessEqual(len(lines), 200_001)


if __name__ == "__main__":
    unittest.main()
