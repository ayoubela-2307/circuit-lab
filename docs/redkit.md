# redkit

Describe a circuit in Python, assemble modules, then deliver three files ready to import, tested again in the real game.

## Full example

A lever, two relays, a lamp. Run it from the folder that contains `scripts/`.

```python
import sys
sys.path.insert(0, "scripts")

from redkit.circuit import Circuit
from redkit.deliver import deliver

# A module. The side of a port is the one the signal goes through.
relay = Circuit()
relay.set((0, 0, 0), "stone")
relay.set((1, 0, 0), "stone")
relay.set((0, 1, 0), "redstone_wire")
relay.set((1, 1, 0), "repeater[facing=west,delay=2]")
relay.port("in", (0, 1, 0), "west")
relay.port("out", (1, 1, 0), "east")

# The circuit. attach rotates and places each module so that the two ports touch.
circuit = Circuit()
circuit.set((0, 0, 0), "stone")
circuit.set((0, 1, 0), "lever[face=floor]")
circuit.port("lever", (0, 1, 0), "east")
circuit.attach(relay, "in", to="lever", prefix="a")
circuit.attach(relay, "in", to="a.out", prefix="b")
circuit.set((5, 1, 0), "redstone_lamp")
circuit.port("lamp", (5, 1, 0))

# Two repeaters of 4 ticks: the lamp follows the lever 8 ticks later, and takes 4 more ticks to turn off.
lamp = {"expect": "state", "port": "lamp"}
scenario = {"max_ticks": 60, "steps": [
    {"at": 5, "do": "pull", "port": "lever"},
    {"at": 12, **lamp, "props": {"lit": "false"}},
    {"at": 13, **lamp, "props": {"lit": "true"}},
    {"at": 20, "do": "pull", "port": "lever"},
    {"at": 31, **lamp, "props": {"lit": "true"}},
    {"at": 32, **lamp, "props": {"lit": "false"}},
    {"at": 32, "by": 50, "expect": "rest"},
]}

delivery = deliver(circuit, scenario, "two-relays", "out/example", title="Lever, two relays, lamp",
                   spam={"port": "lever", "do": "pull", "wait": 40})
print(delivery.summary())
```

The scenario and its steps are described in [lab.md](lab.md). To take a circuit from the archives as a module, see [catalogue.md](catalogue.md).

## Describing and assembling

| Method of `Circuit` | Effect |
|---|---|
| `set(pos, state, items=…)` or `nbt=…` | places a block. Missing properties take their default value. `minecraft:air` reserves a cell that must stay empty |
| `port(name, pos, side)` | names a cell. With a side, a module can be connected to it |
| `attach(module, port, to, prefix, gap=…)` | rotates and places a module so that two ports touch, face to face; `gap` leaves cells between them, for a line |
| `add(module, prefix, at)` | adds a module at a chosen place |
| `expose(name, new)` | turns a module port into an input or an output of the circuit |
| `link(source, target, delay=…)` | draws a line between two distant ports, and returns its delay |
| `bus({source: target, …}, delay=…)` | draws several lines, all with the same delay |
| `side(port, side)` | gives a port a side, or changes it |
| `remove(pos, …)` | removes blocks, and the ports placed on them |
| `part(corner, opposite corner)` | a copy that keeps only this frame, at the same positions |
| `moved(dx, dy, dz)`, `rotated(degrees)` | a copy moved, or rotated clockwise seen from above |
| `problems()` | missing supports and unconnected module ports, without launching the game |
| `settled(folder)` | the circuit in its real resting state, read in game |

- An unknown block, a wrong property or two overlapping modules are refused at once, with the position.
- The ports of an added module are called `prefix.name`. Those that have a side must be connected or exposed.
- An empty `problems()` proves nothing: only the game judges.

## Linking two ports

