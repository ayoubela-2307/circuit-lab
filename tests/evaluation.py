"""The trial of the skill: each file returned by an agent is read, placed in the game, then put through the scenario of its
request.

The eight scenarios were written from what each player says they will check, before reading any answer. Only the
positions, and what the player leaves open, come from the answer.
"""
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from redkit import blocks, calc, lab, nbt, robust
from redkit.circuit import Circuit, settle_all, support
from redkit.convert import convert

Pos = tuple[int, int, int]

SECOND = 20
# A player who pulls a lever then presses a button takes one second between the two.
HAND = SECOND
# Nobody has that many items: the lab then answers how many it sees.
COUNT_ME = 1_000_000
SLOTS = {"hopper": 5, "dropper": 9, "dispenser": 9, "crafter": 9}


@dataclass
class Count:
    """Gestures, then containers whose items are counted at tick ``at``. ``faults`` reads these numbers."""
    steps: list[dict]
    at: int
    reads: dict[str, tuple[str, str]]
    faults: Callable[[dict[str, int]], list[str]]


@dataclass
class Request:
    """What a request demands of a file.

    ``scenarios``: each list holds possible endings, at least one of which must succeed. ``faults``: what can be seen
    without the game. ``labels``: port, and the word expected on a sign close by.
    """
    ports: dict[str, Pos]
    scenarios: list[list[dict]] = field(default_factory=list)
    counts: list[Count] = field(default_factory=list)
    size: tuple[int, int, int] | None = None
    labels: dict[str, str] = field(default_factory=dict)
    faults: list[str] = field(default_factory=list)


@dataclass
class Verdict:
    ok: bool
    lines: list[str]

    def summary(self) -> str:
        return "\n".join(["PASS" if self.ok else "FAIL", *self.lines])


# --- What the player does and looks at

def act(at: int, do: str, port: str, **more) -> dict:
    return {"at": at, "do": do, "port": port, **more}


def lit(at: int, until: int, port: str, on: bool) -> dict:
    return {"at": at, "until": until, "expect": "state", "port": port, "props": {"lit": "true" if on else "false"}}


def block(at: int, until: int, port: str, name: str) -> dict:
    return {"at": at, "until": until, "expect": "block", "port": port, "is": name}


def scenario(steps: list[dict]) -> dict:
    return {"max_ticks": max(step.get("until", step.get("by", step["at"])) for step in steps) + 2, "steps": steps}


# --- The eight requests. They were asked in French, and so were the signs: the words looked for on them are too.

def bridge(castle: Pos, face: Pos, ditch: list[Pos], bridge: dict[Pos, str], spring: int = 20) -> Request:
    """1. ``ditch``: all its cells. ``bridge``: its eight cells, and the block expected in each.

    ``spring``: ticks this button stays down, 20 for stone and 30 for wood.
    """
    ditch = {f"ditch-{n}": tuple(pos) for n, pos in enumerate(ditch)}
    deck = {f"bridge-{n}": tuple(pos) for n, pos in enumerate(bridge)}
    names = dict(zip(deck, bridge.values()))
    faults = []
    if len({y for _, y, _ in deck.values()}) != 1 or sorted(len({pos[axis] for pos in deck.values()}) for axis in (0, 2)) != [2, 4]:
        faults.append("the bridge is not 4 by 2 at a single height")
    if not set(deck.values()) <= set(ditch.values()) or len(ditch) < 32:
        faults.append("the given cells do not make a ditch of 4 by 4, 2 wide")
    empty = lambda at, until: [block(at, until, name, "air") for name in ditch]
    whole = lambda at, until: [block(at, until, name, names[name]) for name in deck]
    limit = 3 * SECOND
    steps = [*empty(0, 4), act(5, "press", "castle"), *whole(5 + limit, 5 + limit + 10 * SECOND)]
    at = 5 + limit + 10 * SECOND + 1
    steps += [act(at, "press", "face"), *empty(at + limit, at + limit + 10)]
    at += limit + 11
    steps += [act(at, "press", "face"), *whole(at + limit, at + limit + 10)]
    at += limit + 11
    steps += [act(at, "press", "castle"), *empty(at + limit, at + limit + 10)]
    at += limit + 11
    steps += [act(at + n * (spring + 1), "press", "castle") for n in range(5)]
    at += 4 * (spring + 1) + 5 * SECOND
    ends = [[*first(at, at + 10), act(at + 11, "press", "castle"), *then(at + 11 + limit, at + 21 + limit)]
            for first, then in ((whole, empty), (empty, whole))]
    return Request({"castle": castle, "face": face, **ditch, **deck}, [[scenario(steps + end) for end in ends]], faults=faults)


