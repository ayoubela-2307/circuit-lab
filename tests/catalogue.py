"""The twenty schematics of the catalogue: where they come from, and the trial that gave their verdict.

    python tests/catalogue.py              downloads and imports what is missing into ~/Redstone/library
    python tests/catalogue.py <module> …   runs the trial of these modules in the lab again, or gives their verdict again

Nothing from the archives is copied here: neither schematic nor text.
"""
import math
import random
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

import witnesses

from redkit import archives, convert, library

# Module: archive, code, file.
FILES = {
    "adder-16-bits": ("logical-redstone", "ADD009", "ADD009_16bit_cca.schem"),
    "display-8-bits": ("logical-redstone", "NUMDISPLAY007", "NUMDISPLAY007_8bit_display_with_switch.schem"),
    "hex-d-latch": ("logical-redstone", "LFF003", "LFF003_hex_d_latch.schem"),
    "t-flip-flop-pistonless": ("logical-redstone", "LFF005", "LFF005_tff_pistonless.schem"),
    "counter-8-bits": ("logical-redstone", "COUNT003", "COUNT003_8bit_counter.schem"),
    "adjustable-clock": ("logical-redstone", "OTHERSEQ003", "OTHERSEQ003_config_clock.schem"),
    "multiplier-10-bits": ("logical-redstone", "MULTIPY008", "MULTIPY008_10_Bit_Redstone_Multiplier.litematic"),
    "register-8-bits": ("logical-redstone", "REGISTER001", "REGISTER001_8bit_register.schem"),
    "cosine-table": ("logical-redstone", "OTHERARITH001", "OTHERARITH001_coslut.schem"),
    "decoder-4-bits": ("soon", "DC006", "DC006_4-9_Bit_Binary_Decoder_With_Top_Output.litematic"),
    "uncrafter": ("autocraft", "ACD002", "ACD002_On-demand_Compacted_Block_Uncrafter.litematic"),
    "box-burner": ("st2", "BU011", "BU011_BU011_stream_box_yeeter.litematic"),
    "filtering-loader": ("st2", "FL003", "FL003_1.13_Simple_1x_Loader_with_Filter.litematic"),
    "box-unloader": ("st2", "BU006", "BU006_perfect_shulker_unloader.litematic"),
    "box-extractor": ("st2", "SSU001", "SSU001_Heilz_SFS_precision_loading_1.21.4.litematic"),
    "unstackable-filter": ("st2", "OIP004", "OIP004_simple_unstackable_filter.litematic"),
    "unstackable-sorter": ("st2", "US001", "US001_CommandLeo_1.20_Ultimate_Unstackable_Sorter_Guide.litematic"),
    "stack-size-sorter": ("st2", "OIP001", "OIP001_stack_type_sorter.litematic"),
    "concrete-converter": ("wither", "CV001", "CV001_tiny_concrete_converter.litematic"),
    "jungle-farm": ("wither", "TF005", "TF005_Dual_Core_Jungle_v2.litematic"),
}


def described(module: str) -> tuple[archives.Entry, archives.Attachment, Path]:
    """The entry, the file, and the place where it is kept."""
    archive, code, name = FILES[module]
    entry = next(entry for entry in archives.load() if (entry.archive, entry.code) == (archive, code))
    return (entry, next(file for file in entry.files if file.name == name),
            archives.LIBRARY / "originals" / archive / code / name)


def fetched(module: str) -> tuple[Path, library.Source]:
    entry, file, path = described(module)
    witness = witnesses.FOLDER / file.name
    if witness.exists() and not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(witness, path)
    return archives.fetch(entry, file), library.source(entry, file)


def importable(modules: list[str], out_dir: Path) -> dict[str, tuple[convert.Imported, library.Source]]:
    """Each module with its converted file, in a single conversion."""
    found = {module: fetched(module) for module in modules}
    converted = convert.convert([path for path, _ in found.values()], out_dir)
    return {module: (one, source) for one, (module, (_, source)) in zip(converted, found.items())}


# --- The trials: the role comes from the entry, the ports come from the layers and the 3D view