```python
delay = circuit.link("a.out", "b.in")                  # the shortest way; returns the delay, in game ticks
circuit.link("a.out", "b.in", delay=20)                # with the delay asked for, a multiple of 2
circuit.bus({f"a.s{n}": f"b.e{n}" for n in range(8)})  # eight bits that arrive in the same tick
```

`attach` puts two modules against each other. `link` connects two ports that have a side, at a distance: wire on glass, and a repeater at each end. The line goes round the modules and the other lines, up and down.

- **Only “on or off” gets through.** A strength from 0 to 15 always comes out at 15.
- **Pulses and gaps of at least 4 ticks get through unchanged,** because each repeater delays by only 2 ticks. To hold a delay, redkit adds some. When there is no room, it slows them down, up to 8 ticks: a gap shorter than that setting disappears, a shorter pulse gets longer. See [ticks.md](../references/ticks.md).
- **The first repeater reads** a wire, a component, or a powered block. A lamp can be lit by a neighbouring block without being powered itself: the line then stays off. Take the port on what lights it.
- **A port on a wire** goes at the end of the wire, or on the block that carries it. Connected to its side, the repeater attracts the wire, which no longer powers what it had opposite: `link` refuses, and names the lost cell. See [signal.md](../references/signal.md).
- **Near a piston,** the line leaves free the cells where it brings a block, and those from which slime, honey or its sticky head would carry one away. Its wire stays at least one cell away from the frame of a module that has pistons, except opposite the port. redkit follows each piston out and back, then those they set off, over four pistons in a row at most: beyond that, only the trial in game will tell.
- **Draw all the lines** of a build **at once**, with a single `bus`: a line that is stuck then goes first. One after the other, a line can shut in the next one.
- **Place all the modules before the first line:** `add` refuses two blocks in the same cell, but does not check that a module placed against a line leaves it alone.
- **A refusal says why** and leaves the circuit intact: `RouteError` names the two ports, and the cell in the way. Most often, it is enough to move the modules apart. When a port is shut in farther than its exit, the message only says that no passage was found.
- A line does not enter the frame of a module, and leaves free the cell in front of each port that has a side, with the one below it. To keep another cell free, reserve it with `minecraft:air`.
- A line can pass under the circuit or beside it. The lab does not accept a negative position: end with `circuit = circuit.moved(*(-low for low in circuit.corners()[0]))`.

## Bricks

`bricks` gives the simple circuits, to set and to connect. Each one fits on a single layer placed on its floor, inputs to the west, output to the east, and always outputs 15.

```python
from redkit import bricks

circuit.add(bricks.gate("xor"), "g", (10, 0, 0))
circuit.link("a.out", "g.a")
circuit.link("b.out", "g.b")
```

| Brick | Effect | Ports |
|---|---|---|
| `gate(kind)` | gate “not”, “and”, “or”, “nand”, “nor” or “xor” | `a`, `b`, `out`; “not” only has `a` |
| `toggle()` | changes state at each start of a pulse, after at least 4 ticks without power | `in`, `out` |
| `clock(period)` | beats as long as `run` is powered, on for half of the time | `run`, `out` |
| `extend(ticks)` | stays on for `ticks` ticks after the end of the input | `in`, `out` |
| `shorten(ticks)` | a single pulse of `ticks` ticks per start of the input | `in`, `out` |
| `debounce(ticks)` | follows the input, without ever changing twice in less than `ticks` ticks | `in`, `out` |

Delay measured in game, from the input to the output, in ticks. All are two blocks high, floor included.

