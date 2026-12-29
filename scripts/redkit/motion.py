"""Piston machines: 2x2 door, retractable stairs and sugar cane farm, and what protects them from fast commands.

The door and the stairs are looked at from the north: their wall hides the mechanism, which is behind it. The measured
delays and the limits are in docs/redkit.md.
"""
from itertools import product

from redkit import blocks, bricks, route
from redkit.circuit import Circuit, CircuitError, near, support

SOLID, GLASS = "smooth_stone", "glass"
GUARD = "guard"
# A move lasts 5 ticks at most: no command arrives before the end of the previous one.
MOVING = 8
# At least two empty cells: even above a piston, nothing touches it.
APART = 2
FARTHEST = 16


def _wall(block: str) -> str:
    """Can this block make a wall that moves? The game is the one to say."""
    try:
        state = blocks.full(block)
    except ValueError as e:
        raise CircuitError(f"wall block: {e}") from None
    if blocks.split(state)[0] not in blocks.named("walls"):
        raise CircuitError(f"wall block: {state} will not do; it takes a full, opaque block that a piston "
                           "pushes and pulls, and that does not fall, stick or react to power")
    return state


def _at_origin(circuit: Circuit) -> Circuit:
    return circuit.moved(*(-low for low in circuit.corners()[0]))


def guarded(machine: Circuit, port: str, ticks: int) -> Circuit:
    """The machine behind a debouncer: ``port`` never changes twice in less than ``ticks`` any more.

    The only input becomes ``command``. The levers and buttons placed on the port are removed: they would bypass the
    protection. The given machine stays intact, and its authors stay credited.
    """
    guard, bare = bricks.debounce(ticks), machine.moved(0, 0, 0)
    entry = bare._side_port(port).pos
    bare.remove(*(pos for pos, block in machine.blocks.items() if _commands(pos, block.state, entry)))
    bare.credits = [f"{credit}, modified: behind a debouncer of {ticks} ticks" for credit in machine.credits]
    route.check_input(bare, port)
    if len(guard.blocks) == 2:  # A single repeater: it touches the port, like the end of a line, and stands on glass.
        ground = near(guard.ports["in"].pos, "down")
        guard.remove(ground)
        guard.set(ground, GLASS)
        return _guarded(bare, port, guard, 0)
    taken = {tuple(map(sum, zip(pos, step))) for pos in bare.blocks
             for step in product(range(-APART, APART + 1), repeat=3)}
    for gap in range(APART, FARTHEST + 1):
        try:
            return _guarded(bare, port, guard, gap, taken)
        except CircuitError as e:
            refusal = e
    raise CircuitError(f"no room for a debouncer in front of {port}, up to {FARTHEST} cells; at the farthest: {refusal}")


def _commands(pos, state: str, entry) -> bool:
    name = blocks.split(state)[0]
    return name.endswith(("lever", "_button")) and near(pos, support(state)) == entry


def _guarded(bare: Circuit, port: str, guard: Circuit, gap: int, taken=frozenset()) -> Circuit:
    whole = bare.moved(0, 0, 0)
    whole.attach(guard, "out", port, GUARD, gap)
    if gap:
        if close := next((pos for pos, block in whole.blocks.items() if block.owner == GUARD and pos in taken), None):
            raise CircuitError(f"it would touch the machine at {close}")
        whole.link(f"{GUARD}.out", port)
    del whole.ports[port], whole.ports[f"{GUARD}.out"]
    whole.expose(f"{GUARD}.in", "command")
    return _at_origin(whole)


def door(block: str = SOLID) -> Circuit:
    """A door two blocks by two, closed as long as ``command`` is off. Ports command, passage-<x>-<y>."""
    wall, c = _wall(block), Circuit()
    way = [(x, y) for x in (4, 5) for y in (1, 2)]
    for x, y in product(range(2, 8), range(5)):
        if (x, y) not in way:
            c.set((x, y, 0), wall)
    for x, y in way:
        c.set((x, y, 1), wall)
        c.port(f"passage-{x - 3}-{y}", (x, y, 1))
    # The floor and ceiling of the passage, and its sides behind the door: once open, it shows nothing of the mechanism.
    for x in (4, 5):
        for y, z in ((0, 1), (3, 1), (3, 2)):
            c.set((x, y, z), wall)
    for y in (1, 2):
        for piston, head, facing in ((2, 3, "east"), (7, 6, "west")):
            c.set((piston, y, 1), f"sticky_piston[extended=true,facing={facing}]")
            c.set((head, y, 1), f"piston_head[type=sticky,facing={facing}]")
            c.set((head, y, 2), wall)
    # On each side, the wire drives the top piston, and the block below it the bottom one. It steps over the passage.
    line = [(2, 2, 2), (2, 2, 3), (3, 3, 3), (4, 4, 3), (5, 4, 3), (6, 3, 3), (7, 2, 3), (7, 2, 2)]
    for n, (x, y, z) in enumerate(line):
        c.set((x, y - 1, z), SOLID)
        c.set((x, y, z), f"redstone_wire[power={15 - abs(n - 3)}]")
    c.set((4, 4, 4), "redstone_wall_torch[facing=north]")
    c.set((4, 4, 5), SOLID)
    c.port("command", (4, 4, 5), "south")
    return guarded(c, "command", MOVING)


def stairs(steps: int, block: str = SOLID) -> Circuit:
    """Steps that come out of the wall when ``command`` is powered. From 1 to 12. Ports command, step-<n>."""
    bricks.check("number of steps", steps, 1, 12, 1)
    wall, c = _wall(block), Circuit()
    for x, y in product(range(steps + 1), range(1, steps + 2)):
        c.set((x, y, 1), wall)
    for n in range(1, steps + 1):
        for up in range(3):  # The step once out, and the room to climb on it.
            c.set((n, n + up, 0), "air")
        c.port(f"step-{n}", (n, n, 0))
        c.set((n, n, 2), "sticky_piston[facing=north]")
        c.set((n, n, 3), SOLID)
        c.set((n, n + 1, 3), "redstone_wire")
    c.port("command", (1, 2, 3), "west")
    return guarded(c, "command", MOVING)


def cane(width: int) -> Circuit:
    """A row of sugar canes, all cut at the second block as soon as one has three. From 1 to 8.

    Ports cane-<n>, their feet, and ``harvest``: the harvest goes into the container placed in front of it.
    """
    bricks.check("number of canes", width, 1, 8, 1)
    c, end = Circuit(), width + 3
    for x in range(1, end):
        c.set((x, 0, 2), "hopper[facing=west]")
        # Lower than a full block: the hopper sucks up what falls on it.
        c.set((x, 1, 2), "mud")
        c.set((x, 5, 2), GLASS)
        for y in (2, 3, 4):
            c.set((x, y, 3), GLASS)
        # At each end, a cell without cane: the item pushed by the piston falls there, instead of going through the wall.
        plant = 1 < x < end - 1
        c.set((x, 2, 1), GLASS)
        c.set((x, 3, 1), "piston[facing=south]" if plant else GLASS)
        c.set((x, 4, 1), "observer[facing=south]" if plant else GLASS)
        if plant:
            # The water is inside a grate: nothing falls into it.
            c.set((x, 1, 3), "waxed_copper_grate[waterlogged=true]")
            c.set((x, 2, 2), "sugar_cane")
            c.port(f"cane-{x - 1}", (x, 2, 2))
            c.set((x, 3, 0), SOLID)
            c.set((x, 4, 0), "redstone_wire")
    for x, y in product((0, end), (2, 3, 4)):
        c.set((x, y, 2), GLASS)
    c.port("harvest", (1, 0, 2), "west")
    return c
