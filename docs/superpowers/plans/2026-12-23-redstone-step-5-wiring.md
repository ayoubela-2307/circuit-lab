# `redstone` skill, step 5: wiring, own modules and references

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

Status: **approved by the user on 23 December 2026**, task 1 included, with two additions of theirs, points 3 and 4 below. Carried out in a single session, with an independent review at the end.

**Goal:** Connect modules together, have our own simple bricks and rule sheets proven in game, then assemble an adder, a register and a display from archives that calculate together.

**Architecture:** `route` looks through the free space for a path of wire and repeaters between two ports, and gives up rather than pass too close to a module. `Circuit.link` and `Circuit.bus` use it and return the exact delay. `calc` makes the calculation scenarios and says what they cover. `bricks` and `motion` are Python functions that return a `Circuit` ready to connect. Each rule of the sheets has its trial in the lab.

**Tech Stack:** Python 3.11, standard library only, `unittest`. Lab unchanged: Java 25, Gradle 9.9.0, Loom 1.20.2, Fabric Loader 0.20.1, Fabric API 0.170.0+26.4.1.

**Spec:** `docs/superpowers/specs/2026-12-21-redstone-skill-design.md` (6.5, 6.7, 6.8, 8, 9, 11). Lab: `docs/lab.md`. Python tool: `docs/redkit.md`. Reused modules: `docs/catalogue.md`.

## Points agreed

1. **Adjustable bricks, not files.** The design foresaw a `modules/` folder. Instead, Python functions: a clock of 20 or 40 ticks, a door in the wanted block, without one file per setting. The `modules/` folder disappears.
2. **Doors set back by one block**, behind a facade that hides the mechanism.
3. **A module can be modified according to the space.** Cut what is not used, move an input, change a block. The result is a new module: its trial starts from scratch, the original stays intact, and the author is still quoted with what changed.
4. **A module that is too big or too complex is first replaced.** In this order: the local index, sorted by size; the web; adapting it; designing it. Any download is proposed beforehand, with its name, its source and its size.

**The 3x3 door is SacredRedstone's.** The user chose this model on 23 December 2026 and asked me to download it. The file of mc-mod.net is served by 9Minecraft, behind advertisements, without quoting a designer: I did not take it. The same door (same size, same 11 observers) is described cell by cell on the [Minecraft wiki](https://minecraft.wiki/w/Tutorial:Piston_door), under the CC BY-NC-SA 3.0 licence. I rebuilt it from that plan: 7 × 8 × 1 and a lever in front, 48 blocks, without slime, items or falling blocks. **It works in 26.4.1** and it is in the library, under the name `door-3x3`, credited to SacredRedstone, never copied into the repository. `door(3)` is therefore not built.

## Global Constraints

- Minecraft Java **26.4.1**, data version **5141**.
- Stop if C: goes under **2 GB** free. Delete nothing to make room, except the files produced by the lab itself.
- One server at a time, 1 GB, under the lab's lock, at low priority. A test module groups its cases in a single launch.
- No download without the user's agreement, given for each file. No content from Mojang, third-party schematic or entry text in the repository. Nothing is published.
- Author and link quoted wherever a third-party module appears.
- A page that contains textures of the game is never published. Do not modify `gablecraft` or any other project, and do not copy their code (restrictive licence).
- Write the scenario **before** the circuit, from its contract. Never weaken a test to make it pass. If the game contradicts an expected value, understand why first.
- A circuit is only called good after its trial in the lab, robustness included.
- Paths relative to the project folder. Tests: `python -m unittest discover -s tests/unit -v`, then `-s tests/lab -v`.
- Delays in **game ticks**, as in the scenarios. One repeater notch is worth 2.

## Review Focus

1. **Line that brushes past a module**: no contact, and the module keeps its behaviour. Task 2.
2. **Circuit with observers, imported or delivered**: read as it is, never upset by the reading. Task 1.
3. **Bits that do not arrive together**: same delay on all the lines of a bus. Task 3.
4. **Calculation test that covers little**: the coverage announced is the real one. Task 4.
5. **Command repeated too fast** on a door, stairs or a pulse brick: never stuck, and still answers. Tasks 5 and 6.

## What is checked (23 December 2026)

