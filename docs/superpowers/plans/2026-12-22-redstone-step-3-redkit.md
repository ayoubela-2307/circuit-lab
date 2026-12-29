# `redstone` skill, step 3: Python tool `redkit`

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

Status: **approved by the user on 22 December 2026**, including the picture by redkit and the download of the witnesses.

**Goal:** Describe a circuit in Python, assemble modules, then deliver three files ready to import, loaded again and tested again in the game with their contents.

**Architecture:** The game provides the list of its blocks and its own rotations; Python conforms to them, and a test in game compares the two. `Circuit` is the only internal representation: the lab, the three formats and the plan start from it or arrive at it. `deliver` chains rest, writing, loading again and a new trial, and delivers nothing that has not succeeded.

**Tech Stack:** Python 3.11, standard library only, `unittest`. Lab unchanged: Java 25, Gradle 9.9.0, Loom 1.20.2, Fabric Loader 0.20.1, Fabric API 0.170.0+26.4.1.

**Spec:** `docs/superpowers/specs/2026-12-21-redstone-skill-design.md` (6.1, 8, 11). Format of the lab: `docs/lab.md`.

## Two points to approve with this plan

1. **The picture would be drawn by redkit, not by `gablecraft`.** This departs from the design. Tried: `gablecraft` has no model for redstone. The wire becomes opaque blue cubes that hide the circuit, repeaters and comparators full cubes. The picture would mislead. Instead: an HTML page with a relief view, the direction of the components, the layers and the materials. A throwaway mock-up shows that it is readable. If refused, task 6 loses its relief view and keeps the rest.
2. **Download of 11 small public schematics, 100 KB in all.** The list is in task 4. They were written by tools other than ours: they are the only independent witnesses for `.litematic` and `.schem`. They stay in `out/`, which git ignores, and are never redistributed.

## Global Constraints

- Minecraft Java **26.4.1**, data version **5141**. A file from another version is clearly refused: converting it is step 4.
- Stop if C: goes under **2 GB** free. Delete nothing to make room, except the files produced by the lab itself.
- Java heap of the server limited to 1 GB, one server at a time. A test in game groups its cases in a single launch.
- No code from Mojang copied into the project. `blocks.json` only contains names of blocks, properties and items.
- Do not modify `gablecraft` or any other project, and do not copy their code (restrictive licence).
- No third-party schematic in the repository. Nothing is published.
- Never weaken a test to make it pass. If the game contradicts an expected value, understand why first.
- Paths relative to the project folder. Tests: `python -m unittest discover -s tests/unit -v`, then `-s tests/lab -v`.

## Review Focus

1. **File that the game reads as empty, without an error**: detected before delivery. Task 5.
2. **Awkward contents** (accented name, quotes, emoji, filled shulker box): identical in the three formats. Tasks 4 and 5.
3. **File that is damaged, from another version, or with entities**: refusal or explicit remark, never a circuit silently incomplete. Task 4.
4. **Large schematic** (more than 128 different states, several regions, negative sizes): read without an offset. Task 4.
5. **Delivery under a name already taken**: refused, the old one stays intact. Task 7.

## What is checked (22 December 2026)

| Finding | Consequence |
|---|---|
| In a `.nbt`, the palette is written `id` / `properties`: all 1,511 structures of the game do so. With the old names `Name` / `Properties`, the game's code returns air, without an error | Reading back one's own file proves nothing: the game must load the `.nbt` itself |
| These 1,511 structures are already on the disk, in the game's jar | Witnesses for `nbt.py`, without a download |
| Litematica 26.4 writes version 7, with `Name` / `Properties` and the contents in `TileEntities` (`x`, `y`, `z`, `id`). It also reads Sponge 2 and 3 | Formats written from its code and from the Sponge specification |
| The game sometimes adds `components:{}` to a block with contents; the lab refuses a key that the game does not keep | Removed on reading when it is empty |
| The game's SNBT text sorts the keys and always puts strings in quotes | `nbt.text` imitates it, so the two compare character by character |
| Out of 337 block classes read, only fire and the chorus plant have directions that the game does not rotate | To be confirmed in game, task 1 |
| `/place template` updates the blocks after placing, except with `strict` | An observer would react: the instructions will give the command with `strict` |
| The game looks for a `.nbt` in `<world>/generated/minecraft/structure/`, with a name in lowercase, without a space or an accent | The delivery name follows this rule; the title remains free |