def sorter(arrival: Pos, coal: Pos, iron: Pos, redstone: Pos, misc: Pos, circuit: Circuit, coal_chest: list[Pos],
           coal_hopper: list[Pos]) -> Request:
    """2. ``coal_chest``: its one or two cells. ``coal_hopper``: the cells that empty into it, to be filled too."""
    ports = {"arrival": arrival, "coal": coal, "iron": iron, "redstone": redstone, "misc": misc}
    goods = {"coal": "coal", "iron": "raw_iron", "redstone": "redstone"}
    load = {"coal": 10, "raw_iron": 10, "redstone": 10, "cobblestone": 10, "iron_pickaxe[damage=50]": 1}
    everywhere = {f"{item.partition('[')[0]} in {port}": (port, item) for port in ports for item in load}

    def first(seen: dict[str, int]) -> list[str]:
        faults, wanted = [], {("coal", "coal"), ("iron", "raw_iron"), ("redstone", "redstone"),
                              ("misc", "cobblestone"), ("misc", "iron_pickaxe[damage=50]")}
        lost = sum(load.values()) - sum(seen[name] for name, where in everywhere.items() if where in wanted)
        if lost > 2:
            faults.append(f"{lost} items are not in their chest, more than 2")
        return faults + [f"{count} {name}" for name, count in seen.items() if count and everywhere[name] not in wanted]

    full = [act(5, "insert", "coal", item="coal", count=room(circuit, coal_chest, "coal"))]
    for n, pos in enumerate(coal_hopper):
        ports[f"hopper-{n}"] = tuple(pos)
        free = room(circuit, [pos], "coal")
        full += [act(5, "insert", f"hopper-{n}", item="coal", count=free)] if free else []

    def second(seen: dict[str, int]) -> list[str]:
        faults = [] if seen["iron in the right place"] >= 8 else [f"{seen['iron in the right place']} raw iron out of 10 in their chest"]
        faults += [] if seen["extra coal"] else ["no coal among the rest"]
        return faults + [f"{seen[name]} {name}" for name in ("coal with the iron", "coal with the redstone") if seen[name]]

    start = 5 + SECOND
    counts = [
        Count([act(5, "insert", "arrival", item=item, count=count) for item, count in load.items()], 5 + 45 * SECOND, everywhere, first),
        Count([*full, act(start, "insert", "arrival", item="coal", count=64), act(start, "insert", "arrival", item="raw_iron", count=10)],
              start + 50 * SECOND, {"iron in the right place": ("iron", "raw_iron"), "extra coal": ("misc", "coal"),
                                    "coal with the iron": ("iron", "coal"), "coal with the redstone": ("redstone", "coal")}, second)]
    faults = [f"chest {name} does not open: {circuit.blocks[above].state} on top" for name in ("arrival", *goods, "misc")
              if (above := tuple(map(sum, zip(ports[name], (0, 1, 0))))) in circuit.blocks
              and blocks.split(circuit.blocks[ports[name]].state)[0] != "minecraft:barrel"
              and blocks.split(circuit.blocks[above].state)[0] in blocks.named("conductors")]
    return Request(ports, counts=counts, faults=faults,
                   labels={"arrival": "", "coal": "charbon", "iron": "fer", "redstone": "redstone", "misc": "divers"})