| Brick | Settings | Delay | Size | Blocks |
|---|---|---|---|---|
| “or” | | 4 | 3 × 3 | 12 |
| “not” | | 6 | 4 × 1 | 8 |
| “nand” | | 6 | 5 × 3 | 20 |
| “nor” | | 6 | 4 × 5 | 18 |
| “and” | | 8 | 6 × 5 | 26 |
| “xor” | | 8 | 8 × 5 | 52 |
| `toggle` | | 4 | 3 × 1 | 6 |
| `clock` | 8 to 400, in steps of 4 | 6 before the first beat | 4 × 3 to 4 × 15 | 16 to 64 |
| `extend` | 2 to 80, in steps of 2 | when turning on: the length itself up to 6, then 6 up to 8, 8 up to 14, 10 up to 24, 12 up to 42, 14 up to 76, 16 beyond | 1 × 1 to 27 × 2 | 2 to 104 |
| `shorten` | 2, 4, 6 or 8 | 8 | 5 × 2 | 16 |
| `debounce` | 2 to 80, in steps of 2 | the length itself up to 8, 12 beyond | 1 × 1 up to 8, then 10 × 7 to 10 × 9 | 2, then 84 to 92 |

- **A gate does not flicker** when its two inputs change in the same tick. To make them arrive together, draw them with one `bus`.
- **A torch that changes too fast burns out:** a gate whose input turns off and on again more than seven times in 60 ticks stays wrong for 8 seconds. Protect it with `debounce`.
- **`shorten`:** an input shorter than the length gives a shorter output too. Between two inputs, leave at least the length plus 6 ticks: 8 for `shorten(2)`, 14 for `shorten(8)`. Any closer, the next pulse is cut short or lost.
- **`extend` also turns on late.** A new pulse starts the length again. Between two pulses, a gap longer than the length minus this delay leaves a hole: 10 ticks for `extend(20)`, 64 for `extend(80)`. Up to 6, the pulse is shifted, not stretched.
- **`debounce` from 10 to 22** in fact spaces the changes by 24 ticks: its lock cannot go faster.
- **A stopped `clock`** is at rest one period and 20 ticks later at the latest. Start it again only then: the beat left in the loop would add to the new one.
- **Commands too fast:** after twenty commands in less than 80 ticks, `clock`, `extend` and `shorten` still work. `toggle` may have counted fewer pulses than there were.

## Machines

`motion` gives three piston machines, and a way to protect others. The 3x3 door of the example is SacredRedstone's, rebuilt from the [Minecraft Wiki](https://minecraft.wiki/w/Tutorial:Piston_door) (CC BY-NC-SA 3.0), and stored in the library.

```python
from redkit import library, motion

circuit.add(motion.door("oak_planks"), "door")
circuit.add(motion.guarded(library.load("door-3x3"), "in", 48), "big", (30, 0, 0))
```

| Machine | Effect | Ports |
|---|---|---|
| `door(block)` | 2 × 2 door, closed at rest, open as long as `command` is powered | `command`, `passage-<x>-<y>` |
| `stairs(steps, block)` | 1 to 12 steps, which come out of the wall as long as `command` is powered | `command`, `step-<n>` |
| `cane(width)` | 1 to 8 sugar canes, cut as soon as one is three blocks high | `cane-<n>`, `harvest` |
| `guarded(machine, port, ticks)` | the same machine, behind a debouncer of this length | `command` replaces `port` |

Measured in game, from the command:

| Machine | Size | Blocks | Movement, in ticks |
|---|---|---|---|
| `door()` | 6 × 5 × 7 | 68 | 12 |
| `stairs(4)` | 5 × 6 × 4 | 51 | 10 |
| `stairs(12)` | 13 × 14 × 4 | 243 | 10 |
| `cane(4)` | 8 × 6 × 4 | 76 | cut finished 8 ticks after the growth |
| `door-3x3`, by SacredRedstone, with `guarded(…, 48)` | 9 × 8 × 13 | 135 | 56 to close, 60 to open |

- **The door and the stairs are looked at from the north.** Their wall is part of the module and hides the mechanism, which is behind it. Around it, extend the wall in the same block.
- **The block is up to you:** solid, opaque, one that a piston pushes and pulls, and that does not fall, stick or react to power. The game knows 305 of them; the others are refused. Only `smooth_stone` was tried in game: `deliver` does the trial again with yours.
- **Commands too fast:** the door and the stairs are protected. For another machine, give `guarded` more than the length of its longest movement, 48 for SacredRedstone's 3x3 door. Levers placed on the port are removed, because they would bypass the protection. A machine is protected through a single input only.
- **The harvest** goes into the container placed in front of `harvest`, to the west. There is no need to plant the canes: they are in the module. Tried with forced growth: the natural growth speed was not measured.

