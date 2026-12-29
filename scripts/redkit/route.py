"""Joins two ports with a line: wire placed on glass, repeaters, and no contact with the rest.

Each line starts and ends with a repeater: it always gives 15, and keeps the line from acting on the module. The line
leaves free what the pistons reach, and refuses a port where it would divert a wire.
"""
import heapq
from collections import ChainMap
from collections.abc import Iterator, Mapping
from itertools import count
from typing import NamedTuple

from redkit import blocks, pistons
from redkit.circuit import AIR, OPPOSITE, SIDES, WHERE, Block, Circuit, CircuitError, Port, Pos, near

FLAT = ("north", "south", "west", "east")
GLASS, SOLID, WIRE = "minecraft:glass", "minecraft:smooth_stone", "minecraft:redstone_wire"
# The strength “before” the first wire: a repeater gives 15, and each wire loses one.
REPEATER = 16
# A repeater is only offered on an already weak wire: at every cell, the search would get lost in long descents.
WEAK = 6
MAX_TRIED = 100_000
CELL, SLOPE, SLOWER, GREED = 10, 5, 10, 1.5
SLANTED = [tuple(a + b for a, b in zip(SIDES[side], SIDES[way])) for side in FLAT for way in ("up", "down")]
# The cells a wire updates when it changes, without touching them.
UPDATED = {tuple(a + b for a, b in zip(SIDES[one], SIDES[two])) for one in SIDES for two in SIDES} - {(0, 0, 0)}


class RouteError(CircuitError):
    """No safe line between these two ports. The circuit has not changed."""


class _Step(NamedTuple):
    """A cell of the line. ``flow`` is the direction of the current when it arrives."""
    pos: Pos
    flow: str
    power: int
    cost: int
    back: "_Step | None"


def _inside(pos: Pos, frame: tuple[Pos, Pos]) -> bool:
    return all(low <= value <= high for low, value, high in zip(frame[0], pos, frame[1]))


def _aims(wire: Pos, states: Mapping[Pos, str]) -> set[str]:
    """The sides this wire gives its power to, after ``RedstoneWireBlock``: what attracts it, else straight on."""
    def name(pos: Pos) -> str:
        return blocks.split(states.get(pos, AIR))[0]

    def drawn(side: str) -> bool:
        beside = near(wire, side)
        other, props = blocks.split(states.get(beside, AIR))
        if other == WIRE or other in blocks.named("sources") and side in {
                "minecraft:repeater": (props.get("facing"), OPPOSITE.get(props.get("facing"))),
                "minecraft:observer": (props.get("facing"),)}.get(other, FLAT):
            return True
        conductors = blocks.named("conductors")
        return (name(near(beside, "up")) == WIRE and name(near(wire, "up")) not in conductors
                or name(near(beside, "down")) == WIRE and other not in conductors)

    kind, own = blocks.split(states[wire])
    found = {side for side in FLAT if drawn(side)}
    if kind != WIRE or not found and all(own[side] == "none" for side in FLAT):
        return set()  # A dot stays a dot.
    length, width = {*FLAT[:2]}, {*FLAT[2:]}
    return found | (set() if found & length else width) | (set() if found & width else length)


