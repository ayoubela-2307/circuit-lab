"""Door, stairs and farm, driven as by a player, then far too fast."""
import random
import unittest

from helpers import out_dir

from redkit import lab, library, motion, robust
from redkit.circuit import SIDES, Circuit, settle_all

WALL, AIR, CANE = "minecraft:smooth_stone", "minecraft:air", "minecraft:sugar_cane"
# Length of a move, in ticks from the command: those that docs/redkit.md states.
DOOR, STAIRS, SLOW_CLOSE, SLOW_OPEN = 12, 10, 56, 60
HARVESTS, PERIOD = 10, 200


def near(pos: tuple, side: str) -> tuple:
    return tuple(a + b for a, b in zip(pos, SIDES[side]))


def grounded(c: Circuit) -> Circuit:
    return c.moved(*(max(0, -low) for low in c.corners()[0]))


def bench(machine: Circuit) -> Circuit:
    """The machine, and a lever placed in front of its command."""
    c, port = machine.moved(0, 0, 0), machine.ports["command"]
    lever = near(port.pos, port.side)
    c.set(near(lever, "down"), "stone")
    c.set(lever, "lever[face=floor]")
    c.port("lever", lever)
    return grounded(c)


def pull(at: int) -> dict:
    return {"at": at, "do": "pull", "port": "lever"}


def holds(cells: dict[str, str], at: int, until: int) -> list[dict]:
    """Each cell keeps this block during the whole interval."""
    return [{"at": at, "until": until, "expect": "block", "port": port, "is": block} for port, block in cells.items()]


def used(resting: dict[str, str], moved: dict[str, str], there: int, back_again: int = 0, stay: int = 60) -> dict:
    """At rest, commanded, released: each position held, each move finished in time."""
    go, back = 5, 5 + stay
    steps = [*holds(resting, 0, go), pull(go), *holds(moved, go + there, back), pull(back),
             *holds(resting, back + (back_again or there), back + stay), {"at": back + stay, "expect": "rest"}]
    return {"max_ticks": back + stay + 1, "steps": steps}


def rushed(resting: dict[str, str], moved: dict[str, str], late: int, seed: int) -> dict:
    """Twenty-one commands far too fast: the last one wins. Then a normal command."""
    dice, at, steps = random.Random(seed), 5, []
    for _ in range(21):
        steps.append(pull(at))
        at += dice.choice((1, 1, 2, 3, 4, 5, 7, 9))
    done = steps[-1]["at"] + 2 * late
    back, end = done + 60, done + 120 + 2 * late
    steps += [*holds(moved, done, back), pull(back), *holds(resting, back + 2 * late, end), {"at": end, "expect": "rest"}]
    return {"max_ticks": end + 1, "steps": steps}


def front(c: Circuit, x: int, y: int) -> str | None:
    """The first block seen looking straight south, from in front of the facade."""
    seen = [c.blocks[(x, y, z)].state for z in range(c.size[2]) if (x, y, z) in c.blocks]
    return next((state for state in seen if state != AIR), None)


def door() -> tuple[Circuit, dict, dict]:
    c = bench(motion.door())
    holes = [name for name in c.ports if name.startswith("passage-")]
    return c, dict.fromkeys(holes, WALL), dict.fromkeys(holes, AIR)


def stairs(steps: int) -> tuple[Circuit, dict, dict]:
    """Each step comes out of the wall, and keeps two free cells above it."""
    c = bench(motion.stairs(steps))
    treads = [f"step-{n}" for n in range(1, steps + 1)]
    clear = []
    for tread in treads:
        x, y, z = c.ports[tread].pos
        for up in (1, 2):
            clear.append(f"{tread}-above-{up}")
            c.port(clear[-1], (x, y + up, z))
        c.port(f"{tread}-wall", (x, y, z + 1))
    free = dict.fromkeys(clear, AIR)
    return (c, {**dict.fromkeys(treads, AIR), **dict.fromkeys([f"{tread}-wall" for tread in treads], WALL), **free},
            {**dict.fromkeys(treads, WALL), **free})


