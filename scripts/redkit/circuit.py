"""Describes and assembles circuits: blocks, named ports, modules moved, turned and connected."""
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path

from redkit import blocks, lab, nbt

Pos = tuple[int, int, int]

SIDES = {"north": (0, 0, -1), "south": (0, 0, 1), "west": (-1, 0, 0), "east": (1, 0, 0), "up": (0, 1, 0),
         "down": (0, -1, 0)}
OPPOSITE = {"north": "south", "south": "north", "west": "east", "east": "west", "up": "down", "down": "up"}
AIR = "minecraft:air"
WHERE = {"north": "to the north", "south": "to the south", "west": "to the west", "east": "to the east", "up": "above",
         "down": "below"}
RESTS_BELOW = {"redstone_wire", "repeater", "comparator", "redstone_torch", "torch", "rail", "powered_rail",
               "detector_rail", "activator_rail"}
CITED = 10
# The largest real witness has 137,445. Beyond, a block was probably placed far away by mistake.
MAX_CELLS = 500_000
CREDITS, BETWEEN = "Credits: ", "; "
# What the game sets on its own: nobody has to redo it by hand.
SET_BY_GAME = {
    "redstone_wire": {"power", "north", "south", "east", "west"}, "repeater": {"powered", "locked"},
    "comparator": {"powered"}, "observer": {"powered"}, "redstone_torch": {"lit"}, "redstone_wall_torch": {"lit"},
    "redstone_lamp": {"lit"}, "piston": {"extended"}, "sticky_piston": {"extended"}, "hopper": {"enabled"},
    "dropper": {"triggered"}, "dispenser": {"triggered"}, "crafter": {"triggered", "crafting"}}
KEPT_BY_GAME = {"OutputSignal", "TransferCooldown", "crafting_ticks_remaining", "triggered"}
# The blocks whose contents are a plain list of stacks, which can be written without the game.
SHELVES = {"chest", "trapped_chest", "barrel", "hopper", "dropper", "dispenser", "crafter", "shulker_box", "furnace",
           "blast_furnace", "smoker", "brewing_stand"}


class CircuitError(ValueError):
    """The described circuit is impossible or incomplete."""


@dataclass(frozen=True)
class Block:
    """``items`` and ``nbt`` have the form the lab expects. ``owner`` is the module the block comes from."""
    state: str
    items: list | None = None
    nbt: str | None = None
    owner: str = ""

    def stacks(self) -> list[tuple[int, int, str]]:
        """The stacks inside: slot, count, item. Without the components, which the game rewrites its own way."""
        found = nbt.parse(self.nbt).get("Items", []) if self.nbt else []
        # When missing, the slot and the count are 0 and 1 for the game.
        listed = [(int(tag.get("Slot", 0)), int(tag.get("count", 1)), tag["id"]) for tag in found
                  if "id" in tag]
        listed += [(item["slot"], item["count"], item["item"].partition("[")[0]) for item in self.items or []]
        return sorted((slot, count, name.removeprefix("minecraft:")) for slot, count, name in listed)

    def written(self) -> "Block":
        """The same block, its items written as NBT without the help of the game."""
        if self.items is None:
            return self
        if (blocks.entity(self.state) or "").removeprefix("minecraft:") not in SHELVES:
            raise CircuitError(f"only the game can store items in {self.state}: give its contents as nbt")
        for item in self.items:
            if "[" in item["item"]:
                raise CircuitError(f"only the game can write {item['item']}: give the contents as nbt")
        listed = ",".join(f'{{Slot:{slot}b,count:{count},id:"minecraft:{name}"}}' for slot, count, name in self.stacks())
        return Block(self.state, None, _normal(f"{{Items:[{listed}]}}"), self.owner)


@dataclass(frozen=True)
class Port:
    """``side`` is the side the signal goes through. ``own`` is false for a port that came with an added module."""
    pos: Pos
    side: str | None = None
    own: bool = True


def near(pos: Pos, side: str) -> Pos:
    """The neighbouring cell on that side."""
    dx, dy, dz = SIDES[side]
    return pos[0] + dx, pos[1] + dy, pos[2] + dz


def cited(lines: list[str]) -> list[str]:
    """The first lines, then the count of the others: a message does not have to recite everything."""
    return lines[:CITED] + ([f"and {len(lines) - CITED} more"] if len(lines) > CITED else [])