class _Space:
    """The free room around a circuit, and what a line must not touch."""

    def __init__(self, circuit: Circuit, ports: tuple[Port, ...]):
        self.blocks, self.ports = dict(circuit.blocks), {port.pos for port in circuit.ports.values()}
        self.states = {pos: block.state for pos, block in circuit.blocks.items()}
        # ``live``: what would react to the touch of a wire. ``waiting``: what a mere update can wake up.
        self.live, wires, waiting, self.diodes = set(), set(), set(), {}
        # The modules that move: a block can arrive anywhere in their frame.
        self.moving: set[str] = set()
        # The empty cells to leave free, and for whom.
        self.kept: dict[Pos, str] = {}
        cells: dict[str, list[Pos]] = {}
        for pos, block in circuit.blocks.items():
            if block.owner:
                cells.setdefault(block.owner, []).append(pos)
            name, props = blocks.split(block.state)
            name = name.removeprefix("minecraft:")
            # Air reserves its cell, and glass conducts nothing: neither of them fears a wire.
            if block.state != AIR and not name.endswith("glass"):
                self.live.add(pos)
            if name == "redstone_wire":
                wires.add(pos)
            elif name in ("repeater", "comparator"):
                self.diodes[pos] = props["facing"]
            elif name in ("piston", "sticky_piston", "dispenser", "dropper"):
                # Power one cell higher sets them off too, at the next update.
                self._guard(name, near(pos, "up"), near(pos, props["facing"]))
                waiting.add(pos)
                if name.endswith("piston") and block.owner:
                    self.moving.add(block.owner)
            elif name == "observer":
                self._guard(name, near(pos, props["facing"]))
        filled, taken = pistons.reach(self.states)
        self._guard("what a piston moves", *filled)
        self.kept.update(dict.fromkeys(taken, "a piston, which would carry this block away"))
        self.beside = {near(pos, side) for pos in self.live for side in SIDES}
        waiting -= {port.pos for port in ports}
        self.barred = {(x + dx, y + dy, z + dz) for found, offsets in ((wires, SLANTED), (waiting, UPDATED))
                       for x, y, z in found for dx, dy, dz in offsets}
        own = {cell for port in ports for cell in self._front(port)}
        for name, port in circuit.ports.items():
            if port.side:
                self.kept.update({cell: f"port {name}" for cell in self._front(port) if cell not in own})
        self.frames = {owner: (tuple(map(min, zip(*own))), tuple(map(max, zip(*own)))) for owner, own in cells.items()}
        self.exits = {pos: owner for port in ports for pos, owner in self._exit(port)}
        self._wire: dict[Pos, bool] = {}

    def _guard(self, name: str, *cells: Pos) -> None:
        self.kept.update(dict.fromkeys(cells, name))
        self.live.update(cells)

    @staticmethod
    def _front(port: Port) -> tuple[Pos, Pos]:
        """The cell where its line starts or ends, and that of the support."""
        front = near(port.pos, port.side)
        return front, near(front, "down")

    def _taken(self, cell: Pos) -> bool:
        return cell in self.blocks or cell in self.kept

    def _exit(self, port: Port) -> list[tuple[Pos, str]]:
        """The cells straight ahead of a port, up to the way out of its module, with their support."""
        owner = self.blocks[port.pos].owner if port.pos in self.blocks else ""
        found, pos = [], near(port.pos, port.side)
        while owner and _inside(pos, self.frames[owner]):
            found += [(pos, owner), (near(pos, "down"), owner)]
            pos = near(pos, port.side)
        return found

    def _modules(self, cell: Pos) -> Iterator[str]:
        """The modules this cell is part of, except the one the line leaves that way."""
        return (owner for owner in self.frames if self._within(cell, owner))

    def _within(self, cell: Pos, owner: str) -> bool:
        return _inside(cell, self.frames[owner]) and self.exits.get(cell) != owner

    def _touches(self, pos: Pos) -> bool:
        """Would a wire, or a powered block, make something react from here, now or later?"""
        return pos in self.beside or any(self._within(near(pos, side), owner) for owner in self.moving for side in SIDES)

    def open(self, pos: Pos) -> bool:
        """The cell and that of its support are free."""
        return not any(self._taken(cell) or any(self._modules(cell)) for cell in (pos, near(pos, "down")))

    def wire(self, pos: Pos) -> bool:
        """Can a wire go through here without touching anything?"""
        if pos not in self._wire:
            self._wire[pos] = pos not in self.barred and self.open(pos) and not self._touches(pos)
        return self._wire[pos]

    def solid(self, pos: Pos) -> bool:
        """Can a full block hold the wire from here? The wire powers it, and it would cut the one below."""
        return not self._touches(near(pos, "down"))

    def turned_from(self, port: Port) -> Pos | None:
        """The cell this port's wire would stop powering, attracted by the repeater connected to it."""
        plugged = ChainMap({near(port.pos, port.side): blocks.full(f"repeater[facing={port.side}]")}, self.states)
        lost = _aims(port.pos, self.states) - _aims(port.pos, plugged)
        return next((cell for side in FLAT if side in lost and self._uses(cell := near(port.pos, side), port.pos)), None)

    def _uses(self, cell: Pos, wire: Pos) -> bool:
        """Is the power of this wire of use here? An ordinary full block only passes it on to its neighbours."""
        plain = blocks.named("walls") | {WIRE}
        if blocks.split(self.states.get(cell, AIR))[0] not in plain:
            return cell in self.live
        return cell in self.ports or any(
            pos in self.live and blocks.split(self.states.get(pos, AIR))[0] not in plain
            for pos in (near(cell, side) for side in SIDES) if pos != wire)

    def _lock(self, pos: Pos, flow: str) -> Pos | None:
        """The repeater or comparator whose output would lock a repeater placed here."""
        return next((near(pos, side) for side in FLAT if side not in (flow, OPPOSITE[flow])
                     and self.diodes.get(near(pos, side)) == side), None)

    def repeater(self, pos: Pos, flow: str) -> bool:
        """A repeater may touch a module, except what would lock it."""
        return self.open(pos) and self._lock(pos, flow) is None

    def obstacle(self, pos: Pos, flow: str) -> str | None:
        """Why a repeater does not go here."""
        for cell in (pos, near(pos, "down")):
            if cell in self.blocks:
                return f"cell {cell} is taken by {self.blocks[cell].state}"
            if cell in self.kept:
                return f"cell {cell} must stay free for {self.kept[cell]}"
            if owner := next(self._modules(cell), None):
                return f"cell {cell} is part of module {owner}"
        lock = self._lock(pos, flow)
        return f"at {pos}, the repeater would be locked by {self.blocks[lock].state}" if lock else None

    def way_out(self, name: str, port: Port, flow: str, other: Pos) -> None:
        """Raises RouteError if the line cannot get far enough from this port to be able to turn."""
        self.plug(name, port, flow)
        pos = near(port.pos, port.side)
        while pos != other:
            pos = near(pos, port.side)
            if self.wire(pos):
                break
            if reason := self.obstacle(pos, flow):
                raise RouteError(f"front of {name}, {reason}")

    def plug(self, name: str, port: Port, flow: str) -> None:
        """Raises RouteError if a repeater connected to this port has no room, or would disturb the circuit."""
        if reason := self.obstacle(near(port.pos, port.side), flow):
            raise RouteError(f"front of {name}, {reason}")
        if lost := self.turned_from(port):
            raise RouteError(f"connected to {name}, a repeater would attract this wire, which would no longer power cell {lost}; "
                             "put the port on the block that holds the wire, or at the end of the wire")

    def following(self, step: _Step, end: Pos, enters: str) -> list[_Step]:
        """The cells where the line can go on."""
        found = []
        for side in [step.flow] if step.power == REPEATER else [side for side in FLAT if side != OPPOSITE[step.flow]]:
            flat = near(step.pos, side)
            if flat == end:
                if side == enters:
                    found.append(_Step(end, side, REPEATER, step.cost + CELL, step))
                continue
            wire = self.wire(flat)
            if (step.power <= WEAK or not wire) and self.repeater(flat, side):
                found.append(_Step(flat, side, REPEATER, step.cost + CELL + SLOWER, step))
            if step.power == 1:
                continue
            if wire:
                found.append(_Step(flat, side, step.power - 1, step.cost + CELL, step))
            if step.power != REPEATER:
                found += [_Step(pos, side, step.power - 1, step.cost + CELL + SLOPE, step)
                          for pos in self._slopes(step.pos, flat) if self.wire(pos)]
        return found

    def _slopes(self, pos: Pos, flat: Pos) -> list[Pos]:
        """One cell up always, one cell down if a full block can hold the wire we come down from."""
        return [near(flat, "up")] + ([near(flat, "down")] if self.solid(pos) else [])


