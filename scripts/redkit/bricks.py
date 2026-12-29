"""Logic and timing bricks, to be set and connected.

Each brick is a single layer on its own floor. Its inputs are on the west and its output on the east, each on a
component that gives 15, alone in its column with the other ports. Durations are in game ticks. The measured delays
and the limits are in docs/redkit.md.
"""
from itertools import pairwise

from redkit.circuit import Circuit, CircuitError

GROUND = "stone"
# One letter per block. A repeater goes where its drawing points, a torch hangs on the block behind it.
PARTS = {">": "repeater[facing=west]", "<": "repeater[facing=east]", "^": "repeater[facing=south]",
         "2": "repeater[facing=west,delay=2]", "4": "repeater[facing=west,delay=4]", "+": "redstone_wire",
         "#": "stone", "i": "redstone_wall_torch[facing=east]", "!": "redstone_wall_torch[facing=west]",
         "o": "waxed_copper_bulb", "=": "comparator[facing=west]", "-": "comparator[facing=west,mode=subtract]"}
FACING = {(1, 0): "west", (-1, 0): "east", (0, 1): "north", (0, -1): "south"}
LONGEST = 8  # The longest delay of one repeater.

# A torch inverts what its block receives. Two wires that touch the same block make an “or” without mixing.
GATES = {
    "not": [">#i>"],
    "and": [">#i+  ",
           "   +  ",
           "   #i>",
           "   +  ",
           ">#i+  "],
    "or": [">+ ",
           " +>",
           ">+ "],
    "nand": [">#i+ ",
               "   +>",
               ">#i+ "],
    "nor": [">+  ",
               " +  ",
               " #i>",
               " +  ",
               ">+  "],
    # a without b, or b without a. The repeaters in the middle delay a and b as much as the torch that compares them:
    # when both change together, the output does not flicker.
    "xor": [">+>+#i+ ",
                    " +  + + ",
                    " #i++ +>",
                    " +  + + ",
                    ">+>+#i+ "]}


def _put(circuit: Circuit, x: int, z: int, state: str) -> None:
    circuit.set((x, 0, z), GROUND)
    circuit.set((x, 1, z), state)


def _drawn(rows: list[str]) -> Circuit:
    """A layer drawn as seen from above, north at the top."""
    circuit = Circuit()
    for z, row in enumerate(rows):
        for x, letter in enumerate(row):
            if letter != " ":
                _put(circuit, x, z, PARTS[letter])
    return circuit


def _with_ports(circuit: Circuit, out: tuple[int, int], **inputs: int) -> Circuit:
    """``inputs``: the row of each input. ``out``: the cell of the output."""
    for name, z in inputs.items():
        circuit.port(name, (0, 1, z), "west")
    circuit.port("out", (out[0], 1, out[1]), "east")
    return circuit


def check(what: str, value: int, low: int, high: int, step: int) -> None:
    if type(value) is not int or value not in range(low, high + 1, step):
        raise CircuitError(f"impossible {what}: {value!r}; possible: from {low} to {high}, in steps of {step}")