def bamboo(feet: list[Pos], chest: Pos, circuit: Circuit) -> Request:
    """3. ``feet``: the eight bottom cells."""
    ports, steps, at = {"chest": chest}, [{"at": 0, "until": 99, "expect": "calm"}], 100
    faults = [] if len(set(map(tuple, feet))) == 8 else ["there are not eight feet"]
    for n, (x, y, z) in enumerate(feet):
        ports.update({f"foot-{n}": (x, y, z), f"two-{n}": (x, y + 1, z), f"three-{n}": (x, y + 2, z)})
        kinds = [blocks.split(circuit.blocks[pos].state)[0].partition(":")[2] if (pos := (x, y + up, z)) in circuit.blocks else "air" for up in range(3)]
        if kinds[0] not in ("bamboo", "bamboo_sapling") or "bamboo" in kinds[1:]:
            faults.append(f"foot {n} is not a bamboo one block high: {kinds}")
        steps += [act(at, "set", f"two-{n}", state="bamboo"), block(at + 1, at + 2 * SECOND - 1, f"two-{n}", "bamboo")]
        at += 2 * SECOND
        steps += [act(at, "set", f"three-{n}", state="bamboo")]
        steps += [{"at": at + 1, "by": at + 2 * SECOND, "expect": "block", "port": f"{part}-{n}", "is": "air"} for part in ("two", "three")]
        steps.append(block(at, at + 3 * SECOND, f"foot-{n}", "bamboo"))
        at += 3 * SECOND + 1
    end = at + 30 * SECOND
    steps += [block(at, end, f"foot-{n}", "bamboo") for n in range(len(feet))]
    enough = lambda seen: [] if seen["bamboo"] >= 14 else [f"{seen['bamboo']} bamboo out of 16 in the chest"]
    return Request(ports, [[scenario(steps)]], [Count(steps, end, {"bamboo": ("chest", "bamboo")}, enough)],
                   size=(12, 10_000, 7), faults=faults)


def multiplier(a2: Pos, a1: Pos, b2: Pos, b1: Pos, l8: Pos, l4: Pos, l2: Pos, l1: Pos) -> Request:
    """4. The player's six examples, then the sixteen combinations. Two seconds to answer, ten seconds without flicker."""
    pairs = [(2, 3), (3, 2), (3, 3), (2, 2), (1, 3), (3, 0), *((a, b) for a in range(4) for b in range(4))]
    table = calc.table({"a": ["a1", "a2"], "b": ["b1", "b2"]}, {"product": ["l1", "l2", "l4", "l8"]},
                       lambda a, b: {"product": a * b}, calc.Values(pairs, "all 16 combinations"), 2 * SECOND, 10 * SECOND)
    ports = {"a2": a2, "a1": a1, "b2": b2, "b1": b1, "l8": l8, "l4": l4, "l2": l2, "l1": l1}
    dark = [lit(0, 4, name, False) for name in ("l8", "l4", "l2", "l1")]
    return Request(ports, [[{**table.scenario, "steps": [*dark, *table.scenario["steps"]]}]], size=(12, 6, 12),
                   labels={name: name[1] for name in ports})


def counter(plus: Pos = (0, 2, 4), minus: Pos = (0, 2, 1), number: Pos = (4, 1, 2)) -> Request:
    """5. One press every two seconds. Starts at 4, up to 14 and one too many, down to 0 and one too many, then 1."""
    steps, value, at = [], 4, 5
    for change in [1] * 11 + [-1] * 15 + [1]:
        value = min(14, max(0, value + change))
        wait = 7 * SECOND if at == 5 else 2 * SECOND
        steps.append(act(at, "press", "plus" if change > 0 else "minus"))
        steps.append({"at": at + (2 * SECOND if at == 5 else 30), "until": at + wait - 1, "expect": "state", "port": "number",
                      "props": {"power": str(value)}})
        at += wait
    return Request({"plus": plus, "minus": minus, "number": number}, [[scenario(steps)]])