| Finding | Consequence |
|---|---|
| The three modules are in the library, each validated on its own: 869, 202 and 1,894 blocks, no piston. Each input is a lamp behind a lever, each output a lamp with a free side | Removing the lever and placing a repeater against the lamp is enough to connect a bit |
| A throwaway draft of a router finds the 16 lines outside the game in less than a second. The last one goes down 14 blocks. The whole is 3,485 blocks, and `problems()` finds nothing in it | A simple A* search is enough |
| Its first version got lost on long descents. It succeeds by only offering a repeater when the strength falls to 6, and by aiming straighter at the goal (estimate × 1.5) | To be reused in task 2 |
| Game code: on glass, a wire goes up but does not come back down | Glass everywhere, a solid block only to go down |
| Game code: a piston also reacts to the power of the cell above it | That cell counts as a block of the module |
| Game code: delays of the repeater, comparator, observer, lamp, torch and buttons; limit of 12 pushed blocks | Expected values of task 7 |
| Local index, 8-bit adders: ADD006 in 11 × 17 × 5 and ADD002 in 10 × 18 × 6, against 9 × 35 × 6 for the 16-bit one already validated, 8 bits of which would not be used | Cut the 16-bit one down to its 8 low bits. No download |
| In game: cut to 18 blocks high instead of 35, the adder keeps 459 blocks out of 869 and its 57 sums are right. Cut one block lower, bit 7 goes out | `Circuit.part` level with y = 17 |
| Local index, registers: REGISTER002 is smaller, 8 × 18 × 4, but it cannot read and write at the same time | Keep `register-8-bits`, already validated |
| Display: in the index, NUMDISPLAY007 is the only one that takes an 8-bit number; the others take a digit. On the web, two searches gave nothing clearly simpler for Java | Keep `display-8-bits` |
| In game, `door-3x3`: 17 variants out of 17. Closed in 38 ticks, open in 42. Six commands 43 ticks apart or less jam it; 44 or more, never | Always behind `debounce(48)` |
| In game: when shaken, `door-3x3` shifts, because its observers react. And `settled`, `library.add` and `deliver` shake the circuit before reading it. I had to store it by hand, in the state of the plan | Task 1 |
| Game code: an observer reacts to the mere recalculation of its shape. An ordinary placing of a structure recalculates all the shapes, a “strict” one does not | Read without touching the observers; keep “strict” in the documentation |
| In game: centre block of concrete powder, pulled by two stacked pistons, 8 variants out of 8 | Fallback principle for a bigger door. Not built |
| In game: 16-bit adder, register with permanent reading and display, connected by the draft router. Eleven sums read on the screen, 6 variants out of 6, in 153 s. The two buses add 4 and 8 ticks | The assembly of task 8 is feasible. It remains to do it again with the cut adder and 57 sums |
| In game: the original register only shows its memory for 4 ticks per read, even with a lever. The display then stays at zero | Adapted register, without the torch (4, 2, 0): point 3 |
| In game: in a narrow cage, a piston that cuts the canes loses about one out of 25. Game code: the item caught in the piston sinks into the side wall, then comes out through the roof | A free cell at each end of the row |
| In game, with those free cells: 1,280 canes out of 1,280, for rows of 1 and 3, in 32 variants | `cane` can promise to lose nothing |
| Request of 23 December, already done on the branch `vue-pack-redstone`: the 3D view reads a resource pack stored in `~/Redstone/packs`. Tried with Redstone Tweaks 2.5.7, by RexxStone | Step 5 starts from that branch |

## Files

```
scripts/redkit/
  route.py            path of a line through the free space
  calc.py             values to try, calculation scenario, coverage
  bricks.py           bricks of logic and time
  motion.py           doors, stairs, farm
  (circuit, deliver, library, view: modified)
references/           signal, ticks, pistons, comparators, observers, hoppers, faults; classes.md already exists
tests/unit/           test_route, test_calc, test_bricks, test_references
tests/lab/            test_route, test_calc, test_bricks, test_motion, test_references, test_chain
tests/chain.py        the final assembly
docs/redkit.md, docs/catalogue.md, docs/lab.md: completed
```

---

### Task 1: Read a circuit without setting it off

**Files:** Modify `lab/src/main/java/redstonelab/Circuit.java`, `ShakeRun.java`, `SettleRun.java`, `tests/lab/test_contents.py`, `tests/lab/test_library.py`, `tests/catalogue.py`, `docs/lab.md`, `docs/catalogue.md`.

