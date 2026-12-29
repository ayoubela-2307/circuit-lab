"""Reads and writes schematic files: ``.nbt`` (game), ``.litematic`` (Litematica), ``.schem`` (WorldEdit)."""
import struct
import time
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path

from redkit import blocks, nbt
from redkit.circuit import AIR, BETWEEN, CREDITS, MAX_CELLS, Circuit, CircuitError, Pos, cited
from redkit.nbt import ByteArray, Int, IntArray, Long, LongArray, Short

EMPTY = {AIR, "minecraft:cave_air", "minecraft:void_air"}
# What locates contents in their file, and is not part of them.
IDENTITY = {"id", "Id", "x", "y", "z", "Pos"}
OURSELVES = "redkit"
# Placed by a schematic, they could act on the user's world.
OPERATOR_BLOCKS = {f"minecraft:{name}" for name in (
    "command_block", "chain_command_block", "repeating_command_block", "structure_block", "jigsaw", "test_block",
    "test_instance_block", "spawner", "trial_spawner")}
CLICK = "click_event"
# The game adds the second key to signs from before 26.1, so that their commands still work.
HIDDEN = {CLICK, "allow_op_features"}


class FileError(ValueError):
    """File that is unreadable, incomplete or from another version. The message always names it."""


@dataclass
class Raw:
    """A file as it is, brought to the corner (0, 0, 0) and without the air.

    ``contents`` gives the stated type, or None, and the data. ``declared`` is what the file says about itself.
    """
    data_version: int
    size: Pos
    states: dict[Pos, str] = field(default_factory=dict)
    contents: dict[Pos, tuple[str | None, dict]] = field(default_factory=dict)
    declared: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    credits: list[str] = field(default_factory=list)

    def __post_init__(self):
        if not isinstance(self.data_version, int):
            raise ValueError(f"unreadable data version: {self.data_version!r}")
        # Before reading the cells: a huge or booby-trapped frame would take all the memory.
        if _volume(self.size) > MAX_CELLS:
            raise ValueError(f"frame of {' × '.join(map(str, self.size))}, over {MAX_CELLS} cells")

    def put(self, pos: Pos, state: str) -> None:
        if state in EMPTY:
            return
        if not all(0 <= value < limit for value, limit in zip(pos, self.size)):
            raise ValueError(f"{state} at {pos}, outside the stated size {self.size}")
        if self.states.setdefault(pos, state) != state:
            raise ValueError(f"two blocks at {pos}: {self.states[pos]} and {state}")

    def fill(self, pos: Pos, data: dict) -> None:
        inner = {key: value for key, value in data.items() if key not in IDENTITY and (key, value) != ("components", {})}
        self.contents[pos] = (data.get("Id", data.get("id")), inner)

    def ignored(self, what: str, names: list) -> None:
        """Reports what the circuit will not keep."""
        if names:
            listed = ", ".join(f"{count} {name}" for name, count in Counter(map(str, names)).most_common())
            self.notes.append(f"{len(names)} {what}: {listed}")


# --- Common tools

def _credits(meta: dict) -> list[str]:
    """The author written in the file, or the credits redkit itself wrote there."""
    name, author, said = (" ".join(text.split())[:200] if type(text) is str else ""
                          for text in (meta.get("Name"), meta.get("Author"), meta.get("Description")))
    if author == OURSELVES:
        return meta["Description"].removeprefix(CREDITS).split(BETWEEN) if said.startswith(CREDITS) else []
    # “?”: unknown, in structures from before 1.13.
    return [(f"“{name}”, " if name else "") + f"by {author}"] if author not in ("", "?") else []


def _state(tag: dict, name: str, properties: str) -> str:
    listed = ",".join(f"{key}={value}" for key, value in sorted(tag.get(properties, {}).items()))
    return tag[name] + (f"[{listed}]" if listed else "")


