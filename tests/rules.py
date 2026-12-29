"""The rules of the guides in ``references/``: a small circuit and its scenario for each.

``tests/lab/test_references.py`` replays them in the real game.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
# At the end: modules of the two test folders share names.
sys.path.append(str(ROOT / "tests" / "lab"))

from catalogue import insert, items, press, pull, put, remove, state
from test_broken import FILTER_SCENARIO
from test_contents import item_filter

from redkit.circuit import Circuit

LEVER, WIRE, STONE = "lever[face=floor]", "redstone_wire", "stone"
EASTWARD, WESTWARD = "repeater[facing=west]", "repeater[facing=east]"


def row(*cells: str, z: int = 0, into: Circuit | None = None) -> Circuit:
    """Blocks side by side, west to east, each on a stone. “name@block” names its cell."""
    c = into or Circuit()
    for x, cell in enumerate(cells):
        name, _, block = cell.rpartition("@")
        c.set((x, 0, z), STONE)
        c.set((x, 1, z), block)
        if name:
            c.port(name, (x, 1, z))
    return c


def named(c: Circuit, name: str, pos: tuple, block: str, items: list | None = None) -> None:
    c.set(pos, block, items=items)
    c.port(name, pos)


def stones(count: int) -> list[dict]:
    return [{"slot": 0, "item": STONE, "count": count}]


def block(port: str, name: str, at: int, until: int) -> dict:
    return {"at": at, "until": until, "expect": "block", "port": port, "is": f"minecraft:{name}"}


# --- Signal

def wire_15():
    c = row(f"lever@{LEVER}", *[WIRE] * 14, f"fifteen@{WIRE}", f"sixteen@{WIRE}")
    return c, [pull("lever", 5), state("fifteen", 5, 20, power=1), state("sixteen", 5, 20, power=0)]


def through_a_block(source: str, power: int):
    """A block powered by ``source``: the lamp placed on it, and the wire on the other side."""
    c = row(f"lever@{LEVER}", source, STONE, f"wire@{WIRE}")
    named(c, "lamp", (2, 2, 0), "redstone_lamp")
    return c, [pull("lever", 5), state("lamp", 7, 20, lit=True), state("wire", 7, 20, power=power)]


def climbing(support: str) -> Circuit:
    c = row(f"lever@{LEVER}", WIRE)
    c.set((2, 1, 0), support)
    named(c, "top", (2, 2, 0), WIRE)
    return c


def glass_up():
    return climbing("glass"), [pull("lever", 5), state("top", 5, 20, power=14)]


def block_cuts():
    """The same wire, with then without a block above its lower cell."""
    c = climbing(STONE)
    named(c, "lid", (1, 2, 0), STONE)
    return c, [pull("lever", 5), state("top", 5, 19, power=0), remove("lid", 20), state("top", 20, 30, power=14)]


def glass_down():
    c = Circuit()
    for z, name, support in ((0, "glass", "glass"), (2, "stone", STONE)):
        c.set((0, 1, z), STONE)
        named(c, f"lever-{name}", (0, 2, z), LEVER)
        c.set((1, 1, z), support)
        c.set((1, 2, z), WIRE)
        c.set((2, 0, z), STONE)
        named(c, name, (2, 1, z), WIRE)
    return c, [pull("lever-glass", 5), pull("lever-stone", 5), state("glass", 5, 20, power=0),
               state("stone", 5, 20, power=14)]


def wire_beside():
    """A straight wire: a lamp beside it, one at the end, one below, and a repeater connected to its side."""
    c = row(f"lever@{LEVER}", WIRE, WIRE, WIRE, "end@redstone_lamp")
    c.remove((1, 0, 0))
    named(c, "below", (1, 0, 0), "redstone_lamp")
    c.set((1, 0, 1), STONE)
    named(c, "repeater", (1, 1, 1), "repeater[facing=north]")
    named(c, "side", (2, 1, 1), "redstone_lamp")
    return c, [pull("lever", 5), *(state(name, 5, 20, lit=lit) for name, lit in (("end", True), ("below", True),
                                                                                  ("side", False))),
               state("repeater", 7, 20, powered=True)]


def diverted_wire():
    """Twice the same wire facing a stone. A repeater connected to the side of the second one attracts it."""
    c = Circuit()
    for z, name in ((0, "alone"), (4, "diverted")):
        row(f"lever-{name}@{LEVER}", WIRE, STONE, z=z, into=c)
        named(c, name, (2, 2, z), "redstone_lamp")
    c.set((1, 0, 5), STONE)
    named(c, "repeater", (1, 1, 5), "repeater[facing=north]")
    return c, [pull("lever-alone", 5), pull("lever-diverted", 5), state("alone", 5, 20, lit=True),
               state("diverted", 5, 20, lit=False), state("repeater", 7, 20, powered=True)]


def under_the_wire():
    """The same wire, with the repeater against the block that holds it."""
    c = row(f"lever@{LEVER}", WIRE, STONE).moved(0, 1, 0)
    named(c, "lamp", (2, 3, 0), "redstone_lamp")
    c.set((1, 0, 1), STONE)
    named(c, "repeater", (1, 1, 1), "repeater[facing=north]")
    return c, [pull("lever", 5), state("lamp", 5, 20, lit=True), state("repeater", 7, 20, powered=True)]


# --- Ticks

def repeater(setting: int):
    c, late = row(f"lever@{LEVER}", f"repeater@repeater[facing=west,delay={setting}]"), 2 * setting
    return c, [pull("lever", 5), state("repeater", 5, 4 + late, powered=False),
               state("repeater", 5 + late, 30, powered=True), pull("lever", 31),
               state("repeater", 31, 30 + late, powered=True), state("repeater", 31 + late, 45, powered=False)]


def repeater_stretches():
    c = row(f"lever@{LEVER}", "repeater@repeater[facing=west,delay=4]")
    return c, [pull("lever", 5), pull("lever", 7), state("repeater", 5, 12, powered=False),
               state("repeater", 13, 20, powered=True), state("repeater", 21, 40, powered=False)]


def short_gap():
    """Two adjacent repeaters: two pulses of 2 ticks, 2 ticks apart, then 4."""
    c, second = row(f"lever@{LEVER}", EASTWARD, f"second@{EASTWARD}"), "second"
    return c, [*(pull("lever", at) for at in (5, 7, 9, 11, 30, 32, 36, 38)),
               state(second, 5, 8, powered=False), state(second, 9, 14, powered=True), state(second, 15, 33, powered=False),
               state(second, 34, 35, powered=True), state(second, 36, 39, powered=False),
               state(second, 40, 41, powered=True), state(second, 42, 60, powered=False)]


def repeater_lock():
    c = row(f"lever@{LEVER}", f"repeater@{EASTWARD}", z=2)
    for z, name, part in ((0, "lock", LEVER), (1, "", "repeater[facing=north]")):
        c.set((1, 0, z), STONE)
        c.set((1, 1, z), part)
        if name:
            c.port(name, (1, 1, z))
    return c, [pull("lock", 5), pull("lever", 10), state("repeater", 10, 29, powered=False),
               pull("lock", 30), state("repeater", 34, 49, powered=True), pull("lock", 50), pull("lever", 55),
               state("repeater", 50, 80, powered=True)]


def inverted() -> Circuit:
    c = row(STONE, "torch@redstone_wall_torch[facing=east]")
    named(c, "lever", (0, 2, 0), LEVER)
    return c


def torch():
    return inverted(), [pull("lever", 5), state("torch", 5, 6, lit=True), state("torch", 7, 19, lit=False),
                        pull("lever", 20), state("torch", 20, 21, lit=False), state("torch", 22, 40, lit=True)]


def lamp_off():
    return row(f"lever@{LEVER}", "lamp@redstone_lamp"), [
        pull("lever", 5), state("lamp", 5, 19, lit=True), pull("lever", 20), state("lamp", 20, 23, lit=True),
        state("lamp", 24, 40, lit=False)]


def buttons():
    c = row("stone@stone_button[face=floor]", "air", "wood@oak_button[face=floor]")
    return c, [press("stone", 5), press("wood", 5), state("stone", 5, 24, powered=True),
               state("stone", 25, 45, powered=False), state("wood", 5, 34, powered=True),
               state("wood", 35, 45, powered=False)]


# --- Pistons

def pushed(count: int, moves: bool):
    c = row(f"lever@{LEVER}", "piston@piston[facing=east]", *[STONE] * count, "end@air")
    return c, [pull("lever", 5), block("end", "stone" if moves else "air", 10, 30),
               state("piston", 10, 30, extended=moves)]


def quasi(*steps: dict):
    """The block under the lever touches the cell above the piston, not the piston."""
    c = Circuit()
    c.set((1, 0, 0), STONE)
    named(c, "piston", (1, 1, 0), "piston[facing=west]")
    c.set((0, 1, 0), "air")
    c.set((2, 2, 0), STONE)
    named(c, "lever", (2, 3, 0), LEVER)
    named(c, "neighbour", (1, 1, 1), "air")
    return c, [pull("lever", 5), state("piston", 5, 19, extended=False), *steps]


def short_pulse():
    c = row(f"lever@{LEVER}", "piston@sticky_piston[facing=east]", f"front@{STONE}", "far@air")
    return c, [pull("lever", 5), pull("lever", 7), block("front", "air", 15, 29), block("far", "stone", 15, 29),
               pull("lever", 30), pull("lever", 32), block("front", "stone", 40, 60), block("far", "air", 40, 60)]


def stuck_fast(name: str):
    c = row(f"lever@{LEVER}", "piston@piston[facing=east]", f"front@{name}", "far@air")
    return c, [pull("lever", 5), state("piston", 5, 30, extended=False), block("front", name, 5, 30)]


def sticky(pushed: str, other: str):
    """A sticky block pushed, a stone stuck to one side, the other sticky block opposite."""
    c = Circuit()
    c.set((0, 0, 1), STONE)
    named(c, "lever", (0, 1, 1), LEVER)
    c.set((1, 1, 1), "piston[facing=east]")
    c.set((2, 1, 1), pushed)
    c.set((2, 1, 0), STONE)
    named(c, "other", (2, 1, 2), other)
    for name, z in (("stone", 0), ("pushed", 1), ("nothing", 2)):
        named(c, name, (3, 1, z), "air")
    return c, [pull("lever", 5), block("pushed", pushed, 10, 30), block("stone", "stone", 10, 30),
               block("other", other, 10, 30), block("nothing", "air", 10, 30)]


# --- Comparators

def compared(mode: str, strong: int):
    """8 behind and 5 on the side, then the reverse. Each strength comes from a composter, read by a comparator."""
    c = Circuit()
    for z, name, behind, beside in ((0, "strong", 8, 5), (4, "weak", 5, 8)):
        row(f"composter[level={behind}]", f"comparator[facing=west,mode={mode}]", f"{name}@{WIRE}", z=z + 2, into=c)
        for at, part in ((z, f"composter[level={beside}]"), (z + 1, "comparator[facing=north]")):
            c.set((1, 0, at), STONE)
            c.set((1, 1, at), part)
    return c, [state("strong", 0, 20, power=strong), state("weak", 0, 20, power=0)]


def container():
    c = row("air", "comparator[facing=west]", f"wire@{WIRE}")
    c.remove((0, 1, 0))
    named(c, "hopper", (0, 1, 0), "hopper", stones(22))
    return c, [state("wire", 0, 4, power=1), insert("hopper", STONE, 1, 5), state("wire", 5, 6, power=1),
               state("wire", 7, 20, power=2)]


def read_through_a_block():
    c = row("chest@barrel", STONE, "comparator[facing=west]", f"wire@{WIRE}")
    return c, [state("wire", 0, 4, power=0), insert("chest", STONE, 1, 5), state("wire", 8, 20, power=1)]


def bulb():
    c = row(f"lever@{LEVER}", "bulb@waxed_copper_bulb", "comparator[facing=west]", f"wire@{WIRE}")
    return c, [pull("lever", 5), state("bulb", 5, 24, lit=True), state("wire", 8, 24, power=15), pull("lever", 15),
               pull("lever", 25), state("bulb", 25, 45, lit=False), state("wire", 28, 45, power=0),
               pull("lever", 35)]


# --- Observers

def pulse():
    c = row("observer@observer[facing=east]", "seen@air")
    steps, eye = [put("seen", STONE, 5), remove("seen", 31)], "observer"
    for start, end in ((5, 30), (31, 50)):
        steps += [state(eye, start, start + 1, powered=False), state(eye, start + 2, start + 3, powered=True),
                  state(eye, start + 4, end, powered=False)]
    return c, steps


def sees_a_state():
    """The fifteenth wire goes from 0 to 1. Next to it, a barrel fills up: its contents are not a state."""
    c = row(f"lever@{LEVER}", *[WIRE] * 15, "wire@observer[facing=west]")
    row("chest@barrel", "contents@observer[facing=west]", z=2, into=c)
    return c, [pull("lever", 5), state("wire", 7, 8, powered=True), insert("chest", STONE, 64, 5),
               state("contents", 5, 30, powered=False)]


# --- Hoppers

def rate():
    """Locked at the start. Two items passed at tick 20, then one more every 8 ticks."""
    c = row("lever@lever[face=floor,powered=true]", "air", "chest@barrel")
    c.remove((1, 1, 0))
    named(c, "hopper", (1, 1, 0), "hopper[facing=east]", stones(64))
    return c, [pull("lever", 5), *(items("chest", STONE, 2 + n, 20 + 8 * n) for n in (0, 1, 2, 10, 20))]


def lock():
    c = row(STONE, "bottom@barrel")
    named(c, "lever", (0, 2, 0), "lever[face=floor,powered=true]")
    named(c, "hopper", (1, 2, 0), "hopper", stones(3))
    named(c, "top", (1, 3, 0), "barrel", stones(5))
    return c, [*(items(name, STONE, count, 100) for name, count in (("top", 5), ("hopper", 3), ("bottom", 0))),
               pull("lever", 101), items("bottom", STONE, 8, 101, 200)]


def wire_lock():
    """A wire points at a stone: one hopper is attached to it, another placed on top."""
    c, both = row(f"lever@{LEVER}", WIRE, STONE, "neighbour@hopper"), ("neighbour", "above")
    named(c, "above", (2, 2, 0), "hopper")
    return c, [pull("lever", 5), pull("lever", 21),
               *(state(name, since, until, enabled=free) for name in both
                 for since, until, free in ((0, 4, True), (6, 20, False), (22, 40, True)))]


def filter_41():
    return Circuit.from_json(item_filter()["circuit"]), FILTER_SCENARIO["steps"]


# --- Faults

def burnt_torch():
    beats = [pull("lever", at) for n in range(8) for at in (5 + 6 * n, 8 + 6 * n)]
    return inverted(), [*beats, state("torch", 46, 48, lit=True), state("torch", 49, 208, lit=False),
                        state("torch", 209, 220, lit=True)]


def backfeed():
    """Two levers on the same output: without a repeater, each one also lights the other's lamp."""
    c = Circuit()
    for z, parts in ((0, (f"direct-1@{LEVER}", WIRE, WIRE, WIRE, f"direct-2@{LEVER}")),
                     (2, (f"separate-1@{LEVER}", WIRE, EASTWARD, WIRE, WESTWARD, WIRE, f"separate-2@{LEVER}"))):
        row(*parts, z=z, into=c)
        c.remove((1, 0, z))
        named(c, "mixed" if z == 0 else "protected", (1, 0, z), "redstone_lamp")
    c.remove((3, 0, 2))
    named(c, "out", (3, 0, 2), "redstone_lamp")
    return c, [pull("direct-2", 5), pull("separate-2", 5), state("mixed", 5, 20, lit=True),
               state("out", 7, 20, lit=True), state("protected", 5, 20, lit=False)]


