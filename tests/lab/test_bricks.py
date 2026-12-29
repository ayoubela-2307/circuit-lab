"""The logic and timing bricks, driven as by a line: a repeater in front of each input."""
import random
import unittest
from itertools import pairwise

from helpers import out_dir

from redkit import bricks, lab, robust, trace
from redkit.circuit import Circuit, settle_all

# The trial lever goes through this repeater: the input of the brick follows it 2 ticks later.
LINE = 2
HOLD = 20
TRUTH = {"not": lambda a: not a, "and": lambda a, b: a and b, "or": lambda a, b: a or b,
         "nand": lambda a, b: not (a and b), "nor": lambda a, b: not (a or b),
         "xor": lambda a, b: a != b}
# From the input to the output, in ticks.
GATES = {"not": 6, "and": 8, "or": 4, "nand": 6, "nor": 6, "xor": 8}
TOGGLE, SHORTEN, CLOCK = 4, 8, 6
# The twelve changes from one combination to another, in a row.
WALK = (0, 1, 0, 2, 0, 3, 1, 2, 1, 3, 2, 3, 0)


def bench(brick: Circuit) -> Circuit:
    """The brick, and in front of each input the last repeater of a line and its lever."""
    c = brick.moved(2, 0, 0)
    for name, port in brick.ports.items():
        if name != "out":
            _, y, z = port.pos
            for x, state in enumerate(("lever[face=floor]", "repeater[facing=west]")):
                c.set((x, y - 1, z), "stone")
                c.set((x, y, z), state)
            c.port(f"lever {name}", (0, y, z))
    return c


def pull(name: str, at: int) -> dict:
    return {"at": at, "do": "pull", "port": f"lever {name}"}


def shows(on: bool, at: int, until: int) -> dict:
    return {"at": at, "until": until, "expect": "state", "port": "out", "props": {"powered": str(bool(on)).lower()}}


def wave(changes: list[int], start: int, end: int, on: bool = False) -> list[dict]:
    """The output changes exactly at these ticks, and at no other."""
    steps = []
    for at, following in pairwise([start, *changes, end]):
        steps.append(shows(on, at, following - 1))
        on = not on
    return steps


def scenario(steps: list[dict], rest: int) -> dict:
    """``rest``: when everything must be back at rest."""
    steps = [*steps, {"at": rest, "by": rest + 40, "expect": "rest"}]
    return {"max_ticks": rest + 41, "steps": sorted(steps, key=lambda step: step["at"])}


def pulses(name: str, *spans: tuple[int, int]) -> list[dict]:
    return [pull(name, at) for span in spans for at in span]


def gate(kind: str) -> dict:
    """Each change, output included at every tick: neither late nor flickering."""
    names = ["a"] if kind == "not" else ["a", "b"]
    walk = (0, 1, 0) if kind == "not" else WALK
    values = [TRUTH[kind](*(combination >> n & 1 for n in range(len(names)))) for combination in walk]
    steps, at = [], 5
    for (old, new), (before, after) in zip(pairwise(walk), pairwise(values)):
        steps += [pull(name, at) for n, name in enumerate(names) if (old ^ new) >> n & 1]
        change = at + LINE + GATES[kind]
        steps += [shows(before, at, change - 1), shows(after, change, at + HOLD - 1)]
        at += HOLD
    return scenario(steps, at)


def toggle() -> dict:
    """Only the start of a pulse counts, however long it is. Then ten pulses at top speed: a gap of 2 ticks would be lost
    between the repeater of the line and that of the brick."""
    spans, at = [], 5
    for length, gap in ((2, 30), (4, 30), (20, 10), (10, 30), *[(2, 4)] * 10):
        spans.append((at, at + length))
        at += length + gap
    changes = [start + LINE + TOGGLE for start, _ in spans]
    return scenario([*pulses("in", *spans), *wave(changes, 0, at + 10)], at + 10)


