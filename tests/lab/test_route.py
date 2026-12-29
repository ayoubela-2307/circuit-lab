"""The lines drawn by redkit, in the real game: the stated delay is right, and nothing else reacts."""
import unittest
from itertools import pairwise

from helpers import out_dir

from redkit import lab, robust
from redkit.circuit import Circuit, settle_all


def wired(c: Circuit, name: str, source: tuple, leaves: str, target: tuple, enters: str, delay: int | None = None) -> int:
    """A lever on its stone, a lamp, and the line between them. Returns the stated delay."""
    x, y, z = source
    c.set(source, "stone")
    c.set((x, y + 1, z), "lever[face=floor]")
    c.set(target, "redstone_lamp")
    c.port(f"start-{name}", source, leaves)
    c.port(f"lever-{name}", (x, y + 1, z))
    c.port(f"lamp-{name}", target, enters)
    return c.link(f"start-{name}", f"lamp-{name}", delay)


def pull(name: str, at: int) -> dict:
    return {"at": at, "do": "pull", "port": f"lever-{name}"}


def lamp(name: str, lit: bool, at: int, until: int | None = None) -> dict:
    ends = {} if until in (None, at) else {"until": until}
    return {"at": at, **ends, "expect": "state", "port": f"lamp-{name}", "props": {"lit": str(lit).lower()}}


def beat(name: str, delay: int, at: int = 5) -> list[dict]:
    """On exactly at the stated delay, off 4 ticks later than it: that is how lamps are."""
    on, off = at + delay, at + delay + 20
    before = [lamp(name, False, at, on - 1)] if delay else []
    return [pull(name, at), *before, lamp(name, True, on, off + delay + 3), pull(name, off),
            lamp(name, False, off + delay + 4)]


def scenario(steps: list[dict]) -> dict:
    end = max(step.get("until", step["at"]) for step in steps)
    steps = sorted(steps, key=lambda step: step["at"])
    return {"max_ticks": end + 41, "steps": [*steps, {"at": end, "by": end + 40, "expect": "rest"}]}


def crossing() -> tuple[Circuit, dict]:
    c = Circuit()
    first = wired(c, "a", (0, 0, 0), "east", (20, 0, 0), "west")
    second = wired(c, "b", (10, 0, -10), "south", (10, 0, 10), "north")
    alone = beat("a", first)
    middle = max(step.get("until", step["at"]) for step in alone) + 1
    then = beat("b", second, middle)
    end = max(step.get("until", step["at"]) for step in then)
    return c, scenario([*alone, lamp("b", False, 5, middle - 1), *then, lamp("a", False, middle, end)])


REACTING = {"wire": ((0, 1, 0), "redstone_wire", {"power": "0"}),
            "repeater": ((1, 1, 0), "repeater[facing=west]", {"powered": "false"}),
            "piston": ((4, 1, 0), "piston[facing=up]", {"extended": "false"}),
            "torch": ((6, 1, 0), "redstone_torch", {"lit": "true"}),
            "observer": ((8, 1, 0), "observer[facing=south]", {"powered": "false"})}


def touchy() -> Circuit:
    """Everything a line too close would make react."""
    module = Circuit()
    for x in range(9):
        module.set((x, 0, 0), "stone")
    module.set((2, 1, 0), "stone")
    for name, (pos, state, _) in REACTING.items():
        module.set(pos, state)
        module.port(name, pos)
    return module


def beside() -> tuple[Circuit, dict]:
    """One line running along the module, another passing above it."""
    c = Circuit()
    c.add(touchy(), "m")
    delays = {"a": wired(c, "a", (-5, 1, 1), "east", (14, 1, 1), "west"),
              "b": wired(c, "b", (-5, 3, 0), "east", (14, 3, 0), "west")}
    return c, unmoved(delays)


def unmoved(delays: dict[str, int]) -> dict:
    """Each line beats in turn, and no component of the module moves."""
    steps, at = [], 5
    for name, delay in delays.items():
        steps += beat(name, delay, at)
        at = steps[-1]["at"] + 5
    return scenario(steps + [{"at": 0, "until": at, "expect": "state", "port": f"m.{name}", "props": props}
                             for name, (_, _, props) in REACTING.items()])


def too_close() -> tuple[Circuit, dict]:
    """The control: a wire placed by hand against the module. The lab must see it."""
    c = Circuit()
    c.add(touchy(), "m")
    for x in range(-1, 10):
        c.set((x, 0, 1), "glass")
        c.set((x, 1, 1), "redstone_wire")
    c.set((-2, 1, 1), "stone")
    c.set((-2, 2, 1), "lever[face=floor]")
    c.set((10, 1, 1), "redstone_lamp")
    c.port("lever-a", (-2, 2, 1))
    c.port("lamp-a", (10, 1, 1))
    return c, unmoved({"a": 0})