def divider(lever: Pos = (8, 5, 0), left: Pos = (0, 1, 0), right: Pos = (7, 1, 0), circuit: Circuit | None = None) -> Request:
    """6. Twenty pulls of the lever, one every two seconds."""
    steps, at = [lit(0, 4, "left", False), lit(0, 4, "right", True)], 5
    for count in range(1, 21):
        steps += [act(at, "pull", "lever"), lit(at + 30, at + 39, "left", count % 10 == 5), lit(at + 30, at + 39, "right", count % 10 == 0)]
        at += 2 * SECOND
    thick = circuit is not None and 1 not in (circuit.size[0], circuit.size[2])
    return Request({"lever": lever, "left": left, "right": right}, [[scenario(steps)]],
                   faults=["the machine is more than one block thick"] if thick else [])


def mystery(l8: Pos, l4: Pos, l2: Pos, l1: Pos, hide: Pos, guess: Pos, small: Pos, big: Pos, won: Pos,
            guesses: list[Pos]) -> Request:
    """7. Three seconds after a press, the lamps are right. They no longer change until the next one, levers included."""
    ports = {"l8": l8, "l4": l4, "l2": l2, "l1": l1, "hide": hide, "guess": guess, "small": small, "big": big,
             "won": won, **{f"guess-{n}": pos for n, pos in enumerate(guesses, 1)}}
    steps, now, at, hidden, tries, answer = [], 0, 5, 0, 0, None

    def shown(start: int, until: int) -> None:
        steps.extend(lit(start, until, name, name == answer) for name in ("small", "big", "won"))
        steps.extend(lit(start, until, f"guess-{n}", n <= tries) for n in range(1, len(guesses) + 1))

    def levers(value: int) -> None:
        nonlocal now, at
        steps.extend(act(at, "pull", f"l{bit}") for bit in (8, 4, 2, 1) if (value ^ now) & bit)
        now, at = value, at + HAND

    shown(0, 4)
    # Each line: the number set on the levers, the button, then the number set one second after the press.
    rounds = [(9, "hide", 0), (5, "guess", 5), (12, "guess", 12), (9, "guess", 9), (8, "hide", 8), (7, "guess", 7),
              (8, "guess", 8), (0, "hide", 0), (1, "guess", 1), (0, "guess", 0)]
    for value, button, after in rounds:
        # Move the levers, wait two seconds: nothing changes.
        shown(at, at + 2 * SECOND - 1)
        pressed = at + 2 * SECOND
        levers(value)
        steps.append(act(pressed, "press", button))
        at = pressed + HAND
        levers(after)
        if button == "hide":
            hidden, tries, answer = value, 0, None
        else:
            tries, answer = min(tries + 1, len(guesses)), "won" if value == hidden else "small" if value < hidden else "big"
        at = pressed + 3 * SECOND
        shown(at, at + SECOND)
        at += SECOND + 1
    # Four more guesses, one every three seconds: the row fills up, then stays full.
    for _ in range(4):
        steps.append(act(at, "press", "guess"))
        tries = min(tries + 1, len(guesses))
        at += 3 * SECOND
        shown(at - 1, at)
        at += 1
    shown(at, at + 5 * SECOND)
    labels = {**{name: name[1] for name in ("l8", "l4", "l2", "l1")}, "hide": "cacher", "guess": "essayer", "small": "petit",
              "big": "grand", "won": "gagn"}
    return Request(ports, [[scenario(steps)]], size=(20, 8, 20), labels=labels, faults=[] if len(guesses) == 5 else ["there are not five guess lamps"])


