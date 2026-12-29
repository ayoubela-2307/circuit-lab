# Catalogue

Find a circuit in the community archives, convert it to 26.4.1, prove in the lab that it does what it announces, then keep it as a module.

Everything is stored in `~/Redstone/library`, outside the project. The schematics and the entries stay on this PC: nothing is copied from them into the project, and nothing is published.

## Full example

A latch that keeps a strength from 0 to 15. Run it from the folder that contains `scripts/`.

```python
import sys
sys.path.insert(0, "scripts")

from redkit import archives, convert, library

# Search, then download. The entries are in English.
entry = archives.search(archives.load(), "hex data latch")[0]
file = entry.files[0]
path = archives.fetch(entry, file)

# Convert with the game's code, then read the resting state. The name of the module is free.
converted, = convert.convert([path], "out/import")
module, = library.add({"memory": (converted, library.source(entry, file))}, "out/import")
print(module.status(), module.notes)

# Verify. Each port: its cell, and the side the signal goes through.
ports = {"data": ((1, 1, 2), "north"), "store": ((0, 2, 0), None), "out": ((1, 1, 4), "south")}
out = {"expect": "state", "port": "out"}
scenario = {"max_ticks": 260, "steps": [
    {"at": 5, "do": "set", "port": "front of data", "state": "redstone_block"},
    {"at": 10, "do": "press", "port": "store"},
    {"at": 60, **out, "props": {"power": "15"}},
    {"at": 61, "do": "remove", "port": "front of data"},
    {"at": 62, "until": 100, **out, "props": {"power": "15"}},
    {"at": 101, "do": "press", "port": "store"},
    {"at": 150, **out, "props": {"power": "0"}},
    {"at": 150, "by": 250, "expect": "rest"},
]}
report = library.verify("memory", ports, scenario, "out/verify")
print(report.summary())

# Reuse: a Circuit with its ports and its credit, ready for attach.
memory = library.load("memory")
```

`load` refuses a module that is not validated in the current version of the game.

## Searching and comparing

```powershell
$env:PYTHONPATH="scripts"; python -m redkit.library update
```

```powershell
$env:PYTHONPATH="scripts"; python -m redkit.library search binary counter
```

```powershell
$env:PYTHONPATH="scripts"; python -m redkit.library show logical-redstone/COUNT003
```

- `update` reads the five archives again. The first time takes about a minute, the next ones a few seconds. If an archive does not answer, its old entries stay.
- `search` first shows the modules already validated here, then the entries. Search in English: the entries have no translation.
- `show` gives the whole entry: size, version, authors' tags, files.
- `list` gives the modules already imported, with their verdict.

To choose, compare the size, the announced speed, the version and how easy it is to connect. The “tested” or “broken” tag of an archive holds for its authors' version, not for 26.4.1.

**File only on Discord.** `search` then writes “no schematic can be imported”, and `show` gives the address of the Discord thread. Pass it on to the user, who downloads the file themselves, then import it like the others, with `library.Source(entry.name, entry.authors, entry.link)` instead of `library.source`.

## Importing

`convert.convert` takes a list of files from any version since 1.12, and converts them in a single launch. A refusal is written in `refusal`, without disturbing the others. Command blocks and the like are refused; `operator_blocks=True` accepts them, only if the user asks for it.

`library.add` keeps each circuit in its real resting state. `notes` says what changed or is missing:

- **entities lost**: minecarts, item frames, creatures. See whether the circuit needs them;
- **block or contents changed at rest**: the file was saved in the middle of a cycle. Look at these cells again before writing the scenario;
- **clickable command removed**: a sign or a book ran a command when clicked;
- **no resting state**: a clock, or a component without support in the file.

## Finding the ports

A schematic does not say where its inputs and outputs are.

1. Read the entry: what goes in, what comes out, the speed.
2. Open `~/Redstone/library/modules/<name>/plan.html`: the 3D view to understand, the layers for the positions. Signs, levers, buttons and lamps are good landmarks.
3. A number has a bit order. The saved state helps: the levers and the lamps of the file often form a correct calculation.

`verify` adds, to each port that has a side, the port `front of <name>`, the neighbouring cell. That is where the scenario places a source, a chest or a hopper, even outside the module.