def trial(ports: dict, steps: list[dict], spam: dict | None = None, cycles: int = 3) -> library.Trial:
    ends = [step.get("until", step.get("by", step["at"])) for step in steps]
    scenario = {"max_ticks": max(ends) + 1, "steps": sorted(steps, key=lambda step: step["at"])}
    return library.Trial(ports, scenario, spam, cycles)


def row(name: str, count: int, first: tuple, step: tuple) -> dict:
    """“name0”, “name1”… from the lowest bit to the highest."""
    return {f"{name}{i}": (tuple(a + i * b for a, b in zip(first, step)), None) for i in range(count)}


def state(port: str, at: int, until: int | None = None, by: int | None = None, **props) -> dict:
    ends = {key: value for key, value in (("until", until), ("by", by)) if value is not None}
    return {"at": at, **ends, "expect": "state", "port": port,
            "props": {key: str(value).lower() for key, value in props.items()}}


def number(name: str, count: int, value: int, at: int, until: int | None = None) -> list[dict]:
    """The lamps give this number."""
    return [state(f"{name}{i}", at, until, lit=bool(value >> i & 1)) for i in range(count)]


def levers(name: str, count: int, before: int, after: int, at: int) -> list[dict]:
    return [{"at": at, "do": "pull", "port": f"{name}{i}"} for i in range(count) if (before ^ after) >> i & 1]


def press(port: str, at: int) -> dict:
    return {"at": at, "do": "press", "port": port}


def pull(port: str, at: int) -> dict:
    return {"at": at, "do": "pull", "port": port}


def put(port: str, block: str, at: int) -> dict:
    return {"at": at, "do": "set", "port": port, "state": block}


def remove(port: str, at: int) -> dict:
    return {"at": at, "do": "remove", "port": port}


def insert(port: str, item: str, count: int, at: int) -> dict:
    return {"at": at, "do": "insert", "port": port, "item": item, "count": count}


def items(port: str, item: str, count: int, at: int, by: int | None = None) -> dict:
    return {"at": at, **({"by": by} if by else {}), "expect": "items", "port": port, "item": item, "count": count}


def box(kind: str, *stacks: tuple[str, int]) -> str:
    """A box filled in this order, as the game describes it."""
    slots = ",".join(f'{{slot:{i},item:{{id:"minecraft:{item}",count:{count}}}}}' for i, (item, count) in enumerate(stacks))
    return f"{kind}[container=[{slots}]]"


def rest(at: int, by: int) -> dict:
    return {"at": at, "by": by, "expect": "rest"}


def adder() -> library.Trial:
    """Sums of two 16-bit numbers, in the stated time: 3 ticks, and 2 more for the high byte."""
    ports = {**row("a", 16, (8, 2, 2), (0, 2, 0)), **row("b", 16, (8, 2, 5), (0, 2, 0)),
             **row("s", 17, (1, 1, 1), (0, 2, 0)), "carry": ((1, 0, 4), None)}
    draw = random.Random(9)
    pairs = [(0, 0), (65535, 1), (43690, 21845), *((draw.randrange(65536), draw.randrange(65536)) for _ in range(5)),
             (0, 0)]
    # Five redstone ticks, then the four game ticks a lamp takes to turn off. The final carry, about which the entry
    # says nothing, takes one more redstone tick.
    steps, a, b, at = [], 0, 0, 5
    for new_a, new_b in pairs:
        steps += [*levers("a", 16, a, new_a, at), *levers("b", 16, b, new_b, at),
                  *number("s", 16, new_a + new_b, at + 14, at + 55),
                  state("s16", at + 16, at + 55, lit=new_a + new_b > 65535)]
        a, b, at = new_a, new_b, at + 60
    # The file comes with the carry lever on: that means “no carry”.
    steps += [pull("carry", at), *number("s", 17, 1, at + 30, at + 55), pull("carry", at + 60), rest(at + 60, at + 120)]
    return trial(ports, steps, {"port": "a0", "do": "pull", "wait": 60})


