"""Shows a circuit: layers, materials, contents of the containers, and an HTML page with a 3D view."""
import html
import re
from collections import Counter, defaultdict

from redkit import blocks, look, nbt, view
from redkit.circuit import AIR, OPPOSITE, Circuit, Pos, support
from redkit.look import DYES
from redkit.replay import Replay

LETTERS = {"repeater": "R", "comparator": "C", "redstone_torch": "T", "redstone_wall_torch": "T", "lever": "V",
           "piston": "P", "sticky_piston": "K", "observer": "O", "hopper": "H", "dropper": "D", "dispenser": "E",
           "crafter": "F", "redstone_lamp": "L"}
ARROWS = {"north": "↑", "east": "→", "south": "↓", "west": "←", "up": "⊙", "down": "⊗"}
WIRES = {"": "•", "e": "╶", "w": "╴", "n": "╵", "s": "╷", "ew": "─", "ns": "│", "ne": "└", "nw": "┘", "es": "┌",
         "sw": "┐", "nes": "├", "nsw": "┤", "esw": "┬", "new": "┴", "nesw": "┼"}
OUTPUT_AHEAD = {"hopper", "piston", "sticky_piston", "dispenser", "dropper", "crafter"}
OUTPUT_BEHIND = {"repeater", "comparator", "observer"}
SETTINGS = {"-": "- in subtract mode", "+": "+ to be used by the player"}
KEY = "North at the top, east on the right. The arrow shows the output; ⊙ up, ⊗ down."

# What the game sets on its own, or what the arrow and the detail already show: the key says nothing about it.
IMPLIED = {"north", "south", "east", "west", "up", "down", "facing", "face", "orientation", "delay", "mode", "part",
           "power", "powered", "extended", "short", "enabled", "triggered", "crafting", "locked", "occupied", "attached",
           "disarmed", "in_wall", "instrument", "distance", "persistent", "age", "stage", "leaves", "hatch", "berries",
           "moisture", "snowy", "bottom", "drag", "tilt", "thickness", "tip", "signal_fire", "side_chain", "shrieking",
           "sculk_sensor_phase"}
FLUIDS = {"water", "lava"}
# For these, the builder chooses the faces.
CLINGING = {"vine", "glow_lichen", "sculk_vein", "resin_clump"}

# Number of items in a single cell.
PILES = ("candles", "pickles", "eggs", "layers", "flower_amount", "segment_amount")
MADE_BY_PISTON = {"piston_head", "moving_piston"}
# What changes on its own, and that nobody has to put back.
PASSING = {"Items", "TransferCooldown", "OutputSignal"}


def _split(state: str) -> tuple[str, dict]:
    name, props = blocks.split(state)
    return name.removeprefix("minecraft:"), props


def _direction(name: str, props: dict) -> str | None:
    """Where the arrow points: the output if there is one, else away from the support, else the front."""
    if "orientation" in props:
        return props["orientation"].split("_")[0]
    if name in OUTPUT_BEHIND:
        return OPPOSITE[props["facing"]]
    if props.get("face") in ("floor", "ceiling"):
        return {"floor": None, "ceiling": "down"}[props["face"]]
    return props.get("facing")


# --- Layers

def _label(name: str, props: dict) -> str:
    """The block and what the builder must set on it. Two blocks with the same letter are placed the same way."""
    if name in FLUIDS:
        return f"{name}, {'source' if props['level'] == '0' else 'flows on its own'}"
    if name in MADE_BY_PISTON:
        return f"{name}, comes with the piston"
    # A door or a tall plant is placed in one go, and stairs take the shape of a corner on their own.
    chosen = [f"{key}={value}" for key, value in sorted(props.items())
              if (key not in IMPLIED or name in CLINGING) and value not in ("false", "upper", "lower")
              and not (key == "shape" and name.endswith("_stairs"))]
    return f"{name}[{','.join(chosen)}]" if chosen else name