**Interfaces:**
- Consumes: `lab.settle_all`, on which `Circuit.settled`, `library.add` and `deliver` depend. No signature changes.
- Produces: the state read is that of the circuit placed and calmed down, **before** the shake. The shake keeps its role: refusing a circuit that runs away.

**Rules**
- After placing, each block recalculates its shape (a wire connects), except the observers, and without notifying its neighbours. Then the current wake-up (`wake`), then waiting for calm, then the reading. The shake comes next, on the same copy.
- A circuit that runs away when shaken is still refused, even if its reading was calm.
- Reading a circuit already at rest returns exactly the same blocks.

- [ ] **Step 1: Tests in game**, in one launch:

| Circuit | Expected |
|---|---|
| observer that pushes a redstone block and leaves it there (`flip_flop` of `test_shake`) | read in the position described |
| filter written without caring about wires or comparator strength | same reading as today |
| two observers face to face | still refused |
| the same `flip_flop`, through `library.add` | kept without an “at rest” remark |

- [ ] **Step 2: See the failure, implement, run everything again.** The twenty modules of the catalogue keep their verdict. `door-3x3` joins the trials of `tests/catalogue.py`: the scenario only, its plan stays in the library.
- [ ] **Step 3: Commit** `fix: read a circuit without waking its observers`

---

### Task 2: Connect two ports

**Files:** Create `scripts/redkit/route.py`, `tests/unit/test_route.py`, `tests/lab/test_route.py`. Modify `scripts/redkit/circuit.py`.

**Interfaces:**
- Consumes: `Circuit.ports` (`Port.pos`, `Port.side`), `Block.owner`, `SIDES`, `OPPOSITE`, `CircuitError`.
- Produces:

```python
class RouteError(CircuitError)          # the message names both ports and the reason
Circuit.link(source: str, target: str, delay: int | None = None) -> int
```

  The signal goes from `source` to `target`, two ports that have a side. Returns the delay of the line, or lays it with the requested delay. All or nothing: a failure leaves the circuit as it is.

**Rules**
- A line starts and ends with a repeater, in the cells in front of the two ports. It always gives back 15, and prevents the line from acting on the module.
- The first one reads a wire, a component, or a powered block. A lamp can be lit by a neighbouring block without being powered itself: the line then stays off. `link` cannot know it, the documentation says so and the lab decides.
- Only “on or off” gets through. A strength from 0 to 15 is lost: the documentation says so.
- Between the two, wire placed on glass. A solid block only under the wire from which the line goes down.
- A repeater only where the line is straight and flat. Never more than 15 wires in a row.
- A wire touches neither a block of a module, nor a wire or repeater of another line. Diagonally, no other wire. A solid block touches no module and covers no wire. A repeater may touch a module, except a repeater or a comparator turned towards its side.
- Count as blocks of the module: the cell above and the cell in front of each piston, dispenser or dropper, because of quasi-connectivity; and the cell that each observer looks at.
- A line does not enter the frame of a module, except straight ahead in front of its port: a piston may need that space. A cell reserved by `minecraft:air` stays empty.
- `delay`: multiple of 2. It is spread over the repeaters, then over straight wires turned into repeaters. Out of reach: `RouteError`, with the minimum and the maximum.
- A* search, limited to 100,000 states: beyond, `RouteError`.

- [ ] **Step 1: Unit tests**

| Situation | Expected |
|---|---|
| three cells between the ports | repeater, wire, repeater; returns 4 |
| one cell between the ports | a single repeater; returns 2 |
| ports already face to face | `RouteError` “already touch” |
| 40 cells straight ahead | never more than 15 wires in a row; the delay returned is the sum of the repeaters |
| arrival 8 blocks higher, then lower | glass everywhere, then a solid block under each wire from which the line goes down |
| line across another one | passes over it, without contact |
| torch, wire, then bare block of a module in the way | avoided |
| reserved cell, frame of a module | avoided |
| wire that would pass two blocks above a piston, or in front of an observer at the edge | avoided |
| port surrounded by blocks | `RouteError` with both names; blocks and ports of the circuit unchanged |
| `delay=20` over 10 cells; `delay=3`; `delay=2` with two repeaters | 20; refusal “multiple of 2”; refusal that gives the minimum, 4 |
| 200 scenes drawn at random, fixed seed | no line has a forbidden contact, according to a check written separately in the test, which reads only the blocks placed |