def rockets(cane: Pos, powder: Pos, lamp: Pos, button: Pos, barrel: Pos) -> Request:
    """8. The barrel is not emptied between batches, just as between the first three presses: the numbers add up."""
    rocket = "firework_rocket[fireworks={flight_duration:1}]"
    steps, at = [lit(0, 4, "lamp", False)], 5

    def brings(cane: int, powder: int) -> None:
        nonlocal at
        steps.append(act(at, "insert", "cane", item="sugar_cane", count=cane))
        steps.extend([act(at, "insert", "powder", item="gunpowder", count=powder)] if powder else [])
        at += 30 * SECOND
        steps.append(lit(at, at + 4, "lamp", True))
        at += 5

    def press(total: int, more: bool) -> None:
        nonlocal at
        steps.append(act(at, "press", "button"))
        at += 10 * SECOND
        steps.extend({"at": at - 5, "until": at - 1, "expect": "items", "port": "barrel", "item": item, "count": count}
                     for item, count in ((rocket, total), ("paper", 0), ("gunpowder", 0), ("sugar_cane", 0)))
        steps.append(lit(at - 5, at - 1, "lamp", more))

    brings(6, 6)
    press(8, True), press(16, True), press(18, False)
    brings(3, 10)
    press(26, True), press(27, False)
    brings(3, 0)
    press(35, True), press(36, False)
    return Request({"cane": cane, "powder": powder, "lamp": lamp, "button": button, "barrel": barrel}, [[scenario(steps)]], size=(15, 8, 10))


REQUESTS = {1: bridge, 2: sorter, 3: bamboo, 4: multiplier, 5: counter, 6: divider, 7: mystery, 8: rockets}
# These also look at the contents of the file.
NEED_CIRCUIT = {2, 3, 6}


# --- The judge

def room(circuit: Circuit, cells: list[Pos], item: str) -> int:
    """How many of this item still fit in this container of one or two cells."""
    free = 0
    for pos in cells:
        held = circuit.blocks[tuple(pos)]
        stacks = held.stacks()
        slots = SLOTS.get((blocks.entity(held.state) or "").removeprefix("minecraft:"), 27)
        free += 64 * (slots - len(stacks)) + sum(64 - count for _, count, name in stacks if name == item)
    return free


def plain(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if not unicodedata.combining(c))


def signs(circuit: Circuit) -> dict[Pos, str]:
    """The text of each sign, on one line."""
    found = {}
    for pos, held in circuit.blocks.items():
        if blocks.split(held.state)[0].endswith("_sign"):
            sides = nbt.parse(held.nbt) if held.nbt else {}
            found[pos] = " ".join(str(line) for side in ("front_text", "back_text") for line in sides.get(side, {}).get("messages", []) if str(line))
    return found


def unlabelled(circuit: Circuit, ports: dict[str, Pos], labels: dict[str, str]) -> list[str]:
    """The ports without a sign within two cells, or where no sign nearby carries the expected word."""
    written, faults = signs(circuit), []
    for name, word in labels.items():
        near = [text for pos, text in written.items() if max(abs(a - b) for a, b in zip(pos, ports[name])) <= 2]
        if not any(text.strip() and re.search(rf"(?<!\d){re.escape(plain(word))}(?!\d)" if word.isdigit() else re.escape(plain(word)), plain(text)) for text in near):
            faults.append(f"{name}: no sign “{word or 'written'}” beside it, only {near}")
    return faults


def too_big(size: Pos, limit: tuple[int, int, int]) -> list[str]:
    width, height, depth = size
    fits = height <= limit[1] and sorted((width, depth)) <= sorted((limit[0], limit[2])) and max(width, depth) <= max(limit[0], limit[2])
    return [] if fits else [f"{width} × {height} × {depth}, larger than {limit[0]} × {limit[1]} × {limit[2]}"]