def _folds(step: _Step) -> bool:
    """Would the line touch itself? Two of its wires side by side would mix."""
    (x, y, z), last = step.pos, step.back
    if last is None:
        return False
    dropped = y < last.pos[1]
    newer, older = last, last.back
    while older:
        (ox, oy, oz), wire = older.pos, older.power != REPEATER
        apart, higher = abs(x - ox) + abs(z - oz), oy - y
        if apart == 0 and (abs(higher) < 2 or higher == 2 and newer.pos[1] < oy and step.power != REPEATER):
            return True
        if apart == 1 and abs(higher) < 2 and wire and step.power != REPEATER:
            return True
        # The full block under the wire we come down from would cut a wire placed just below.
        if dropped and wire and older.pos == (last.pos[0], last.pos[1] - 2, last.pos[2]):
            return True
        newer, older = older, older.back
    return False


def _search(space: _Space, start: Pos, leaves: str, end: Pos, enters: str) -> list[_Step]:
    """The most direct line, from the first repeater to the last."""
    first, order, strongest = _Step(start, leaves, REPEATER, 0, None), count(), {}
    queue = [(0, 0, first)]
    for _ in range(MAX_TRIED):
        if not queue:
            raise RouteError("no safe way")
        step = heapq.heappop(queue)[2]
        # Already came here in this direction, for less and with more power.
        key = (step.pos, step.flow, step.power == REPEATER)
        if step.power <= strongest.get(key, 0) or _folds(step):
            continue
        if (step.pos, step.flow) == (end, enters):
            path = [step]
            while path[-1].back:
                path.append(path[-1].back)
            return path[::-1]
        strongest[key] = step.power
        for one in space.following(step, end, enters):
            dx, dy, dz = (abs(a - b) for a, b in zip(one.pos, end))
            left = CELL * max(dx + dz, dy) + SLOPE * dy
            heapq.heappush(queue, (one.cost + GREED * left, next(order), one))
    raise RouteError(f"no way found in {MAX_TRIED} tries")


def _straight(path: list[_Step], space: _Space) -> list[int]:
    """The wires that can become repeaters: the line is straight and flat there."""
    return [n for n in range(1, len(path) - 1) if path[n].power != REPEATER and path[n].flow == path[n + 1].flow
            and path[n - 1].pos[1] == path[n].pos[1] == path[n + 1].pos[1] and space.repeater(path[n].pos, path[n].flow)]


