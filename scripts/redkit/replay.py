"""What a recorded trial shows: the states tick by tick, the blocks that a piston moves, and what was done."""
from typing import NamedTuple

from redkit import blocks
from redkit.circuit import AIR, SIDES, Pos

MOVING = "minecraft:moving_piston"
# The game numbers the directions of a piston in this order.
DIRECTIONS = ("down", "up", "north", "south", "west", "east")
PISTONS = {"minecraft:piston": "normal", "minecraft:sticky_piston": "sticky"}
# What a block takes to change cell, if the record stops before it arrives.
TRAVEL = 2


class Slide(NamedTuple):
    """A block on its way: it leaves ``pos - step`` at tick ``start`` and arrives at ``pos`` at tick ``end``."""
    start: int
    end: int
    pos: Pos
    step: Pos
    state: str


class Replay(NamedTuple):
    """``changes``: the state of a cell from a tick on, in order; those before tick 0 lead to the starting state.

    ``cut``: the lab stopped recording before the end of the trial.
    """
    changes: list[tuple[int, Pos, str]]
    slides: list[Slide]
    actions: list[tuple[int, str]]
    end: int
    cut: bool


def _words(step: dict) -> str:
    name = step.get("item", step.get("state", "")).removeprefix("minecraft:")
    return {"insert": f"insert {step.get('count')} {name} in {step['port']}",
            "set": f"set {step['port']} to {name}"}.get(step["do"], f"{step['do']} {step['port']}")


def _groups(events: list[dict]):
    """The changes that follow each block event, up to the next one or to the next tick, with that event."""
    cause, group = None, []
    for e in events:
        if e["type"] not in ("block", "block_event"):
            continue
        if e["type"] == "block_event" or group and group[-1]["t"] != e["t"] or cause and cause["t"] != e["t"]:
            yield cause, group
            cause, group = None, []
        if e["type"] == "block_event":
            cause = e
        else:
            group.append(e)
    yield cause, group


def _departures(cause: dict | None, group: list[dict]) -> dict[Pos, tuple[Pos, str]]:
    """For each cell where a block is about to arrive: the step that leads there, and that block."""
    if cause is None or cause["block"] not in PISTONS:
        return {}
    facing, base = DIRECTIONS[cause["b"]], tuple(cause["pos"])
    out = SIDES[facing]
    # Only the first event of the game pushes; the others bring the head back.
    step = out if cause["a"] == 0 else tuple(-value for value in out)
    head = blocks.full(f"piston_head[facing={facing},type={PISTONS[cause['block']]}]")
    front = tuple(a + b for a, b in zip(base, out))
    before = {}
    for e in group:
        before.setdefault(tuple(e["pos"]), e["old"])
    found = {}
    for e in group:
        pos = tuple(e["pos"])
        if not e["new"].startswith(MOVING):
            continue
        if pos == (front if step == out else base):
            found[pos] = step, head
        else:
            # The cell it comes from changes in the same group: its first state is the block that leaves.
            state = before.get(tuple(a - b for a, b in zip(pos, step)), AIR)
            if state != AIR and not state.startswith(MOVING):
                found[pos] = step, blocks.full(state)
    return found


def read(events: list[dict], scenario: dict) -> Replay:
    """From the record of a case played without rotation."""
    ticks, slides, moving = {}, [], {}
    for cause, group in _groups(events):
        departures = _departures(cause, group)
        for e in group:
            t, pos, new = e["t"], tuple(e["pos"]), e["new"]
            if e["old"].startswith(MOVING) and pos in moving:
                start, step, state = moving.pop(pos)
                if t > start:
                    slides.append(Slide(start, t, pos, step, state))
            if new.startswith(MOVING):
                if pos in departures:
                    moving[pos] = t, *departures[pos]
                # The game keeps drawing the base of a piston whose head comes back; elsewhere, only the moving block.
                new = e["old"] if cause and pos == tuple(cause["pos"]) else AIR
            first, _ = ticks.setdefault(t, {}).get(pos, (e["old"], None))
            ticks[t][pos] = first, blocks.full(new)
    slides += [Slide(start, start + TRAVEL, pos, step, state) for pos, (start, step, state) in moving.items()]

    changes, now = [], {}
    for t, cells in ticks.items():
        for pos, (first, state) in cells.items():
            if now.setdefault(pos, blocks.full(first)) != state:
                now[pos] = state
                changes.append((t, pos, state))
    cut = next((e["t"] for e in events if e["type"] == "truncated"), None)
    actions = sorted(((step["at"], _words(step)) for step in scenario["steps"]
                      if "do" in step and (cut is None or step["at"] <= cut)), key=lambda action: action[0])
    last = max([0, *(t for t, _, _ in changes), *(t for t, _ in actions)])
    return Replay(changes, slides, actions, last if cut is None else cut, cut is not None)
