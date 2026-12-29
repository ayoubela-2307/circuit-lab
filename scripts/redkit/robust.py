"""Puts a circuit through its paces: orientations, position in the chunks, repeated cycles, commands too fast."""
from dataclasses import dataclass, field
from pathlib import Path

from redkit import lab

ROTATIONS = (0, 90, 180, 270)
CHUNK = 16
SPAM_COUNT = 20  # Even: a lever ends in its starting position.
CALM_TICKS = 40
WHERE = {"": "in a single chunk", "x": "straddling in X", "z": "straddling in Z", "xz": "straddling in X and Z"}
# What the caller chose not to try.
LEFT_OUT = NOT_REPEATED, NOT_RUSHED, NOT_ANSWERED = (
    "repeated cycles: not tested", "commands too fast: not tested",
    "response after commands too fast: not checked")


def _end(step: dict) -> int:
    return step.get("until", step.get("by", step["at"]))


def _shifted(steps: list[dict], offset: int) -> list[dict]:
    return [{**step, **{key: step[key] + offset for key in ("at", "until", "by") if key in step}}
            for step in steps]


def _start(size: int, crossing: bool) -> int:
    """Place of the corner in its chunk: a border runs through the middle of the circuit, or beside it."""
    return (CHUNK - size // 2) % CHUNK if crossing else min(2, CHUNK - size)


def _can(size: int, crossing: bool) -> bool:
    return size >= 2 if crossing else size <= CHUNK


def _placements(case: dict) -> dict[str, tuple[int, str, dict]]:
    """By id: rotation, straddling and case ready to launch."""
    width, _, depth = case["circuit"]["size"]
    result = {}
    for rotation in ROTATIONS:
        x_size, z_size = (width, depth) if rotation % 180 == 0 else (depth, width)
        for where in WHERE:
            if not (_can(x_size, "x" in where) and _can(z_size, "z" in where)):
                continue
            name = f"{case['id']}-r{rotation}" + (f"-{where}" if where else "")
            chunk = [_start(x_size, "x" in where), _start(z_size, "z" in where)]
            result[name] = (rotation, where, {**case, "id": name, "placement": {"rotation": rotation, "chunk": chunk}})
    return result


def _with_steps(case: dict, suffix: str, steps: list[dict]) -> dict:
    return {**case, "id": f"{case['id']}-{suffix}",
            "scenario": {**case["scenario"], "steps": steps, "max_ticks": max(map(_end, steps)) + 1}}


def _cycles(case: dict, count: int, rest_wait: int) -> dict:
    steps = case["scenario"]["steps"]
    last = max(map(_end, steps))
    result = []
    for cycle in range(count):
        offset = cycle * (last + rest_wait + 1)
        result += _shifted(steps, offset)
        result.append({"at": offset + last, "by": offset + last + rest_wait, "expect": "rest"})
    return _with_steps(case, "cycles", result)


def _spam(case: dict, spam: dict) -> dict:
    steps, tick = [], 5
    for i in range(SPAM_COUNT):
        steps.append({"at": tick, "do": spam["do"], "port": spam["port"]})
        tick += i % 7 + 1
    calm = steps[-1]["at"] + spam["wait"]
    steps.append({"at": calm, "until": calm + CALM_TICKS, "expect": "calm"})
    if spam.get("rest", True):
        steps.append({"at": calm + CALM_TICKS, "expect": "rest"})
        steps += _shifted(case["scenario"]["steps"], calm + CALM_TICKS + 1)
    steps += _shifted(spam.get("then", []), max(map(_end, steps)) + 1)
    return _with_steps(case, "fast", steps)


def variants(case: dict, spam: dict | None = None, cycles: int = 3, rest_wait: int = 100) -> list[dict]:
    """``spam``: {"port", "do", "wait", "rest", "then"}. ``rest`` is False for a toggle, which may end up
    elsewhere: ``then`` then gives the steps that prove it still responds."""
    result = [variant for _, _, variant in _placements(case).values()]
    if cycles and case["scenario"].get("rest", True):
        result.append(_cycles(case, cycles, rest_wait))
    if spam and case["scenario"].get("rest", True):
        result.append(_spam(case, spam))
    return result


def describe(name: str, failure: dict) -> str:
    """A failure on one line, as the lab gave it."""
    return (f"{name}: {failure['kind']} at tick {failure['tick']} at {failure['pos']}, "
            f"expected {failure['expected']}, got {failure['actual']}")


@dataclass
class Report:
    ok: bool
    failures: dict[str, dict]
    passed: list[str]
    # For each placement variant: its rotation and the way it straddles the chunks.
    placements: dict[str, tuple[int, str]]
    untested: list[str] = field(default_factory=list)

    def summary(self) -> str:
        lines = [f"{len(self.passed)} variants passed out of {len(self.passed) + len(self.failures)}"]
        good = [r for r in ROTATIONS
                if not any(name in self.failures for name, (rotation, _) in self.placements.items() if rotation == r)]
        if len(good) == len(ROTATIONS):
            lines.append("placement: 4 orientations and every tested position pass")
        elif good:
            lines.append("placement: only works at " + ", ".join(f"{r}°" for r in good))
        broken = sorted({WHERE[where] for name, (_, where) in self.placements.items() if name in self.failures})
        if broken and any(name in self.passed for name in self.placements):
            lines.append("position failures: " + ", ".join(broken))
        lines += [describe(name, failure) for name, failure in list(self.failures.items())[:5]]
        return "\n".join(lines + self.untested)


def check(case: dict, out_dir: Path, spam: dict | None = None, cycles: int = 3, rest_wait: int = 100,
          **options) -> Report:
    results = lab.run_cases(variants(case, spam, cycles, rest_wait), out_dir, **options)["cases"]
    return report(case, spam, cycles, results)


def report(case: dict, spam: dict | None, cycles: int, results: list[dict]) -> Report:
    """The report of the results of ``variants``, and of them only."""
    names = [result["id"] for result in results]
    untested = []
    if min(case["circuit"]["size"][0], case["circuit"]["size"][2]) < 2:
        untested.append("straddling two chunks: not tested on an axis where the circuit is a single block")
    if max(case["circuit"]["size"][0], case["circuit"]["size"][2]) > CHUNK:
        untested.append("in a single chunk: not tested, the circuit is wider than a chunk")
    # A single run proves the return to rest, not the repetition.
    if f"{case['id']}-cycles" not in names or cycles < 2:
        untested.append(NOT_REPEATED)
    if f"{case['id']}-fast" not in names:
        untested.append(NOT_RUSHED)
    elif not spam.get("rest", True) and not spam.get("then"):
        untested.append(NOT_ANSWERED)
    failures = {r["id"]: r["failure"] for r in results if not r["ok"]}
    return Report(not failures, failures, [r["id"] for r in results if r["ok"]],
                  {name: (rotation, where) for name, (rotation, where, _) in _placements(case).items()}, untested)
