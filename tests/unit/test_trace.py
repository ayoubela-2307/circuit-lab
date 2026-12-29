import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from redkit import trace

EVENTS = [
    {"t": 5, "n": 0, "type": "block", "pos": [0, 1, 0], "old": "lever[powered=false]", "new": "lever[powered=true]"},
    {"t": 5, "n": 1, "type": "neighbor", "pos": [0, 0, 0], "block": "lever"},
    {"t": 5, "n": 2, "type": "block", "pos": [0, 0, 0], "old": "lamp[lit=false]", "new": "lamp[lit=true]"},
    {"t": 19, "n": 0, "type": "ran", "pos": [0, 0, 0], "block": "lamp"},
]
FAILURE = {"kind": "expect", "tick": 5, "step": 1, "pos": [0, 0, 0],
           "expected": "lit=false", "actual": "lamp[lit=true]"}


class Trace(unittest.TestCase):
    def test_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.trace.jsonl"
            path.write_text("".join(json.dumps(e) + "\n" for e in EVENTS), encoding="utf-8")
            self.assertEqual(trace.load(path), EVENTS)

    def test_filters(self):
        self.assertEqual(trace.at(EVENTS, pos=[0, 0, 0]), EVENTS[1:])
        self.assertEqual(trace.at(EVENTS, t=5), EVENTS[:3])
        self.assertEqual(trace.at(EVENTS, type="block"), [EVENTS[0], EVENTS[2]])
        self.assertEqual(trace.at(EVENTS, pos=(0, 0, 0), t=5, type="block"), [EVENTS[2]])

    def test_summary_starts_with_the_difference(self):
        first = trace.summary(EVENTS, FAILURE).splitlines()[0]
        for part in ("expect", "tick 5", "(0, 0, 0)", "lit=false", "lamp[lit=true]"):
            self.assertIn(part, first)

    def test_bounded_summary(self):
        many = [dict(EVENTS[0], t=i) for i in range(100)]
        lines = [line for line in trace.summary(many, limit=20).splitlines() if line.startswith("t=")]
        self.assertEqual(len(lines), 20)

    def test_summary_keeps_what_comes_before_the_difference(self):
        many = [dict(EVENTS[0], t=i) for i in range(100)]
        text = trace.summary(many, dict(FAILURE, tick=50), limit=5)
        self.assertIn("t=50 ", text)
        self.assertNotIn("t=51 ", text)

    def test_summary_of_a_truncated_record(self):
        cut = {"t": 20, "n": 0, "type": "truncated", "pos": None}
        self.assertIn("truncated", trace.summary(EVENTS + [cut]))


if __name__ == "__main__":
    unittest.main()