## Files

```
scripts/redkit/
  blocks.py           states: validation, full form, rotation
  data/blocks.json    properties, defaults, contents and item of each block, read in the game
  nbt.py              binary and text NBT, types kept
  circuit.py          blocks, ports, move, rotate, assemble, check
  files.py            read and write .litematic, .schem, .nbt
  plan.py             layers, materials, page with relief view
  deliver.py          rest, writing, loading again, new trial
  (lab.py, robust.py: modified)
lab/src/main/java/redstonelab/
  Registry.java       writes the data of the blocks and their rotations
  (Job, Circuit, CaseRun, LabEngine: modified)
tests/unit/           test_blocks, test_nbt, test_circuit, test_files, test_witnesses, test_plan, test_deliver
tests/lab/            test_registry, test_assembly, test_structure, test_delivery
tests/witnesses.py    downloads the witnesses into out/witnesses
docs/redkit.md
```

---

### Task 1: Known blocks and rotation

**Files:** Create `Registry.java`, `blocks.py`, `data/blocks.json`, `tests/unit/test_blocks.py`, `tests/lab/test_registry.py`. Modify `Job.java`, `LabEngine.java`, `lab.py`.

**Interfaces:**
- Produces:
  - `lab.registry(out_dir, **options) -> dict`: `game_version`, `data_version`, `blocks` (`{name: {"properties": {prop: [values]}, "default": {prop: value}, "entity": id or null, "item": id or null}}`) and `rotated` (`{"90": {state: state}, "180": …, "270": …}`, only the states that the game changes).
  - `blocks.GAME_VERSION`, `blocks.DATA_VERSION`, `blocks.BlockError(ValueError)`.
  - `blocks.full(state) -> str`: full state, properties in alphabetical order, like the game. `blocks.split(state) -> (name, props)`, `blocks.rotated(state, degrees) -> str`, `blocks.entity(state)` and `blocks.item(state) -> str | None`.
  - `python -m redkit.blocks`: makes the export again and rewrites `data/blocks.json`, one block per line. The module only reads this file at the first request, so as to be able to create it.

- [ ] **Step 1: Test in game.** A case `{"id": "blocks", "registry": true}`, without a circuit or a scenario:
  - the export, without `rotated`, is equal to `data/blocks.json`;
  - for **each state of each block** and each angle, `blocks.rotated(state, angle)` is equal to `rotated[angle].get(state, state)`. The test shows the differences.
- [ ] **Step 2: Unit tests**

| Call | Expected |
|---|---|
| `full("lever[face=floor]")` | `minecraft:lever[face=floor,facing=north,powered=false]` |
| `full("minecraft:levver")` | `BlockError` that suggests `minecraft:lever` |
| `full("minecraft:lever[power=1]")` | `BlockError` that quotes `face, facing, powered` |
| `full("minecraft:lever[face=ground]")` | `BlockError` that quotes `floor, wall, ceiling` |
| `rotated("rail[shape=ascending_east]", 90)` | `shape=ascending_south` |
| `rotated("crafter[orientation=north_up]", 90)` | `orientation=east_up` |
| `rotated("oak_sign[rotation=14]", 90)` | `rotation=2` |
| `rotated("lever", 45)` | `ValueError` |

- [ ] **Step 3: See the failure, then implement.** Rotation by property name: `facing`, `north`/`east`/`south`/`west`, `axis` (x and z swapped), `rotation` (+4 per quarter turn), `shape` of rails, `orientation`. Exceptions: fire and chorus plant. If they differ, the game is right.
- [ ] **Step 4: Run everything again, then commit** `feat: known blocks and rotation, read in the game`

---

### Task 2: NBT

**Files:** Create `nbt.py`, `tests/unit/test_nbt.py`.