## Checking a calculation

`calc` writes the scenario of a circuit that computes: the values to set, and the expected results, given by a Python function.

```python
from redkit import calc, deliver

bits = lambda name, count: [f"{name}{n}" for n in range(count)]       # from the lowest bit to the highest
tried = calc.values([8, 8])                                           # two 8-bit numbers
table = calc.table({"a": bits("a", 8), "b": bits("b", 8)}, {"s": bits("s", 9)},
                   lambda a, b: {"s": a + b}, tried, settle=60)
deliver.deliver(circuit, table.scenario, "adder", "out/delivery", coverage=table.coverage)
```

- **`values`** returns all the combinations if there are at most 1,024 (`limit`). Beyond that: the edge cases of each number, crossed (0, 1, the maximum, every other bit both ways), then 32 random draws that are always the same (`draws`, `seed`).
- **`table`** leaves `settle` ticks to the circuit, then checks that the result no longer moves for `hold` ticks. Count the longest way: the delay of each line and each gate crossed, plus 4 for a lamp turning off. An output is “on” when its `lit` property is `true`; `reads="powered"` reads another one. An input is a lever, or, with `block="redstone_block"`, an empty cell where that block is placed then removed. A result that is too big loses its extra bits: 300 on 8 outputs is expected as 44. To check the carry, give it an output.
- **A combination that passes says nothing about the others.** `coverage` says how many were tried, out of how many. Give it to `deliver`: it is written in the summary and on the page.
- A circuit with memory is not a function of its inputs: write its scenario by hand.

## A complete assembly