- [ ] **Step 2: Tests in game**, in one launch, all robustness variants:

| Setup | Expected |
|---|---|
| lever, line of 40, lamp; then a climb of 8; then a descent of 8 | the lamp lights exactly at the announced delay, and goes out 4 ticks later than it |
| two crossed lines | each one lights only its lamp |
| line as close as possible to a module with wire, torch, repeater, piston and observer | no block of the module changes when the line beats |

- [ ] **Step 3: See the failure, implement, run everything again, commit** `feat: connect two ports with a line`

---

### Task 3: Buses, and modules adapted to the space

**Files:** Modify `route.py`, `circuit.py`, `library.py`, `tests/unit/test_route.py`, `tests/unit/test_circuit.py`, `tests/unit/test_library.py`, `tests/lab/test_route.py`, `docs/catalogue.md`.

**Interfaces:**
- Consumes: the search of task 2.
- Produces:

```python
Circuit.bus(links: dict[str, str], delay: int | None = None) -> int      # {source: target}; a single delay for all
Circuit.remove(*positions: Pos) -> None                                  # CircuitError if a cell is empty
Circuit.side(name: str, side: str) -> None                               # gives or changes the side of a port
Circuit.part(low: Pos, high: Pos) -> Circuit                             # keeps only this frame, ports included
library.adapt(name: str, new_name: str, circuit: Circuit, changes: str) -> Module
```

**Rules**
- All the lines take the delay of the slowest, or `delay`.
- The lines are laid in the order given. A stuck line goes first and everything starts again, at most twice the number of lines. After that, `RouteError` names the one that blocks, and the circuit is unchanged.
- `adapt` stores the modified version beside the original, without a verdict: only `verify` can declare it validated. Its credit takes that of the original, followed by “modified: …”. A name already taken, or a refused original, is refused.
- `docs/catalogue.md` gains the procedure of point 4, with the search by size (`archives.search(..., max_cells=…)`, which already exists).
- `remove` and `side` prepare a module of the catalogue: remove the lever of an input, then say where the line arrives. A port placed on a removed cell disappears with it.

- [ ] **Step 1: Unit tests**

| Situation | Expected |
|---|---|
| 8 stacked bits to 8 stacked bits, 6 cells away | 8 straight lines, same delay |
| 8 stacked bits to 8 bits side by side, 14 blocks lower for the last one | 8 lines without contact, same sum of repeaters |
| order that locks in the last line | found by laying it first |
| an unreachable target | `RouteError` that names it, circuit unchanged |
| `remove` of a lever, then of an empty cell | block and port gone; `CircuitError` |
| `part` on a frame that cuts a module in two | outside blocks and ports gone, credits kept; an empty frame is refused |
| `adapt` then `load` | refused as long as `verify` has not succeeded; credit with the author and “modified: …”; original unchanged |
| `side` on a port without a side, on a missing port, with an unknown side | side set, and followed by `rotated`; `CircuitError` twice |

- [ ] **Step 2: Test in game**: the second setup with 8 levers and 8 lamps. Each lever alone lights only its lamp. The number 165 arrives whole: at the tick of the announced delay, the four lamps light together.
- [ ] **Step 3: See the failure, implement, run everything again, commit** `feat: bus with equal delay, adapted modules`

---

### Task 4: Calculation tests

**Files:** Create `scripts/redkit/calc.py`, `tests/unit/test_calc.py`, `tests/lab/test_calc.py`. Modify `deliver.py`, `tests/unit/test_deliver.py`.

**Interfaces:**
- Produces:

```python
class Values(NamedTuple):
    listed: list[tuple[int, ...]]
    coverage: str             # “all 256 combinations”, or “57 combinations out of 65,536: edge cases and 32 draws, seed 1”
class Table(NamedTuple):
    scenario: dict
    coverage: str

def values(widths: list[int], limit: int = 1024, draws: int = 32, seed: int = 1) -> Values
def table(inputs: dict[str, list[str]], outputs: dict[str, list[str]], function, tried: Values, settle: int,
          hold: int = 20, block: str | None = None, reads: str = "lit") -> Table
deliver(..., coverage: str | None = None)      # one more line in the report and in the page
```