def _settings(path: list[_Step], space: _Space, delay: int | None) -> dict[int, int]:
    """The setting of each repeater, from 1 to 4, for this delay. Raises ValueError if it is out of reach.

    A repeater erases a pause shorter than its delay, and two adjacent repeaters a pause of 2 ticks. The delay is
    therefore spread over as many repeaters as possible, kept apart as long as the line has room.
    """
    repeaters = [n for n, step in enumerate(path) if step.power == REPEATER]
    if delay is None:
        return dict.fromkeys(repeaters, 1)
    if delay % 2:
        raise ValueError(f"delay of {delay} ticks, it must be a multiple of 2")
    spare = _straight(path, space)
    least, most = 2 * len(repeaters), 8 * (len(repeaters) + len(spare))
    if not least <= delay <= most:
        raise ValueError(f"delay of {delay} ticks out of reach: on this path, from {least} to {most}")
    for apart in (True, False):
        for n in spare:
            if 2 * len(repeaters) < delay and n not in repeaters and not (apart and {n - 1, n + 1} & {*repeaters}):
                repeaters.append(n)
    each, slower = divmod(delay // 2, len(repeaters))
    return {n: each + (rank < slower) for rank, n in enumerate(repeaters)}


def _laid(path: list[_Step], settings: dict[int, int]) -> dict[Pos, Block]:
    """The blocks of the line, at rest."""
    found = {}
    for n, step in enumerate(path):
        drops = n + 1 < len(path) and path[n + 1].pos[1] < step.pos[1]
        found[near(step.pos, "down")] = Block(SOLID if drops else GLASS)
        found[step.pos] = Block(blocks.full(f"repeater[facing={OPPOSITE[step.flow]},delay={settings[n]}]"
                                            if n in settings else "redstone_wire"))
    return found


def _flat_port(circuit: Circuit, name: str) -> Port:
    port = circuit._side_port(name)
    if port.side not in FLAT:
        raise RouteError(f"{name} looks {WHERE[port.side]}, but a line leaves and arrives horizontally")
    return port


def check_input(circuit: Circuit, name: str) -> None:
    """Raises RouteError if a repeater against this input would disturb the circuit. ``Circuit.link`` checks it already."""
    port = _flat_port(circuit, name)
    _Space(circuit, (port,)).plug(name, port, OPPOSITE[port.side])


def _trace(circuit: Circuit, source: str, target: str) -> tuple[list[_Step], _Space]:
    """The path of a line, and the room where it runs."""
    ports = _flat_port(circuit, source), _flat_port(circuit, target)
    start, end = (near(port.pos, port.side) for port in ports)
    if (start, end) == (ports[1].pos, ports[0].pos):
        raise RouteError("they already touch")
    leaves, enters = ports[0].side, OPPOSITE[ports[1].side]
    if start == end and leaves != enters:
        raise RouteError(f"they share cell {start}, one of the two must be moved apart")
    space = _Space(circuit, ports)
    space.way_out(source, ports[0], leaves, end)
    space.way_out(target, ports[1], enters, start)
    return _search(space, start, leaves, end, enters), space


def _all_traced(circuit: Circuit, links: dict[str, str]) -> dict[str, tuple[list[_Step], _Space]]:
    """Each line, clear of the previous ones. A stuck line goes first, and everything starts again."""
    order = list(links)
    for _ in range(2 * len(links)):
        trial, traced = circuit.moved(0, 0, 0), {}
        for source in order:
            try:
                path, space = traced[source] = _trace(trial, source, links[source])
            except RouteError as e:
                stuck, refusal = source, _refusal(source, links[source], e)
                break
            trial.blocks.update(_laid(path, _settings(path, space, None)))
        else:
            return traced
        if stuck == order[0]:
            break  # No other line was in its way.
        order.remove(stuck)
        order.insert(0, stuck)
    raise refusal


def _refusal(source: str, target: str, reason: Exception) -> RouteError:
    return RouteError(f"cannot join {source} to {target}: {reason}")


def bus(circuit: Circuit, links: dict[str, str], delay: int | None = None) -> int:
    """See ``Circuit.bus``."""
    if not links:
        raise RouteError("empty bus: no line to draw")
    traced, found = _all_traced(circuit, links), {}
    if delay is None:
        delay = max(2 * sum(step.power == REPEATER for step in path) for path, _ in traced.values())
    for source, (path, space) in traced.items():
        try:
            found.update(_laid(path, _settings(path, space, delay)))
        except ValueError as e:
            raise _refusal(source, links[source], e) from None
    circuit.blocks.update(found)
    return delay
