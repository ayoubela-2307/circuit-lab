"""Our own drawing of the blocks, made to read a circuit: nothing here comes from a file of the game.

``Look`` offers what ``view.Assets`` offers, the shape of a state and its pictures, so the same viewer shows both. The
name of a picture says everything about it: ``colour pattern mark ink``. Strengths, delays, modes and outputs are
written on the blocks; walls stay calm.
"""
import functools
import math
import re
import struct
import zlib
from collections.abc import Callable
from typing import NamedTuple

from redkit import blocks, view
from redkit.circuit import OPPOSITE, SIDES, Circuit
from redkit.replay import Replay
from redkit.view import CORNERS, LIGHT, Face, Point

SIZE = 64
FLAT = ("west", "east", "north", "south")
# In a picture laid on a side of a block that looks north, where north is.
TOWARD_NORTH = {"up": "up", "down": "down", "west": "left", "east": "right"}
# How to turn a block that looks north so that it looks elsewhere.
TURNS = {"north": ("y", 0), "west": ("y", 90), "south": ("y", 180), "east": ("y", -90), "up": ("x", 90), "down": ("x", -90)}
TURN_LEFT = {"north": "west", "west": "south", "south": "east", "east": "north"}

INK, PALE, RED, DARK_RED = "#23252b", "#eceef1", "#ff4326", "#54211c"
PLATE, IRON, WOOD, STONE = "#cbc7bd", "#54585f", "#b48a55", "#8b8e94"

DYES = {"white": "#e4e8e8", "light_gray": "#9a9a92", "gray": "#474c50", "black": "#22222a", "brown": "#7a4f30",
        "red": "#a92c25", "orange": "#ec7a1c", "yellow": "#f2c52e", "lime": "#77b822", "green": "#5a7320",
        "cyan": "#198b95", "light_blue": "#43b2dc", "blue": "#393ca0", "purple": "#7e2fae", "magenta": "#bf49b5",
        "pink": "#ee92b0"}
# The first word found in the name gives the colour: the most precise come first.
MATERIALS = {
    "redstone": "#b02a1c", "blackstone": "#34303a", "deepslate": "#4d4e55", "end_stone": "#dcdfa6", "sandstone": "#d9cd9c",
    "nether_brick": "#3d1f26", "mud": "#6d5a4d", "smooth_stone": "#a4a6aa", "cobble": "#7c7f84", "tuff": "#6a6e66",
    "andesite": "#898c8d", "diorite": "#c2c3c5", "granite": "#9b6f5e", "stone": "#85888d", "purpur": "#a77ba7",
    "prismarine": "#63a49a", "obsidian": "#40325f", "bedrock": "#3f4045", "quartz": "#e9e5dd", "calcite": "#dedfda",
    "snow": "#eef4f6", "ice": "#92b7f0", "clay": "#a1a7b3", "terracotta": "#98604a", "brick": "#985c4b",
    "netherrack": "#6f3434", "basalt": "#4e4f55", "magma": "#8a4522", "glowstone": "#d9ab63", "shroomlight": "#ef9a4d",
    "sea_lantern": "#bcd3cb", "sand": "#dccfa1", "gravel": "#827d7b", "podzol": "#5f4326", "dirt": "#82603f",
    "grass": "#719a48", "moss": "#5b7030", "farmland": "#6d4a2c", "soul": "#514034", "sculk": "#12303a",
    "waxed_weathered": "#6c9a75", "weathered": "#6c9a75", "waxed_exposed": "#a17f69", "exposed": "#a17f69",
    "oxidized": "#53a386", "copper": "#c26d50", "iron": "#d6d7d8", "gold": "#f2cb45", "diamond": "#68dcd5",
    "emerald": "#30bd60", "lapis": "#25479c", "netherite": "#433d40", "amethyst": "#8763bd", "coal": "#202125",
    "bone": "#dedac5", "hay": "#ad9028", "pale_oak": "#ded4d1", "dark_oak": "#48301a", "oak": "#ae8e58",
    "spruce": "#765737", "birch": "#c8b67c", "jungle": "#a47754", "acacia": "#ab5e35", "mangrove": "#793a34",
    "cherry": "#e1b3ac", "bamboo": "#c6b054", "crimson": "#693148", "warped": "#2c6e6b", "poplar": "#c9b98f",
    "leaves": "#4d7a35", "wool": "#e4e8e8", "resin": "#dd6a25", "pumpkin": "#c97a1f", "melon": "#7d9a2c"}
WOODS = ("oak", "spruce", "birch", "jungle", "acacia", "mangrove", "cherry", "bamboo", "crimson", "warped", "poplar")

# Three dots by five, read line by line.
FONT = dict(zip("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-≥♪", (
    "75557 26227 71747 71717 55711 74717 74757 71122 75757 75717 25755 65656 34443 65556 74647 74644 34553 55755 72227 "
    "11152 55655 44447 57755 65555 25552 65644 25563 65655 34216 72222 55557 55552 55775 55255 55222 71247 00700 42407 "
    "32264").split()))


# --- Pictures