# The digits seen from the front, top to bottom. Seen during the trial: the middle bar of the 3 has only two cells.
SHAPES = {"0": "### #.# #.# #.# ###", "1": "..# ..# ..# ..# ..#", "2": "### ..# ### #.. ###", "3": "### ..# .## ..# ###",
          "4": "#.# #.# ### ..# ..#", "5": "### #.. ### ..# ###", "6": "### #.. ### #.# ###", "7": "### ..# ..# ..# ..#",
          "8": "### #.# ### #.# ###", "9": "### #.# ### ..# ###", " ": "... ... ... ... ..."}


def shown(value: int, at: int, until: int) -> list[dict]:
    """The screen is read from the north: the units are to the west. No zero before the number."""
    steps = []
    for place, digit in enumerate(f"{abs(value):>3}"[::-1]):
        for line, cells in enumerate(SHAPES[digit].split()):
            steps += [state(f"screen-{4 * place + 3 - column}-{6 - line}", at, until, lit=cell == "#")
                      for column, cell in enumerate(cells) if not (column == 1 and line in (1, 3))]
    return steps + [state(f"screen-{x}-4", at, until, lit=value < 0) for x in (13, 14)]


def display() -> library.Trial:
    """An 8-bit number, from -128 to 127, or from 0 to 255 with the side lever."""
    ports = {**row("n", 8, (0, 3, 33), (2, 0, 0)), "signed": ((16, 2, 29), None)}
    ports |= {f"screen-{4 * place + column}-{y}": ((4 * place + column, y, 0), None) for place in range(3)
              for column in (1, 2, 3) for y in range(2, 7) if column != 2 or y % 2 == 0}
    ports |= {f"screen-{x}-4": ((x, 4, 0), None) for x in (13, 14)}
    # The file comes with the lever on: that means “signed”.
    steps, before, at = [], 0, 5
    for signed, values in ((True, (0, 255, 128, 127, 200, 3)), (False, (0, 42, 255, 107, 198, 36, 0))):
        if not signed:
            steps.append(pull("signed", at))
        for value in values:
            steps += [*levers("n", 8, before, value, at),
                      *shown(value - 256 if signed and value > 127 else value, at + 100, at + 119)]
            before, at = value, at + 120
    steps += [pull("signed", at), rest(at, at + 150)]
    return trial(ports, steps, {"port": "n0", "do": "pull", "wait": 150})


def d_latch() -> library.Trial:
    """Keeps the strength present at the input when the button is pressed, from 0 to 15."""
    ports = {"data": ((1, 1, 2), "north"), "store": ((0, 2, 0), None), "out": ((1, 1, 4), "south")}

    def kept(power: int, at: int, until: int | None = None) -> dict:
        return state("out", at, until, power=power)

    # A half-charged anchor gives 7 to a comparator.
    source = "front of data"
    steps = [kept(0, 0), put(source, "respawn_anchor[charges=2]", 5), kept(0, 5, 9), press("store", 10),
             kept(7, 60), remove(source, 61), kept(7, 62, 84), put(source, "redstone_block", 85), kept(7, 86, 89),
             press("store", 90), kept(15, 140), remove(source, 141), kept(15, 142, 164),
             press("store", 165), kept(0, 215), rest(215, 240)]
    return trial(ports, steps, {"port": "store", "do": "press", "wait": 60})


def t_flip_flop() -> library.Trial:
    """Both versions change state at each press."""
    ports = {"button1": ((8, 1, 1), None), "lamp1": ((1, 3, 0), None),
             "button2": ((8, 1, 9), None), "lamp2": ((0, 1, 7), None)}
    steps = [state(f"lamp{version}", 0, 5, lit=False) for version in (1, 2)]
    for turn in range(4):
        at = 5 + 60 * turn
        for version in (1, 2):
            steps += [press(f"button{version}", at), state(f"lamp{version}", at + 30, at + 59, lit=turn % 2 == 0)]
    # Very fast presses may leave it in the other position. It must still answer, both ways.
    then = [state("lamp1", 0, lit=True), press("button1", 1), state("lamp1", 31, 60, lit=False), press("button1", 61),
            state("lamp1", 91, 120, lit=True)]
    return trial(ports, [*steps, rest(245, 300)],
                 {"port": "button1", "do": "press", "wait": 60, "rest": False, "then": then})