def support(state: str) -> str | None:
    """The side that must hold this redstone component, or None if unknown: the lab will judge."""
    name, props = blocks.split(state)
    name = name.removeprefix("minecraft:")
    if name in RESTS_BELOW or name.endswith("_pressure_plate"):
        return "down"
    if name == "lever" or name.endswith("_button"):
        return {"floor": "down", "ceiling": "up"}.get(props["face"]) or OPPOSITE[props["facing"]]
    if name in ("redstone_wall_torch", "tripwire_hook"):
        return OPPOSITE[props["facing"]]
    return None


class Circuit:
    def __init__(self):
        self.blocks: dict[Pos, Block] = {}
        self.ports: dict[str, Port] = {}
        # Author and origin of each reused module. They follow the blocks wherever they go.
        self.credits: list[str] = []

    def credit_line(self) -> str:
        """The credits on one line, empty if there are none."""
        return CREDITS + BETWEEN.join(self.credits) if self.credits else ""

    def corners(self) -> tuple[Pos, Pos]:
        """The lowest and the highest corner, reserved cells and ports included."""
        cells = [*self.blocks, *(port.pos for port in self.ports.values())]
        if not cells:
            raise CircuitError("the circuit is empty")
        return tuple(map(min, zip(*cells))), tuple(map(max, zip(*cells)))

    @property
    def size(self) -> Pos:
        """From (0, 0, 0), reserved cells and ports included."""
        return tuple(high + 1 for high in self.corners()[1])

    def _empty(self, pos: Pos) -> bool:
        return pos not in self.blocks or self.blocks[pos].state == AIR

    # --- Describing

    def set(self, pos: Pos, state: str, items: list | None = None, nbt: str | None = None) -> None:
        """Places a block. ``minecraft:air`` reserves a cell that must stay empty."""
        pos = tuple(pos)
        if len(pos) != 3 or not all(type(value) is int for value in pos):
            raise CircuitError(f"impossible position: {pos}")
        try:
            block = Block(blocks.full(state), items, None if nbt is None else _normal(nbt))
        except ValueError as e:
            raise CircuitError(f"at {pos}: {e}") from None
        if items is not None and nbt is not None:
            raise CircuitError(f"at {pos}: give either items or nbt")
        if (items is not None or nbt is not None) and blocks.entity(state) is None:
            raise CircuitError(f"at {pos}: {block.state} has no contents")
        if pos in self.blocks:
            raise CircuitError(f"at {pos}: {block.state} cannot replace {self.blocks[pos].state}")
        self.blocks[pos] = block

    def port(self, name: str, pos: Pos, side: str | None = None) -> None:
        """Names a cell. ``side`` makes it a connection point."""
        self._check_new_port(name)
        self.ports[name] = Port(tuple(pos), None if side is None else self._known_side(name, side))

    @staticmethod
    def _known_side(name: str, side: str) -> str:
        if side not in SIDES:
            raise CircuitError(f"port {name}: unknown side “{side}”; possible: {', '.join(SIDES)}")
        return side

    def _check_new_port(self, name: str) -> None:
        if name in self.ports or not name or "." in name:
            raise CircuitError(f"port name already taken, empty or with a dot: “{name}”")

    # --- Changing

    def remove(self, *positions: Pos) -> None:
        """Removes blocks or reserved cells, with the ports they hold."""
        missing = [str(pos) for pos in positions if pos not in self.blocks]
        if missing:
            raise CircuitError(f"nothing to remove at {', '.join(cited(missing))}")
        for pos in positions:
            self.blocks.pop(pos, None)
        self.ports = {name: port for name, port in self.ports.items() if port.pos not in positions}

    def side(self, name: str, side: str) -> None:
        """Gives or changes the side of a port."""
        if name not in self.ports:
            raise self._no_port(name)
        self.ports[name] = replace(self.ports[name], side=self._known_side(name, side))

    def part(self, low: Pos, high: Pos) -> "Circuit":
        """What is inside this frame, corners included, at the same positions. The rest goes away, ports included."""
        def inside(pos: Pos) -> bool:
            return all(a <= value <= b for a, value, b in zip(low, pos, high))
        result = self.moved(0, 0, 0)
        result.blocks = {pos: block for pos, block in result.blocks.items() if inside(pos)}
        result.ports = {name: port for name, port in result.ports.items() if inside(port.pos)}
        if not result.blocks:
            raise CircuitError(f"empty frame, from {tuple(low)} to {tuple(high)}")
        return result

    # --- Moving and turning

    def _mapped(self, place, side=lambda side: side, state=lambda state: state) -> "Circuit":
        result = Circuit()
        result.credits = list(self.credits)
        result.blocks = {place(pos): replace(block, state=state(block.state)) for pos, block in self.blocks.items()}
        result.ports = {name: replace(port, pos=place(port.pos), side=port.side and side(port.side))
                        for name, port in self.ports.items()}
        return result

    def moved(self, dx: int, dy: int, dz: int) -> "Circuit":
        return self._mapped(lambda pos: (pos[0] + dx, pos[1] + dy, pos[2] + dz))

    def rotated(self, degrees: int) -> "Circuit":
        """A copy turned clockwise as seen from above, like the lab does. The north-west corner stays in place."""
        if degrees % 90:
            raise CircuitError(f"impossible rotation: {degrees}°, it must be a multiple of 90")
        result = self.moved(0, 0, 0)
        for _ in range(degrees % 360 // 90):
            (west, _, north), (_, _, south) = result.corners()
            result = result._mapped(lambda pos: (west + south - pos[2], pos[1], north + pos[0] - west),
                                    lambda side: blocks.CLOCKWISE.get(side, side),
                                    lambda state: blocks.rotated(state, 90))
        return result

    # --- Assembling

    def add(self, module: "Circuit", prefix: str, at: Pos = (0, 0, 0)) -> None:
        """Adds a module, shifted by ``at``. Its ports become ``prefix.name``."""
        if not prefix or "." in prefix or any(block.owner == prefix for block in self.blocks.values()):
            raise CircuitError(f"prefix already taken, empty or with a dot: “{prefix}”")
        placed = module.moved(*at)
        taken = sorted(self.blocks.keys() & placed.blocks.keys())
        if taken:
            listed = [f"{pos} ({self.blocks[pos].state} and {placed.blocks[pos].state})" for pos in taken]
            raise CircuitError(f"module {prefix} overlaps the circuit at {', '.join(cited(listed))}")
        self.blocks.update({pos: replace(block, owner=prefix) for pos, block in placed.blocks.items()})
        self.ports.update({f"{prefix}.{name}": replace(port, own=False) for name, port in placed.ports.items()})
        self.credits += [credit for credit in placed.credits if credit not in self.credits]

    def _no_port(self, name: str) -> CircuitError:
        return CircuitError(f"missing port: {name}; known: {', '.join(self.ports) or 'none'}")

    def _side_port(self, name: str) -> Port:
        if name not in self.ports:
            raise self._no_port(name)
        if not self.ports[name].side:
            raise CircuitError(f"port without a side: {name}")
        return self.ports[name]

    def attach(self, module: "Circuit", port: str, to: str, prefix: str, gap: int = 0) -> None:
        """Turns and places the module so that its port ``port`` touches the port ``to``, face to face.

        ``gap`` leaves that many cells between the two, to be joined afterwards with ``link``.
        """
        target, source = self._side_port(to), module._side_port(port)
        side, turn = source.side, 0
        while side != OPPOSITE[target.side] and turn < 360:
            side, turn = blocks.CLOCKWISE.get(side, side), turn + 90
        if turn == 360:
            raise CircuitError(f"{prefix}.{port} looks {WHERE[source.side]}: no rotation puts it face to face with {to}, "
                               f"which looks {WHERE[target.side]}")
        turned = module.rotated(turn)
        way, start = SIDES[target.side], turned.ports[port].pos
        self.add(turned, prefix, tuple(a + (gap + 1) * step - b for a, step, b in zip(target.pos, way, start)))

    def expose(self, name: str, new_name: str) -> None:
        """Makes a module's port an input or an output of the circuit itself."""
        if name not in self.ports or self.ports[name].own:
            raise CircuitError(f"no module port to expose: {name}")
        self._check_new_port(new_name)
        self.ports[new_name] = replace(self.ports.pop(name), own=True)

    def link(self, source: str, target: str, delay: int | None = None) -> int:
        """Draws a line of wire and repeaters from one port to the other, and returns its delay in game ticks.

        ``delay`` asks for a precise delay. Both ports have a side. Raises ``route.RouteError`` if there is no safe
        way: the circuit then stays as it is. Only “on or off” goes through, not a strength from 0 to 15.
        """
        return self.bus({source: target}, delay)

    def bus(self, links: dict[str, str], delay: int | None = None) -> int:
        """Draws several lines, ``{source: target}``, all with the same delay: that of the slowest one, or
        ``delay``. Returns that delay. All or nothing, like ``link``."""
        from redkit import route  # Here: route needs this module.
        return route.bus(self, links, delay)

    # --- Checking

    def problems(self) -> list[str]:
        """The certain mistakes, found without starting the game. An empty list proves nothing: the lab judges."""
        found = []
        for pos, block in sorted(self.blocks.items()):
            side = support(block.state)
            if side and self._empty(near(pos, side)):
                found.append(f"at {pos}: nothing {WHERE[side]} to hold {block.state}")
        for name, port in self.ports.items():
            if port.side and not port.own:
                found += self._unlinked(name, port)
        return found

    def _unlinked(self, name: str, port: Port) -> list[str]:
        front = near(port.pos, port.side)
        label = f"port {name} at {port.pos}"
        if self._empty(front):
            return [f"{label}: nothing {WHERE[port.side]}"]
        owner = self.blocks[front].owner
        faced = any(other.pos == front and other.side == OPPOSITE[port.side] for other in self.ports.values())
        if owner in ("", name.split(".")[0]) or faced:
            return []
        return [f"{label}: touches module {owner} {WHERE[port.side]}, but not through one of its ports"]

    # --- Exchanging with the lab

    def to_json(self, unchecked: bool = False) -> dict:
        """The circuit in the lab's format. ``unchecked`` lets problems through, to diagnose a fault."""
        low, _ = self.corners()
        if min(low) < 0:
            back = tuple(max(0, -value) for value in low)
            raise CircuitError(f"negative coordinates, down to {low}: call moved{back} first")
        width, height, length = self.size
        if width * height * length > MAX_CELLS:
            hint = f": call moved{tuple(-value for value in low)} first" if any(low) else ""
            raise CircuitError(f"frame of {width} × {height} × {length}, over {MAX_CELLS} cells{hint}")
        solid = {pos: block for pos, block in self.blocks.items() if block.state != AIR}
        if not solid:
            raise CircuitError("the circuit is empty")
        problems = [] if unchecked else self.problems()
        if problems:
            raise CircuitError("\n".join(cited(problems)))
        listed = []
        for pos in sorted(solid, key=lambda pos: (pos[1], pos[2], pos[0])):
            block = {"pos": list(pos), "state": solid[pos].state, "items": solid[pos].items, "nbt": solid[pos].nbt}
            listed.append({key: value for key, value in block.items() if value is not None})
        return {"size": list(self.size), "blocks": listed,
                "ports": {name: list(port.pos) for name, port in self.ports.items()}}

    @classmethod
    def from_json(cls, data: dict) -> "Circuit":
        result = cls()
        for block in data["blocks"]:
            result.set(tuple(block["pos"]), block["state"], block.get("items"), block.get("nbt"))
        result.ports = {name: Port(tuple(pos)) for name, pos in data["ports"].items()}
        return result

    def settled(self, out_dir: Path, **options) -> "Circuit":
        """The circuit in its real resting state, read in the game. The options are those of the lab.

        Raises ``lab.NoRest`` if it has none, or if a component disappeared: a block may move, not go missing.
        """
        found, = settle_all([self], out_dir, **options)
        if isinstance(found, lab.NoRest):
            raise found
        return found

    def written(self) -> "Circuit":
        """The same circuit, all its items written as NBT without the help of the game. ``settled`` does it better."""
        result = self.moved(0, 0, 0)
        for pos, block in self.blocks.items():
            try:
                result.blocks[pos] = block.written()
            except CircuitError as e:
                raise CircuitError(f"at {pos}: {e}") from None
        return result

    def _at_rest(self, found: "Circuit") -> "Circuit | lab.NoRest":
        """The reading, with what the game does not know: ports, source modules, reserved cells, credits."""
        lost = self._lost(found)
        if lost:
            return lost
        result = Circuit()
        result.ports, result.credits = dict(self.ports), list(self.credits)
        result.blocks = {pos: block for pos, block in self.blocks.items() if block.state == AIR}
        for pos, block in found.blocks.items():
            owner = self.blocks[pos].owner if pos in self.blocks else ""
            result.blocks[pos] = replace(block, owner=owner)
        return result

    def _lost(self, found: "Circuit") -> "lab.NoRest | None":
        """The first component missing from the reading."""
        before, after = (Counter(blocks.item(block.state) for block in circuit.blocks.values())
                         for circuit in (self, found))
        lost = before - after
        # A machine saved in mid-cycle may put its shulker box away: that block is meant to become an item.
        stored = found._stored() - self._stored()
        for item in lost:
            if item and item.endswith("shulker_box"):
                lost[item] -= min(lost[item], stored[item.removeprefix("minecraft:")])
        for pos, block in sorted(self.blocks.items()):
            item, now = blocks.item(block.state), found.blocks[pos].state if pos in found.blocks else AIR
            # Without an item, like water or a piston head, it can disappear without anything being missing.
            if item and lost[item] and blocks.item(now) != item:
                return lab.NoRest({"kind": "rest", "tick": 0, "step": None, "pos": list(pos), "expected": block.state,
                                   "actual": now})
        return None

    def _stored(self) -> Counter:
        """The items stored in the containers."""
        found = Counter()
        for block in self.blocks.values():
            for _, count, name in block.stacks():
                found[name] += count
        return found


def settle_all(circuits: list[Circuit], out_dir: Path, unchecked: bool = False,
               **options) -> list[Circuit | lab.NoRest]:
    """Each circuit in its real resting state, read in the game in a single launch.

    A ``lab.NoRest`` takes the place of a circuit without a resting state: it does not bother the others. ``unchecked``
    lets through the problems that Python sees, and that the game will judge.
    """
    found = lab.settle_all([circuit.to_json(unchecked) for circuit in circuits], out_dir, **options)
    return [one if isinstance(one, lab.NoRest) else circuit._at_rest(Circuit.from_json(one))
            for circuit, one in zip(circuits, found)]


def differences(before: Circuit, after: Circuit) -> list[str]:
    """One line per cell to redo to go from one to the other, layer by layer."""
    lines = []
    for pos in sorted(before.blocks.keys() | after.blocks.keys(), key=lambda pos: (pos[1], pos[2], pos[0])):
        old, new = (None if circuit._empty(pos) else circuit.blocks[pos] for circuit in (before, after))
        changes = _changes(old, new)
        if changes:
            lines.append(f"{pos}: {changes}")
    return lines


def _changes(old: Block | None, new: Block | None) -> str:
    (was, had), (now, has) = _built(old), _built(new)
    if was != now:
        shown = ",".join(f"{key}={value}" for key, value in has.items() if value != "false")
        return f"{was} → {now}" + (f"[{shown}]" if shown else "") + (", with contents" if new and _filled(new) else "")
    changed = [f"{key} {had[key]} → {has[key]}" for key in has if had[key] != has[key]]
    if old and new and not _same_contents(old, new):
        changed.append("contents changed")
    return ", ".join([now, *changed]) if changed else ""


def _built(block: Block | None) -> tuple[str, dict[str, str]]:
    """The name of the block, and what the player chooses when placing it."""
    if block is None:
        return "empty", {}
    name, props = blocks.split(block.state)
    name = name.removeprefix("minecraft:")
    return name, {key: value for key, value in sorted(props.items()) if key not in SET_BY_GAME.get(name, ())}


def _filled(block: Block) -> dict:
    """The contents as NBT, without the counters the game keeps there."""
    tag = nbt.parse(block.nbt) if block.nbt else {}
    return {key: value for key, value in tag.items() if key not in KEPT_BY_GAME and value != []} or (
        {"Items": block.items} if block.items else {})


def _same_contents(old: Block, new: Block) -> bool:
    if old.items is not None or new.items is not None:
        return old.stacks() == new.stacks() and _components(old) == _components(new)
    return _filled(old) == _filled(new)


def _components(block: Block) -> dict:
    """What is added to the items: name, enchantments… Written in two forms, it cannot be compared and counts as changed."""
    items = nbt.parse(block.nbt).get("Items", []) if block.nbt else []
    found = {int(tag.get("Slot", 0)): tag["components"] for tag in items if tag.get("components")}
    return found | {item["slot"]: item["item"].partition("[")[2] for item in block.items or [] if "[" in item["item"]}


def changed_at_rest(before: Circuit, after: Circuit) -> list[str]:
    """The blocks and items that moved between the description and rest. Nothing is missing, but it must be said."""
    lines = []
    for pos in sorted(before.blocks.keys() | after.blocks.keys()):
        planned, found = before.blocks.get(pos), after.blocks.get(pos)
        was, now = (blocks.split(block.state)[0] if block else AIR for block in (planned, found))
        if was != now and planned and was == AIR:
            lines.append(f"at rest, {pos}, meant to stay empty, holds {found.state}")
        # Spreading water or a piston head have no item: they teach nothing.
        elif was != now and (planned or blocks.item(found.state)):
            lines.append(f"at rest, {pos} holds {found.state if found else AIR} instead of {was}")
        elif (planned.stacks() if planned else []) != (found.stacks() if found else []):
            lines.append(f"at rest, the contents of {now.removeprefix('minecraft:')} {pos} are no longer those described")
    return cited(lines)


def _normal(source: str) -> str:
    """The same contents, written as the game writes them."""
    tag = nbt.parse(source)
    if type(tag) is not dict:
        raise nbt.NbtError(f"contents are written between braces: “{source[:60]}”")
    return nbt.text(tag)