**Rules**
- `inputs` and `outputs`: name of the number, then its ports, from the low bit to the high bit. `function` receives the inputs by their name and returns the outputs likewise, taken modulo their width.
- An input is a lever. With `block`, it is an empty cell where that block is placed, then removed.
- Exhaustive up to `limit` combinations. Beyond, for each input: 0, 1, the maximum and the two alternating patterns, all crossed, then `draws` draws never seen before. Same seed, same draws.
- Each value is checked from `settle` to `settle + hold` ticks after the input. The scenario ends by setting everything back to zero and requiring rest.

- [ ] **Step 1: Unit tests**: 2 + 2 bits, 16 combinations, steps checked one by one; 8 + 8 bits, 57 combinations including (255, 1), (255, 255) and (85, 170); same seed, same list; the announced coverage counts the combinations really present in the scenario; width 0 or more than 1,000,000 ticks refused; two numbers that share a port refused.
- [ ] **Step 2: Test in game**: exclusive or and 1-bit adder written in the test, exhaustive. The same table with a function wrong by one fails at the first value concerned.
- [ ] **Step 3: See the failure, implement, run everything again, commit** `feat: calculation tests`

---

### Task 5: Bricks of logic and time

**Files:** Create `scripts/redkit/bricks.py`, `tests/unit/test_bricks.py`, `tests/lab/test_bricks.py`. Modify `docs/redkit.md`.

**Interfaces:**
- Consumes: `Circuit`, `calc.table`.
- Produces: functions that return a `Circuit` with its ports, inputs to the west, outputs to the east, each behind a component that gives back 15.

```python
def gate(kind: str) -> Circuit         # "not", "and", "or", "nand", "nor", "xor"; ports a, b, out
def toggle() -> Circuit                # T flip-flop; ports in, out
def clock(period: int) -> Circuit      # ports run, out; multiple of 4, at least 12
def extend(ticks: int) -> Circuit      # the output stays on `ticks` after the end of the input; 2 to 80
def shorten(ticks: int) -> Circuit     # at most `ticks` per rising edge; 2, 4, 6 or 8
def debounce(ticks: int) -> Circuit    # at most one change every `ticks`; 16 to 80
```

**Rules**
- A setting out of range is refused, with the possible values.
- `toggle`: a waxed copper bulb, read by a comparator. `clock`: a torch and repeaters in a loop, no less than 12 ticks, because a torch turned off 8 times in 60 ticks burns out. `shorten`: a comparator in subtract mode, with the delayed input on its side. `debounce`: a repeater locked after each of its changes.
- The delay of each brick is measured in the lab, then written into `docs/redkit.md`.
- The wiring bricks of the design (repeated line, bus, climb, descent, crossing, offset) are those of tasks 2 and 3.

- [ ] **Step 1: Tests in game**, in one launch, all robustness variants, written before the circuits:

| Brick | Expected |
|---|---|
| `gate`, all six | truth table, and the 12 passages from one combination to another |
| `toggle` | four pulses: on, off, on, off; the end of a pulse changes nothing |
| `clock(12)`, `(20)`, `(40)` | exact period as long as `run` is powered, 2,000 ticks without a burnt-out torch; nothing moves otherwise |
| `extend(20)`, `(80)` | with inputs of 2, 4 and 20 ticks: no gap, end exactly `ticks` after that of the input |
| `shorten(2)`, `(8)` | input of 40 ticks: a single pulse, of the exact duration |
| `debounce(20)` | 20 fast changes: never two changes of the output less than 20 ticks apart, and the output ends like the input |

- [ ] **Step 2: Unit tests**: refused settings, ports and sides, no `problems()`, two bricks connected through `link`.
- [ ] **Step 3: See the failure, implement, run everything again, commit** `feat: bricks of logic and time`

---

### Task 6: Doors, stairs and farm

**Files:** Create `scripts/redkit/motion.py`, `tests/lab/test_motion.py`. Modify `docs/redkit.md`, `docs/catalogue.md`.

**Interfaces:**
- Consumes: `bricks.debounce`, `bricks.shorten`, `Circuit.link`, `library.load("door-3x3")`.
- Produces:

```python
def door(block: str = "smooth_stone") -> Circuit               # 2x2; ports command, passage-<x>-<y>
def guarded(machine: Circuit, port: str, ticks: int) -> Circuit # the machine behind a debouncer; port command
def stairs(steps: int, block: str = "smooth_stone") -> Circuit # 1 to 12 steps; ports command, step-<n>
def cane(width: int) -> Circuit                                # 1 to 8 canes; ports cane-<n>, harvest
```