**Interfaces:**
- Produces: types `Byte`, `Short`, `Int`, `Long`, `Float`, `Double`, `ByteArray`, `IntArray`, `LongArray`, with `str`, `list` and `dict`; `nbt.loads(data: bytes) -> dict` (gzip or raw); `nbt.dumps(root: dict, name: str = "") -> bytes` (gzip without a date, so reproducible); `nbt.parse(text: str)` and `nbt.text(tag) -> str`; `NbtError`.

- [ ] **Step 1: Unit tests.** Compare bytes or texts, never trees: in Python, `Byte(1) == Int(1)`.

| Data | Expected |
|---|---|
| `{"a": Byte(1)}`, decompressed | `0A 00 00 01 00 01 61 01 00` |
| emoji 😀, null character | `ED A0 BD ED B8 80`, `C0 80` |
| mixed list `[Int(1), "a"]` | in binary, two compounds with an empty key; read back identically |
| `text({"b": Byte(1), "a": Long(5)})` | `{a:5L,b:1b}` |
| `text('a "b"')`, `text("it's")` | `'a "b"'`, `"it's"` |
| `parse("{a:")` | `NbtError` with the position |

- [ ] **Step 2: Witnesses from the game.** For one structure of the jar out of five, `dumps(loads(x))` gives back the same bytes once decompressed, and `text(parse(text(t))) == text(t)`. With `REDKIT_FULL=1`, all 1,511: to be run once. Without a jar, the test is skipped with a message.
- [ ] **Step 3: See the failure, implement, run again, commit** `feat: NBT reading and writing`

---

### Task 3: Describe and assemble

**Files:** Create `circuit.py`, `tests/unit/test_circuit.py`, `tests/lab/test_assembly.py`.

**Interfaces:**
- Consumes: `blocks.full`, `blocks.rotated`, `lab.settle`.
- Produces (`Pos` is a triplet of integers):

```python
class CircuitError(ValueError)
class Block:  state: str; items: list | None; nbt: str | None; owner: str
class Port:   pos: Pos; side: str | None; own: bool
class Circuit:
    blocks: dict[Pos, Block]; ports: dict[str, Port]; size: Pos
    def set(pos, state, items=None, nbt=None)
    def port(name, pos, side=None)
    def moved(dx, dy, dz) -> Circuit
    def rotated(degrees) -> Circuit
    def add(module, prefix, at=(0, 0, 0))
    def attach(module, port, to, prefix)
    def expose(name, new_name)
    def problems() -> list[str]
    def to_json(unchecked=False) -> dict
    def from_json(data) -> Circuit          # class method
    def settled(out_dir, **options) -> Circuit
```

**Rules**
- `set` and `add` refuse any cell already taken and quote the positions. A refused `add` changes nothing. `minecraft:air` **reserves** an empty cell, for example in front of a piston; these reservations do not go to the lab, and `settled` keeps them.
- `rotated` turns clockwise seen from above, like the lab, and the north-west corner of the circuit does not move. The sides of the ports turn too.
- `add` renames the ports to `prefix.name`. `attach` rotates and moves the module so that its port touches the port `to`, sides face to face, then adds it. Vertical sides must already be opposite.
- `problems` only reports certainties, so as never to reject a healthy circuit:
  - **support**: the cell that carries the component is empty. Below for wire, repeater, comparator, torch, rails and pressure plates; according to `face` for lever and buttons; behind for wall torch and tripwire hook;
  - **unconnected port**: an imported port, with a side and not exposed, has nothing in front of it, or touches another module elsewhere than through a port that faces it. A wire placed by hand is enough to connect it.
- `to_json` raises `CircuitError` if a problem or a negative coordinate remains; in the second case, the message gives the `moved(…)` to call. `unchecked=True` lets problems through, to diagnose a broken schematic.

- [ ] **Step 1: Unit tests**, with a module `relay()`: two stones, a wire at (0,1,0), a repeater `facing=west` at (1,1,0), ports `in` (west) and `out` (east).

