"""3D view of a circuit, with the shapes and textures of the game the lab installed.

Nothing of the game is kept in the project: everything is read again from its jar, then put in the page. A resource
pack stored in ``PACKS`` goes before the game: some show the strength of wires, the direction and state of components.
"""
import base64
import json
import math
import re
import zipfile
from collections.abc import Iterable
from html import escape
from pathlib import Path
from typing import NamedTuple

from redkit import blocks, lab
from redkit.circuit import AIR, OPPOSITE, SIDES, Circuit
from redkit.replay import Replay

Point = tuple[float, float, float]

ASSETS = "assets/minecraft/"
PACKS = Path.home() / "Redstone" / "packs"
SCRIPT = Path(__file__).resolve().parent / "data" / "view.js"
MIDDLE = (.5, .5, .5)
# The corners of a face, in the order the texture is laid: top left, bottom left, bottom right, top right.
CORNERS = {"down": ((0, 0, 1), (0, 0, 0), (1, 0, 0), (1, 0, 1)), "up": ((0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0)),
           "north": ((1, 1, 0), (1, 0, 0), (0, 0, 0), (0, 1, 0)), "south": ((0, 1, 1), (0, 0, 1), (1, 0, 1), (1, 1, 1)),
           "west": ((0, 1, 0), (0, 0, 0), (0, 0, 1), (0, 1, 1)), "east": ((1, 1, 1), (1, 0, 1), (1, 0, 0), (1, 1, 0))}
# The light of the game, which only depends on the side.
LIGHT = {"up": 1, "north": .8, "south": .8, "west": .6, "east": .6, "down": .5}
INVISIBLE = {"air", "cave_air", "void_air", "barrier", "light", "structure_void", "moving_piston"}
WHITE, WATER, PLANT = (1, 1, 1), (.25, .46, .89), (.57, .74, .35)
# Their model plans for a tint the game does not give them.
UNTINTED = {"lava_cauldron", "powder_snow_cauldron", "stonecutter"}
LID_TURNS = {"south": 0, "west": 90, "north": 180, "east": 270}
SHULKER_TURNS = {"up": ("x", 0), "down": ("x", 180), "south": ("x", 90), "north": ("x", -90), "west": ("z", 90),
                 "east": ("z", -90)}

# A single grey dot, for what the view cannot draw.
GREY = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAAAAAA6fptVAAAACklEQVR4nGOYBQAAnACbqKSu3AAAAABJRU5ErkJggg==")

STYLE = """
#view canvas{display:block;width:100%;height:62vh;min-height:300px;border-radius:8px;cursor:grab;touch-action:none}
#view .bar{display:flex;gap:26px;align-items:center;flex-wrap:wrap;margin-top:8px}#view input{vertical-align:middle}#view [type=range]{width:220px}
#view .north{display:inline-block;font-size:20px;line-height:1}#view .key{margin:4px 0}
"""


class Face(NamedTuple):
    """A textured quadrilateral. Corners in blocks, texture from 0 to 1 from the top left.

    ``side`` gives the light, ``cull`` the side of the neighbour that can hide it.
    """
    texture: str
    corners: tuple[Point, ...]
    uv: tuple[tuple[float, float], ...]
    side: str
    cull: str | None
    color: Point


def jar() -> Path | None:
    """The game, in the lab's cache and in redkit's version. None if it is not there."""
    version = blocks.data()["game_version"]
    cache = lab.LAB_DIR / ".gradle" / "loom-cache" / "minecraftMaven" / "net" / "minecraft"
    return next(iter(sorted(cache.glob(f"*/{version}/*-{version}.jar"))), None)


# --- Geometry

def _turned(point: Point, axis: str, degrees: float, center: Point = MIDDLE, scale: float = 1) -> Point:
    """Counter-clockwise around the axis. ``scale`` enlarges what is perpendicular to it."""
    c, s = math.cos(math.radians(degrees)) * scale, math.sin(math.radians(degrees)) * scale
    x, y, z = (value - middle for value, middle in zip(point, center))
    x, y, z = {"x": (x, y * c - z * s, y * s + z * c), "y": (x * c + z * s, y, z * c - x * s),
               "z": (x * c - y * s, x * s + y * c, z)}[axis]
    return x + center[0], y + center[1], z + center[2]


def _toward(corners: tuple[Point, ...]) -> str:
    """The side this quadrilateral looks at, to the nearest."""
    (ax, ay, az), (bx, by, bz) = ([b - a for a, b in zip(corners[1], corners[i])] for i in (2, 0))
    normal = ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx
    return max(SIDES, key=lambda side: sum(a * b for a, b in zip(SIDES[side], normal)))