def farm(width: int) -> tuple[Circuit, dict]:
    """Ten growths in a row. Each time, two more canes per foot in the barrel, and the feet stay."""
    c = motion.cane(width)
    port = c.ports["harvest"]
    c.set(near(port.pos, port.side), "barrel")
    c.port("barrel", near(port.pos, port.side))
    feet = [f"cane-{n}" for n in range(1, width + 1)]
    for foot in feet:
        c.port(f"{foot}-two", near(c.ports[foot].pos, "up"))
        c.port(f"{foot}-three", near(c.ports[f"{foot}-two"].pos, "up"))
    steps = []
    for harvest in range(1, HARVESTS + 1):
        at = 5 + PERIOD * (harvest - 1)
        for foot in feet:
            steps += [{"at": at, "do": "grow", "port": foot}, {"at": at + 2, "do": "grow", "port": f"{foot}-two"},
                      {"at": at + 3, "expect": "block", "port": f"{foot}-three", "is": CANE},
                      {"at": at + 20, "until": at + PERIOD - 1, "expect": "block", "port": f"{foot}-two", "is": AIR},
                      {"at": at, "until": at + PERIOD - 1, "expect": "block", "port": foot, "is": CANE}]
        steps.append({"at": at + PERIOD - 1, "expect": "items", "port": "barrel", "item": CANE,
                      "count": 2 * width * harvest})
    steps.sort(key=lambda step: step["at"])
    return grounded(c), {"max_ticks": 5 + PERIOD * HARVESTS, "steps": steps}


def slow_door() -> tuple[Circuit, dict, dict] | None:
    """SacredRedstone's 3x3 door, which jams as soon as two commands come less than 44 ticks apart."""
    if "door-3x3" not in {module.name for module in library.modules()}:
        return None
    c = bench(motion.guarded(library.load("door-3x3"), "in", 48))
    holes = [name for name in c.ports if name.startswith("passage-")]
    return c, dict.fromkeys(holes, AIR), dict.fromkeys(holes, "minecraft:light_gray_concrete")


class Machines(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = out_dir(cls)
        moving = {"door": (door(), {"there": DOOR}), "stairs-4": (stairs(4), {"there": STAIRS}),
                  "stairs-12": (stairs(12), {"there": STAIRS}),
                  "door-3x3": (slow_door(), {"there": SLOW_CLOSE, "back_again": SLOW_OPEN, "stay": 160})}
        moving = {name: made for name, made in moving.items() if made[0]}
        farms = {f"cane-{width}": farm(width) for width in (1, 4)}
        circuits = [*(made[0] for made, _ in moving.values()), *(c for c, _ in farms.values())]
        cls.settled = dict(zip([*moving, *farms], settle_all(circuits, out)))
        cls.groups = {}
        for name, ((_, resting, moved), timing) in moving.items():
            case = {"id": name, "circuit": cls.settled[name].to_json(), "scenario": used(resting, moved, **timing)}
            late = max(timing["there"], timing.get("back_again", 0))
            cls.groups[name] = [*robust.variants(case, {"port": "lever", "do": "pull", "wait": 3 * late}),
                                *({**case, "id": f"{name}-pressed-{seed}", "scenario": rushed(resting, moved, late, seed)}
                                  for seed in range(6))]
        for name, (_, scenario) in farms.items():
            case = {"id": name, "circuit": cls.settled[name].to_json(), "scenario": scenario}
            cls.groups[name] = robust.variants(case, cycles=0)
        found = lab.run_cases([case for group in cls.groups.values() for case in group], out)["cases"]
        cls.results = {result["id"]: result for result in found}

    def judge(self, name: str) -> None:
        if name not in self.groups:
            self.skipTest(f"{name}: module missing from the library")
        failed = [robust.describe(case["id"], self.results[case["id"]]["failure"]) for case in self.groups[name]
                  if not self.results[case["id"]]["ok"]]
        self.assertEqual(failed, [])

    def test_door(self):
        self.judge("door")

    def test_protected_3x3_door(self):
        self.judge("door-3x3")

    def test_stairs(self):
        for steps in (4, 12):
            with self.subTest(steps):
                self.judge(f"stairs-{steps}")

    def test_farms(self):
        for width in (1, 4):
            with self.subTest(width):
                self.judge(f"cane-{width}")

    def test_nothing_shows_in_front_of_the_door(self):
        """Closed: the chosen block everywhere. Open: the passage is empty right through, and nothing else changes."""
        c = self.settled["door"]
        holes = {port.pos for name, port in c.ports.items() if name.startswith("passage-")}
        columns = {(x, y) for x, y, _ in holes}
        lever = c.ports["lever"].pos
        c.remove(lever, near(lever, "down"))
        xs, ys = ({pos[axis] for pos in c.blocks} for axis in (0, 1))
        self.assertEqual({front(c, x, y) for x in xs for y in ys}, {WALL})
        c.remove(*holes)
        for x in xs:
            for y in ys:
                self.assertEqual(front(c, x, y), None if (x, y) in columns else WALL, (x, y))


if __name__ == "__main__":
    unittest.main()