## Adapting a module

A module is modified to fit the space: cut what is not needed, remove a lever, change a block. The original stays intact, and the modified version is a new module, to be verified from the beginning.

```python
from redkit import library

circuit = library.load("adder-16-bits").part((0, 0, 0), (8, 17, 5))   # its 8 low bits
library.adapt("adder-16-bits", "adder-8-bits", circuit.settled("out/trial"), "cut down to its 8 low bits")
library.verify("adder-8-bits", ports, scenario, "out/trial")
```

The credit keeps the author, and adds “modified: …”. `part`, `remove` and `side` are described in [redkit.md](redkit.md#describing-and-assembling).

**Module too big or too complicated**, in this order:

1. search for a smaller one in the index: `archives.search(archives.load(), "adder 8", max_cells=1500)` only returns the entries whose smallest schematic fits in that number of cells;
2. search the web for an improved version. Before any download, tell the user the name, the source and the size, and wait for their agreement;
3. adapt it;
4. design it, with the [bricks](redkit.md#bricks).

## Verifying and classifying

Write the scenario **before** the first trial, from the role the entry announces. It is described as in [lab.md](lab.md).

Several modules to verify: a single launch is enough, with `library.verify_all({"memory": library.Trial(ports, scenario), …}, folder)`. Each one keeps its own verdict. `Trial` also accepts `spam`, `cycles` and `rest_wait`, like `verify`.

| Verdict | When | Who gives it |
|---|---|---|
| validated | all the robustness variants tried pass | `verify` only |
| broken | the role fails in the lab, and a scenario error is ruled out | `judge`, after a failed `verify` |
| unverifiable | it lacks a player, a creature, a minecart | `judge`, with what is missing |

**A failure does not prove that the circuit is broken.** Before concluding, read the trace again and look for the error on your own side: bit order, delay too short, starting state misread. A good check: repair the supposed cause, and see the same scenario pass.

“Validated” holds for the role tested, in the version stated. It does not cover everything the entry announces. What the trial left aside is written in brackets after the verdict: without `spam`, no command that comes too fast was tried; with `cycles` at 0 or 1, repetition was not either.

The folder of the module is what counts: renaming it renames the module, and a copy becomes a separate module.

**Machine made to be placed in slices side by side**: alone, it can get stuck, because a wire or a comparator waits for the signal of the neighbouring slice. Place that signal in the scenario, at tick 2, with a port on the cell where it arrives.

## The first twenty

Twenty schematics from five archives, from 1.12.2 to 26.3, classified on 22 December 2026 and verified again on 23 December 2026. The ports and the scenarios are in [tests/catalogue.py](../tests/catalogue.py). To redo a verdict, for example after a change of game version:

```powershell
python tests/catalogue.py register-8-bits counter-8-bits
```

| Module | Entry | Authors | Version | Verdict in 26.4.1 | Role proven, or reason |
|---|---|---|---|---|---|
| `adder-16-bits` | [logical-redstone/ADD009](https://github.com/mattbatwings/Logical-Redstone-Archive/tree/4a3f494b25664de819e406788dd4229f66dd60aa/Archive/ADD_adders-subtractors/ADD009_16-bit_Carry_Cancel_Adder_CCA) | Aminotreal | 1.21.4 | validated | Sums of two 16-bit numbers, in the announced time: 3 ticks, and 2 more for the upper byte |
| `adjustable-clock` | [logical-redstone/OTHERSEQ003](https://github.com/mattbatwings/Logical-Redstone-Archive/tree/4a3f494b25664de819e406788dd4229f66dd60aa/Archive/OTHERSEQ_other-sequential/OTHERSEQ003_Configurable_clock) | not given | 1.21.4 | validated | Beats with a fixed period as long as the lever is on; the first delay sets that period |
| `box-burner` | [st2/BU011](https://github.com/Storage-Catalog/Archive/tree/7e873fbfed362060793dc9e05169cebc72030e17/Archive/BU_box-unloaders/BU011_Stream_Box_Yeeter) | wawuli / i am 胖纸wzx | 26.3 | validated ¹ | A box thrown into the stream is destroyed, and all its contents come out |
| `box-extractor` | [st2/SSU001](https://github.com/Storage-Catalog/Archive/tree/7e873fbfed362060793dc9e05169cebc72030e17/Archive/SSU_sequential-shulker-unloaders/SSU001_Sequential_Fixed_Sorter_also_known_as_an_SSU) | heilzmaker, pfeffabeissa, SamosTheSage (Original concept of the device) | 1.21.4 | validated ¹ ² | Sorts out a single item from a mixed box and returns the box with the rest; needs a neighbouring slice |
| `box-unloader` | [st2/BU006](https://github.com/Storage-Catalog/Archive/tree/7e873fbfed362060793dc9e05169cebc72030e17/Archive/BU_box-unloaders/BU006_Simple_1x_Shulker_Box_Unloader) | Raffq, SamosTheSage | 1.16.2 | validated ¹ ² | Empties a box, returns the empty box separately, then starts again |
| `concrete-converter` | [wither/CV001](https://github.com/DuskScorpio/wither-archive/tree/d3b4347a872ab004b28ce54fee097632516db0b2/Archive/CV_block-converters/CV001_Tiny_Dustless_Concrete_Converter) | deathsneeze.sys | 1.17.1 | unverifiable | it takes a player to place the concrete powder and a wither to break it |
| `cosine-table` | [logical-redstone/OTHERARITH001](https://github.com/mattbatwings/Logical-Redstone-Archive/tree/4a3f494b25664de819e406788dd4229f66dd60aa/Archive/OTHERARITH_other-arithmetic/OTHERARITH001_Cosine_Lookup_Table) | LLucas | 1.20.4 | broken | sixteen repeaters have no support in the file: they fall at the first update |
| `counter-8-bits` | [logical-redstone/COUNT003](https://github.com/mattbatwings/Logical-Redstone-Archive/tree/4a3f494b25664de819e406788dd4229f66dd60aa/Archive/COUNT_counters/COUNT003_8-bit_Counter_3x3) | mattbatwings | 1.21.4 | validated ² ³ | Adds one at each press: the full round, 256 presses, including the step from 255 to 0 |
| `decoder-4-bits` | [soon/DC006](https://github.com/Soontech-Annals/SoonNowArchive/tree/fe095b853352dac6ac6c74a5076f6cbe06e89007/Archive/DC_decoders/DC006_4-9_Bit_Binary_Decoder_With_Top_Output) | dashie, Crain | 1.19.3 | validated ¹ | Each code from 0 to 15 makes only its own slice react. Each change of the fence gate is a clock beat |
| `display-8-bits` | [logical-redstone/NUMDISPLAY007](https://github.com/mattbatwings/Logical-Redstone-Archive/tree/4a3f494b25664de819e406788dd4229f66dd60aa/Archive/NUMDISPLAY_number-displays/NUMDISPLAY007_8bit_to_7seg_with_2s_comp_switch) | Penscii | 1.21.4 | validated | An 8-bit number, from -128 to 127, or from 0 to 255 with the side lever |
| `filtering-loader` | [st2/FL003](https://github.com/Storage-Catalog/Archive/tree/7e873fbfed362060793dc9e05169cebc72030e17/Archive/FL_filter-loaders/FL003_Simple_1x_Filtered_Box_Loader) | not given | 1.14 | validated ¹ ² | Fills a box with a single item, takes it out full and goes on with the next one; needs a neighbouring slice |
| `hex-d-latch` | [logical-redstone/LFF003](https://github.com/mattbatwings/Logical-Redstone-Archive/tree/4a3f494b25664de819e406788dd4229f66dd60aa/Archive/LFF_latches-flipflops/LFF003_Hex_Data_D_Latch) | not given | 1.21.8 | validated | Keeps the strength present at the input at the moment of the press, from 0 to 15 |
| `jungle-farm` | [wither/TF005](https://github.com/DuskScorpio/wither-archive/tree/d3b4347a872ab004b28ce54fee097632516db0b2/Archive/TF_tree-farms/TF005_125.6k_Dualcore_Jungle_Tree_Farm) | floppydonkey | 1.12.2 | unverifiable | operator-only blocks: minecraft:command_block at (18, 9, 13), minecraft:command_block at (12, 12, 36) |
| `multiplier-10-bits` | [logical-redstone/MULTIPY008](https://github.com/mattbatwings/Logical-Redstone-Archive/tree/4a3f494b25664de819e406788dd4229f66dd60aa/Archive/MULTIPY_multipliers/MULTIPY008_Combinational_10_Bit_Multiplier) | Froxxel | 1.21.8 | broken | some products are wrong: 0 × 512 gives 262,144, because a leftover signal turns off the torch (12, 39, 42) |
| `register-8-bits` | [logical-redstone/REGISTER001](https://github.com/mattbatwings/Logical-Redstone-Archive/tree/4a3f494b25664de819e406788dd4229f66dd60aa/Archive/REGISTER_registers/REGISTER001_8-bit_Register) | mattbatwings | 1.21.4 | validated | Writes 165, keeps it when the input changes, and outputs nothing without a read |
| `stack-size-sorter` | [st2/OIP001](https://github.com/Storage-Catalog/Archive/tree/7e873fbfed362060793dc9e05169cebc72030e17/Archive/OIP_other-item-processors/OIP001_Stack-type_Sorter) | Andrews54757 | 1.17.1 | validated ¹ | Three outputs: unstackable items, items by 16, items by 64 |
| `t-flip-flop-pistonless` | [logical-redstone/LFF005](https://github.com/mattbatwings/Logical-Redstone-Archive/tree/4a3f494b25664de819e406788dd4229f66dd60aa/Archive/LFF_latches-flipflops/LFF005_Toggle_T_Flip-flop_2_versions_pistonless) | not given | 1.21.4 | validated | Both versions change state at each press |
| `uncrafter` | [autocraft/ACD002](https://github.com/XPBot1/Autocrafting-Archive/tree/db3733e5d839e7afeda24b60b6bbcd836259cd9f/Archive/ACD_uncrafter-decompactor/ACD002_1wt_on_demand_decompactor) | Matt, geg2055 (CC BY-SA 4.0) | 1.20.4 | validated ¹ | One iron block gives nine ingots |
| `unstackable-filter` | [st2/OIP004](https://github.com/Storage-Catalog/Archive/tree/7e873fbfed362060793dc9e05169cebc72030e17/Archive/OIP_other-item-processors/OIP004_Simple_Unstackable_Filter) | andrews54757, written in the file | 1.21.4 | validated ¹ ² | Separates unstackable items. The last one waits in the hopper, as the entry says |
| `unstackable-sorter` | [st2/US001](https://github.com/Storage-Catalog/Archive/tree/7e873fbfed362060793dc9e05169cebc72030e17/Archive/US_unstackable-sorting/US001_CommandLeos_1.20_Unstackable_Sorter) | CommandLeo | 1.20.2 | unverifiable | its first filter goes through a hopper minecart, which the import does not keep |

What “validated” does not cover for some of them: ¹ no command that comes too fast was tried; ² repetition not tried; ³ response after commands too fast not checked.

## Rebuilt from a plan

| Module | Plan | Author | Verdict in 26.4.1 | Role proven |
|---|---|---|---|---|
| `door-3x3` | [Minecraft Wiki](https://minecraft.wiki/w/Tutorial:Piston_door), CC BY-NC-SA 3.0 | SacredRedstone | validated ¹ | Open at rest, closed 38 ticks after the command, open again 42 ticks after it ends |

Its scenario is in [tests/catalogue.py](../tests/catalogue.py), its plan in the library only. Two commands less than 44 ticks apart jam it: place it behind `motion.guarded(…, "in", 48)`, see [redkit.md](redkit.md#machines).

## Limits

- Minecarts, item frames and creatures are not placed: a module that needs them is “unverifiable”.
- No `.schematic`, no `.mcstructure` and no `.zip` world.
- An entry without an author (53 out of 578) is credited to the player written in the file. That is sometimes the one who saved it, not its designer.
- The licence is only quoted if the entry announces it, which only two entries do. For the others, ask the author before republishing anything.

## Measurements

| Measurement | Result |
|---|---|
| First update of the five archives, 584 requests | 78 s |
| Next update | 4.4 s |
| Index of 578 entries and 702 schematics | 807 KB |
| 13 modules verified in one launch, 215 variants, busy PC | 3 min 40 s |