def _projected(side: str, point: Point) -> tuple[float, float]:
    """Where a texture laid straight on this side falls at this point."""
    x, y, z = point
    return {"up": (x, z), "down": (x, 1 - z), "north": (1 - x, 1 - y), "south": (x, 1 - y), "west": (z, 1 - y),
            "east": (1 - z, 1 - y)}[side]


def _between(low: Point, high: Point, side: str) -> tuple[Point, ...]:
    return tuple(tuple(b if far else a for a, b, far in zip(low, high, corner)) for corner in CORNERS[side])


def _rectangle(left: float, top: float, right: float, bottom: float) -> tuple[tuple[float, float], ...]:
    return (left, top), (left, bottom), (right, bottom), (right, top)


def _tint(name: str, props: dict[str, str]) -> Point:
    if name == "redstone_wire":
        power = int(props["power"]) / 15
        return power * .6 + (.4 if power else .3), max(power ** 2 * .7 - .5, 0), max(power ** 2 * .6 - .7, 0)
    if name in UNTINTED:
        return WHITE
    return WATER if "water" in name or name == "bubble_column" else PLANT


# --- What the game draws with its code, and whose shape is not in the jar

def _fluid(name: str, level: int) -> list[Face]:
    top = 1 if level >= 8 else (14.2 - 1.6 * level) / 16
    color = WATER if name == "water" else WHITE
    return [Face(f"block/{name}_still", corners, tuple(_projected(side, corner) for corner in corners), side, side, color)
            for side in SIDES for corners in (_between((0, 0, 0), (1, top, 1), side),)]


def _unfolded(texture: str, u: int, v: int, low: Point, size: Point, turn, flipped: bool = False) -> list[Face]:
    """An entity box, in sixteenths. Its unfolding starts at (u, v) of a 64 by 64 texture.

    ``flipped``: the drawing of chests is stored upside down.
    """
    w, h, d = size
    places = {"up": (u + d, v, u + d + w, v + d), "down": (u + d + w, v, u + d + 2 * w, v + d),
              "west": (u, v + d, u + d, v + d + h), "north": (u + d, v + d, u + d + w, v + d + h),
              "east": (u + d + w, v + d, u + 2 * d + w, v + d + h),
              "south": (u + 2 * d + w, v + d, u + 2 * d + 2 * w, v + d + h)}
    if flipped:
        places = {side: places[OPPOSITE[side]] if side in ("up", "down") else (right, bottom, left, top)
                  for side, (left, top, right, bottom) in places.items()}
    high, found = tuple(a + b for a, b in zip(low, size)), []
    for side, place in places.items():
        corners = tuple(turn(tuple(value / 16 for value in corner)) for corner in _between(low, high, side))
        found.append(Face(texture, corners, _rectangle(*(value / 64 for value in place)), _toward(corners), None, WHITE))
    return found


def _chest(name: str, props: dict[str, str]) -> list[Face]:
    words = name.removeprefix("waxed_").removesuffix("chest").strip("_").split("_")
    # “oxidized_copper_chest” has “copper_oxidized” as its texture.
    kind, part = "_".join(reversed(words)) or "normal", props.get("type", "single")
    texture = f"entity/chest/{kind}" + ("" if part == "single" else f"_{part}")
    left, width, lock, lock_width = {"single": (1, 14, 7, 2), "left": (1, 15, 15, 1), "right": (0, 15, 0, 1)}[part]

    def turn(point: Point) -> Point:
        return _turned(point, "y", -LID_TURNS[props["facing"]])

    return [face for v, low, size in ((19, (left, 0, 1), (width, 10, 14)), (0, (left, 9, 1), (width, 5, 14)),
                                      (0, (lock, 7, 15), (lock_width, 4, 1)))
            for face in _unfolded(texture, 0, v, low, size, turn, flipped=True)]


def _shulker_box(name: str, props: dict[str, str]) -> list[Face]:
    texture = "_".join(filter(None, ["entity/shulker/shulker", name.removesuffix("shulker_box").strip("_")]))
    axis, degrees = SHULKER_TURNS[props["facing"]]

    def turn(point: Point) -> Point:
        return _turned(point, axis, degrees)

    return (_unfolded(texture, 0, 28, (0, 0, 0), (16, 8, 16), turn)
            + _unfolded(texture, 0, 0, (0, 4, 0), (16, 12, 16), turn))