**Contracts**
- `door`: closed at rest. With `command` powered, the cells of the passage are empty, in the facade, the door and behind. The facade, one block thick, is part of the module: in front of it, no visible piston or wire, door open or closed.
- `stairs`: at rest, the steps are in the plane of the wall. With `command` powered, they come out by one block, each one a notch higher and further than the previous one, with two free cells above.
- `cane`: when a cane reaches three blocks, all are cut at the second one. Nothing is lost: the whole harvest arrives in the container placed under `harvest`.

**Principles**
- `door`: one sticky piston per block, towards the sides.
- `door-3x3` is open at rest and closes when the command is powered. It has no facade: its mechanism is in the plane of the wall. `guarded` adds its debouncer, which makes it a new module, credited to SacredRedstone.
- `guarded` places the debouncer in front of the given port, at the smallest distance where `link` succeeds, from 2 to 16 cells. It becomes the only input, `command`: the original lever is removed, otherwise it would bypass the protection.
- `door` and `stairs` go through `guarded`, set above the duration of a complete operation. For `door-3x3`: port `in`, 48 ticks.
- `cane`: the feet on mud, which a hopper empties from below; the water in a copper grate, into which nothing falls. At each end of the row, a cell without cane, on the same mud and the same hopper: without it, the item pushed by the piston goes through the wall.
- A `block` that cannot be pushed, or that falls, is refused.

- [ ] **Step 1: Tests in game**, written before the circuits, all robustness variants:

| Machine | Expected |
|---|---|
| `door()` | closed, open, closed again, block by block; duration measured; 20 commands too fast, then it still answers |
| `guarded(door-3x3, 48)`, skipped if the library is missing | open, closed, open again; same ordeal, the one that jams it today |
| `stairs(4)`, `stairs(12)` | in, out, in; same ordeal |
| `cane(1)`, `cane(4)` | ten growths in a row with the `grow` action: each time, exactly two canes per foot in the trial chest, and the feet stay |

- [ ] **Step 2: See the failure, implement, run everything again.** After two failed corrections, read the trace then the game's code before trying a third.
- [ ] **Step 3: Look** at the machines in the 3D view: passage free, mechanism hidden. **Deliver** the guarded 3x3 door in `out/livraison/porte-3x3`, three formats, author quoted.
- [ ] **Step 4: Commit** `feat: doors, retractable stairs and sugar cane farm`

---

### Task 7: Rule sheets, proven in game

**Files:** Create `references/signal.md`, `ticks.md`, `pistons.md`, `comparators.md`, `observers.md`, `hoppers.md`, `faults.md`, `tests/lab/test_references.py`, `tests/unit/test_references.py`.

**Interfaces:**
- Produces: in a sheet, a rule is a bullet that ends with `[trial: <name>]`. `tests/lab/test_references.py` exposes `RULES: dict[str, dict]`, one lab case per name.

**Rules**
- A sheet gives the rule, what it changes when building, and the trial that proves it. 80 lines at most, in our own words. No game code: the class to read is named, and `redkit source` shows it.
- A rule without a trial carries “not proven in game”. No rule from memory without that mention.

- [ ] **Step 1: Unit test**: each `[trial: …]` of the seven sheets exists in `RULES`, each name of `RULES` is quoted, no sheet exceeds 80 lines.
- [ ] **Step 2: Tests in game**, in one launch. The values come from the game's code, read on 23 December:

| Sheet | Trial | Expected |
|---|---|---|
| signal | `wire-15` | the 15th wire is at 1, the 16th at 0 |
| signal | `weak-block`, `strong-block` | a block powered by a wire lights a lamp but not a wire; by a repeater, both |
| signal | `glass-up`, `glass-down` | on glass, the wire goes up; it only comes down from a solid block |
| signal | `block-cuts` | a solid block above the lower wire cuts the climb |
| ticks | `repeater-1` to `repeater-4` | 2, 4, 6 and 8 ticks |
| ticks | `repeater-stretches` | a 2-tick pulse comes out 8 long from a repeater set to 8 |
| ticks | `repeater-lock` | powered from the side, it keeps its output |
| ticks | `lamp-off` | lights at once, goes out 4 ticks later |
| ticks | `buttons` | stone 20 ticks, wood 30 |
| pistons | `push-12`, `push-13` | twelve blocks move forward, thirteen do not |
| pistons | `quasi`, `quasi-no-neighbour` | powered through the cell above: it only moves at the next update |
| pistons | `short-pulse` | the sticky piston lets go of its block, and takes it back at the next pulse |
| pistons | `obsidian`, `chest` | do not move |
| pistons | `slime`, `honey` | the stuck block follows; slime and honey do not stick together |
| comparators | `compare`, `subtract` | 9 against 5: 9 and 4; 5 against 9: 0 and 0 |
| comparators | `container` | hopper with 22 stones: 1; with 23: 2 |
| comparators | `read-through-a-block` | reads the chest behind a solid block |
| comparators | `bulb` | a copper bulb changes at each rising edge; lit, it gives 15 |
| observers | `pulse` | starts 2 ticks after the change, lasts 2 ticks |
| observers | `sees-a-state` | a wire that goes from 0 to 1 is enough; a chest that fills up is not |
| hoppers | `rate` | one item every 8 ticks |
| hoppers | `lock` | powered, it no longer gives or sucks in anything |
| hoppers | `filter-41` | the 42nd item gets through, and the filter keeps 41 |
| faults | `burnt-torch` | eight turn-offs in 60 ticks: it stays off for 160 ticks |
| faults | `backfeed` | two neighbouring wires mix; a repeater separates them |
| faults | `dropper` | fires 4 ticks after being powered, only once per rising edge |

- [ ] **Step 3: See the failure, write the sheets, run everything again, commit** `feat: rule sheets proven in game`

---

### Task 8: The final assembly

**Files:** Create `tests/chain.py`, `tests/lab/test_chain.py`. Modify `deliver.py`, `view.py`, `tests/unit/test_view.py`, `docs/redkit.md`, `docs/lab.md`.

**Interfaces:**
- Consumes: `library.load`, `library.adapt`, `Circuit.part`, `Circuit.remove`, `Circuit.side`, `Circuit.bus`, `calc.values`, `calc.table`, `deliver`.
- Produces: `chain.assembled() -> Circuit`, `chain.table(tried: Values) -> Table`.

**Rules**
- Test in stages, in this order: each module alone (already done in step 4), each connection, then the whole.
- Three modules, two of them adapted (`adapt`): the adder cut to its 8 low bits; the register without the torch (4, 2, 0) that blocks its outputs, because its original reading lasts only 4 ticks; the display, unchanged. The authors of the three modules appear in the delivered files, with what was modified.
- The 3D view must not cause a long result to be lost: an unknown shape is drawn as a cube, with a remark.

- [ ] **Step 1: Tests in game**, module skipped with a message if the library is missing:

| Stage | Expected |
|---|---|
| cut adder, alone | 57 sums, modulo 256; half as high as the original |
| register with permanent reading, alone | continuously shows what it keeps; changes only on writing |
| adder → register | 57 sums, including (255, 1) and (255, 255); the register keeps the last one when the inputs change |
| register → display | 0, 1, 85, 170 and 255 are displayed in full |
| the whole | the 57 sums, modulo 256, can be read on the screen; four orientations and three cycles |
| a line cut on purpose | failure, at the first number that uses that bit |

- [ ] **Step 2: Deliver** the whole in `out/livraison/chaine`: three formats loaded again and tested again, coverage written in the report, page with the 3D view.
- [ ] **Step 3: Look** at the page in the browser.
- [ ] **Step 4: Full suite**, then measurements in `docs/lab.md`: duration of a bus of 8, size and delay of each brick, duration of the trials of the chain.
- [ ] **Step 5: Commit** `feat: adder, register and display connected`

---

## Accepted limits

- The router only carries bits. A strength from 0 to 15 requires a conversion made by hand.
- A line goes around the frames of the modules: two modules too close together give a refusal, not a risky passage.
- “Proven in game” holds for 26.4.1, on vanilla and Fabric. Paper changes some rules.
- The door and the stairs are tested with the default block. Another block requires a new trial, which `deliver` does again in any case.
- The farm is tried with triggered growth (`grow`). The speed of natural growth depends on chance: it is not measured.

## Outside this step

`SKILL.md`, the installation of the skill, the repair procedure and the evaluation on eight requests: step 6.