def burner() -> library.Trial:
    """A box thrown into the stream is destroyed, and all its contents come out."""
    ports = {"in": ((1, 3, 2), "up"), "out": ((3, 1, 3), None)}
    full = box("white_shulker_box", ("stone", 64), ("diamond", 5))
    steps = [put("out", "hopper[facing=down]", 5), put("in", "dropper[facing=down]", 5), insert("in", full, 1, 6),
             put("front of in", "redstone_block", 10), items("out", "stone", 64, 10, 400),
             items("out", "diamond", 5, 10, 400), items("out", "white_shulker_box", 0, 401),
             remove("front of in", 401), remove("in", 401), remove("out", 401), rest(402, 500)]
    return trial(ports, steps)


def loader() -> library.Trial:
    """Fills a box with a single item, sends it out full and goes on with the next; needs a neighbouring slice."""
    ports = {"in": ((2, 6, 0), "up"), "box": ((2, 3, 0), None), "out": ((3, 2, 0), "north"),
             "wire": ((4, 2, 0), "north"), "support": ((4, 1, 0), "north"),
             "passage": ((2, 4, 0), None)}
    # The machine is placed in slices side by side. Alone, its wire turns towards the output hopper and blocks it:
    # the wire of the neighbouring slice prevents that.
    steps = [put("front of support", "white_concrete", 2), put("front of wire", "redstone_wire", 2)]
    # To avoid waiting for 1,728 items, the first box only lacks 64 stones. The filter keeps 41 of them, and two
    # wait in the hopper it blocks.
    steps += [put("front of out", "barrel", 2), insert("box", "stone", 26 * 64, 5),
             put("front of in", "hopper[facing=down]", 5), insert("front of in", "stone", 41 + 64 + 100, 5),
             items("front of out", box("white_shulker_box", *[("stone", 64)] * 27), 1, 5, 1600),
             items("box", "stone", 98, 2601), items("in", "stone", 41, 2601), items("passage", "stone", 2, 2601),
             remove("front of in", 2601), remove("front of out", 2601), {"at": 2602, "until": 2700, "expect": "calm"}]
    return trial(ports, steps, cycles=0)


def counter() -> library.Trial:
    """Adds one at each press: the whole round, 256 presses, going from 255 to 0 included."""
    ports = {"count": ((2, 1, 3), None), **row("q", 8, (2, 3, 2), (0, 2, 0))}
    # The file comes with 74 in memory.
    steps, first, turns = number("q", 8, 74, 0, 4), 74, 256
    for turn in range(turns):
        at = 5 + 30 * turn
        steps += [press("count", at), *number("q", 8, (first + turn + 1) % 256, at + 25, at + 29)]
    end = 5 + 30 * turns
    # The scenario already repeats the same action 256 times and comes back to its start: a single pass is enough.
    return trial(ports, [*steps, rest(end, end + 60)], {"port": "count", "do": "press", "wait": 60, "rest": False}, 1)


def door() -> library.Trial:
    """Open at rest. Closed then opened again with the lever, unhurried; then from behind, at its fastest pace."""
    cells = {f"passage-{x}-{y}": ((x, y, 0), None) for x in (2, 3, 4) for y in (2, 3, 4)}
    ports, behind = {"command": ((4, 7, 1), None), "in": ((4, 7, 0), "north")} | cells, "front of in"

    def filled(closed: bool, at: int, **until) -> list[dict]:
        block = "minecraft:light_gray_concrete" if closed else "minecraft:air"
        return [{"at": at, "expect": "block", "port": cell, "is": block, **until} for cell in cells]

    steps = [pull("command", 5), *filled(True, 48, until=104), pull("command", 105), *filled(False, 148, until=204),
             put(behind, "lever[face=wall,facing=north]", 205)]
    # 44 ticks between two commands: at 43, it ends up jamming.
    for turn in range(4):
        steps += [pull(behind, 210 + 44 * turn), *filled(turn % 2 == 0, 253 + 44 * turn)]
    return trial(ports, [*steps, remove(behind, 400), rest(401, 460)])