# --- What the jar describes

def _matches(when: dict, props: dict[str, str]) -> bool:
    if "OR" in when:
        return any(_matches(one, props) for one in when["OR"])
    if "AND" in when:
        return all(_matches(one, props) for one in when["AND"])
    return all(props[key] in str(value).split("|") for key, value in when.items())


def _first(apply: dict | list) -> dict:
    """The game draws lots between several looks: the first one will do."""
    return apply[0] if type(apply) is list else apply


class Assets:
    """The shapes and textures of a jar of the game, and of packs placed before it. The first pack wins."""

    def __init__(self, jar: Path, packs: Iterable[Path] = ()):
        self._layers = [zipfile.ZipFile(path) for path in (*packs, jar)]
        self._jar, self._game = jar, None
        self._read, self._models = {}, {}

    def _file(self, path: str) -> bytes:
        for layer in self._layers[:-1]:
            if f"{ASSETS}{path}" in layer.NameToInfo:
                return layer.read(f"{ASSETS}{path}")
        return self._layers[-1].read(f"{ASSETS}{path}")

    def _json(self, path: str) -> dict:
        if path not in self._read:
            self._read[path] = json.loads(self._file(f"{path}.json"))
        return self._read[path]

    def texture(self, name: str) -> bytes:
        """The PNG image, as it is."""
        return self._file(f"textures/{name}.png")

    def faces(self, state: str) -> list[Face]:
        """The shape of a state, the block taking the cube from (0, 0, 0) to (1, 1, 1)."""
        if len(self._layers) == 1:
            return self._drawn(state)
        try:
            found = self._drawn(state)
            for face in found:
                self.texture(face.texture)
            return found
        except Exception:
            # A pack may be badly written, or meant for another version: this block keeps the look of the game.
            self._game = self._game or Assets(self._jar)
            return self._game.faces(state)

    def _drawn(self, state: str) -> list[Face]:
        name, props = blocks.split(blocks.full(state))
        name = name.removeprefix("minecraft:")
        if name in INVISIBLE:
            return []
        if name in ("water", "bubble_column", "lava"):
            return _fluid("lava" if name == "lava" else "water", int(props.get("level", 0)))
        if name.endswith("chest"):
            found = _chest(name, props)
        elif name.endswith("shulker_box"):
            found = _shulker_box(name, props)
        else:
            parts, tint = self._parts(name, props), _tint(name, props)
            found = [face for part in parts for face in self._part(part, tint)] or self._plain_cube(parts[0]["model"])
        return found + (_fluid("water", 0) if props.get("waterlogged") == "true" else [])

    def _parts(self, name: str, props: dict[str, str]) -> list[dict]:
        """The models of this state, with their rotation."""
        described = self._json(f"blockstates/{name}")
        for wanted, apply in described.get("variants", {}).items():
            if all(props[key] == value for key, value in (pair.split("=") for pair in wanted.split(",") if pair)):
                return [_first(apply)]
        return [_first(part["apply"]) for part in described.get("multipart", [])
                if "when" not in part or _matches(part["when"], props)]

    def _model(self, name: str) -> tuple[dict, list[dict]]:
        """The textures and boxes of a model, completed by its parents."""
        if name not in self._models:
            own = self._json(f"models/{name.removeprefix('minecraft:')}")
            textures, elements = self._model(own["parent"]) if "parent" in own else ({}, [])
            self._models[name] = {**textures, **own.get("textures", {})}, own.get("elements", elements)
        return self._models[name]

    def _plain_cube(self, model: str) -> list[Face]:
        """For the few blocks the game draws otherwise: their material, in their place."""
        texture = _resolved("particle", self._model(model)[0])
        return [Face(texture, CORNERS[side], _rectangle(0, 0, 1, 1), side, side, WHITE) for side in SIDES]

    def _part(self, part: dict, tint: Point) -> list[Face]:
        textures, elements = self._model(part["model"])
        turns = [(axis, -part[axis]) for axis in "xyz" if part.get(axis)]

        def turn(point: Point) -> Point:
            for axis, degrees in turns:
                point = _turned(point, axis, degrees)
            return point

        found = []
        for element in elements:
            low, high = ([value / 16 for value in element[key]] for key in ("from", "to"))
            for side, face in element["faces"].items():
                corners = _between(low, high, side)
                uv = _rectangle(*(value / 16 for value in face["uv"])) if "uv" in face else [
                    _projected(side, corner) for corner in corners]
                shift = face.get("rotation", 0) // 90
                uv = tuple(uv[(i + shift) % 4] for i in range(4))
                if part.get("uvlock"):
                    uv = _locked(uv, side, turn)
                if "rotation" in element:
                    corners = [_leaned(corner, element["rotation"]) for corner in corners]
                corners = tuple(map(turn, corners))
                cull = face.get("cullface")
                found.append(Face(_resolved(face["texture"], textures), corners, uv,
                                  element.get("shade_direction_override", _toward(corners)),
                                  cull and _toward([turn(corner) for corner in CORNERS[cull]]),
                                  tint if "tintindex" in face else WHITE))
        return found