def state_tag(state: str, name: str, properties: str) -> dict:
    block, props = blocks.split(state)
    return {name: block, **({properties: props} if props else {})}


def _cells(size: Pos):
    """Every cell, in the order common to Litematica and Sponge."""
    return ((x, y, z) for y in range(size[1]) for z in range(size[2]) for x in range(size[0]))


def _volume(size: Pos) -> int:
    if min(size) < 1:
        raise ValueError(f"impossible size: {size}")
    return size[0] * size[1] * size[2]


def _pick(palette: list[str], index: int) -> str:
    if not 0 <= index < len(palette):
        raise ValueError(f"number {index} missing from the palette ({len(palette)} states)")
    return palette[index]


def _bits(palette: list) -> int:
    return max(2, (len(palette) - 1).bit_length())


def _pack(indices: list[int], bits: int) -> list[int]:
    """The numbers put end to end in 64-bit integers, straddling two if needed."""
    data = bytearray()
    for start in range(0, len(indices), 8):
        # Eight numbers of n bits make exactly n bytes.
        group = sum(index << bits * i for i, index in enumerate(indices[start:start + 8]))
        data += group.to_bytes(bits, "little")
    count = -(-len(indices) * bits // 64)
    return list(struct.unpack(f"<{count}q", data.ljust(count * 8, b"\0")[:count * 8]))


def _unpack(longs: list[int], bits: int, count: int) -> list[int]:
    if len(longs) * 64 < count * bits:
        raise ValueError(f"{len(longs)} integers are not enough for the stated size, {count} cells of {bits} bits")
    data = struct.pack(f"<{len(longs)}q", *longs)
    mask = (1 << bits) - 1
    indices = []
    for start in range(0, count * bits, bits * 8):
        group = int.from_bytes(data[start // 8:start // 8 + bits], "little")
        indices += [group >> bits * i & mask for i in range(8)]
    return indices[:count]


def _varints(indices: list[int]) -> list[int]:
    data = bytearray()
    for index in indices:
        while index > 0x7F:
            data.append(index & 0x7F | 0x80)
            index >>= 7
        data.append(index)
    return list(struct.unpack(f"{len(data)}b", data))


def _read_varints(data: list[int], count: int) -> list[int]:
    indices, index, shift = [], 0, 0
    for byte in data:
        index |= (byte & 0x7F) << shift
        shift += 7
        if byte >= 0:
            indices.append(index)
            index = shift = 0
    if len(indices) != count or shift:
        raise ValueError(f"{len(indices)} cells instead of the {count} of the stated size")
    return indices


def _ints(values) -> Pos:
    x, y, z = map(int, values)
    return x, y, z


def _point(tag: dict) -> Pos:
    return _ints(tag[axis] for axis in "xyz")


def _point_tag(pos: Pos) -> dict:
    return dict(zip("xyz", map(Int, pos)))


# --- Reading

def _read_nbt(root: dict) -> Raw:
    raw = Raw(root["DataVersion"], _ints(root["size"]))
    raw.declared = {"size": raw.size}
    # The game wrote the player's name there, before 1.13; redkit puts all its credits there.
    said = root.get("author")
    ours = type(said) is str and said.startswith(CREDITS)
    raw.credits = _credits({"Author": OURSELVES if ours else said, "Description": said})
    listed = root["palette"] if "palette" in root else root["palettes"][0]
    # The game reads names in lower case; older files had a capital letter.
    palette = [_state(tag, "id", "properties") if "id" in tag else _state(tag, "Name", "Properties") for tag in listed]
    for block in root["blocks"]:
        pos = _ints(block["pos"])
        raw.put(pos, _pick(palette, block["state"]))
        if "nbt" in block:
            raw.fill(pos, block["nbt"])
    if "palette" not in root and len(root["palettes"]) > 1:
        raw.notes.append(f"{len(root['palettes'])} palettes to choose from: only the first is read")
    raw.ignored("entities", [entity.get("nbt", {}).get("id") for entity in root.get("entities", [])])
    return raw


def _read_litematic(root: dict) -> Raw:
    if not 2 <= root["Version"] <= 7:
        raise ValueError(f"version {root['Version']} of the format not supported (2 to 7 are)")
    regions = []
    for region in root["Regions"].values():
        position, size = _point(region["Position"]), _point(region["Size"])
        low = tuple(p + s + 1 if s < 0 else p for p, s in zip(position, size))
        regions.append((region, low, tuple(map(abs, size))))
    if not regions:
        raise ValueError("no block")
    corner = tuple(min(low[axis] for _, low, _ in regions) for axis in range(3))
    raw = Raw(root["MinecraftDataVersion"],
              tuple(max(low[axis] + size[axis] for _, low, size in regions) - corner[axis] for axis in range(3)))
    cells = sum(_volume(size) for _, _, size in regions)
    if cells > MAX_CELLS:
        raise ValueError(f"{cells} cells to read in {len(regions)} regions, over {MAX_CELLS}")
    meta = root["Metadata"]
    raw.declared = {"blocks": meta["TotalBlocks"], "size": _point(meta["EnclosingSize"])}
    raw.credits = _credits(meta)
    entities, ticks = [], []
    for region, low, size in regions:
        dx, dy, dz = (a - b for a, b in zip(low, corner))
        palette = [_state(tag, "Name", "Properties") for tag in region["BlockStatePalette"]]
        indices = _unpack(region["BlockStates"], _bits(palette), _volume(size))
        for (x, y, z), index in zip(_cells(size), indices):
            raw.put((x + dx, y + dy, z + dz), _pick(palette, index))
        for tag in region["TileEntities"]:
            x, y, z = _point(tag)
            raw.fill((x + dx, y + dy, z + dz), tag)
        entities += [entity.get("id") for entity in region.get("Entities", [])]
        ticks += [tick.get("Block") for tick in region.get("PendingBlockTicks", [])]
        ticks += [tick.get("Fluid") for tick in region.get("PendingFluidTicks", [])]
    raw.ignored("entities", entities)
    raw.ignored("pending ticks", ticks)
    if raw.declared["blocks"] != len(raw.states):
        raw.notes.append(f"{raw.declared['blocks']} blocks stated, {len(raw.states)} read: file may be damaged")
    return raw


def _read_schem(root: dict) -> Raw:
    root = root.get("Schematic", root)
    if root["Version"] not in (2, 3):
        raise ValueError(f"Sponge version {root['Version']} not supported (2 and 3 are)")
    # These sizes are unsigned short integers.
    raw = Raw(root["DataVersion"], tuple(root[key] & 0xFFFF for key in ("Width", "Height", "Length")))
    raw.declared, raw.credits = {"size": raw.size}, _credits(root.get("Metadata", {}))
    held = root if root["Version"] == 2 else root["Blocks"]
    palette = sorted(held["Palette"], key=held["Palette"].get)
    if sorted(held["Palette"].values()) != list(range(len(palette))):
        raise ValueError("the palette has missing or repeated numbers")
    indices = _read_varints(held["BlockData" if root["Version"] == 2 else "Data"], _volume(raw.size))
    for pos, index in zip(_cells(raw.size), indices):
        raw.put(pos, _pick(palette, index))
    # Some tools keep in version 2 the name this list had in version 1.
    for tag in held.get("BlockEntities") or held.get("TileEntities") or []:
        raw.fill(_ints(tag["Pos"]), tag if root["Version"] == 2 else {**tag.get("Data", {}), "Id": tag["Id"]})
    raw.ignored("entities", [entity.get("Id") for entity in root.get("Entities", [])])
    return raw


def read(path: Path) -> Raw:
    """Raw reading, from any version of the game. To make use of it, go through ``load``."""
    path = Path(path)
    reader, data = _format(path)[0], path.read_bytes()
    try:
        return reader(nbt.loads(data))
    except ValueError as e:
        raise FileError(f"{path.name}: {e}") from None
    except Exception as e:  # A damaged file can make any operation fail.
        raise FileError(f"{path.name}: unexpected contents ({type(e).__name__}: {e})") from None


def ignored_content(pos: Pos, kind: str | None, state: str | None) -> str:
    return f"contents ignored at {pos}: {kind or 'without a type'}, on {state or 'an empty cell'}"


def assemble(raw: Raw) -> tuple[Circuit, list[str]]:
    """The circuit of a file from the current version, and the contents that do not match their block."""
    if not raw.states:
        raise ValueError("no block")
    circuit, strays = Circuit(), dict(raw.contents)
    circuit.credits = list(raw.credits)
    for pos, state in raw.states.items():
        kind, data = raw.contents.get(pos, (None, {}))
        fits = blocks.entity(state) is not None and kind in (None, blocks.entity(state))
        if fits:
            strays.pop(pos, None)
        circuit.set(pos, state, nbt=nbt.text(data) if fits and data else None)
    return circuit, cited([ignored_content(pos, kind, raw.states.get(pos)) for pos, (kind, _) in strays.items()])


def accept(raw: Raw, operator_blocks: bool = False) -> tuple[Circuit, list[str]]:
    """Like ``assemble``, for a file from elsewhere: refuses operator-only blocks, except with
    ``operator_blocks``, and always removes the commands hidden in clickable texts."""
    names = {pos: blocks.split(state)[0] for pos, state in raw.states.items()}
    reserved = [f"{name} at {pos}" for pos, name in names.items() if name in OPERATOR_BLOCKS]
    if reserved and not operator_blocks:
        raise ValueError("operator-only blocks: " + ", ".join(cited(reserved)))
    clicks = sum(_count_clicks(data) for _, data in raw.contents.values())
    contents = {pos: (kind, _without_hidden(data)) for pos, (kind, data) in raw.contents.items()}
    circuit, notes = assemble(replace(raw, contents=contents))
    if clicks:
        s = "s" if clicks > 1 else ""
        notes.append(f"{clicks} clickable command{s} removed")
    return circuit, notes


def _without_hidden(tag):
    if type(tag) is dict:
        return {key: _without_hidden(value) for key, value in tag.items() if key not in HIDDEN}
    return [_without_hidden(value) for value in tag] if type(tag) is list else tag


def _count_clicks(tag) -> int:
    inner = tag.values() if type(tag) is dict else tag if type(tag) is list else ()
    return (type(tag) is dict and CLICK in tag) + sum(map(_count_clicks, inner))


def load(path: Path, operator_blocks: bool = False) -> tuple[Circuit, list[str]]:
    """The circuit of the file, and what could not be kept. A file has no ports. See ``accept``."""
    path = Path(path)
    raw = read(path)
    known = blocks.data()
    if raw.data_version != known["data_version"]:
        raise FileError(f"{path.name}: data version {raw.data_version}, only {known['data_version']} "
                        f"(Minecraft {known['game_version']}) is supported")
    try:
        circuit, lost = accept(raw, operator_blocks)
    except ValueError as e:
        raise FileError(f"{path.name}: {e}") from None
    return circuit, raw.notes + lost


# --- Writing

@dataclass
class _Grid:
    """A circuit ready to write: a palette that starts with air, and one number per cell."""
    size: Pos
    palette: list[str]
    indices: list[int]
    contents: dict[Pos, tuple[str, dict]]
    credits: str

    @classmethod
    def of(cls, circuit: Circuit) -> "_Grid":
        data = circuit.to_json(unchecked=True)
        size, cells, contents, palette = tuple(data["size"]), {}, {}, {AIR: 0}
        for block in data["blocks"]:
            pos, state = tuple(block["pos"]), block["state"]
            if "items" in block:
                raise ValueError(f"at {pos}, the items of {state} have not been read yet: "
                                 "call settled() first, or give them as nbt")
            cells[pos] = palette.setdefault(state, len(palette))
            if "nbt" in block:
                contents[pos] = (blocks.entity(state), nbt.parse(block["nbt"]))
        return cls(size, list(palette), [cells.get(pos, 0) for pos in _cells(size)], contents, circuit.credit_line())

    def tags(self, name: str, properties: str) -> list[dict]:
        return [state_tag(state, name, properties) for state in self.palette]


def _write_nbt(grid: _Grid, title: str) -> bytes:
    listed = []
    for pos, index in zip(_cells(grid.size), grid.indices):
        block = {"pos": list(map(Int, pos)), "state": Int(index)}
        if pos in grid.contents:
            kind, data = grid.contents[pos]
            block["nbt"] = {"id": kind, **data}
        listed.append(block)
    return nbt.dumps({"DataVersion": Int(blocks.data()["data_version"]), "size": list(map(Int, grid.size)),
                      "palette": grid.tags("id", "properties"), "blocks": listed, "entities": [],
                      **({"author": grid.credits} if grid.credits else {})})


def _write_litematic(grid: _Grid, title: str) -> bytes:
    now = Long(time.time() * 1000)
    region = {"BlockStatePalette": grid.tags("Name", "Properties"),
              "BlockStates": LongArray(_pack(grid.indices, _bits(grid.palette))),
              "TileEntities": [{"id": kind, **_point_tag(pos), **data} for pos, (kind, data) in grid.contents.items()],
              "Entities": [], "PendingBlockTicks": [], "PendingFluidTicks": [],
              "Position": _point_tag((0, 0, 0)), "Size": _point_tag(grid.size)}
    return nbt.dumps({
        "MinecraftDataVersion": Int(blocks.data()["data_version"]), "Version": Int(7), "SubVersion": Int(1),
        "Metadata": {"Name": title, "Author": OURSELVES, "Description": grid.credits, "RegionCount": Int(1),
                     "TotalVolume": Int(_volume(grid.size)), "TotalBlocks": Int(sum(map(bool, grid.indices))),
                     "TimeCreated": now, "TimeModified": now, "EnclosingSize": _point_tag(grid.size)},
        "Regions": {title: region}})


def _write_schem(grid: _Grid, title: str) -> bytes:
    width, height, length = map(Short, grid.size)
    return nbt.dumps({
        "Version": Int(2), "DataVersion": Int(blocks.data()["data_version"]),
        "Metadata": {"Name": title, "Author": OURSELVES, "Date": Long(time.time() * 1000),
                     **({"Description": grid.credits} if grid.credits else {})},
        "Width": width, "Height": height, "Length": length, "Offset": IntArray([0, 0, 0]),
        "PaletteMax": Int(len(grid.palette)), "Palette": {state: Int(i) for i, state in enumerate(grid.palette)},
        "BlockData": ByteArray(_varints(grid.indices)),
        "BlockEntities": [{"Id": kind, "Pos": IntArray(pos), **data} for pos, (kind, data) in grid.contents.items()],
    }, name="Schematic")


FORMATS = {".nbt": (_read_nbt, _write_nbt), ".litematic": (_read_litematic, _write_litematic),
           ".schem": (_read_schem, _write_schem)}


def _format(path: Path) -> tuple:
    if path.suffix.lower() not in FORMATS:
        raise FileError(f"{path.name}: unknown extension; possible: {', '.join(FORMATS)}")
    return FORMATS[path.suffix.lower()]


def save(circuit: Circuit, path: Path, title: str = "") -> None:
    """Writes the circuit in the format of the extension. The empty cells of the frame are written as air."""
    path = Path(path)
    writer = _format(path)[1]
    try:
        data = writer(_Grid.of(circuit), title or path.stem)
    except CircuitError:
        raise
    except ValueError as e:
        raise FileError(f"{path.name}: {e}") from None
    path.write_bytes(data)