| Test | Expected |
|---|---|
| `relay().rotated(90)` | repeater at (0,1,1), `facing=north`; `out` to the south |
| `rotated(90)` four times | identical circuit |
| second relay added at (1,0,0) | `CircuitError` that quotes (1,0,0) and (1,1,0), circuit unchanged |
| block placed on a reserved cell | `CircuitError` |
| `attach(relay().rotated(180), "in", to="a.out", prefix="b")` | `b.in` at (2,1,0), `b.out` at (3,1,0) to the east |
| then `problems()` | quotes `a.in` and `b.out`; empty once both are exposed |
| an empty cell between `a.out` and `b.in` | both reported; nothing left if a stone and a wire are placed there |
| wall lever without a block behind it, wire above the void | reported with their position |

- [ ] **Step 2: Tests in game**, reading of the rest then one launch:
  - lever, two connected relays and a lamp, rotated **by Python** by 0, 90, 180 and 270°: lever at tick 5, lamp off at 8, on at 9; lever at 20, on at 27, off at 28;
  - for each family of components and each value of `face`, a stone only where Python asks for it: the lab accepts. Stones everywhere around except there: the lab refuses (`rest`) and `problems` reports it.
- [ ] **Step 3: See the failure, implement, run everything again, commit** `feat: description and assembly of circuits`

---

### Task 4: The three formats

**Files:** Create `files.py`, `tests/unit/test_files.py`, `tests/unit/test_witnesses.py`, `tests/witnesses.py`.

**Interfaces:**
- Consumes: `nbt`, `Circuit`, `blocks.entity`.
- Produces: `files.save(circuit, path, title="")`, format chosen by the extension; `files.load(path) -> (Circuit, notes: list[str])`; `files.read(path) -> Raw(data_version, size, states, contents, declared, notes)`, raw reading without a version check, without the air, where `declared` is what the file announces about itself; `FileError`, which always names the file.

| | `.nbt` | `.litematic` | `.schem` |
|---|---|---|---|
| Written | palette `id` / `properties` | version 7, sub-version 1, one region, author `redkit` | Sponge 2 |
| Read | also `Name` / `Properties`, and `palettes` (the first one) | versions 2 to 7, several regions, negative sizes | Sponge 2 and 3 |
| Contents | `nbt` of the block, with `id` | `TileEntities`, with `id`, `x`, `y`, `z` | `BlockEntities`, with `Id`, `Pos` |

On reading, these identity keys and an empty `components` are removed from the contents.

- [ ] **Step 1: Unit tests**
  - Values computed separately, without the tested code. Litematica: 24 cells worth `i % 5`, on 3 bits, give `[-8588063626344774008, 104]`; `[0, 1, 1, 0]` on 2 bits gives `[20]`. Sponge: 127, 128 and 300 give `7F`, `80 01`, `AC 02`.
  - Round trip in the three formats of a 3 × 4 × 5 circuit whose cells are all different, to reveal an inverted axis, with a chest containing a filled shulker box and an item named `"Éloïse"'s Épée 😀`. The same with 200 note block states.
  - Files built by hand: region of size (-3, 2, -2), two regions, Sponge 3.
  - Refusals: `items` not read yet (“go through `settled`”), data version 3953 (the message quotes both versions), truncated file, data shorter than the announced size, unknown extension, two different blocks in the same cell.
  - Entities and pending ticks: counted in `notes`, with their type.
- [ ] **Step 2: Real witnesses.** `tests/witnesses.py` downloads them by their hash (`https://api.github.com/repos/<repository>/git/blobs/<hash>`) and checks it. Without them, the test is skipped with a message.