`python tests/chain.py` links three modules of the [Logical Redstone Archive](https://github.com/mattbatwings/Logical-Redstone-Archive): the sum of two 8-bit numbers, by the [adder](https://github.com/mattbatwings/Logical-Redstone-Archive/tree/4a3f494b25664de819e406788dd4229f66dd60aa/Archive/ADD_adders-subtractors/ADD009_16-bit_Carry_Cancel_Adder_CCA) by Aminotreal, goes into the [register](https://github.com/mattbatwings/Logical-Redstone-Archive/tree/4a3f494b25664de819e406788dd4229f66dd60aa/Archive/REGISTER_registers/REGISTER001_8-bit_Register) by mattbatwings, then is read on the [display](https://github.com/mattbatwings/Logical-Redstone-Archive/tree/4a3f494b25664de819e406788dd4229f66dd60aa/Archive/NUMDISPLAY_number-displays/NUMDISPLAY007_8bit_to_7seg_with_2s_comp_switch) by Penscii. In a new library, first store the twenty modules, then verify these three:

```powershell
python tests/catalogue.py
```

```powershell
python tests/catalogue.py adder-16-bits register-8-bits display-8-bits
```

The script is a model for a big build:

1. **Adapt** what does not suit (`library.adapt`): the adder is cut down to its 8 useful bits, the register shows its memory all the time.
2. **Place** each module relative to the previous one, with room for the lines, then connect with one `bus` per joint.
3. **Check in stages:** each module alone, each joint, then the whole. A fault then only has to be looked for in one stage.
4. **Cut a line on purpose:** the trial must fail, on the first number that uses it. Otherwise, it proves nothing.

The whole is 38 × 20 × 54 and 3,105 blocks. The eight bits go from the adder to the register in 4 ticks, and from the register to the display in 12 ticks. The memory holds the right sum 14 ticks after the write, the display 68 ticks after.

## Delivering

`deliver` reads the resting state, writes the files, reads them again, then tries in a single launch the [robustness](lab.md#robustness) variants, each file as read back, and the `.nbt` placed by the game itself.

- **Everything passes:** `dest/name` receives the three files and [`plan.html`](#the-page). Without `dest`, it is `~/Redstone/name`.
- **A single failure, or no resting state:** nothing is written in `dest`, and `summary()` says why. A component that falls while the circuit is being read counts as a failure.
- **Coming to rest changed the described circuit** (reserved cell filled, block pushed, items moved): `summary()` says so.
- **`CircuitError`:** the circuit is incomplete, `problems()` saw it without launching the game.
- **`LabError`:** the lab could not conclude. The message quotes its log.

`name` only accepts `a-z`, `0-9`, `_` and `-`, like the game. `title` is free. A name already taken is refused, and so are `library`, `packs` and `scripts`. `spam`, `cycles` and `rest_wait` are those of `robust.check`; the other options go to the lab.

A circuit declared `rest: false` has no resting state: its files keep the described states, and the summary says so. Give its contents as `nbt`, not as `items`.

**Repair.** With `original`, the schematic received, `deliver` adds the list of changed blocks to the summary and to the page. The two circuits must keep the same frame. What the game settles by itself (strength of a wire, lit repeater) is not in it. `notes` receives the remarks of the import, quoted separately. The whole procedure is in [lab.md](lab.md#repairing-a-schematic).

**Circuit not validated.** If the lab does not start, or if no trial passes, `deliver` writes nothing. `draft` then writes the same files in `~/Redstone/name-not-validated`, without launching the game. The folder, the files, their title and the page say “NOT VALIDATED” and why:

```python
from redkit.deliver import draft
draft(circuit, "my-door", "the lab does not start: Java not found")
```

`draft` writes simple items itself. An item that has components, such as a name, must be given as `nbt`.

**Copy for Litematica.** If `~/Redstone/settings.json` contains `{"litematica": "<folder>"}`, each `.litematic` delivered in `~/Redstone` is also copied to that folder. A file already there is not replaced, and the summary says so.

## The page

`plan.html` opens in a browser, without network: 3D view, layers, materials, contents and credits. `plan.page(circuit, title)` makes it on its own; to replay a fault too, add `replay=replay.read(trace.load(file), scenario)`, with the trace of a case that is not rotated. Beside it, `plan-game.html` is the same page with the textures of the game, if the lab installed it.

- **3D view:** drag to rotate, wheel after a click to zoom, right click to move, two fingers on a phone. The slider cuts by layer, and hovering gives the name and the position. “See through the walls” leaves only the mechanism solid, and “Save a picture” gives a PNG of what is on screen.
- **Replay:** “Play” replays the trial of the delivered `.nbt`, as recorded in the game: signals, moving pistons, and each action in words. Go on or back one tick at a time, or drag the slider; the space bar also starts and stops it. It runs at a quarter of the speed of the game unless told otherwise, and shortens the moments when nothing changes. The states are those at the end of each tick: a pulse shorter than a tick does not show. A draft and a module of the library have no replay.
- **`plan.html` can be shared, and so can its pictures.** `look.py` draws every block itself: nothing comes from the game. It shows the strength of each wire, the delay, direction and lock of the repeaters, the mode of the comparators, an arrow toward the output of the hoppers, observers, pistons, droppers and dispensers, and what is on. Walls are plain. A rare block is a cube that says its name. If the circuit reuses a module, ask its author first.
- **`plan-game.html` stays private.** Its shapes and images are read from the jar the lab installed, never copied into the project. The page contains some: keep it to yourself, do not publish it, nor a `plan.html` made before 29 December 2026.
- **Resource pack,** for `plan-game.html`: a `.zip` stored in `~/Redstone/packs` goes before the game, and the page quotes its name and its author. A pack made for redstone shows the strength of the wires, the delay and the mode of the components, the direction of the observers, or that a hopper is locked. If there are several, the first in alphabetical order wins. A block that the pack describes badly keeps the look of the game. The options of the pack and its `overlays` per version are not read. Tried with Redstone Tweaks 2.5.7, by RexxStone.
- Without WebGL2, a sentence says so and the rest of the page works.

## Where to put the files

| File | Tool | Folder | Then |
|---|---|---|---|
| `.litematic` | Litematica | `schematics/` in the game folder | menu of the mod, “Load Schematics” |
| `.schem` | WorldEdit | `config/worldedit/schematics/` with Fabric, `plugins/WorldEdit/schematics/` on a Paper server | `//schem load name`, then `//paste` |
| `.nbt` | no mod | `<world>/generated/minecraft/structure/` | `/place template name ~ ~ ~ none none 1 0 strict` |

The word `strict` matters: without it, the game updates the blocks while placing them, and an observer would react.

`/place` requires a world where commands are allowed, or being an operator on a server. The game remembers each name tried, even one not found: after copying or replacing a file under a name already tried, type `/reload` before `/place`.

## Reading and writing a file

```python
from redkit import files, plan

circuit, notes = files.load("piston.litematic")       # notes: what could not be kept
files.save(circuit, "piston.schem", title="Piston")
print(plan.layers(circuit), plan.materials(circuit), plan.contents(circuit))
```

| Format | Read | Written |
|---|---|---|
| `.nbt` | one or several palettes; only the first counts | palette `id` / `properties` |
| `.litematic` | versions 2 to 7, several regions, negative sizes | version 7, one region |
| `.schem` | Sponge 2 and 3 | Sponge 2 |

- `load` refuses a file from another version of the game: [`convert`](catalogue.md#importing) updates it. `read` reads it as is, without making a circuit of it.
- Command blocks, spawners and the like are refused. `load(path, operator_blocks=True)` accepts them, only if the user asks for it. Commands hidden in a clickable text are always removed, and `notes` counts them.
- The credits of the circuit are written in the three formats, and `load` reads them back. The author written in a file becomes a credit.
- A file over 32 MB once decompressed, or with more than 4 million elements, is refused: it would fill up the memory.
- Entities and pending ticks are not kept: `notes` counts them.
- A `.litematic` that does not have the number of blocks it announces is read, and `notes` reports it.
- A file has no ports: give them again with `circuit.port`.
- `items` must be read by `settled` before writing.

## Measurements

On 22 December 2026, on this PC, with a Minecraft open alongside:

| Operation | Time |
|---|---|
| Describe, check or rotate 5,000 blocks | less than 0.5 s each |
| Write and read back 5,000 blocks | less than 1.5 s per format |
| Page of the biggest witness tried, 15,191 blocks | 7 s, for 3.3 MB |
| Read the largest witness, 33,189 blocks | 0.4 s |
| Deliver the item filter: 2 launches of the game, 12 trials | 1 min 40 to 2 min 30 |

## Limits

- The game proves the `.nbt`. The `.litematic` and the `.schem` follow the code of Litematica and the Sponge specification, but the game does not test them. One delivered `.litematic`, a 2x2 door, displays correctly in Litematica 0.30.0 for Minecraft 26.4 (seen by the user, 1 January 2027; not pasted). No `.schem` has been opened in WorldEdit yet. Cross-check of 22 December 2026 with `gablecraft`, an independent reader: same blocks in the three formats written by redkit, and in the 11 real files used as witnesses (50,068 blocks, no difference). It does not read contents.
- Everything is tested in 26.4.1, in the original game. In another version, or on a server such as Paper, which changes details of the game, the circuit is not guaranteed.
- `attach` only connects ports that touch. With `gap`, it only places the module: the line remains to be drawn with `link`.
- `problems` only sees missing supports. An unsuitable support, such as a chest under a wire, is refused by the lab, both when reading and when testing.
- The 3D view shows neither the contents of containers, nor the text of signs, nor flowing water. Banners, heads, statues and a few other blocks are plain cubes in it: the layers are what counts. A block whose shape the game describes badly is also drawn as a cube, grey, and the page names it.