def dropper():
    c = row(f"lever@{LEVER}", "air", "chest@barrel")
    c.remove((1, 1, 0))
    named(c, "dropper", (1, 1, 0), "dropper[facing=east]", stones(5))
    return c, [pull("lever", 5), *(items("chest", STONE, count, at) for count, at in ((0, 8), (1, 9), (1, 40))),
               pull("lever", 41), pull("lever", 51), items("chest", STONE, 1, 54), items("chest", STONE, 2, 55)]


def _case(name: str, circuit: Circuit, steps: list[dict]) -> dict:
    end = max(max(step["at"], step.get("until", 0), step.get("by", 0)) for step in steps)
    return {"id": name, "circuit": circuit,
            "scenario": {"max_ticks": end + 1, "steps": sorted(steps, key=lambda step: step["at"])}}


# One lab case per name quoted in a guide. The circuit is read at rest before the trial.
RULES = {name: _case(name, *made) for name, made in {
    "wire-15": wire_15(), "wire-beside": wire_beside(), "weak-block": through_a_block(WIRE, 0),
    "strong-block": through_a_block(EASTWARD, 15), "diverted-wire": diverted_wire(), "under-the-wire": under_the_wire(),
    "glass-up": glass_up(), "glass-down": glass_down(), "block-cuts": block_cuts(),
    **{f"repeater-{setting}": repeater(setting) for setting in (1, 2, 3, 4)},
    "repeater-stretches": repeater_stretches(), "short-gap": short_gap(), "repeater-lock": repeater_lock(),
    "torch": torch(), "lamp-off": lamp_off(), "buttons": buttons(),
    "push-12": pushed(12, True), "push-13": pushed(13, False), "quasi-no-neighbour": quasi(),
    "quasi": quasi(put("neighbour", STONE, 20), state("piston", 24, 40, extended=True)),
    "short-pulse": short_pulse(), "obsidian": stuck_fast("obsidian"), "chest": stuck_fast("chest"),
    "slime": sticky("slime_block", "honey_block"), "honey": sticky("honey_block", "slime_block"),
    "compare": compared("compare", 8), "subtract": compared("subtract", 3), "container": container(),
    "read-through-a-block": read_through_a_block(), "bulb": bulb(),
    "pulse": pulse(), "sees-a-state": sees_a_state(),
    "rate": rate(), "lock": lock(), "wire-lock": wire_lock(), "filter-41": filter_41(),
    "burnt-torch": burnt_torch(), "backfeed": backfeed(), "dropper": dropper(),
}.items()}