def clock(period: int, long: int = 0) -> dict:
    """Beats only when asked, at a fixed period, half on and half off."""
    first = 5 + LINE + CLOCK
    end = first + max(4 * period, long)
    beats = [first + n * period // 2 for n in range(8)]
    steps = [pull("run", 5), *wave(beats, 0, first + 4 * period),
             {"at": first, "until": end, "expect": "period", "port": "out", "props": {"powered": "true"},
              "ticks": period}]
    # Stopped in the middle of a pulse, then during a gap: in both cases, nothing moves any more.
    stop = end + period // 4 + 1
    again = stop + 2 * period + 40
    steps += [pull("run", stop), {"at": stop + period + 20, "until": again - 1, "expect": "calm"},
              pull("run", again), pull("run", again + period * 3 // 4 + 1)]
    return scenario(steps, again + 2 * period + 40)


def late(ticks: int) -> int:
    """The turn-on delay of an extender."""
    for limit, found in ((6, ticks), (8, 6), (14, 8), (24, 10), (42, 12), (76, 14), (80, 16)):
        if ticks <= limit:
            return found
    raise AssertionError(ticks)


def crowd(longest: int, seed: int) -> list[tuple[int, int]]:
    """Twelve random pulses, never more than ``longest`` ticks apart."""
    dice, spans, at = random.Random(seed), [], 0
    for length in (*(dice.randint(1, 12) for _ in range(11)), 4):
        spans.append((at, at + length))
        at += length + dice.randint(1, longest)
    return spans


def extend(ticks: int) -> dict:
    """Pulses of 2, 4 and 20 ticks, then several, as far apart as the brick promises: not one hole."""
    steps, changes, at = [], [], 5
    trains = [[(0, 2)], [(0, 4)], [(0, 20)]]
    if ticks > 6:
        covered = ticks - late(ticks)
        trains += [[(0, 2), (2 + covered, 6 + covered)], crowd(covered, ticks)]
    else:  # A plain delay: two pulses stay two.
        trains.append([(0, 2), (6, 10)])
    for spans in trains:
        spans = [(at + start, at + end) for start, end in spans]
        steps += pulses("in", *spans)
        end = spans[-1][1] + LINE + ticks
        changes += ([at + LINE + late(ticks), end] if ticks > 6
                    else [moment + LINE + ticks for span in spans for moment in span])
        at = end + 20
    return scenario([*steps, *wave(changes, 0, at)], at)


def shorten(ticks: int) -> dict:
    """A single pulse per start of the input, even for the shortest one, and nothing at the end. Then five pulses with the
    shortest promised gap between them."""
    spans, at = [], 5
    for length, gap in ((40, 35), (2, 28), (20, 20), (50, 40), *((length, ticks + 6) for length in (2, 4, 20, 2, 9))):
        spans.append((at, at + length))
        at += length + gap
    changes = [moment for start, end in spans
               for moment in (start + LINE + SHORTEN,
                              # The input stays on at least 4 ticks: beyond that, the output stops with it.
                              start + LINE + SHORTEN + min(ticks, max(end - start, 4)))]
    return scenario([*pulses("in", *spans), *wave(changes, 0, at + 20)], at + 20)


def through(ticks: int) -> int:
    """The delay of a debouncer when things are calm."""
    return ticks if ticks <= 8 else 12


def debounce(ticks: int) -> dict:
    """Slow changes go through with the same delay."""
    slow = ticks + 20
    changes = [5 + n * slow for n in range(4)]
    return scenario([*(pull("in", at) for at in changes),
                     *wave([at + LINE + through(ticks) for at in changes], 0, 5 + 4 * slow)], 5 + 4 * slow)


def hurried(ticks: int, seed: int) -> dict:
    """Changes far too fast for 600 ticks. The output ends like the input."""
    dice, at, steps = random.Random(seed), 5, []
    while at < 605 or len(steps) % 2 == 0:
        steps.append(pull("in", at))
        at += dice.choice((1, 2, 2, 3, 4, 5, 6, 7, 9, 13, 30))
    last = steps[-1]["at"]
    calm = last + LINE + through(ticks) + 2 * ticks + 20
    steps += [shows(True, calm, calm + 40), pull("in", calm + 41)]
    return scenario(steps, calm + 41 + 3 * ticks + 40)


FULL = {**{f"gate-{kind}": (lambda kind=kind: bricks.gate(kind), lambda kind=kind: gate(kind)) for kind in TRUTH},
        "toggle": (bricks.toggle, toggle),
        **{f"clock-{n}": (lambda n=n: bricks.clock(n), lambda n=n: clock(n, 2000)) for n in (8, 12, 20, 40)},
        **{f"extend-{n}": (lambda n=n: bricks.extend(n), lambda n=n: extend(n)) for n in (20, 80)},
        **{f"shorten-{n}": (lambda n=n: bricks.shorten(n), lambda n=n: shorten(n)) for n in (2, 4, 6, 8)},
        **{f"debounce-{n}": (lambda n=n: bricks.debounce(n), lambda n=n: debounce(n)) for n in (8, 16, 20, 48, 80)}}
# After twenty commands that are too fast, how many ticks to wait before running the whole trial again.
CALM = {"clock": lambda n: 2 * n + 40, "extend": lambda n: n + 20, "shorten": lambda n: 40}
# All the other settings, in a single position.
ONCE = {**{f"clock-{n}": (lambda n=n: bricks.clock(n), lambda n=n: clock(n)) for n in (*range(8, 84, 4), 200, 400)},
        **{f"extend-{n}": (lambda n=n: bricks.extend(n), lambda n=n: extend(n)) for n in range(2, 82, 2)},
        **{f"debounce-{n}": (lambda n=n: bricks.debounce(n), lambda n=n: debounce(n)) for n in range(2, 82, 2)}}


def rushed(name: str) -> dict | None:
    """For the pulse bricks. The toggle and the debouncer have fast commands of their own."""
    kind, _, setting = name.partition("-")
    if kind not in CALM:
        return None
    return {"port": "lever run" if kind == "clock" else "lever in", "do": "pull",
            "wait": CALM[kind](int(setting))}


class Bricks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out, listed = out_dir(cls), {**ONCE, **FULL}
        circuits = dict(zip(listed, settle_all([bench(build()) for build, _ in listed.values()], out)))
        cls.lost = {name: found.failure for name, found in circuits.items() if isinstance(found, lab.NoRest)}
        cls.cases = {name: {"id": name, "circuit": found.to_json(), "scenario": listed[name][1]()}
                     for name, found in circuits.items() if name not in cls.lost}
        cls.groups = {name: robust.variants(case, rushed(name)) if name in FULL else [case] for name, case in cls.cases.items()}
        found = lab.run_cases([one for group in cls.groups.values() for one in group], out)["cases"]
        cls.results = {result["id"]: result for result in found}

    def judge(self, *starts: str) -> None:
        names = [name for name in {**ONCE, **FULL} if name.startswith(starts)]
        self.assertTrue(names)
        for name in names:
            with self.subTest(name):
                self.assertNotIn(name, self.lost)
                failed = [robust.describe(one["id"], self.results[one["id"]]["failure"]) for one in self.groups[name]
                          if not self.results[one["id"]]["ok"]]
                self.assertEqual(failed, [])

    def test_logic_gates(self):
        self.judge("gate-")

    def test_toggle(self):
        self.judge("toggle")

    def test_clocks(self):
        self.judge("clock-")

    def test_extenders(self):
        self.judge("extend-")

    def test_shorteners(self):
        self.judge("shorten-")

    def test_debouncers(self):
        self.judge("debounce-")

    def test_never_two_changes_too_close(self):
        """Read in the record: that is the promise of a debouncer."""
        out, cases = out_dir(type(self)), []
        for ticks in (4, 8, 10, 16, 18, 20, 48, 80):
            case = self.cases[f"debounce-{ticks}"]
            cases += [{**case, "id": f"pressed-{ticks}-{seed}", "scenario": hurried(ticks, seed)} for seed in range(6)]
        for result in lab.run_cases(cases, out, trace=True)["cases"]:
            ticks, pos = int(result["id"].split("-")[1]), None
            with self.subTest(result["id"]):
                self.assertTrue(result["ok"], result["failure"])
                pos = self.cases[f"debounce-{ticks}"]["circuit"]["ports"]["out"]
                changes = [event["t"] for event in trace.at(trace.load(out / f"{result['id']}.trace.jsonl"), pos,
                                                            type="block")]
                self.assertGreater(len(changes), 4)
                self.assertGreaterEqual(min(b - a for a, b in pairwise(changes)), ticks)


if __name__ == "__main__":
    unittest.main()
