"""The adder, register and display from the archives, joined: the sum of two numbers is read on the screen.

    python tests/chain.py    adapts and checks the modules to change, then delivers the whole into out/delivery/chain

The adder is by Aminotreal, the register by mattbatwings and the display by Penscii, in the Logical Redstone Archive:
https://github.com/mattbatwings/Logical-Redstone-Archive. Nothing of them is copied here: the modules come from the
library of this computer, where ``python tests/catalogue.py`` stores them, then checks those it is given.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

from catalogue import levers, number, press, pull, rest, row, shown, trial

from redkit import calc, deliver, library
from redkit.circuit import Circuit, settle_all

ADDER, REGISTER, DISPLAY = "adder-8-bits", "live-register", "display-8-bits"
# Adapted module: the original, and what changes.
ORIGINALS = {ADDER: "adder-16-bits", REGISTER: "register-8-bits", DISPLAY: DISPLAY}
CHANGES = {ADDER: "cut down to its 8 low bits",
           REGISTER: "without the read button or the torch that cut its outputs, it always shows its memory"}
BITS = range(8)
# The register file comes with this number in memory.
KEPT = 10


def bits(name: str) -> list[str]:
    return [f"{name}{n}" for n in BITS]


def added(a: int, b: int) -> dict:
    return {"s": a + b}


# --- The adapted modules

def changed(name: str, folder: Path) -> Circuit:
    circuit = library.load(ORIGINALS[name], folder=folder)
    if name == ADDER:
        return circuit.part((0, 0, 0), (8, 17, 5))
    circuit.remove(circuit.ports["read"].pos, (4, 2, 0))
    return circuit


def adder() -> library.Trial:
    """The sums of two 8-bit numbers, modulo 256."""
    ports = {**row("a", 8, (8, 2, 2), (0, 2, 0)), **row("b", 8, (8, 2, 5), (0, 2, 0)),
             **row("s", 8, (1, 1, 1), (0, 2, 0)), "carry": ((1, 0, 4), None)}
    made = calc.table({"a": bits("a"), "b": bits("b")}, {"s": bits("s")}, added, calc.values([8, 8]), settle=14)
    return library.Trial(ports, made.scenario, {"port": "a0", "do": "pull", "wait": 60})


def register() -> library.Trial:
    """Shows at any time what it keeps, and changes only on a write."""
    ports = {**row("d", 8, (0, 3, 3), (0, 2, 0)), **row("q", 8, (5, 3, 3), (0, 2, 0)), "write": ((2, 1, 6), None)}
    steps, kept, at = number("q", 8, KEPT, 0, 4), KEPT, 5
    for value in (165, 90, 0, 255, KEPT):
        steps += [*levers("d", 8, kept, value, at), *number("q", 8, kept, at, at + 19), press("write", at + 20),
                  *number("q", 8, value, at + 40, at + 59)]
        kept, at = value, at + 60
    return trial(ports, [*steps, rest(at, at + 60)], {"port": "write", "do": "press", "wait": 60})


def prepare(out_dir: Path, folder: Path = library.LIBRARY) -> None:
    """Stores and checks the adapted modules that are missing."""
    known = {module.name for module in library.modules(folder)}
    missing = {name: changed(name, folder) for name in CHANGES if name not in known}
    for (name, _), found in zip(missing.items(), settle_all([*missing.values()], out_dir) if missing else []):
        library.adapt(ORIGINALS[name], name, found, CHANGES[name], folder)
    trials = {ADDER: adder(), REGISTER: register()}
    wanted = {name: trials[name] for name in CHANGES
              if name in missing or next(m for m in library.modules(folder) if m.name == name).verdict != library.VALID}
    for name, report in library.verify_all(wanted, out_dir, folder).items() if wanted else ():
        print(name, report.summary(), sep="\n")


# --- L'assemblage

# For each module: the line that leads to it, and its place relative to the start of that line.
JOINTS = {"reg": ("add.s%d", "reg.d%d", (6, 0, 0)), "disp": ("reg.q%d", "disp.n%d", (4, 0, -18))}


def _part(name: str, linked: bool, folder: Path) -> Circuit:
    """A module ready to join. ``linked``: a line replaces the levers of its inputs."""
    if name == "add":
        circuit = library.load(ADDER, folder=folder)
        for n in BITS:
            circuit.side(f"s{n}", "west")
        return circuit.rotated(180)
    circuit = library.load(REGISTER if name == "reg" else DISPLAY, folder=folder)
    port, side, way = ("d", "west", (1, 0, 0)) if name == "reg" else ("n", "south", (0, 0, -1))
    if name == "reg":
        for n in BITS:
            circuit.side(f"q{n}", "east")
    for n in BITS if linked else ():
        lever = circuit.ports[f"{port}{n}"].pos
        circuit.remove(lever)
        circuit.port(f"{port}{n}", tuple(a + b for a, b in zip(lever, way)), side)
    return circuit


def assembled(names: tuple[str, ...] = ("add", "reg", "disp"), folder: Path = library.LIBRARY) -> Circuit:
    """The modules asked for, each joined to the next. Their other ports keep their names."""
    whole = Circuit()
    for rank, name in enumerate(names):
        part = _part(name, rank > 0, folder)
        if rank == 0:
            whole.add(part, name)
            continue
        source, target, gap = JOINTS[name]
        start, end = whole.ports[source % 0].pos, part.ports[target.partition(".")[2] % 0].pos
        whole.add(part, name, tuple(a + shift - b for a, shift, b in zip(start, gap, end)))
    linked = set()
    for name in names[1:]:
        source, target, _ = JOINTS[name]
        links = {source % n: target % n for n in BITS}
        whole.bus(links)
        linked |= {*links, *links.values()}
    for name in [name for name in whole.ports if name not in linked]:
        whole.expose(name, name.partition(".")[2])
    return whole.moved(*(-low for low in whole.corners()[0]))


# --- The scenarios. Measured in the lab, with the write asked 20 ticks after the levers: the memory changed 34 ticks
# after them, the screen 88.

WRITE, STORED, READ, HOLD = 20, 36, 100, 10


def _rounds(pairs: list[tuple[int, int]], seen, first: int, period: int) -> tuple[list[dict], int]:
    """Sets each pair, writes, then checks with ``seen(sum, tick)``. Ends by restoring the starting memory."""
    steps, before, at = [], (0, 0), first
    for a, b in [*pairs, (KEPT, 0)]:
        steps += [*levers("a", 8, before[0], a, at), *levers("b", 8, before[1], b, at), press("write", at + WRITE),
                  *seen((a + b) % 256, at)]
        before, at = (a, b), at + period
    # The inputs go back to zero: the memory does not move.
    return [*steps, *levers("a", 8, KEPT, 0, at), *seen(KEPT, at)], at


def stored(tried: calc.Values) -> library.Trial:
    """The adder and the register alone: each sum is in memory, and stays there."""
    period = STORED + HOLD + 1
    steps, at = _rounds(tried.listed, lambda value, at: number("q", 8, value, at + STORED, at + STORED + HOLD), 5, period)
    return trial({}, [*steps, rest(at + period, at + period + 100)])


def displayed(values: tuple[int, ...]) -> library.Trial:
    """The register and the display alone: the register still has its levers."""
    steps, before, at = [pull("signed", 5)], KEPT, 5
    for value in (*values, KEPT):
        steps += [*levers("d", 8, before, value, at), press("write", at + WRITE), *shown(value, at + READ, at + READ + HOLD)]
        before, at = value, at + READ + HOLD + 1
    return trial({}, [*steps, pull("signed", at), rest(at, at + 200)])


def table(tried: calc.Values) -> calc.Table:
    """Each sum is set, stored, then read in full on the screen, unsigned: from 0 to 255."""
    period = READ + HOLD + 1
    steps, at = _rounds(tried.listed, lambda value, at: shown(value, at + READ, at + READ + HOLD), 5, period)
    steps += [pull("signed", 5), pull("signed", at + period), rest(at + period, at + period + 200)]
    return calc.Table(trial({}, steps).scenario, tried.coverage)


SPAM = {"port": "a0", "do": "pull", "wait": 60}


def main() -> None:
    out = ROOT / "out" / "chain"
    prepare(out)
    made = table(calc.values([8, 8]))
    delivery = deliver.deliver(assembled(), made.scenario, "chain", ROOT / "out" / "delivery",
                               "8-bit adder, register and display", SPAM, coverage=made.coverage,
                               timeout_s=3600)
    print(delivery.summary())


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