def eight_bits() -> tuple[Circuit, dict]:
    """Eight stacked levers, eight lamps side by side. Each lever alone, then 165 at once."""
    c = Circuit()
    for n in range(8):
        c.set((0, 2 * n, 0), "stone")
        c.set((-1, 2 * n, 0), "lever[face=wall,facing=west]")
        c.set((24, 0, 2 * n), "redstone_lamp")
        c.port(f"start-{n}", (0, 2 * n, 0), "east")
        c.port(f"lever-{n}", (-1, 2 * n, 0))
        c.port(f"lamp-{n}", (24, 0, 2 * n), "west")
    delay = c.bus({f"start-{n}": f"lamp-{n}" for n in range(8)})
    steps, at = [], 5
    for value in [*(1 << n for n in range(8)), 165]:
        lit = [n for n in range(8) if value >> n & 1]
        rounds = [beat(n, delay, at) for n in lit]
        end = rounds[0][-1]["at"]
        steps += [step for one in rounds for step in one]
        steps += [lamp(n, False, at, end) for n in range(8) if n not in lit]
        at = end + 1
    return c, scenario(steps)


def slowed() -> tuple[Circuit, dict]:
    """A line slowed on purpose: pulses and gaps of 4 ticks go through it without being distorted."""
    c = Circuit()
    delay = wired(c, "a", (0, 0, 0), "east", (24, 0, 0), "west", 40)
    c.port("end", (23, 0, 0))  # The last repeater: a lamp turns off too slowly to show a gap.
    changes = [5 + 4 * n for n in range(10)]
    steps, on = [pull("a", at) for at in changes], False
    for start, end in pairwise([0, *(at + delay for at in changes), changes[-1] + delay + 20]):
        steps.append({"at": start, "until": end - 1, "expect": "state", "port": "end", "props": {"powered": str(on).lower()}})
        on = not on
    return c, scenario(steps)


GESTURE = 40


def near_machine(machine: Circuit, line: tuple, sent: str, go: list[dict] | None = None,
                 back: list[dict] | None = None) -> tuple[Circuit, dict]:
    """A line as close as possible to a machine, which extends then retracts. The lamp only follows the lever of the line,
    with the same delay both times, and the machine completes each move: ``sent`` is the block expected in “arrival”."""
    c, pulled = Circuit(), [{"at": 0, "do": "pull", "port": "m.lever"}]
    c.add(machine, "m")
    delay, steps, at = wired(c, "a", *line), [], 5
    for gesture, there in ((go or pulled, sent), (back or pulled, "air")):
        steps += [{**step, "at": at + step["at"]} for step in gesture]
        alone = beat("a", delay, at + GESTURE)
        end = alone[-1]["at"]
        steps += [lamp("a", False, at, at + GESTURE - 1), *alone,
                  {"at": at + GESTURE, "until": end, "expect": "block", "port": "m.arrival", "is": f"minecraft:{there}"}]
        at = end + 1
    return c, scenario(steps)


def machine(blocks: dict[tuple, str], arrives: tuple, lever: tuple | None = None) -> Circuit:
    c = Circuit()
    for pos, state in blocks.items():
        c.set(pos, state)
    c.port("arrival", arrives)
    if lever:
        c.port("lever", lever)
    return c