def _resolved(reference: str, textures: dict) -> str:
    """“#top” refers to another entry, which may itself refer further."""
    while reference.removeprefix("#") in textures:
        found = textures[reference.removeprefix("#")]
        reference = found["sprite"] if type(found) is dict else found
    return reference.removeprefix("minecraft:")


def _leaned(point: Point, rotation: dict) -> Point:
    """The rotation of a box of its own, which may enlarge it so that it still touches the edges."""
    center = tuple(value / 16 for value in rotation["origin"])
    turns = [(rotation["axis"], rotation["angle"])] if "axis" in rotation else [
        (axis, rotation[axis]) for axis in "xyz" if axis in rotation]
    for axis, degrees in turns:
        angle = math.radians(degrees)
        scale = 1 / max(abs(math.cos(angle)), abs(math.sin(angle))) if rotation.get("rescale") else 1
        point = _turned(point, axis, degrees, center, scale)
    return point


def _locked(uv: tuple[tuple[float, float], ...], side: str, turn) -> tuple[tuple[float, float], ...]:
    """The texture stays straight when the block turns: we follow where the corners of a whole face go."""
    corners = [turn(corner) for corner in CORNERS[side]]
    now = _toward(corners)
    origin, down, _, right = (_projected(now, corner) for corner in corners)
    return tuple(tuple(round(o + u * (r - o) + v * (d - o), 6) for o, r, d in zip(origin, right, down)) for u, v in uv)


# --- The page

def _credited(pack: Path) -> str:
    """The name of the pack, and how its author introduces it. Raises an error, of any type, if it is unreadable."""
    with zipfile.ZipFile(pack) as file:
        try:
            about = json.loads(file.read("pack.mcmeta"))["pack"]["description"]
        except (KeyError, TypeError, ValueError):
            about = None
    # “§7” is a colour of the game.
    words = " ".join(re.sub("§.", "", about).split()) if type(about) is str else ""
    return f"{pack.stem} ({words})" if words else pack.stem


def html(circuit: Circuit, replay: Replay | None = None) -> str:
    """The view with the textures of the game, for the user alone. ``look.html`` gives the one to share."""
    path = jar()
    if path is None:
        return ('<p class="key">No 3D view: it reads the textures from the game installed by the lab, not found '
                'here. The layers are enough.</p>')
    packs, broken = {}, []
    for pack in sorted(PACKS.glob("*.zip")):
        try:
            packs[pack] = _credited(pack)
        except Exception:
            # A pack that is cut short, damaged or locked with a password must not lose the page.
            broken.append(pack.name)
    origin = "Mojang textures read from your game" + (f", and from {', '.join(packs.values())}" if packs else "")
    origin += ": keep this page to yourself." + (f" Unreadable, ignored: {', '.join(broken)}." if broken else "")
    return fragment(circuit, Assets(path, packs), origin, (.62, .72, .82), replay=replay)


def _controls(replay: Replay) -> str:
    """The buttons that play a trial."""
    speeds = "".join(f'<option value="{value}"{" selected" if value == .25 else ""}>{name}</option>'
                     for value, name in ((1, "that of the game"), (.5, "1/2"), (.25, "1/4"), (.1, "1/10")))
    return ('<div class="bar trial"><button type="button" class="play">Play</button>'
            '<button type="button" class="back">One tick back</button><button type="button" class="next">One tick on</button>'
            f'<label>Tick <output>0</output> <input type="range" min="0" max="{replay.end}" value="0"></label>'
            f'<label>Speed <select>{speeds}</select></label><span class="action"></span></div>'
            '<p class="key">“Play” replays a trial recorded in the real game, tick by tick: 20 ticks make a second. '
            'Moments when nothing changes are shortened.'
            + (f" The recording stopped at tick {replay.end}, before the end of the trial." if replay.cut else "") + "</p>")