def _rgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def _hex(rgb) -> str:
    return "#" + "".join(f"{max(0, min(255, round(value))):02x}" for value in rgb)


def _shade(color: str, by: float) -> str:
    """Darker below 1, closer to white above."""
    return _hex(value * by if by <= 1 else value + (255 - value) * (by - 1) for value in _rgb(color))


class _Picture:
    """A square of ``SIZE`` dots, transparent at first."""

    def __init__(self):
        self.dots = bytearray(4 * SIZE * SIZE)

    def rectangle(self, left: float, top: float, right: float, bottom: float, color: str, alpha: int = 255) -> None:
        left, top, right, bottom = (max(0, min(SIZE, round(value))) for value in (left, top, right, bottom))
        for y in range(top, bottom):
            self.dots[4 * (y * SIZE + left):4 * (y * SIZE + right)] = bytes((*_rgb(color), alpha)) * (right - left)

    def shape(self, inside: Callable[[float, float], bool], color: str) -> None:
        """Paints over what is there, with soft edges. The coordinates go from 0 to ``SIZE``."""
        wanted = _rgb(color)
        for y in range(SIZE):
            for x in range(SIZE):
                part = sum(inside(x + i / 3, y + j / 3) for i in (.5, 1.5, 2.5) for j in (.5, 1.5, 2.5)) / 9
                if part:
                    at = 4 * (y * SIZE + x)
                    old = self.dots[at:at + 4]
                    self.dots[at:at + 4] = bytes((*(round(a + (b - a) * part) for a, b in zip(old, wanted)), old[3] or 255))

    def write(self, text: str, scale: int, top: int, color: str) -> None:
        left = (SIZE - (4 * len(text) - 1) * scale) // 2
        for rank, letter in enumerate(text):
            for row, bits in enumerate(FONT.get(letter, "00000")):
                for column in range(3):
                    if int(bits) >> 2 - column & 1:
                        x, y = left + (4 * rank + column) * scale, top + row * scale
                        self.rectangle(x, y, x + scale, y + scale, color)

    def png(self) -> bytes:
        def chunk(kind: bytes, data: bytes) -> bytes:
            return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

        rows = b"".join(b"\0" + self.dots[4 * SIZE * y:4 * SIZE * (y + 1)] for y in range(SIZE))
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


def _pattern(picture: _Picture, pattern: str, color: str) -> None:
    dark, light = _shade(color, .84), _shade(color, 1.12)
    if pattern == "none":
        return
    if pattern in ("glass", "jelly", "water"):
        picture.rectangle(0, 0, 64, 64, color, {"glass": 38, "jelly": 120, "water": 130}[pattern])
        if pattern == "glass":
            for spot in ((0, 0, 64, 3), (0, 61, 64, 64), (0, 0, 3, 64), (61, 0, 64, 64)):
                picture.rectangle(*spot, color)
        return
    if pattern in ("grate", "bars", "rungs", "rails"):
        lines = {"grate": [(i, 0, i + 6, 64) for i in range(0, 64, 14)] + [(0, i, 64, i + 6) for i in range(0, 64, 14)],
                 "bars": [(i, 0, i + 5, 64) for i in range(5, 64, 16)] + [(0, 0, 64, 4), (0, 60, 64, 64)],
                 "rungs": [(0, i, 64, i + 7) for i in (5, 21, 37, 53)] + [(6, 0, 13, 64), (51, 0, 58, 64)],
                 "rails": [(4, i, 60, i + 7) for i in (4, 20, 36, 52)]}[pattern]
        for spot in lines:
            picture.rectangle(*spot, color)
        if pattern == "rails":
            for left in (10, 48):
                picture.rectangle(left, 0, left + 6, 64, "#b9bcc2")
        return
    picture.rectangle(0, 0, 64, 64, color)
    if pattern == "bricks":
        for row in range(4):
            picture.rectangle(0, 16 * row + 14, 64, 16 * row + 16, dark)
            for x in (30, 62) if row % 2 else (14, 46):
                picture.rectangle(x, 16 * row, x + 2, 16 * row + 14, dark)
    elif pattern == "planks":
        for row in range(4):
            picture.rectangle(0, 16 * row + 14, 64, 16 * row + 16, dark)
            picture.rectangle((9, 41, 25, 52)[row], 16 * row, (9, 41, 25, 52)[row] + 2, 16 * row + 14, dark)
    elif pattern == "bark":
        for x in range(6, 64, 13):
            picture.rectangle(x, 0, x + 3, 64, dark)
    elif pattern == "rings":
        for i in (6, 16, 26):
            picture.rectangle(i, i, 64 - i, 64 - i, dark)
            picture.rectangle(i + 3, i + 3, 61 - i, 61 - i, color)
    elif pattern == "speckles":
        for i in range(26):
            x, y = i * 37 % 59, i * 23 % 61
            picture.rectangle(x, y, x + 5, y + 3, light if i % 2 else dark)
    elif pattern == "lamp":
        for i in (16, 40):
            picture.rectangle(i, 0, i + 8, 64, dark)
            picture.rectangle(0, i, 64, i + 8, dark)
        picture.rectangle(24, 24, 40, 40, light)
    # A fine edge: two blocks side by side can be counted.
    edge = _shade(color, .74)
    for spot in ((0, 0, 64, 2), (0, 62, 64, 64), (0, 0, 2, 64), (62, 0, 64, 64)):
        picture.rectangle(*spot, edge)