def machines() -> dict[str, tuple[Circuit, dict]]:
    """What a piston can do to a line: push a block into it, light it, carry it away, update it."""
    floor, alongside = "lever[face=floor]", ((-10, 1, 2), "east", (10, 1, 2), "west")
    pushed = machine({(0, 0, 0): "stone", (0, 1, 0): "sticky_piston[facing=south]", (0, 1, 1): "smooth_stone",
                      (0, 1, -1): "stone", (0, 2, -1): floor}, (0, 1, 2), (0, 2, -1))
    power = machine({(-1, 1, 0): "stone", (-1, 2, 0): floor, (0, 1, 0): "sticky_piston[facing=east]",
                     (1, 1, 0): "redstone_block", (2, 0, 0): "stone"}, (2, 1, 0), (-1, 2, 0))
    lifted = machine({(0, 1, 0): "sticky_piston[facing=up]", (0, 2, 0): "slime_block", (0, 1, -1): "stone",
                      (0, 1, -2): "lever[face=wall,facing=north]"}, (0, 3, 0), (0, 1, -2))
    along = machine({(-1, 1, 0): "stone", (-1, 2, 0): floor, (0, 1, 0): "sticky_piston[facing=east]",
                     (1, 1, 0): "slime_block"}, (2, 1, 0), (-1, 2, 0))
    # Two pistons in a row push by two cells. The second one comes back for the block.
    double = machine({(0, 1, 0): "sticky_piston[facing=south]", (0, 1, 1): "sticky_piston[facing=south]",
                      (0, 1, 2): "smooth_stone"}, (0, 1, 4))
    for z in range(3):
        double.port(f"current-{z}", (1, 1, z))
    on = lambda z, at: {"at": at, "do": "set", "port": f"m.current-{z}", "state": "redstone_block"}
    off = lambda z, at: {"at": at, "do": "remove", "port": f"m.current-{z}"}
    # The block under the lever touches the cell above the piston, which fires at the first update that comes.
    waiting = machine({(0, 0, 0): "stone", (0, 1, 0): "piston[facing=west]", (1, 2, 0): "stone", (1, 3, 0): floor},
                      (-1, 1, 0), (1, 3, 0))
    return {
        "pushed": near_machine(pushed, alongside, "smooth_stone"),
        "current": near_machine(power, ((3, 1, -8), "south", (3, 1, 8), "north"), "redstone_block"),
        "lifted": near_machine(lifted, ((-10, 3, 1), "east", (10, 3, 1), "west"), "slime_block"),
        "stuck": near_machine(along, ((-6, 2, 1), "east", (24, 2, 1), "west"), "slime_block"),
        "double": near_machine(double, ((-10, 1, 4), "east", (10, 1, 4), "west"), "smooth_stone", [on(0, 0), on(2, 10)],
                               [off(2, 0), off(0, 8), on(1, 16), off(1, 24)]),
        "waiting": near_machine(waiting, alongside, "air"),
    }


class Lines(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out, built = out_dir(cls), {}
        for name, target in (("plate", (41, 0, 0)), ("up", (20, 8, 0)), ("down", (20, -8, 0))):
            c = Circuit()
            built[name] = c, scenario(beat("a", wired(c, "a", (0, 0, 0), "east", target, "west")))
        built |= {"crossing": crossing(), "module": beside(), "bus": eight_bits(), "slowed": slowed(),
                  "witness": too_close(), **machines()}
        cls.circuits = {name: c.moved(*(-low for low in c.corners()[0])) for name, (c, _) in built.items()}
        settled = settle_all(list(cls.circuits.values()), cls.out)
        cases = {name: {"id": name, "circuit": c.to_json(), "scenario": steps}
                 for (name, (_, steps)), c in zip(built.items(), settled)}
        spam = {name: {"port": "lever-0" if name == "bus" else "lever-a", "do": "pull", "wait": 60} for name in cases}
        groups = {name: [case] if name == "witness" else robust.variants(case, spam[name]) for name, case in cases.items()}
        results = lab.run_cases([one for group in groups.values() for one in group], cls.out)["cases"]
        taken = iter(results)
        cls.results = {name: [next(taken) for _ in group] for name, group in groups.items()}
        cls.reports = {name: robust.report(cases[name], spam[name], 3, own) for name, own in cls.results.items()}

    def test_stated_delay_and_nothing_else(self):
        for name, report in self.reports.items():
            if name != "witness":
                with self.subTest(name):
                    self.assertTrue(report.ok, report.summary())
                    self.assertIn(f"{name}-cycles", report.passed)
                    self.assertIn(f"{name}-fast", report.passed)

    def test_the_line_really_passes_as_close_as_possible(self):
        """Otherwise the trial would prove nothing: a single empty cell between a wire and the module."""
        blocks = self.circuits["module"].blocks
        own = [pos for pos, block in blocks.items() if block.owner == "m"]
        gaps = {min(sum(abs(a - b) for a, b in zip(pos, other)) for other in own)
                for pos, block in blocks.items() if "redstone_wire" in block.state and not block.owner}
        self.assertEqual(min(gaps), 2)

    def test_a_line_too_close_shows(self):
        """The control fails because a component of the module moves, not for another reason."""
        result, = self.results["witness"]
        self.assertFalse(result["ok"])
        parts = [port.pos for name, port in self.circuits["witness"].ports.items() if name.startswith("m.")]
        self.assertIn(tuple(result["failure"]["pos"]), parts, result["failure"])


if __name__ == "__main__":
    unittest.main()