def played(whole: Circuit, request: Request, out_dir: Path, rest: bool = True) -> tuple[int, list[str]]:
    """The number of trials, in four orientations and straddling chunks, and everything in which the game contradicts it."""
    circuit = whole.to_json(unchecked=True)
    cases, groups, readings = [], {}, {}

    def variants(name: str, steps: dict) -> list[dict]:
        return robust.variants({"id": name, "circuit": circuit, "scenario": {**steps, "rest": rest}}, cycles=0)

    for n, ends in enumerate(request.scenarios):
        for m, end in enumerate(ends):
            for k, case in enumerate(variants(f"trial{n}-{m}", end)):
                groups.setdefault((n, k), []).append(case["id"])
                cases.append(case)
    for n, count in enumerate(request.counts):
        gestures = [step for step in count.steps if "do" in step]
        for m, (name, (port, item)) in enumerate(count.reads.items()):
            asked = {"at": count.at, "expect": "items", "port": port, "item": item, "count": COUNT_ME}
            for case in variants(f"count{n}-{m}", {"max_ticks": count.at + 1, "steps": [*gestures, asked]}):
                reading = readings.setdefault((n, case["placement"]["rotation"]), {})
                if name not in reading:  # A single placement per orientation: each count already takes one trial.
                    reading[name] = case["id"]
                    cases.append(case)
    results = {result["id"]: result for result in lab.run_cases(cases, out_dir)["cases"]}
    faults = []
    for ids in groups.values():
        if not any(results[one]["ok"] for one in ids):
            faults += [robust.describe(one, results[one]["failure"]) for one in ids]
    for (n, rotation), ids in readings.items():
        seen = {}
        for name, one in ids.items():
            failure = results[one]["failure"]
            number = re.match(r"(\d+) × ", str(failure["actual"]))
            if failure["kind"] == "expect" and number:
                seen[name] = int(number[1])
            else:
                faults.append(robust.describe(one, failure))
        if len(seen) == len(ids):
            faults += [f"count {n}, orientation {rotation}°: {fault}" for fault in request.counts[n].faults(seen)]
    return len(groups) + len(readings), faults


def ground(circuit: Circuit) -> None:
    """The ground a player puts the schematic on, under the bottom components that need it."""
    for pos, one in list(circuit.blocks.items()):
        if pos[1] == 0 and support(one.state) == "down":
            circuit.set((pos[0], -1, pos[2]), "smooth_stone")


def judge(number: int, path: Path, ports: dict, out_dir: Path) -> Verdict:
    """The verdict of a request on a file. ``ports``: what its function asks for, with the file's corner at (0, 0, 0)."""
    out_dir = Path(out_dir)
    one, = convert([Path(path)], out_dir / "reading")
    if one.refusal:
        return Verdict(False, [f"file refused: {one.refusal}"])
    circuit = one.circuit.moved(0, 0, 0)
    size = circuit.size
    ground(circuit)  # At y = -1: the circuit is raised by one each time it goes to the lab.
    whole, = settle_all([circuit.moved(0, 1, 0)], out_dir / "rest", unchecked=True)
    rest = not isinstance(whole, lab.NoRest)
    lines = [] if rest else [f"(no resting state: {whole})"]
    whole = whole.moved(0, -1, 0) if rest else circuit
    request = REQUESTS[number](**ports, **({"circuit": whole} if number in NEED_CIRCUIT else {}))
    faults = [*request.faults, *(too_big(size, request.size) if request.size else []), *unlabelled(whole, request.ports, request.labels)]
    for name, pos in request.ports.items():
        whole.port(name, tuple(pos))
    number_of_trials, wrong = played(whole.moved(0, 1, 0), request, out_dir / "tries", rest)
    game = wrong or [f"{number_of_trials} trials in game, all passed"]
    return Verdict(not faults and not wrong, [*lines, *faults, *game])


def judged(path: Path, ports: dict[str, Pos], scenario: dict, out_dir: Path, spam: dict | None = None,
           cycles: int = 3) -> robust.Report:
    """The lab's report on a file. ``ports``: positions in the file, with the corner at (0, 0, 0).

    The player places the schematic, then acts: the circuit first has time to settle. A circuit that never settles is
    judged as it is written. An unreadable file raises ``ValueError``.
    """
    one, = convert([Path(path)], out_dir / "reading")
    if one.refusal:
        raise ValueError(f"file refused: {one.refusal}")
    circuit = one.circuit.moved(0, 0, 0)
    for name, pos in ports.items():
        circuit.port(name, tuple(pos))
    whole, = settle_all([circuit], out_dir / "rest", unchecked=True)
    if isinstance(whole, lab.NoRest):
        whole, scenario = circuit, {**scenario, "rest": False}
    case = {"id": "trial", "circuit": whole.to_json(unchecked=True), "scenario": scenario}
    return robust.check(case, out_dir / "tries", spam, cycles)
