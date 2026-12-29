"""Block states: validation, full form and rotation, from what the game says about its blocks."""
import difflib
import functools
import json
import re
import tempfile
from pathlib import Path

from redkit import lab

DATA_PATH = Path(__file__).resolve().parent / "data" / "blocks.json"
STATE = re.compile(r"(?:([a-z0-9_.-]+):)?([a-z0-9_./-]+)(?:\[([^\[\]]*)\])?")

CLOCKWISE = {"north": "east", "east": "south", "south": "west", "west": "north"}
# Order of the words in rail names: north_south, south_east, ascending_west.
RAIL_WORDS = ("ascending", "north", "south", "east", "west")
# These blocks have sides, but the game does not turn them: it works them out again once placed.
NOT_ROTATED = {"minecraft:fire", "minecraft:chorus_plant"}
# Lists of names: the walls a piston can move, what it does not move, what attracts a wire, what conducts.
LISTS = ("walls", "fixed", "sources", "conductors")


class BlockError(ValueError):
    """A block state the game does not know."""


@functools.cache
def data() -> dict:
    """``game_version``, ``data_version``, ``blocks`` and the ``LISTS``. Read on demand: this module creates the file."""
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))


@functools.cache
def named(key: str) -> frozenset[str]:
    """One of the ``LISTS``: ``fixed`` for what a piston does not move, for example."""
    return frozenset(data()[key])


def split(state: str) -> tuple[str, dict[str, str]]:
    """Splits the name and the properties, without checking that they exist."""
    match = STATE.fullmatch(state)
    if not match:
        raise BlockError(f"unreadable block state: “{state}”")
    namespace, path, listed = match.groups()
    props = {}
    for part in filter(None, (listed or "").split(",")):
        key, equals, value = (text.strip() for text in part.partition("="))
        if not equals or not key or key in props:
            raise BlockError(f"unreadable or repeated property: “{part}” in “{state}”")
        props[key] = value
    return f"{namespace or 'minecraft'}:{path}", props


def _join(name: str, props: dict[str, str]) -> str:
    listed = ",".join(f"{key}={props[key]}" for key in sorted(props))
    return f"{name}[{listed}]" if listed else name


def _block(name: str) -> dict:
    known = data()["blocks"]
    if name not in known:
        paths = {other.split(":")[1]: other for other in known}
        close = difflib.get_close_matches(name.split(":")[1], paths, n=3)
        raise BlockError(f"unknown block: {name}" + (f"; close: {', '.join(paths[c] for c in close)}" if close else ""))
    return known[name]


@functools.cache
def full(state: str) -> str:
    """The full state, written as the game does: every property, in alphabetical order."""
    name, given = split(state)
    block = _block(name)
    for key, value in given.items():
        if key not in block["properties"]:
            possible = ", ".join(sorted(block["properties"])) or "none"
            raise BlockError(f"{name} has no property “{key}”; possible: {possible}")
        if value not in block["properties"][key]:
            raise BlockError(f"{name}: {key}={value} is impossible; possible: {', '.join(block['properties'][key])}")
    return _join(name, {**block["default"], **given})


def _quarter_turn(props: dict[str, str]) -> dict[str, str]:
    turned = {}
    for key, value in props.items():
        words = value.split("_")
        if key == "axis":
            value = {"x": "z", "z": "x"}.get(value, value)
        elif key == "rotation":
            value = str((int(value) + 4) % 16)
        elif key == "facing" or key == "orientation":
            value = "_".join(CLOCKWISE.get(word, word) for word in words)
        elif key == "shape" and set(words) <= set(RAIL_WORDS):
            value = "_".join(sorted((CLOCKWISE.get(word, word) for word in words), key=RAIL_WORDS.index))
        turned[CLOCKWISE.get(key, key)] = value
    return turned


@functools.cache
def rotated(state: str, degrees: int) -> str:
    """The full state after a clockwise rotation, seen from above."""
    if degrees % 90:
        raise ValueError(f"impossible rotation: {degrees}°, it must be a multiple of 90")
    name, props = split(full(state))
    if name not in NOT_ROTATED:
        for _ in range(degrees % 360 // 90):
            props = _quarter_turn(props)
    return _join(name, props)


def entity(state: str) -> str | None:
    """The kind of contents of this block (chest, comparator, sign), or None."""
    return _block(split(state)[0])["entity"]


def item(state: str) -> str | None:
    """The item that places this block, or None if there is none (water, piston head)."""
    return _block(split(state)[0])["item"]


# What a circuit is made of, among the blocks that neither give a signal nor hold anything.
WORKING = re.compile("redstone|repeater|piston|observer|torch|lamp|bulb|rail|slime|honey|note_block|tnt|door|gate|water|lava|"
                     "cauldron|composter|tripwire|powder_snow|ladder|sugar_cane|bamboo(_sapling)?$|cactus|rod$")


@functools.cache
def decor(state: str) -> bool:
    """A wall, a floor, a support: what can be made transparent to see the circuit."""
    name = split(state)[0]
    return not (WORKING.search(name) or name in named("sources") or entity(state))


def main() -> None:
    """Exports again from the game. To be run when the Minecraft version changes."""
    with tempfile.TemporaryDirectory() as tmp:
        game = lab.registry(Path(tmp))
    lines = ",\n".join(f"{json.dumps(name)}: {json.dumps(block)}" for name, block in sorted(game["blocks"].items()))
    lists = "".join(f',\n"{key}": [\n' + ",\n".join(map(json.dumps, sorted(game[key]))) + "\n]" for key in LISTS)
    DATA_PATH.parent.mkdir(exist_ok=True)
    DATA_PATH.write_text(f'{{\n"game_version": {json.dumps(game["game_version"])},\n"data_version": {game["data_version"]},\n'
                         f'"blocks": {{\n{lines}\n}}{lists}\n}}\n', encoding="utf-8", newline="\n")
    print(f"{len(game['blocks'])} blocks of {game['game_version']} written to {DATA_PATH}")


if __name__ == "__main__":
    main()