def unloader() -> library.Trial:
    """Empties a box, returns the empty box separately, then starts again."""
    ports = {"in": ((3, 3, 0), "up"), "out": ((3, 0, 0), "down"), "boxes": ((1, 0, 0), None)}
    chest, steps = "front of out", [put("front of out", "barrel", 2)]
    for turn, at in enumerate((30, 700)):
        steps += [insert("in", box("white_shulker_box", ("stone", 64), ("diamond", 5)), 1, at),
                  items(chest, "stone", 64 * (turn + 1), at, at + 690), items(chest, "diamond", 5 * (turn + 1), at, at + 690),
                  items("boxes", "white_shulker_box", turn + 1, at, at + 690)]
    return trial(ports, steps, cycles=0)


def decoder() -> library.Trial:
    """Each code from 0 to 15 sets off only its own slice. Each change of the fence gate is one clock beat."""
    ports = {**row("code", 4, (0, 5, 2), (1, 0, 0)), "clock": ((4, 1, 0), "east"),
             **row("slice", 16, (0, 5, 4), (0, 0, 1))}
    steps, before, at, gate = [], 0, 5, "front of clock"
    for code in range(16):
        steps += [*levers("code", 4, before, code, at),
                  put(gate, "redstone_block", at + 30) if code % 2 == 0 else remove(gate, at + 30),
                  state(f"slice{code}", at + 30, by=at + 50, powered=True)]
        steps += [state(f"slice{other}", at, at + 79, powered=False) for other in range(16) if other != code]
        before, at = code, at + 80
    return trial(ports, [*steps, *levers("code", 4, before, 0, at), rest(at, at + 100)])


def uncrafter() -> library.Trial:
    """An iron block gives nine ingots."""
    ports = {"in": ((0, 3, 3), "up"), "out": ((0, 0, 3), "south")}
    chest = "front of out"
    steps = [put(chest, "barrel", 2), insert("in", "iron_block", 1, 5), items(chest, "iron_ingot", 9, 5, 200),
             items(chest, "iron_block", 0, 201), insert("in", "iron_block", 3, 202),
             items(chest, "iron_ingot", 36, 202, 700), items("in", "iron_block", 0, 701), remove(chest, 702),
             rest(702, 800)]
    return trial(ports, steps)


def extractor() -> library.Trial:
    """Sets apart a single item of a mixed box and returns the box with the rest; needs a neighbouring slice."""
    ports = {"in": ((5, 5, 1), None), "stack_filter": ((3, 4, 0), None), "passage": ((3, 3, 0), None),
             "box": ((3, 2, 0), None), "leftover": ((5, 5, 0), "north"), "full": ((3, 0, 0), "down"),
             "neighbour": ((4, 1, 1), "south")}
    mixed, left = ("stone", 64), ("dirt", 64)
    # The machine is placed in slices side by side: a comparator reads the box store of the neighbouring slice. A
    # redstone block gives the same strength, and the loader places its first box.
    steps = [put("front of neighbour", "redstone_block", 2), put("front of leftover", "barrel", 2),
             put("front of full", "barrel", 2), insert("stack_filter", "stone", 18, 2),
             # This box only lacks 64 stones. The filter keeps 18 of them, and three wait in the hopper
             # it blocks.
             insert("box", "stone", 26 * 64, 40),
             insert("in", box("shulker_box", left, mixed, mixed), 1, 60),
             items("front of leftover", box("shulker_box", left), 1, 60, 1600),
             items("front of full", box("shulker_box", *[("stone", 64)] * 27), 1, 60, 1600),
             items("box", "stone", 61, 1701), items("passage", "stone", 3, 1701), items("stack_filter", "stone", 18, 1701),
             remove("front of leftover", 1702), remove("front of full", 1702), {"at": 1703, "until": 1800, "expect": "calm"}]
    return trial(ports, steps, cycles=0)


# One item of each kind, in no order: unstackable, by 64 and by 16.
MIXED = {"iron_pickaxe": 1, "stone": 3, "ender_pearl": 2, "diamond_sword": 1, "cobblestone": 2}


def fed(port: str, at: int) -> list[dict]:
    """The mix arrives through a hopper placed in front of the input, so at its speed."""
    return [put(f"front of {port}", "hopper[facing=down]", at),
            *(insert(f"front of {port}", item, count, at) for item, count in MIXED.items())]