def _split(ticks: int) -> list[int]:
    """The repeaters that make this delay."""
    return [LONGEST] * (ticks // LONGEST) + ([ticks % LONGEST] if ticks % LONGEST else [])


def _eastward(ticks: int) -> str:
    """A repeater towards the output."""
    return f"repeater[facing=west,delay={ticks // 2}]"


def _line(circuit: Circuit, path: list[tuple[int, int]], ticks: int) -> None:
    """Joins the two ends of ``path``, already placed, in ``ticks``: repeaters near the arrival, wire elsewhere."""
    delays = _split(ticks)
    for before, cell, after in reversed(list(zip(path, path[1:], path[2:]))):
        way = tuple(b - a for a, b in zip(cell, after))
        straight = way == tuple(b - a for a, b in zip(before, cell))
        _put(circuit, *cell, f"repeater[facing={FACING[way]},delay={delays.pop() // 2}]" if straight and delays
             else "redstone_wire")


def _path(*corners: tuple[int, int]) -> list[tuple[int, int]]:
    """Every cell from one corner to the next."""
    cells = [corners[0]]
    for (x, z), (to_x, to_z) in pairwise(corners):
        length = max(abs(to_x - x), abs(to_z - z))
        cells += [(x + (to_x - x) * n // length, z + (to_z - z) * n // length) for n in range(1, length + 1)]
    return cells


def gate(kind: str) -> Circuit:
    """A logic gate: “not”, “and”, “or”, “nand”, “nor” or “xor”. Ports a, b, out."""
    if kind not in GATES:
        raise CircuitError(f"unknown gate: {kind!r}; possible: {', '.join(GATES)}")
    rows = GATES[kind]
    inputs = [z for z, row in enumerate(rows) if row[0] == ">"]
    out = next((len(row) - 1, z) for z, row in enumerate(rows) if row[-1] == ">")
    return _with_ports(_drawn(rows), out, **dict(zip("ab", inputs)))


def toggle() -> Circuit:
    """The output changes at each start of a pulse, after at least 4 ticks without power. Ports in, out."""
    return _with_ports(_drawn([">o="]), (2, 0), **{"in": 0})


def clock(period: int) -> Circuit:
    """Beats as long as ``run`` is powered, on for half of the time. From 8 to 400 ticks, in steps of 4."""
    check("period", period, 8, 400, 4)
    circuit = _drawn([">-+>"])
    # The comparator turns off when its own output comes back to its side, after half a period.
    loop = period // 2 - 2
    depth = (len(_split(loop)) + 1) // 2 + 1
    _line(circuit, _path((2, 0), (2, depth), (1, depth), (1, 0)), loop)
    return _with_ports(circuit, (3, 0), run=0)


def extend(ticks: int) -> Circuit:
    """The output turns off ``ticks`` after the end of the input, restarted by each pulse. From 2 to 80, in steps of 2.

    It also turns on late: between two pulses, a pause longer than ``ticks`` minus that delay leaves a gap. Up to
    6 ticks, both delays are equal: the pulse is shifted, not extended.
    """
    check("duration", ticks, 2, 80, 2)
    if ticks <= 6:
        return _with_ports(_drawn([">" * (ticks // 2)]), (ticks // 2 - 1, 0), **{"in": 0})
    # At each stage, the signal and its late copy add up: the delay can double without leaving a gap.
    # The copy may turn on in the tick when the signal turns off, but just after it. The repeater that reads them then
    # notes a turn-off. It does not count if it delays no more than the copy: when its turn comes, it finds power again.
    stages = next(n for n in range(1, 9) if 2 * n + 2 ** (n + 1) + 2 >= ticks)
    left, shortest, before, x, circuit = ticks - 4 - 2 * stages, 2, 2, 1, _drawn([">+", " +"])
    for _ in range(stages):
        more = min(left, shortest)
        first = min(more, before)
        copy = [*_split(first), *_split(more - first), 2] if more else []
        end = x + max(len(copy), 1) + 1
        _put(circuit, x + 1, 0, PARTS[">"])
        for cell in range(x + 2, end + 1):
            _put(circuit, cell, 0, PARTS["+"])
        for cell, delay in enumerate(copy, x + 1):
            _put(circuit, cell, 1, _eastward(delay))
        _put(circuit, end, 1, PARTS["+"])
        left, shortest, before, x = left - more, shortest + more, more, end
    _put(circuit, x + 1, 0, PARTS[">"])
    return _with_ports(circuit, (x + 1, 0), **{"in": 0})


def shorten(ticks: int) -> Circuit:
    """A pulse of ``ticks`` at each start of the input: 2, 4, 6 or 8.

    After each input, it needs a pause of at least ``ticks`` + 6, otherwise the next pulse is cut short or lost.
    """
    check("duration", ticks, 2, 8, 2)
    circuit = _drawn([" ++->",
                      "2+ + "])
    # For 2 ticks, a comparator: it runs after the one at the top, which therefore has time to turn on.
    _put(circuit, 2, 1, PARTS["="] if ticks == 2 else _eastward(ticks))
    return _with_ports(circuit, (4, 0), **{"in": 1})


def debounce(ticks: int) -> Circuit:
    """The output follows the input, but never changes twice in less than ``ticks``. From 2 to 80, in steps of 2."""
    check("duration", ticks, 2, 80, 2)
    if ticks <= LONGEST:  # A repeater keeps each state at least as long as its delay.
        circuit = Circuit()
        _put(circuit, 0, 0, _eastward(ticks))
        return _with_ports(circuit, (0, 0), **{"in": 0})
    circuit = _drawn([">4+++++++>",
                      " ^    + ",
                      " +!#+<+ ",
                      " + +  + ",
                      " + ++!# ",
                      " + +  + ",
                      " +!#+<+ "])
    # The repeater at the top is locked as long as the output differs from its late copy. The lock comes 6 ticks
    # after a change, and the next one is only possible 8 ticks after it starts. Below a delay of 10 ticks,
    # a change asked for before the lock would go through after it.
    late = max(ticks - 14, 10)
    count = len(_split(late))
    # Straight to the arrival, or by a lower row if it takes more than six repeaters.
    depth = 6 if count <= 6 else (count + 8) // 2
    _line(circuit, _path((8, 0), (8, depth), (6, depth), *([(6, 6)] if depth > 6 else [])), late)
    return _with_ports(circuit, (9, 0), **{"in": 0})
