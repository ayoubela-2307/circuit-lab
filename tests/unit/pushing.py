"""The move of a piston, replayed outside the game after ``PistonStructureResolver``. It judges the routing tests.

Written without looking at ``redkit.pistons``. ``tests/lab/test_pistons.py`` compares it with the real game.
"""
import random
from collections.abc import Iterator

from redkit import blocks
from redkit.circuit import OPPOSITE, SIDES, Pos

# Cell → name and properties, without “minecraft:”.
Cells = dict[Pos, tuple[str, dict[str, str]]]
PISTONS, GLUE = ("piston", "sticky_piston"), ("slime_block", "honey_block")
BROKEN = {"redstone_wire", "repeater", "comparator", "redstone_torch", "redstone_wall_torch", "lever"}
FIXED = {"obsidian", "hopper", "dispenser", "dropper", "chest", "piston_head"}
MOST = 12


def step(pos: Pos, side: str, count: int = 1) -> Pos:
    return tuple(a + count * b for a, b in zip(pos, SIDES[side]))


def name(cells: Cells, pos: Pos) -> str:
    return cells.get(pos, ("air", {}))[0]


def _slides(cells: Cells, pos: Pos) -> bool:
    kind, props = cells.get(pos, ("air", {}))
    return kind not in BROKEN | FIXED | {"air"} and not (kind in PISTONS and props["extended"] == "true")


def _glued(one: str, two: str) -> bool:
    return bool({one, two} & {*GLUE}) and {one, two} != {*GLUE}


def pushed(cells: Cells, piston: Pos, start: Pos, way: str) -> tuple[list[Pos], list[Pos]] | None:
    """The blocks moved towards ``way`` and those this breaks, or None if the piston cannot move."""
    moved, broken = [], []

    def line(first: Pos) -> bool:
        """A row of blocks, with what slime or honey drags behind it. False if it is blocked."""
        if not _slides(cells, first) or first == piston or first in moved:
            return True
        file = [first]
        while name(cells, file[-1]) in GLUE:
            behind = step(file[-1], OPPOSITE[way])
            if behind == piston or not _slides(cells, behind) or not _glued(name(cells, file[-1]), name(cells, behind)):
                break
            file.append(behind)
        if len(moved) + len(file) > MOST:
            return False
        moved.extend(reversed(file))
        ahead = step(first, way)
        while ahead not in moved and name(cells, ahead) != "air":
            if name(cells, ahead) in BROKEN:
                broken.append(ahead)
                return True
            if ahead == piston or not _slides(cells, ahead) or len(moved) >= MOST:
                return False
            moved.append(ahead)
            ahead = step(ahead, way)
        return True

    if name(cells, start) in BROKEN:
        return ([], [start]) if start == step(piston, way) else None
    if name(cells, start) != "air" and not _slides(cells, start) or not line(start):
        return None
    for pos in moved:  # The list grows during the loop.
        if name(cells, pos) in GLUE:
            for side in SIDES:
                beside = step(pos, side)
                if side not in (way, OPPOSITE[way]) and _glued(name(cells, pos), name(cells, beside)) and not line(beside):
                    return None
    return moved, broken


def gesture(cells: Cells, piston: Pos) -> Cells:
    """The blocks once this piston has extended if it was retracted, or retracted if it was extended."""
    kind, props = cells[piston]
    way, head = props["facing"], step(piston, props["facing"])
    if props["extended"] == "false":
        found, after = pushed(cells, piston, head, way), dict(cells)
        if found is None:
            return cells
        after = _shifted(cells, *found, way)
        after[head] = ("piston_head", {"facing": way, "type": "sticky" if kind == "sticky_piston" else "normal"})
        after[piston] = (kind, {**props, "extended": "true"})
        return after
    after = {pos: block for pos, block in cells.items() if pos != head} | {piston: (kind, {**props, "extended": "false"})}
    found = pushed(after, piston, step(head, way), OPPOSITE[way]) if kind == "sticky_piston" else None
    return _shifted(after, *found, OPPOSITE[way]) if found else after


def _shifted(cells: Cells, moved: list[Pos], broken: list[Pos], way: str) -> Cells:
    after = {pos: block for pos, block in cells.items() if pos not in moved and pos not in broken}
    return after | {step(pos, way): cells[pos] for pos in moved}


def played(cells: Cells, nested: int = 2) -> Iterator[Cells]:
    """All the blocks after each move. A piston extends then retracts, and those it affects do the same from there."""
    for piston in [pos for pos, (kind, _) in cells.items() if kind in PISTONS]:
        yield from _played(cells, piston, nested)


def _played(cells: Cells, piston: Pos, nested: int) -> Iterator[Cells]:
    for _ in range(2):
        after = gesture(cells, piston)
        if after is cells:
            return
        yield after
        for other in [pos for pos in after if nested and pos != piston and _concerned(cells, after, pos, piston)]:
            yield from _played(after, other, nested - 1)
        cells = after


def _concerned(cells: Cells, after: Cells, pos: Pos, mover: Pos) -> bool:
    """A piston that was just moved, or in front of which a block just arrived. ``mover`` itself did not arrive."""
    kind, props = after[pos]
    if kind not in PISTONS:
        return False
    ahead = step(pos, props["facing"], 2 if props["extended"] == "true" else 1)
    return cells.get(pos) != after[pos] or ahead in after.keys() - {mover} and cells.get(ahead) != after[ahead]


def read(state: str) -> tuple[str, dict[str, str]]:
    kind, props = blocks.split(blocks.full(state))
    return kind.removeprefix("minecraft:"), props


def written(block: tuple[str, dict[str, str]]) -> str:
    kind, props = block
    return f"{kind}[{','.join(map('='.join, props.items()))}]"


def random_machine(dice: random.Random, size: int = 2, density: float = .35) -> Cells:
    """A piston in the centre, and random blocks around it."""
    states = ["stone"] * 4 + ["glass", "slime_block", "slime_block", "honey_block", "obsidian", "redstone_block"]
    states += [f"{kind}[facing={side}]" for kind in (*PISTONS, "observer") for side in SIDES]
    around = range(-size, size + 1)
    machine = {(x, y, z): read(dice.choice(states)) for x in around for y in around for z in around
               if dice.random() < density}
    return machine | {(0, 0, 0): read(f"{dice.choice(PISTONS)}[facing={dice.choice([*SIDES])}]")}