def stack_filter() -> library.Trial:
    """Separates unstackable items. The last one waits in the hopper, as the entry says."""
    ports = {"in": ((0, 1, 1), "up"), "stackable": ((0, 1, 2), None), "unstackable": ((0, 0, 2), None),
             "waiting": ((0, 0, 1), None)}
    steps = [*fed("in", 5), *(items("stackable", item, MIXED[item], 5, 300) for item in ("stone", "ender_pearl",
                                                                                            "cobblestone")),
             items("unstackable", "iron_pickaxe", 1, 5, 300), items("waiting", "diamond_sword", 1, 5, 300),
             items("stackable", "iron_pickaxe", 0, 301), items("stackable", "diamond_sword", 0, 301),
             remove("front of in", 301), {"at": 302, "until": 360, "expect": "calm"}]
    return trial(ports, steps, cycles=0)


def clock() -> library.Trial:
    """Beats at a fixed period as long as the lever is on; the first delay sets this period."""
    ports = {"lever": ((9, 1, 1), None), "out": ((0, 1, 1), None), "period": ((6, 1, 0), None),
             "duration": ((4, 1, 0), None)}

    def beat(ticks: int, at: int, until: int) -> dict:
        return {"at": at, "until": until, "expect": "period", "port": "out", "props": {"lit": "true"}, "ticks": ticks}

    def delays(first: int, second: int, at: int) -> list[dict]:
        return [put("period", f"repeater[delay={first},facing=west]", at),
                put("duration", f"repeater[delay={second},facing=east]", at)]

    # The comparator turns on and off one redstone tick after its repeater: twice (delay + 1).
    # The second delay sets the length of the pulse. At 1 it would be shorter than the comparator: nothing comes out.
    steps = [pull("lever", 5), beat(20, 30, 150), pull("lever", 151), *delays(2, 2, 200), pull("lever", 210),
             beat(12, 230, 330), pull("lever", 331), *delays(4, 4, 380), state("out", 380, 400, lit=False),
             rest(400, 420)]
    return trial(ports, steps, {"port": "lever", "do": "pull", "wait": 60})


def multiplier() -> library.Trial:
    """Products of two 10-bit numbers, in the stated time: 52 ticks."""
    ports = {**row("a", 10, (25, 13, 52), (-2, 0, 0)), **row("b", 10, (28, 13, 52), (0, 2, 0)),
             **row("p", 21, (29, 4, 11), (0, 2, 0))}
    draw = random.Random(9)
    pairs = [(1023, 1023), (682, 341), (0, 777), (1, 1), *((draw.randrange(1024), draw.randrange(1024)) for _ in range(3)),
             (200, 5)]
    # The file comes with 200 × 5 on the levers.
    steps, (a, b), at = number("p", 21, 1000, 0, 4), (200, 5), 5
    for new_a, new_b in pairs:
        steps += [*levers("a", 10, a, new_a, at), *levers("b", 10, b, new_b, at),
                  *number("p", 21, new_a * new_b, at + 56, at + 100)]
        a, b, at = new_a, new_b, at + 105
    return trial(ports, [*steps, rest(at, at + 100)], {"port": "a0", "do": "pull", "wait": 200})


def register() -> library.Trial:
    """Writes 165, keeps it when the input changes, and outputs nothing without a read."""
    ports = {**row("d", 8, (0, 3, 3), (0, 2, 0)), **row("q", 8, (5, 3, 3), (0, 2, 0)), "write": ((2, 1, 6), None),
             "read": ((4, 1, 6), None)}

    def read(value: int, at: int) -> list[dict]:
        """The read is a brief pulse: all the bits are there together, then nothing."""
        return [press("read", at), *number("q", 8, value, at + 10), *number("q", 8, 0, at + 30, at + 49)]

    # The file comes with 10 at the input and in memory.
    steps = [*levers("d", 8, 10, 165, 5), press("write", 15), *levers("d", 8, 165, 90, 60),
             *number("q", 8, 0, 0, 99), *read(165, 100), press("write", 150), *read(90, 200),
             *levers("d", 8, 90, 10, 250), press("write", 260), *read(10, 310), rest(360, 420)]
    return trial(ports, steps, {"port": "write", "do": "press", "wait": 60})


