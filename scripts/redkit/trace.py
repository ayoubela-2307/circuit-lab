"""Reading and summary of a tick-by-tick record."""
import json
from collections.abc import Iterable
from pathlib import Path


def load(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as lines:
        return parse(lines)


def parse(lines: Iterable[str]) -> list[dict]:
    return [json.loads(line) for line in lines]


def at(events: list[dict], pos=None, t: int | None = None, type: str | None = None) -> list[dict]:
    return [e for e in events
            if (pos is None or e["pos"] == list(pos))
            and (t is None or e["t"] == t)
            and (type is None or e["type"] == type)]


def summary(events: list[dict], failure: dict | None = None, limit: int = 20) -> str:
    """The difference first, then the last events that led to it."""
    lines = []
    if failure:
        where = tuple(failure["pos"]) if failure["pos"] else "?"
        lines.append(f"{failure['kind']} at tick {failure['tick']} at {where}: "
                     f"expected {failure['expected']}, got {failure['actual']}")
        events = [e for e in events if e["t"] <= failure["tick"]]
    kept = events[-limit:] if limit > 0 else []
    if len(kept) < len(events):
        lines.append(f"({len(events) - len(kept)} older events not shown)")
    for e in kept:
        details = " ".join(f"{k}={v}" for k, v in e.items() if k not in ("t", "n", "type", "pos"))
        lines.append(f"t={e['t']} n={e['n']} {e['type']} {tuple(e['pos'] or ())} {details}")
    return "\n".join(lines)