def fragment(circuit: Circuit, assets, origin: str, background: Point, smooth: bool = False,
             replay: Replay | None = None) -> str:
    """The view, ready to go into a page: it needs neither network nor any other file.

    ``assets`` gives the shape of a state and its pictures: ``Assets``, or ``look.Look``. ``replay`` adds a trial to play.
    """
    sides, unknown = list(SIDES), set()
    images, textures, shapes, cells = {"": GREY}, {}, {}, []

    def faces(state: str) -> list[Face]:
        try:
            found = assets.faces(state)
            for name in {face.texture for face in found} - images.keys():
                images[name] = assets.texture(name)
            return found
        except Exception:
            # The page is written after the trials: an impossible drawing must not lose them.
            unknown.add(blocks.split(state)[0].removeprefix("minecraft:"))
            return [Face("", CORNERS[side], _rectangle(0, 0, 1, 1), side, side, WHITE) for side in SIDES]

    def shape(state: str) -> int:
        return -1 if state == AIR else shapes.setdefault(state, len(shapes))

    low, high = circuit.corners()
    start = {pos: block.state for pos, block in circuit.blocks.items() if block.state != AIR}
    if replay and not replay.changes:
        replay = None
    if replay:
        # What a piston pushes may leave the circuit, and fill cells that start empty.
        filled = [pos for _, pos, state in replay.changes if state != AIR] + [slide.pos for slide in replay.slides]
        low, high = (tuple(pick(values) for values in zip(corner, *filled)) for pick, corner in ((min, low), (max, high)))
        start |= {pos: AIR for pos in [pos for _, pos, _ in replay.changes] + filled if pos not in start}
    for pos, state in start.items():
        cells += [value - first for value, first in zip(pos, low)]
        cells.append(shape(state))
    played = replay and _played(replay, {pos: number for number, pos in enumerate(start)}, low, shape)
    listed = [{"name": state.removeprefix("minecraft:"), "decor": blocks.decor(state), "faces": [
        [textures.setdefault(face.texture, len(textures)), _short(corner for corners in face.corners for corner in corners),
         _short(value for pair in face.uv for value in pair), sides.index(face.cull) if face.cull else -1,
         _short(value * LIGHT[face.side] for value in face.color)] for face in faces(state)]} for state in shapes]
    data = {"low": low, "size": [b - a + 1 for a, b in zip(low, high)], "cells": cells, "shapes": listed, "background": background, "smooth": smooth,
            "sides": list(SIDES.values()), "ports": {name: port.pos for name, port in circuit.ports.items()},
            "textures": ["data:image/png;base64," + base64.b64encode(images[name]).decode() for name in textures]}
    if played:
        data["replay"] = played
    # A port's name is free: it must not be able to close the tag.
    plain = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return (f'<style>{STYLE}</style>'
            '<div id="view"><canvas tabindex="0" role="img" aria-label="3D view of the circuit"></canvas>'
            + (_controls(replay) if replay else "")
            + '<div class="bar"><label>Layers 1 to <output class="top"></output> <input type="range" min="1" class="cut"></label>'
            '<label><input type="checkbox"> See through the walls</label><button type="button" class="save">Save a picture</button>'
            '<span>North <b class="north">↑</b></span></div>'
            '<p class="key info">Drag: turn. Wheel, after a click: zoom. Right click: move. '
            'Hover: name and position.</p>'
            f'<p class="key">{escape(origin)}</p>'
            + (f'<p class="key">Unknown shape, drawn as a cube: {escape(", ".join(sorted(unknown)))}.</p>'
               if unknown else "") + '</div>'
            f'<script type="application/json" id="view-data">{plain}</script>'
            f'<script>{SCRIPT.read_text(encoding="utf-8")}</script>')


def _played(replay: Replay, cells: dict, low: Point, shape) -> dict:
    """The trial, with the numbers of the cells and of the shapes."""
    changes = {}
    for t, pos, state in replay.changes:
        changes.setdefault(t, []).extend((cells[pos], shape(state)))
    slides = [[slide.start, slide.end, *(value - first for value, first in zip(slide.pos, low)), *slide.step, shape(slide.state)]
              for slide in replay.slides]
    return {"changes": list(changes.items()), "slides": slides, "actions": replay.actions, "end": replay.end}


def _short(values) -> list[float]:
    # A chest texture is cut in sixty-fourths: it takes six decimals.
    return [round(value, 6) for value in values]