| File | Bytes | Git hash |
|---|---|---|
| **`Storage-Catalog/Archive`** | | |
| `OIP004_simple_unstackable_filter.litematic` | 653 | `84c706f3b51431bb00db06bc362808995b21abc8` |
| `OIP001_stack_type_sorter.litematic` | 951 | `d95aa265f1f19c9c7191840d5a90f3c052ee0ee9` |
| `FL003_1.13_Simple_1x_Loader_with_Filter.litematic` | 1,330 | `e9c0209d765dbf17d0546c6fd49b10019b27a8e2` |
| `SSU001_Heilz_SFS_precision_loading_1.21.4.litematic` | 1,503 | `2fad20f6ed80b85101535048cdc163f842597561` |
| `US001_CommandLeo_1.20_Ultimate_Unstackable_Sorter_Guide.litematic` | 4,891 | `1476c59f2c778a7f1cd4f34d558c0be6a5ba1a85` |
| **`mattbatwings/Logical-Redstone-Archive`** | | |
| `LFF003_hex_d_latch.schem` | 570 | `6e61fe9102cda67b06a730f51fceb78d03342910` |
| `OTHERSEQ003_config_clock.schem` | 576 | `0929be1b15621fc59a341b5949ae4bd0e37f4f57` |
| `LFF005_tff_pistonless.schem` | 711 | `cf86ef76f86bf019b1a7c13456b43b9df60601fd` |
| `ADD009_16bit_cca.schem` | 1,813 | `e66390c3db6c98882279f52a978a52964ce11de1` |
| `MULTIPY008_10_Bit_Redstone_Multiplier.litematic` | 21,520 | `bbf2824c463c4cf56e14e29628157a6f84650f9a` |
| `OTHERARITH001_coslut.schem` | 65,359 | `8d5b075497fb3c726efcd32d714cde1527a713ff` |

  - `.litematic`: number of blocks and size read equal to `TotalBlocks` and `EnclosingSize`, announced by the file itself.
  - All: each piece of contents falls on a block of its type, which would fail if two axes were inverted.
- [ ] **Step 3: See the failure, implement, run again, commit** `feat: reading and writing of the three formats`

---

### Task 5: The game loads the `.nbt` itself

**Files:** Create `tests/lab/test_structure.py`. Modify `Job.java`, `Circuit.java`, `CaseRun.java`, `LabEngine.java`.

**Interfaces:**
- Consumes: `files.save`, `Circuit.settled`.
- Produces: optional case key `structure`, absolute path of a `.nbt`. The game places this file instead of `circuit.blocks`, which remains what is expected. A difference right after placing, an extra block included, gives a failure of `kind` `structure`.

- [ ] **Step 1: Tests in game**, from the filter of `test_contents.item_filter()` read then written by `files.save`:

| File placed by the game | Expected |
|---|---|
| the filter, with the scenario of `test_broken.settled_filter` | `ok` true |
| the awkward chest of task 4 | `ok` true |
| palette rewritten as `Name` / `Properties` | `structure`, actual `minecraft:air` |
| 40 stones instead of 41 in the hopper | `structure`, “slot 0” |
| one stone too many in an empty cell | `structure`, at that cell |
| missing file; rotation 90 | `invalid` |

  And for each piece of contents read in the game: `nbt.text(nbt.parse(x)) == x`.
- [ ] **Step 2: See the failure, then implement** like `/place template … strict`: `NbtIo.readCompressed`, `DataFixTypes.STRUCTURE.updateToCurrentVersion`, `StructureTemplate.load`, then `placeInWorld` with `setKnownShape(true)` and the flags `2 | 816`. The upgrade by the game will also serve in step 4.
- [ ] **Step 3: Run everything again, then commit** `feat: structure file placed and checked by the game`

---

### Task 6: Plan, materials and relief view

**Files:** Create `plan.py`, `tests/unit/test_plan.py`.

**Interfaces:**
- Consumes: `Circuit`, `blocks.split`, `blocks.item`, `nbt.parse`.
- Produces: `plan.layers(circuit) -> str`; `plan.materials(circuit) -> dict[str, int]`, from the most to the least numerous; `plan.contents(circuit) -> list[str]`, one line per container; `plan.page(circuit, title, note="") -> str`, a self-contained HTML page.

- [ ] **Step 1: Unit tests**
  - `layers(Circuit.from_json(case["circuit"]))`, with the case of `test_broken.delayed_lamp()`, returns exactly:

```
Layer 1, y = 0
     0   1   2
 0   a   a   .

Layer 2, y = 1
     0   1   2
 0   V   R→2 L

North is up, east is right. The arrow shows the output; ⊙ upwards, ⊗ downwards.
L redstone_lamp · R repeater, with its delay · V lever · a stone · . empty
```

  - The output is opposite `facing` for repeater, comparator and observer, on the side of `facing` for hopper, piston, dispenser and dropper.
  - `materials` of the filter: `stone` 7, `redstone` 3, `hopper` 2, then `chest`, `comparator`, `redstone_torch`, `repeater` 1 each. `contents` gives 41 `stone` and 4 `stick` in the hopper (0, 3, 0).
  - A door, a bed or a tall plant counts as one item, a double slab as two, four candles as four. A piston head does not count. Water appears, marked “no item”.
  - `page`: one table per layer, the full state on hover, no external resource. An item named `<script>` is escaped. A full 10 × 10 × 10 cube draws 300 faces, not 3,000.
- [ ] **Step 2: See the failure, then implement.** SVG view, blocks drawn from back to front and from bottom to top, wire and repeaters at their real height, translucent glass, arrow on directional components.
- [ ] **Step 3: Look** in the browser at the pages of the filter, the still piston and the two relays. Each arrow must match the circuit.
- [ ] **Step 4: Run again, then commit** `feat: plan by layers, materials and relief view`

---

### Task 7: Delivery, final trial and report

**Files:** Create `deliver.py`, `tests/unit/test_deliver.py`, `tests/lab/test_delivery.py`, `docs/redkit.md`. Modify `robust.py`, `docs/lab.md` (keys `registry` and `structure`).

**Interfaces:**
- Consumes: everything above, `robust.variants`.
- Produces: `robust.report(case, spam, results) -> Report`, extracted from `check` without changing its behaviour; `deliver.deliver(circuit, scenario, name, dest, title=None, spam=None, cycles=3, rest_wait=100, **options) -> Delivery`, with `ok`, `folder`, `files`, `game_version`, `report`, `failures` and `summary() -> str`.

**Course of `deliver`**
1. Read the resting state, then write the three files in a working folder.
2. Load them again: blocks and contents must be identical to the reading.
3. **In a single launch:** the robustness variants, the scenario on each file loaded again, and the `.nbt` placed by the game.
4. If everything passes, add `plan.html` and move the folder to `dest/name`. Otherwise, `dest` stays intact and `summary()` says “not delivered”, with the cause.

- [ ] **Step 1: Unit tests**, `run_cases` replaced:
  - a single failing file: `ok` false, `dest` empty, the summary names that file;
  - `dest/name` exists: `FileExistsError` before any launch;
  - `name` outside `[a-z0-9_-]+`: `ValueError`, because `/place template` refuses capitals, spaces and accents. `title` accepts them;
  - summary of a success: version 26.4.1, the three files, what the robustness check did not test, and “not opened in Litematica or WorldEdit”.
- [ ] **Step 2: Final trial in game**
  - The item filter, delivered in a folder with an accented name and spaces: `ok` true. Read back by `files.load`, the three files contain 41 stones and 4 sticks named `filter` in the hopper (0, 3, 0).
  - The same filter with 40 stones: `ok` false, nothing in `dest`.
- [ ] **Step 3: See the failure, implement, then run everything again**, units and game, tests of steps 1 and 2 included.
- [ ] **Step 4: Write `docs/redkit.md`**: a full example, the formats, where to put each file, the measurements and the limits.
- [ ] **Step 5: Commit** `feat: checked delivery`, **independent review**, corrections, then **report to the user and stop**. The report suggests that they open the filter's `.litematic` in their game. The plan of step 4 waits for their agreement.

## Accepted limits

- The game proves the `.nbt`. For `.litematic` and `.schem`, the proof is indirect: Litematica's source code, Sponge specification and real files. Only opening them in those mods will confirm it.
- The tests hold for 26.4.1. In a world of another version, the circuit is not guaranteed.
- `attach` only connects ports that touch. Wiring at a distance is step 5.
- `problems` only sees missing supports. An unsuitable support is refused by the lab.
- Entities are not kept; `load` says so.
- The relief view hides the back: the layers are authoritative.