def _arrow(x: float, y: float, start: float) -> bool:
    """An arrow that points up, from ``start`` to the top."""
    return 8 <= y < 30 and abs(x - 32) <= (y - 8) * .82 or 30 <= y <= start and abs(x - 32) <= 6.5


TURNED = {"up": lambda x, y: (x, y), "down": lambda x, y: (x, 64 - y), "left": lambda x, y: (y, x), "right": lambda x, y: (y, 64 - x)}


def _mark(picture: _Picture, mark: str, ink: str) -> None:
    kind, _, detail = mark.partition(":")

    def ring(*edges: float) -> Callable[[float, float], bool]:
        return lambda x, y: any(a <= math.hypot(x - 32, y - 32) <= b for a, b in zip(edges[::2], edges[1::2]))

    if kind == "arrow":
        picture.shape(lambda x, y: _arrow(*TURNED[detail](x, y), 56), ink)
    elif kind == "aside":  # Leaves room for a figure on its right.
        picture.shape(lambda x, y: _arrow(x + 11, y + 2, 58), ink)
    elif kind == "after":  # The first quarter of the side belongs to something else.
        picture.shape(lambda x, y: _arrow(TURNED[detail](x, y)[0], TURNED[detail](x, y)[1] - 13, 45), ink)
    elif kind == "tip":
        picture.shape(lambda x, y: 3 <= TURNED[detail](x, y)[1] <= 15 and
                      abs(TURNED[detail](x, y)[0] - 32) <= (TURNED[detail](x, y)[1] - 3) * .9, ink)
    elif kind == "disc":
        picture.shape(ring(0, float(detail)), ink)
    elif kind == "rings":
        picture.shape(ring(0, 7, 14, 20, 26, 30), ink)
    elif kind == "drop":
        picture.shape(ring(0, 9, 17, 23), ink)
    elif kind == "eyes":
        for x in (10, 38):
            picture.rectangle(x, 14, x + 16, 30, ink)
        picture.rectangle(18, 42, 46, 50, ink)
    elif kind == "grid":
        for x in (10, 27, 44):
            for y in (10, 27, 44):
                picture.rectangle(x, y, x + 11, y + 11, ink)
    elif kind == "lines":
        for y, right in ((22, 54), (31, 46), (40, 50)):
            picture.rectangle(10, y, right, y + 3, ink)
    elif kind == "small":
        scale = 4 if len(detail) > 1 else 6
        picture.write(detail, scale, 32 - 5 * scale // 2, ink)
    elif kind == "big":
        scale = {1: 11, 2: 8}.get(len(detail), 5)
        picture.write(detail, scale, 32 - 5 * scale // 2, ink)
    elif kind == "name":
        words = [word[:8] for word in detail.upper().split("_")][:5]
        for rank, word in enumerate(words):
            picture.write(word, 2, 32 - 6 * len(words) + 12 * rank + 1, ink)


@functools.cache
def _png(name: str) -> bytes:
    color, pattern, mark, ink = name.split(" ")
    picture = _Picture()
    _pattern(picture, pattern, color)
    _mark(picture, mark, ink)
    return picture.png()


def _paint(color: str, pattern: str = "plain", mark: str = "-", ink: str = INK) -> str:
    return f"{color} {pattern} {mark} {ink}"


# --- Shapes, all described as if the block looked north

class Box(NamedTuple):
    """In sixteenths. ``pictures``: one for all the sides, or one per side; a missing side is not drawn."""
    low: Point
    high: Point
    pictures: str | dict[str, str]
    glow: bool = False
    lean: Callable[[Point], Point] | None = None


Turn = Callable[[Point], Point]


def _toward(facing: str) -> Turn:
    axis, degrees = TURNS[facing]
    return lambda point: view._turned(point, axis, degrees)


def _drawn(boxes: list[Box], turn: Turn = lambda point: point) -> list[Face]:
    found = []
    for box in boxes:
        low, high = (tuple(value / 16 for value in corner) for corner in (box.low, box.high))
        pictures = dict.fromkeys(SIDES, box.pictures) if type(box.pictures) is str else box.pictures
        for side, picture in pictures.items():
            corners = view._between(low, high, side)
            axis = next(i for i, step in enumerate(SIDES[side]) if step)
            touching = not box.lean and corners[0][axis] == max(SIDES[side][axis], 0)
            placed = tuple(tuple(round(value, 6) for value in turn(box.lean(corner) if box.lean else corner))
                           for corner in corners)
            now = view._toward(placed)
            # What glows does not depend on the side the light comes from.
            light = 1 / LIGHT[now] if box.glow else 1
            found.append(Face(picture, placed, tuple(tuple(min(max(value, 0), 1) for value in view._projected(side, corner))
                                                  for corner in corners), now,
                              now if touching else None, (light,) * 3))
    return found


def _label(text: str, at: Point, size: float, ink: str) -> Face:
    """Lies flat, always readable from the south, whichever way the block looks."""
    x, y, z = at
    half = size / 2
    corners = tuple((x + (2 * a - 1) * half, y, z + (2 * c - 1) * half) for a, _, c in CORNERS["up"])
    return Face(_paint("#000000", "none", f"big:{text}", ink), corners, view._rectangle(0, 0, 1, 1), "up", None, (1, 1, 1))


def _cube(pictures: str | dict[str, str], glow: bool = False) -> Box:
    return Box((0, 0, 0), (16, 16, 16), pictures, glow)


def _directed(color: str, ink: str, front: str, back: str, pattern: str = "plain") -> dict[str, str]:
    """Four sides with an arrow toward the front, which is north."""
    return {side: _paint(color, pattern, f"arrow:{way}", ink) for side, way in TOWARD_NORTH.items()} | {
        "north": front, "south": back}


def _on(props: dict[str, str], *keys: str) -> bool:
    return any(props.get(key) == "true" for key in keys) or props.get("power", "0") != "0"


def material(name: str) -> tuple[str, str]:
    """The colour and the pattern of a wall."""
    dye = max((dye for dye in DYES if name.startswith(dye + "_")), key=len, default=None)
    wood = any(word in name for word in WOODS)
    color = DYES[dye] if dye else next((color for word, color in MATERIALS.items() if word in name), "#9b9b9b")
    if dye and "terracotta" in name:
        color = _hex((a + b) / 2 for a, b in zip(_rgb(color), _rgb(MATERIALS["terracotta"])))
    if "glass" in name:
        return (color if dye else "#d5ebf2"), "glass"
    for word, pattern in (("grate", "grate"), ("brick", "bricks"), ("tiles", "bricks"), ("planks", "planks"), ("log", "bark"),
                          ("wood", "bark"), ("stem", "bark"), ("leaves", "speckles"), ("cobble", "speckles"),
                          ("gravel", "speckles"), ("_ore", "speckles"), ("dirt", "speckles"), ("mud", "plain")):
        if word in name:
            return color, pattern
    return color, "planks" if wood else "plain"


# --- Components

def _wire(props: dict[str, str]) -> list[Face]:
    power = int(props["power"])
    part = power / 15
    color = _hex((140 + 115 * part, 18 + 50 * part, 14 + 24 * part)) if power else "#43201e"
    arm, glow = _paint(color), power > 0
    boxes = [Box((3.5, 0, 3.5), (12.5, 1.2, 12.5), dict.fromkeys(FLAT, arm) | {
        "up": _paint(color, "plain", f"small:{power}", "#ffffff" if power else "#82504b")}, glow)]
    found = _drawn(boxes)
    for side in ("north", "west", "south", "east"):
        if props[side] != "none":
            arms = [Box((6.5, 0, 0), (9.5, .9, 4), arm, glow)]
            if props[side] == "up":
                arms.append(Box((6.5, 0, 0), (9.5, 16, .7), arm, glow))
            found += _drawn(arms, _toward(side))
    return found


def _post(x: float, z: float, lit: bool, height: float = 7) -> Box:
    return Box((x - 1.2, 2, z - 1.2), (x + 1.2, height, z + 1.2), _paint(RED if lit else DARK_RED), lit)


def _repeater(props: dict[str, str]) -> list[Face]:
    turn, on, delay = _toward(OPPOSITE[props["facing"]]), _on(props, "powered"), int(props["delay"])
    side, place = _paint(PLATE), 4 + 2 * delay
    boxes = [Box((0, 0, 0), (16, 2, 16), dict.fromkeys((*FLAT, "down"), side) | {
        "up": _paint(PLATE, "plain", "aside", "#d8341f" if on else INK)})]
    if props["locked"] == "true":
        boxes.append(Box((1, 2, place - 1), (9, 4.5, place + 1), _paint("#2b2d33")))
    else:
        boxes.append(_post(5.25, place, on, 6))
    return _drawn(boxes, turn) + [_label(str(delay), turn((12 / 16, 2.1 / 16, 9 / 16)), .62, INK)]


def _comparator(props: dict[str, str]) -> list[Face]:
    turn, on, subtract = _toward(OPPOSITE[props["facing"]]), _on(props, "powered"), props["mode"] == "subtract"
    boxes = [Box((0, 0, 0), (16, 2, 16), dict.fromkeys((*FLAT, "down"), _paint(PLATE)) | {
        "up": _paint(PLATE, "plain", "tip:up", "#d8341f" if on else INK)}),
        _post(2.8, 13.2, on, 5.5), _post(13.2, 13.2, on, 5.5), _post(8, 5.2, subtract, 4.5)]
    return _drawn(boxes, turn) + [_label("-" if subtract else "≥", turn((.5, 2.1 / 16, 11 / 16)), .62, INK)]


def _observer(props: dict[str, str]) -> list[Face]:
    on = _on(props, "powered")
    return _drawn([_cube(_directed("#63666d", RED if on else PALE, _paint("#63666d", "plain", "disc:13", RED if on else DARK_RED),
                                   _paint("#7d8087", "plain", "eyes", INK)))], _toward(OPPOSITE[props["facing"]]))


def _front(sticky: bool) -> str:
    return _paint(WOOD, "plain", "disc:20", "#6cc04a") if sticky else _paint(WOOD, "plain", "disc:9", "#8c673a")


def _piston(name: str, props: dict[str, str]) -> list[Face]:
    out = props["extended"] == "true"
    sides = {side: _paint(STONE, "plain", f"after:{way}", RED if out else INK) for side, way in TOWARD_NORTH.items()}
    boxes = [Box((0, 0, 4), (16, 16, 16), sides | {"north": _paint("#5e6167"), "south": _paint(STONE)})]
    if out:
        boxes.append(Box((6, 6, 0), (10, 10, 4), _paint(WOOD)))
    else:
        boxes.append(Box((0, 0, 0), (16, 16, 4), dict.fromkeys(TOWARD_NORTH, _paint(WOOD)) | {
            "north": _front(name.startswith("sticky"))}))
    return _drawn(boxes, _toward(props["facing"]))


def _piston_head(props: dict[str, str]) -> list[Face]:
    return _drawn([Box((0, 0, 0), (16, 16, 4), dict.fromkeys((*TOWARD_NORTH, "south"), _paint(WOOD)) | {
        "north": _front(props["type"] == "sticky")}), Box((6, 6, 4), (10, 10, 16), _paint(WOOD))], _toward(props["facing"]))


def _hopper(props: dict[str, str]) -> list[Face]:
    down, side = props["facing"] == "down", _paint(IRON)
    ink = PALE if props["enabled"] == "true" else RED
    boxes = [Box((0, 10, 0), (16, 14.5, 16), dict.fromkeys((*FLAT, "down"), side) | {
        "up": _paint("#3a3d43", "plain", "drop" if down else "arrow:up", ink)}),
        Box((0, 14.5, 0), (16, 16, 1.5), side), Box((0, 14.5, 14.5), (16, 16, 16), side),
        Box((0, 14.5, 1.5), (1.5, 16, 14.5), side), Box((14.5, 14.5, 1.5), (16, 16, 14.5), side),
        Box((4, 4, 4), (12, 10, 12), side),
        Box((6, 0, 6), (10, 4, 10), side) if down else Box((6, 4, 0), (10, 8, 4), side)]
    return _drawn(boxes, _toward("north" if down else props["facing"]))


def _shooter(name: str, props: dict[str, str]) -> list[Face]:
    """Dispenser, dropper and crafter."""
    color, facing = "#85878c", props.get("facing") or props["orientation"].split("_")[0]
    pictures = _directed(color, RED if _on(props, "triggered") else INK,
                         _paint(color, "plain", "drop" if name == "dispenser" else "disc:12", INK), _paint(color))
    if name == "crafter":
        pictures["up"] = _paint(color, "plain", "grid", INK)
    return _drawn([_cube(pictures)], _toward(facing))


def _torch(name: str, props: dict[str, str]) -> list[Face]:
    redstone = name.startswith("redstone")
    lit = props.get("lit", "true") == "true"
    fire = (RED if lit else DARK_RED) if redstone else "#5fe0e0" if name.startswith("soul") else "#ffc94a"
    on_wall = "wall" in name
    lean = (lambda point: view._turned(point, "x", -22.5, (.5, 3.5 / 16, 1))) if on_wall else None
    z, y = (15.5, 3) if on_wall else (8, 0)
    boxes = [Box((7, y, z - 1), (9, y + 7, z + 1), _paint("#7a5a36"), False, lean),
             Box((6.2, y + 7, z - 1.8), (9.8, y + 10.6, z + 1.8), _paint(fire), lit, lean)]
    return _drawn(boxes, _toward(props.get("facing", "north")))


def _attached(props: dict[str, str]) -> Turn:
    """For what clings to a floor, a wall or a ceiling. At first, the wall is at the south."""
    if props["face"] == "wall":
        return _toward(props["facing"])
    lying, facing = _toward("up" if props["face"] == "floor" else "down"), _toward(props["facing"])
    return lambda point: facing(lying(point))


def _lever(props: dict[str, str]) -> list[Face]:
    on = _on(props, "powered")
    # On the floor, a lever leans toward its facing when it is on; on a wall, it then points down.
    up = 45 if props["face"] == "ceiling" else -45

    def lean(point: Point) -> Point:
        return view._turned(point, "x", up if on else -up, (.5, .5, 14 / 16))

    return _drawn([Box((5, 4, 13), (11, 12, 16), _paint(STONE)),
                   Box((7.2, 7.2, 5), (8.8, 8.8, 14), _paint("#7a5a36"), False, lean),
                   Box((6.4, 6.4, 3), (9.6, 9.6, 6), _paint(RED if on else "#d9cbb0"), on, lean)], _attached(props))


def _button(name: str, props: dict[str, str]) -> list[Face]:
    on = _on(props, "powered")
    return _drawn([Box((5, 6, 15 if on else 14), (11, 10, 16), _paint(RED if on else _shade(material(name)[0], 1.15)), on)],
                  _attached(props))


def _lamp(name: str, props: dict[str, str]) -> list[Face]:
    lit = props["lit"] == "true"
    off = "#5b3d28" if name == "redstone_lamp" else _shade(material(name)[0], .6)
    mark = "disc:7" if props.get("powered") == "true" else "-"
    return _drawn([_cube(_paint("#ffce6b" if lit else off, "lamp", mark, RED), lit)])


def _rail(name: str, props: dict[str, str]) -> list[Face]:
    on = _on(props, "powered")
    tie = {"powered_rail": "#d9a92c", "detector_rail": "#8b8e94", "activator_rail": "#96584a"}.get(name, "#7a5a36")
    first, second = props["shape"].split("_")
    boxes = [Box((0, .6, 0), (16, .6, 16), {"up": _paint(tie, "rails", "disc:8" if on else "-", RED)})]
    if first == "ascending":
        def climb(point: Point) -> Point:
            x, y, z = point
            return x, y + 1 - z, z

        found = _drawn([boxes[0]._replace(lean=climb)], _toward(second))
        # Seen from below too.
        return found + [face._replace(corners=face.corners[::-1], uv=face.uv[::-1]) for face in found]
    if {first, second} in ({"north", "south"}, {"east", "west"}):
        return _drawn(boxes, _toward(first))
    # A bend: half of each way.
    return _drawn([Box((0, .6, 0), (16, .6, 8), boxes[0].pictures)], _toward(first)) + _drawn(
        [Box((0, .7, 0), (16, .7, 8), boxes[0].pictures)], _toward(second))


def _chest(name: str, props: dict[str, str]) -> list[Face]:
    color = {"chest": "#a5702d", "trapped_chest": "#a5702d", "ender_chest": "#2a3b3d"}.get(name) or material(name)[0]
    left, right = {"single": (1, 15), "left": (0, 15), "right": (1, 16)}[props.get("type", "single")]
    latch = {"single": (7, 9), "left": (0, 1), "right": (15, 16)}[props.get("type", "single")]
    return _drawn([Box((left, 0, 1), (right, 9.5, 15), _paint(color)), Box((left, 9.5, 1), (right, 14, 15), _paint(_shade(color, 1.1))),
                   Box((latch[0], 7, 0), (latch[1], 11, 1), _paint(RED if name == "trapped_chest" else "#d7d9dc"))],
                  _toward(props["facing"]))


def _tub(color: str, floor: float, content: str | None, height: float, glow: bool = False) -> list[Face]:
    """A composter or a cauldron: four walls, a bottom and what is inside."""
    side = _paint(color)
    boxes = [Box((0, 0, 0), (16, floor, 16), side)] + [
        Box((west, floor, north), (east, 16, south), side)
        for west, north, east, south in ((0, 0, 16, 2), (0, 14, 16, 16), (0, 2, 2, 14), (14, 2, 16, 14))]
    if content:
        boxes.append(Box((2, floor, 2), (14, height, 14), {"up": content}, glow))
    return _drawn(boxes)


def _fluid(name: str, level: int) -> list[Face]:
    height = 16 if level >= 8 else 14.2 - 1.6 * level
    return _drawn([Box((0, 0, 0), (16, height, 16), _paint("#3d78e0", "water") if name == "water" else _paint("#f0761c"),
                       name == "lava")])


def _stairs(name: str, props: dict[str, str]) -> list[Face]:
    picture, top = _paint(*material(name)), props["half"] == "top"
    facing, (kind, _, hand) = props["facing"], props["shape"].partition("_")
    sideways = TURN_LEFT[facing] if hand == "left" else OPPOSITE[TURN_LEFT[facing]]

    def full(x: int, z: int) -> bool:
        def toward(side: str) -> bool:
            step = SIDES[side]
            return (x if step[0] else z) == max(step[0] + step[2], 0)

        return {"straight": toward(facing), "outer": toward(facing) and toward(sideways),
                "inner": toward(facing) or toward(sideways)}[kind]

    base, rest = (8, 0) if top else (0, 8)
    return _drawn([Box((0, base, 0), (16, base + 8, 16), picture)] + [
        Box((8 * x, rest, 8 * z), (8 * x + 8, rest + 8, 8 * z + 8), picture) for x in (0, 1) for z in (0, 1) if full(x, z)])


def _leaf(name: str, props: dict[str, str]) -> list[Face]:
    """Doors and trapdoors: a plate three sixteenths thick."""
    picture = _paint(material(name)[0], "planks" if material(name)[1] == "planks" else "plain", "disc:6" if _on(props, "powered") else "-", RED)
    facing = props["facing"]
    if "trapdoor" in name and props["open"] == "false":
        low = 13 if props["half"] == "top" else 0
        return _drawn([Box((0, low, 0), (16, low + 3, 16), picture)])
    if "trapdoor" not in name and props["open"] == "true":
        facing = OPPOSITE[TURN_LEFT[facing]] if props["hinge"] == "left" else TURN_LEFT[facing]
    return _drawn([Box((0, 0, 13), (16, 16, 16), picture)], _toward(facing))


def _arms(name: str, props: dict[str, str]) -> list[Face]:
    """Fences, walls, panes and bars: a post, and an arm toward each neighbour."""
    color, pattern = material(name)
    half, height, thin = (4, 16, 3) if name.endswith("_wall") else (2, 16, 1.5) if "fence" in name else (1, 16, 1)
    picture = _paint(color, "bars" if name.endswith("bars") else pattern)
    boxes = [Box((8 - half, 0, 8 - half), (8 + half, height, 8 + half), _paint(color) if pattern != "glass" else picture)]
    found = _drawn(boxes)
    for side in ("north", "west", "south", "east"):
        if props.get(side, "false") not in ("false", "none"):
            low, high = (0, 14) if name.endswith("_wall") else (5, 15) if "fence" in name else (0, 16)
            found += _drawn([Box((8 - thin, low, 0), (8 + thin, high, 8 - half), picture)], _toward(side))
    return found


def _sign(name: str, props: dict[str, str]) -> list[Face]:
    color = material(name)[0]
    board = dict.fromkeys(SIDES, _paint(color)) | dict.fromkeys(("north", "south"), _paint(color, "plain", "lines", INK))
    if "facing" in props:
        return _drawn([Box((0, 4.5, 14.2), (16, 12.5, 16), board)], _toward(props["facing"]))
    degrees = 180 - 22.5 * int(props["rotation"])
    return _drawn([Box((0, 8, 7.2), (16, 16, 8.8), board), Box((7.2, 0, 7.2), (8.8, 8, 8.8), _paint(_shade(color, .8)))],
                  lambda point: view._turned(point, "y", degrees))


def _plant(name: str) -> list[Face]:
    green = _paint("#7fb24a") if name == "sugar_cane" else _paint("#6f9c33")
    spots = ((3, 4), (11, 3), (5, 11), (12, 12)) if name == "sugar_cane" else ((7, 7),)
    return _drawn([Box((x - 1, 0, z - 1), (x + 1.4, 16, z + 1.4), green) for x, z in spots])


def _pillar(name: str, props: dict[str, str]) -> list[Face]:
    """Logs and columns: the rings show the way they lie."""
    color, _ = material(name)
    side, end = _paint(_shade(color, .8), "bark"), _paint(color, "rings")
    return _drawn([_cube({which: end if which in {"x": ("west", "east"), "y": ("up", "down"), "z": ("north", "south")}[
        props["axis"]] else side for which in SIDES})])


def _shape(name: str, props: dict[str, str]) -> list[Face]:
    if name == "redstone_wire":
        return _wire(props)
    if name == "repeater":
        return _repeater(props)
    if name == "comparator":
        return _comparator(props)
    if name == "observer":
        return _observer(props)
    if name in ("piston", "sticky_piston"):
        return _piston(name, props)
    if name == "piston_head":
        return _piston_head(props)
    if name == "hopper":
        return _hopper(props)
    if name in ("dispenser", "dropper", "crafter"):
        return _shooter(name, props)
    if name.endswith("torch"):
        return _torch(name, props)
    if name == "lever":
        return _lever(props)
    if name.endswith("_button"):
        return _button(name, props)
    if name == "redstone_lamp" or name.endswith("copper_bulb"):
        return _lamp(name, props)
    if name.endswith("rail"):
        return _rail(name, props)
    if name.endswith("chest"):
        return _chest(name, props)
    if name.endswith("_pressure_plate"):
        on = _on(props, "powered")
        return _drawn([Box((1, 0, 1), (15, .5 if on else 1, 15), _paint(RED if on else material(name)[0]), on)])
    if name == "redstone_block":
        return _drawn([_cube(_paint("#d32a17", "lamp"), True)])
    if name == "target":
        return _drawn([_cube(_paint("#eadfd6", "plain", "rings", "#d4402f"))])
    if name == "note_block":
        return _drawn([_cube(dict.fromkeys((*FLAT, "down"), _paint("#7c5238", "plain", "big:♪", RED if _on(props, "powered") else PALE)) | {
            "up": _paint("#7c5238", "plain", f"big:{props['note']}", PALE)})])
    if name == "tnt":
        return _drawn([_cube(_paint("#cf3a2a", "plain", "big:TNT", PALE))])
    if name in ("slime_block", "honey_block"):
        color = "#74c95b" if name == "slime_block" else "#f0a52c"
        return _drawn([_cube(_paint(color, "jelly")), Box((3, 3, 3), (13, 13, 13), _paint(color))])
    if name == "barrel":
        return _drawn([_cube(dict.fromkeys((*TOWARD_NORTH, "south"), _paint("#8a6236", "planks")) | {
            "north": _paint("#a67a48", "plain", "disc:9", "#4b3319")})], _toward(props["facing"]))
    if name.endswith("shulker_box"):
        color = material(name)[0] if name != "shulker_box" else "#8f658f"
        return _drawn([Box((0, 0, 0), (16, 7, 16), _paint(_shade(color, .85))), Box((0, 7, 0), (16, 16, 16), _paint(color))],
                      lambda point: _toward(props["facing"])(view._turned(point, "x", -90)))
    if name == "composter":
        level = int(props["level"])
        return _tub("#8a5f34", 2, _paint("#e9e6d8" if level == 8 else "#6b7a2c", "speckles") if level else None, min(15, 1 + 2 * level))
    if name.endswith("cauldron"):
        kind = name.removesuffix("cauldron")
        content = {"": None, "water_": _paint("#3d78e0"), "lava_": _paint("#f0761c"), "powder_snow_": _paint("#eef4f6")}[kind]
        return _tub("#4a4d54", 3, content, 6 + 3 * int(props.get("level", 3)), kind == "lava_")
    if name == "daylight_detector":
        return _drawn([Box((0, 0, 0), (16, 6, 16), dict.fromkeys((*FLAT, "down"), _paint(WOOD)) | {
            "up": _paint("#6d7fa0" if props["inverted"] == "true" else "#d9cda2", "plain", f"big:{props['power']}", INK)})])
    if name in ("sculk_sensor", "calibrated_sculk_sensor"):
        return _drawn([Box((0, 0, 0), (16, 8, 16), dict.fromkeys((*FLAT, "down"), _paint("#12303a")) | {
            "up": _paint("#12303a", "plain", f"big:{props['power']}", "#4fd6d9")})])
    if name.endswith("lightning_rod"):
        return _drawn([Box((7, 7, 4), (9, 9, 16), _paint(material(name)[0])),
                       Box((6, 6, 0), (10, 10, 4), _paint(RED if _on(props, "powered") else _shade(material(name)[0], 1.15)))],
                      _toward(props["facing"]))
    if name == "tripwire_hook":
        return _drawn([Box((6, 1, 14), (10, 9, 16), _paint(WOOD)), Box((7, 5, 9), (9, 7, 14), _paint(RED if _on(props, "powered") else IRON))],
                      _toward(props["facing"]))
    if name == "ladder":
        return _drawn([Box((0, 0, 15), (16, 16, 16), {side: _paint(WOOD, "rungs") for side in ("north", "south")})], _toward(props["facing"]))
    if name.endswith("_sign") and "hanging" not in name:
        return _sign(name, props)
    if name.endswith("_slab"):
        low, high = {"bottom": (0, 8), "top": (8, 16), "double": (0, 16)}[props["type"]]
        return _drawn([Box((0, low, 0), (16, high, 16), _paint(*material(name)))])
    if name.endswith("_stairs"):
        return _stairs(name, props)
    if name.endswith("_fence_gate"):
        picture, bar = _paint(*material(name)), _toward(props["facing"])
        if props["open"] == "true":
            return _drawn([Box((0, 5, 1), (2, 15, 9), picture), Box((14, 5, 1), (16, 15, 9), picture)], bar)
        return _drawn([Box((0, 5, 7), (16, 15, 9), picture)], bar)
    if name.endswith("door"):
        return _leaf(name, props)
    if name.endswith(("_fence", "_wall", "_pane", "_bars")) and "north" in props:
        return _arms(name, props)
    if name.endswith("carpet"):
        return _drawn([Box((0, 0, 0), (16, 1, 16), _paint(material(name)[0]))])
    if name in ("sugar_cane", "bamboo", "bamboo_sapling"):
        return _plant(name)
    if "axis" in props:
        return _pillar(name, props)
    full = f"minecraft:{name}"
    if "glass" in name or "grate" in name or name.endswith("leaves") or (
            full in blocks.named("conductors") | blocks.named("walls") and blocks.entity(full) is None):
        return _drawn([_cube(_paint(*material(name)))])
    # The view must not hide what it cannot draw: a cube that says its name.
    return _drawn([_cube(_paint(material(name)[0], "plain", f"name:{name}", PALE if sum(_rgb(material(name)[0])) < 380 else INK))])


ORIGIN = "Drawn by Circuit Lab, without any file of the game: this page can be shared."


def html(circuit: Circuit, replay: Replay | None = None) -> str:
    """The view to share. It needs neither the game nor a pack."""
    return view.fragment(circuit, Look(), ORIGIN, (.09, .1, .13), smooth=True, replay=replay)


class Look:
    """The shape and the pictures of any state, without the game."""

    def faces(self, state: str) -> list[Face]:
        """The block takes the cube from (0, 0, 0) to (1, 1, 1)."""
        name, props = blocks.split(blocks.full(state))
        name = name.removeprefix("minecraft:")
        if name in view.INVISIBLE:
            return []
        if name in ("water", "bubble_column", "lava"):
            return _fluid("lava" if name == "lava" else "water", int(props.get("level", 0)))
        return _shape(name, props) + (_fluid("water", 0) if props.get("waterlogged") == "true" else [])

    def texture(self, name: str) -> bytes:
        """A PNG image."""
        return _png(name)