def sorter() -> library.Trial:
    """Three outputs: unstackable, items by 16, items by 64."""
    # Which output gets what: the entry does not say, a first trial showed it.
    ports = {"in": ((2, 3, 1), "up"), "by-16": ((0, 0, 1), "down"), "by-1": ((1, 0, 1), "down"),
             "by-64": ((2, 0, 1), "down")}
    chests = {"by-1": ("iron_pickaxe", "diamond_sword"), "by-16": ("ender_pearl",), "by-64": ("stone", "cobblestone")}
    steps = [*(put(f"front of {chest}", "barrel", 2) for chest in chests), *fed("in", 5)]
    for chest, wanted in chests.items():
        steps += [items(f"front of {chest}", item, MIXED[item] if item in wanted else 0, 300) for item in MIXED]
    steps += [remove("front of in", 301), *(remove(f"front of {chest}", 301) for chest in chests), rest(302, 400)]
    return trial(ports, steps)


def table() -> library.Trial:
    """Cosine of an angle in 128ths of a radian, given in 128ths on 8 signed bits, in 9 ticks."""
    ports = {**row("angle", 8, (37, 5, 3), (0, 2, 0)), **row("cos", 8, (1, 20, 53), (0, 2, 0))}
    # The file comes with 201, almost a right angle.
    steps, before, at = number("cos", 8, 0, 0, 4), 201, 5
    for angle in (0, 1, 20, 50, 85, 100, 128, 134, 170, 200, 202, 230, 255, 201):
        # Rounded down, seen during the trial. 1 does not fit in 8 signed bits: the largest is 127/128.
        value = min(127, math.floor(128 * math.cos(angle / 128)))
        steps += [*levers("angle", 8, before, angle, at), *number("cos", 8, value % 256, at + 22, at + 45)]
        before, at = angle, at + 50
    return trial(ports, [*steps, rest(at, at + 60)], {"port": "angle0", "do": "pull", "wait": 60})


TRIALS = {"adder-16-bits": adder, "display-8-bits": display, "hex-d-latch": d_latch,
          "t-flip-flop-pistonless": t_flip_flop, "box-burner": burner, "filtering-loader": loader,
          "counter-8-bits": counter, "box-unloader": unloader, "decoder-4-bits": decoder,
          "uncrafter": uncrafter, "box-extractor": extractor,
          "unstackable-filter": stack_filter, "adjustable-clock": clock, "multiplier-10-bits": multiplier,
          # Rebuilt from a plan, so missing from FILES: it only exists in the library.
          "door-3x3": door, "register-8-bits": register, "cosine-table": table, "stack-size-sorter": sorter}

# Those the lab cannot try, or that failed there for a reason of their own.
JUDGED = {
    "concrete-converter": (library.UNTESTABLE, "it takes a player to place the concrete powder and a wither to "
                                                "break it"),
    "multiplier-10-bits": (library.BROKEN, "some products are wrong: 0 × 512 gives 262,144, because a leftover signal "
                                            "turns off the torch (12, 39, 42)"),
    # Even with glass below, as under all the others, angle 100 still gives 0 instead of 90.
    "cosine-table": (library.BROKEN, "sixteen repeaters have no support in the file: they fall at the first "
                                      "update"),
    "unstackable-sorter": (library.UNTESTABLE, "its first filter goes through a hopper minecart, which the import "
                                                  "does not keep"),
}


def main(modules: list[str]) -> None:
    out = ROOT / "out" / "catalogue"
    missing = [module for module in FILES if module not in {known.name for known in library.modules()}]
    if missing:
        library.add(importable(missing, out), out)
    if trials := {module: TRIALS[module]() for module in modules if module in TRIALS}:
        for module, report in library.verify_all(trials, out, timeout_s=1800).items():
            print(module, report.summary(), sep="\n")
    for module in modules:
        if module in JUDGED:
            library.judge(module, *JUDGED[module])
    for module in library.modules():
        if module.name in FILES or module.name in TRIALS:
            print(f"{module.name}: {module.status()}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main(sys.argv[1:])