def _symbols(circuit: Circuit) -> tuple[dict[Pos, str], list[str]]:
    """The symbol of each cell, and the key."""
    cells, letters, notes, wires = {}, {}, defaultdict(dict), set()
    for pos in sorted(circuit.blocks, key=lambda pos: (pos[1], pos[2], pos[0])):
        state = circuit.blocks[pos].state
        name, props = _split(state)
        if state == AIR:
            cells[pos] = "×"
            continue
        if name == "redstone_wire":
            cells[pos] = WIRES["".join(side[0] for side in ("north", "east", "south", "west") if props[side] != "none")]
            wires.add(cells[pos])
            continue
        label = name if name in LETTERS else _label(name, props)
        if name not in LETTERS and label not in letters:
            rank = len(letters)
            letters[label] = (chr(96 + rank // 26) if rank >= 26 else "") + chr(97 + rank % 26)
        letter = LETTERS.get(name) or letters[label]
        direction = _direction(name, props)
        detail = (props["delay"] if name == "repeater" else "-" if props.get("mode") == "subtract"
                  else "+" if name == "lever" and props["powered"] == "true" else "")
        cells[pos] = letter + (ARROWS[direction] if direction else "") + detail
        # A dictionary rather than a set: it keeps the order.
        said = notes[letter].setdefault(label, {})
        if name == "repeater":
            said["with its delay"] = True
        elif detail:
            said[SETTINGS[detail]] = True
        if direction and name not in OUTPUT_AHEAD | OUTPUT_BEHIND:
            said["arrow away from the support" if support(state) else "arrow on the side it looks at"] = True
    legend = [f"{letter} " + ", ".join(", ".join([label, *said]) for label, said in labels.items())
              for letter, labels in sorted(notes.items())]
    legend += [f"{''.join(sorted(wires))} redstone_wire"] if wires else []
    legend += ["× to be left empty"] if "×" in cells.values() else []
    return cells, legend


def _rows(circuit: Circuit, cells: dict[Pos, str]):
    """For each layer: its height, then its rows (z, cells)."""
    (x0, y0, z0), (x1, y1, z1) = circuit.corners()
    for y in range(y0, y1 + 1):
        yield y, [(z, [(x, y, z) for x in range(x0, x1 + 1)]) for z in range(z0, z1 + 1)]


def layers(circuit: Circuit) -> str:
    cells, legend = _symbols(circuit)
    width = max(4, 1 + max(map(len, cells.values()), default=0))
    margin = max(2, *(len(str(corner[2])) for corner in circuit.corners()))
    lines = []
    for number, (y, rows) in enumerate(_rows(circuit, cells), 1):
        lines.append(f"Layer {number}, y = {y}")
        lines.append(" " * (margin + 3) + "".join(f"{x:<{width}}" for x, _, _ in rows[0][1]))
        lines += [f"{z:>{margin}}   " + "".join(f"{cells.get(pos, '.'):<{width}}" for pos in row) for z, row in rows]
        lines.append("")
    return "\n".join(line.rstrip() for line in [*lines, KEY, " · ".join([*legend, ". empty"])]) + "\n"


# --- Materials and contents

def materials(circuit: Circuit) -> dict[str, int]:
    """The items to gather, from the most to the least numerous, without what the containers hold."""
    found = Counter()
    for block in circuit.blocks.values():
        name, props = _split(block.state)
        if props.get("waterlogged") == "true":
            found["water (no item)"] += 1
        # A door, a bed or a tall plant takes two cells for a single item, and water spreads on its own.
        if (block.state == AIR or name in MADE_BY_PISTON or props.get("half") == "upper" or props.get("part") == "head"
                or name in FLUIDS and props["level"] != "0"):
            continue
        item = blocks.item(block.state)
        count = 2 if props.get("type") == "double" else next((int(props[key]) for key in PILES if key in props), 1)
        found[item.removeprefix("minecraft:") if item else f"{name} (no item)"] += count
    return dict(sorted(found.items(), key=lambda entry: (-entry[1], entry[0])))


def _item(tag: dict) -> str:
    more = dict(tag.get("components", {}))
    name = more.pop("minecraft:custom_name", None)
    label = "" if name is None else f" “{name if type(name) is str else nbt.text(name)}”"
    return tag["id"].removeprefix("minecraft:") + label + (f" {nbt.text(more)}" if more else "")


def _slots(slots: list[int]) -> str:
    if len(slots) > 2 and slots == list(range(slots[0], slots[-1] + 1)):
        return f"slots {slots[0]} to {slots[-1]}"
    return ("slots " if len(slots) > 1 else "slot ") + ", ".join(map(str, slots))


def contents(circuit: Circuit) -> list[str]:
    """One line per block that holds something."""
    lines = []
    for pos in sorted(circuit.blocks, key=lambda pos: (pos[1], pos[2], pos[0])):
        block = circuit.blocks[pos]
        data = nbt.parse(block.nbt) if block.nbt else {}
        stacks = defaultdict(list)
        for item in block.items or []:
            stacks[item["count"], item["item"].removeprefix("minecraft:")].append(item["slot"])
        for item in data.get("Items", []):
            # When missing, the count and the slot are 1 and 0 for the game. Without a name, there is no item.
            if "id" in item:
                stacks[int(item.get("count", 1)), _item(item)].append(int(item.get("Slot", 0)))
        parts = [f"{f'{len(slots)} × ' if len(slots) > 1 else ''}{count} {label} ({_slots(sorted(slots))})"
                 for (count, label), slots in stacks.items()]
        # A non-zero setting counts too, like the closed slots of a crafter.
        settings = {key: value for key, value in data.items() if key not in PASSING and value}
        parts += [nbt.text(settings)] if settings else []
        if parts:
            lines.append(f"{_split(block.state)[0]} {pos}: {', '.join(parts)}")
    return lines


# --- Page

COLORS = {"redstone_wire": "#b3170a", "repeater": "#c9c5bd", "comparator": "#c9c5bd", "redstone_torch": "#ff5a1f",
          "redstone_wall_torch": "#ff5a1f", "redstone_block": "#b3170a", "lever": "#8a6a45", "piston": "#b7965c",
          "sticky_piston": "#86ad5c", "piston_head": "#b7965c", "observer": "#6a6a6a", "hopper": "#4d4f57",
          "redstone_lamp": "#a8743a", "target": "#e0c9b8", "chest": "#b98238", "trapped_chest": "#b98238",
          "barrel": "#8a6638", "slime_block": "#7fcf6b", "honey_block": "#f0a63a", "glass": "#d5ebf2",
          "note_block": "#7a4b33", "water": "#3f76e4", "lava": "#e2681a", "obsidian": "#2b2140"}
GREY = "#9b9b9b"

STYLE = """
body{font:15px/1.5 system-ui,sans-serif;margin:24px;background:#f6f5f2;color:#1d1d1d}
h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:26px 0 8px}
.note{white-space:pre-line;color:#444}.layers{display:flex;gap:22px;flex-wrap:wrap}
figure{margin:0;overflow-x:auto}figcaption{font-weight:600;font-size:13px;margin-bottom:4px}
table{border-collapse:collapse}td{min-width:38px;height:38px;padding:0 3px;text-align:center;border:1px solid #bbb;background:#fff;font:600 15px ui-monospace,Consolas,monospace}
th{font-weight:400;color:#777;font-size:11px;padding:2px 5px}.key{font-size:13px;color:#444}ul{margin:0;padding-left:20px}
"""


def _color(name: str) -> str:
    dye = next((dye for dye in DYES if name.startswith(f"{dye}_")), None)
    return COLORS.get(name) or DYES.get(dye, GREY)


def _tables(circuit: Circuit, cells: dict[Pos, str]) -> str:
    figures = []
    for number, (y, rows) in enumerate(_rows(circuit, cells), 1):
        head = "".join(f"<th>{x}</th>" for x, _, _ in rows[0][1])
        body = []
        for z, row in rows:
            body.append(f"<tr><th>{z}</th>")
            for pos in row:
                state = circuit.blocks[pos].state if pos in circuit.blocks else AIR
                color = _color(_split(state)[0])
                ink = "#fff" if sum(int(color[i:i + 2], 16) for i in (1, 3, 5)) < 380 else "#111"
                body.append(f"<td>{cells.get(pos, '')}</td>" if state == AIR else
                            f'<td style="background:{color};color:{ink}" title="{html.escape(state)}">{cells[pos]}</td>')
            body.append("</tr>")
        figures.append(f"<figure><figcaption>Layer {number}, y = {y}</figcaption>"
                       f"<table><tr><th></th>{head}</tr>{''.join(body)}</table></figure>")
    return "".join(figures)


def _linked(text: str) -> str:
    """The escaped text, where only web addresses become links."""
    return re.sub(r"https://[^\s<>\"']*[^\s<>\"';]", lambda found: f'<a href="{found[0]}">{found[0]}</a>', html.escape(text))


def pages(circuit: Circuit, title: str, note: str = "", replay: Replay | None = None) -> dict[str, str]:
    """The page to share and, if the game is there, the one with its textures, which must stay on this PC."""
    found = {"plan.html": page(circuit, title, note, replay=replay)}
    return found | {"plan-game.html": page(circuit, title, note, game=True, replay=replay)} if view.jar() else found


def page(circuit: Circuit, title: str, note: str = "", game: bool = False, replay: Replay | None = None) -> str:
    """Standalone page: everything is inside, no network needed. ``game``: with the textures of the user's game.

    ``replay``: a trial recorded in game, which the 3D view can play.
    """
    cells, legend = _symbols(circuit)
    title, note, key = map(html.escape, (title, note, " · ".join(legend)))
    ports = ", ".join(f"{name} {port.pos}" for name, port in circuit.ports.items())

    def listed(name: str, lines: list[str]) -> str:
        items = "".join(f"<li>{html.escape(line)}</li>" for line in lines)
        return f"<h2>{name}</h2><ul>{items}</ul>" if lines else ""

    return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{title}</title><style>{STYLE}</style>'
            f'<h1>{title}</h1><p class="note">{note}</p>{(view if game else look).html(circuit, replay)}'
            f'<h2>Layers, from bottom to top</h2><div class="layers">{_tables(circuit, cells)}</div>'
            f'<p class="key">{KEY} Hover for the full state.<br>{key}</p>'
            + (f'<p class="key">Marked positions: {html.escape(ports)}</p>' if ports else "")
            + (f'<p class="note">{_linked(circuit.credit_line())}</p>' if circuit.credits else "")
            + listed("Materials", [f"{count} {name}" for name, count in materials(circuit).items()])
            + listed("Contents of the blocks", contents(circuit)) + "</html>\n")
