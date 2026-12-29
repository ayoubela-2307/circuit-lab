"""Tries out a circuit that computes: which values, which expected results, and what the trial really covers."""
import random
from itertools import product
from typing import NamedTuple

FIRST_TICK, REST_WAIT = 5, 200
MAX_TICKS, MAX_EDGES = 1_000_000, 100_000


class CalcError(ValueError):
    """The requested trial is impossible, or the numbers are badly described."""


class Values(NamedTuple):
    """The input combinations to try, and the sentence that says what they cover."""
    listed: list[tuple[int, ...]]
    coverage: str


class Table(NamedTuple):
    scenario: dict
    coverage: str


def _spaced(number: int) -> str:
    return f"{number:,}"


def _coverage(count: int, widths: list[int], why: str = "") -> str:
    total = 2 ** sum(widths)
    if count == total:
        return f"all {_spaced(total)} combinations"
    return f"{_spaced(count)} combinations out of {_spaced(total)}" + (f": {why}" if why else "")


def _edges(width: int) -> list[int]:
    """0, 1, the maximum, and every other bit both ways."""
    odd, even = (sum(1 << n for n in range(first, width, 2)) for first in (0, 1))
    return list(dict.fromkeys((0, 1, 2 ** width - 1, odd, even)))


def values(widths: list[int], limit: int = 1024, draws: int = 32, seed: int = 1) -> Values:
    """Everything, up to ``limit`` combinations. Beyond, the edge cases crossed, then ``draws`` new random draws.

    ``widths``: the number of bits of each input.
    """
    if not widths or min(widths) < 1:
        raise CalcError("no input" if not widths else f"an input of {min(widths)} bits carries no value")
    total = 2 ** sum(widths)
    if total <= limit:
        return Values(list(product(*(range(2 ** width) for width in widths))), _coverage(total, widths))
    if 5 ** len(widths) > MAX_EDGES:
        raise CalcError(f"{len(widths)} inputs: too many edge cases to cross, try fewer at a time")
    listed = dict.fromkeys(product(*map(_edges, widths)))
    dice, wanted = random.Random(seed), min(total, len(listed) + draws)
    while len(listed) < wanted:
        listed[tuple(dice.randrange(2 ** width) for width in widths)] = None
    why = "edge cases" + (f" and {draws} random draws, seed {seed}" if draws else "")
    return Values(list(listed), _coverage(len(listed), widths, why))


def _checked(numbers: dict[str, list[str]], seen: set[str]) -> None:
    for name, ports in numbers.items():
        if not ports:
            raise CalcError(f"{name}: 0 bits")
        for port in ports:
            if port in seen:
                raise CalcError(f"port {port} is used twice")
            seen.add(port)


def _expected(function, given: dict[str, int], outputs: dict[str, list[str]]) -> dict[str, int]:
    found = function(**given)
    if set(found) != set(outputs):
        raise CalcError(f"the function returns {', '.join(found) or 'nothing'}, expected: {', '.join(outputs)}")
    return {name: value % 2 ** len(outputs[name]) for name, value in found.items()}


def table(inputs: dict[str, list[str]], outputs: dict[str, list[str]], function, tried: Values, settle: int,
          hold: int = 20, block: str | None = None, reads: str = "lit") -> Table:
    """The scenario that sets each value, then expects the result from ``settle`` to ``settle + hold`` ticks later.

    ``inputs`` and ``outputs``: name of the number, then its ports, from the lowest bit to the highest. ``function``
    receives the inputs by name and returns the outputs the same way. An input is a lever; with ``block``, an empty
    cell where this block is placed, then removed. ``reads`` is the property read on each output port.
    """
    if not outputs:
        raise CalcError("no output to check")
    seen: set[str] = set()
    _checked(inputs, seen)
    _checked(outputs, seen)
    if not tried.listed:
        raise CalcError("no value to try")
    steps, at, before = [], FIRST_TICK, dict.fromkeys(inputs, 0)
    end = at + (len(tried.listed)) * (settle + hold + 1) + settle + REST_WAIT
    if end >= MAX_TICKS:
        raise CalcError(f"{_spaced(end)} ticks, over {_spaced(MAX_TICKS)}: try fewer values")
    for combination in tried.listed:
        given = _named(combination, inputs)
        steps += _changes(inputs, before, given, at, block)
        for name, value in _expected(function, given, outputs).items():
            steps += [{"at": at + settle, "until": at + settle + hold, "expect": "state", "port": port,
                       "props": {reads: "true" if value >> n & 1 else "false"}} for n, port in enumerate(outputs[name])]
        at, before = at + settle + hold + 1, given
    steps += _changes(inputs, before, dict.fromkeys(inputs, 0), at, block)
    steps.append({"at": at, "by": end, "expect": "rest"})
    # Counted again on the scenario: a list may repeat itself, have been shortened, or chosen for other widths.
    count, widths = len(set(tried.listed)), [len(ports) for ports in inputs.values()]
    exact = tried.coverage == _coverage(count, widths, tried.coverage.partition(": ")[2])
    return Table({"max_ticks": end + 1, "steps": steps}, tried.coverage if exact else _coverage(count, widths))


def _named(combination: tuple[int, ...], inputs: dict[str, list[str]]) -> dict[str, int]:
    if len(combination) != len(inputs):
        raise CalcError(f"{combination}: {len(inputs)} inputs expected")
    for value, (name, ports) in zip(combination, inputs.items()):
        if not 0 <= value < 2 ** len(ports):
            raise CalcError(f"{name} = {value} does not fit in {len(ports)} bits")
    return dict(zip(inputs, combination))


def _changes(inputs: dict[str, list[str]], before: dict[str, int], after: dict[str, int], at: int,
             block: str | None) -> list[dict]:
    """The levers to flip, or the blocks to place and remove."""
    steps = []
    for name, ports in inputs.items():
        for n, port in enumerate(ports):
            if (before[name] ^ after[name]) >> n & 1:
                on = after[name] >> n & 1
                steps.append({"at": at, "do": "pull", "port": port} if block is None else
                             {"at": at, "do": "set", "port": port, "state": block} if on else
                             {"at": at, "do": "remove", "port": port})
    return steps
