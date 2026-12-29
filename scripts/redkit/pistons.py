"""What the pistons of a circuit at rest can reach, so that nothing is placed in their way."""
from collections import ChainMap
from collections.abc import Mapping

from redkit import blocks
from redkit.circuit import AIR, OPPOSITE, SIDES, Pos, near

STICKY = "minecraft:sticky_piston"
PISTONS = ("minecraft:piston", STICKY)
# Each one carries its neighbours along, except the other.
GLUE = ("minecraft:slime_block", "minecraft:honey_block")
# A piston does not move more blocks: beyond, it does not move at all.
MOST = 12
# A move can change another one, which changes another.
NESTED = 3


def reach(states: Mapping[Pos, str]) -> tuple[set[Pos], set[Pos]]:
    """The cells a piston can bring something into, and those from which it would carry a block away.

    ``states`` gives the full state of each block at rest. We follow each piston out and back, then the pistons it
    carried along or brought a block in front of. A longer chain of moves can lead further.
    """
    filled, taken = set(), set()
    for pos, state in states.items():
        if blocks.split(state)[0] in PISTONS:
            _there_and_back(pos, states, filled, taken, NESTED)
    return filled, taken


def _there_and_back(piston: Pos, states: Mapping[Pos, str], filled: set[Pos], taken: set[Pos], nested: int) -> None:
    for _ in range(2):
        moved, states = _gesture(piston, states, filled, taken)
        if nested:
            for other in _concerned(moved, states) - {piston}:
                _there_and_back(other, states, filled, taken, nested - 1)


def _concerned(moved: Mapping[Pos, str], states: Mapping[Pos, str]) -> set[Pos]:
    """The pistons that were just moved, and those a block just arrived in front of."""
    found = {pos for pos, state in moved.items() if blocks.split(state)[0] in PISTONS}
    for pos in moved:
        for side in SIDES:
            beside = near(pos, side)
            for other, out in ((beside, "false"), (near(beside, side), "true")):
                name, props = blocks.split(states.get(other, AIR))
                if name in PISTONS and (props["facing"], props["extended"]) == (OPPOSITE[side], out):
                    found.add(other)
    return found


def _gesture(piston: Pos, states: Mapping[Pos, str], filled: set[Pos], taken: set[Pos]) -> tuple[
        dict[Pos, str], Mapping[Pos, str]]:
    """One way out or back: the blocks brought elsewhere, and the circuit afterwards."""
    name, props = blocks.split(states[piston])
    way, head, comes_out = props["facing"], near(piston, props["facing"]), props["extended"] == "false"
    filled.add(head)
    after = {piston: states[piston].replace(*("=false", "=true") if comes_out else ("=true", "=false"))}
    if comes_out:
        carried = _carried(piston, head, way, states)
        if len(carried) > MOST:
            return {}, states
    else:
        after[head], states = AIR, ChainMap({head: AIR}, states)
        ahead, way, carried = near(head, way), OPPOSITE[way], set()
        if name == STICKY:
            taken.add(ahead)
            carried = _carried(piston, ahead, way, states)
            if len(carried) > MOST:
                carried = set()
    moved = {near(pos, way): states[pos] for pos in carried}
    filled.update(moved)
    for pos, state in moved.items():
        name, props = blocks.split(state)
        if name in GLUE:
            taken.update(near(spot, side) for spot in (pos, near(pos, OPPOSITE[way])) for side in SIDES)
        elif name == "minecraft:observer":
            filled.add(near(pos, props["facing"]))
        elif name in PISTONS:
            filled.add(near(pos, "up"))
    if comes_out:
        moved = {**moved, head: "minecraft:piston_head"}
    return moved, ChainMap({**dict.fromkeys(carried, AIR), **after, **moved}, states)


def _carried(piston: Pos, first: Pos, way: str, states: Mapping[Pos, str]) -> set[Pos]:
    """The blocks that move forward by one cell: ``first``, those it pushes, and what sticks to them.

    A fixed block in the way should stop everything. We ignore it: another move may have removed it.
    """
    found, left = set(), [(first, "")]
    while left:
        pos, glue = left.pop()
        name, props = blocks.split(states.get(pos, AIR))
        if (pos in found or pos == piston or name in blocks.named("fixed") or props.get("extended") == "true"
                or glue and {glue, name} == {*GLUE}):
            continue
        found.add(pos)
        left.append((near(pos, way), ""))
        if name in GLUE:
            left += [(near(pos, side), name) for side in SIDES]
    return found
