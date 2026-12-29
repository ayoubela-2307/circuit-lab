# `redstone` skill, step 2: full lab

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

Status: **to be approved by the user**. Nothing in this plan is built.

**Goal:** A lab whose “good” can be trusted, and that can operate, check and mistreat the circuits foreseen by the design document.

**Architecture:** The engine of step 1 is kept and split up: `Circuit` (placing, rotation, comparison), `Actions`, `Checks`, `ShakeRun` (shaken copy). The game is still driven by a JSON file. Python makes the robustness variants and sums up the verdicts.

**Tech Stack:** unchanged. Java 25, Gradle 9.9.0, Loom 1.20.2, Fabric Loader 0.20.1, Fabric API 0.170.0+26.4.1, Python 3.11 and `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-21-redstone-skill-design.md` (6.2, 6.3, 6.4). Starting point: `docs/feasibility.md`.

## Global Constraints

- Minecraft Java **26.4.1**, vanilla and Fabric. No test on Paper.
- Stop if C: goes under **2 GB** free. Decompile only with at least **3 GB** free beforehand. Delete nothing to make room, except the files produced by the lab itself.
- Java heap of the server limited to 1 GB, one server at a time.
- No code from Mojang copied into the project. No acceptance of the EULA.
- Do not modify `gablecraft` or any other project.
- Never weaken a test to make it pass.
- Paths relative to the project folder. Tests from that folder: `python -m unittest discover -s tests/unit -v`, then `-s tests/lab -v`. A test in game groups its cases in a single launch (`setUpClass`).

## Review Focus

1. **Healthy circuit wrongly rejected** (comparator, observer at rest, T flip-flop): it must pass. Tasks 1 and 3.
2. **Check that checks nothing** (empty interval, period without enough edges, empty port): refused or failing, never good. Task 5.
3. **Full or missing container during an insertion**: clear failure, no items lost silently. Task 4.
4. **Circuit that only works in one orientation**: the report says which one, instead of a plain failure. Task 6.
5. **Two sessions launching the lab together**: the second one waits, then succeeds. Task 2.

## What is checked in the game (26.4.1 classes)

| Finding | Consequence |
|---|---|
| An observer only reacts to `updateShape`: it then schedules a pulse | The current wake-up (`neighborChanged`) does not reach it: this is the defect to correct |
| `Block.updateFromNeighbourShapes` replays that update from the six sides | It is used to shake the circuit |
| A comparator keeps its strength in `OutputSignal`, outside the block state | The format must carry this data, otherwise a healthy comparator seems unstable |
| `ButtonBlock.press`, `HopperBlockEntity.addItem`, `BlockState.randomTick`, `BlockState.rotate` and `ItemParser` can be used | No home-made simulation |
| Sugar cane ages through `randomTick` up to 15, then grows | `grow` action |
| The Vineflower decompiler is not in the cache | `genSources` will download a few files |

## Files

```
lab/src/main/java/redstonelab/
  Circuit.java      states, contents, rotation, placing, comparison with the declared rest
  Actions.java      pull, press, set, remove, insert, grow
  Checks.java       state, block, signal, items, rest, period
  ShakeRun.java     shaken copy: the circuit must calm down
  SettleRun.java    reads the real resting state of a circuit
  CaseRun.java      course of a scenario (made lighter)
  (Job, LabEngine, LabTest, ResultWriter, Watchdog, trace/Trace: modified)
scripts/redkit/
  lab.py            launch, lock, run_cases, settle
  robust.py         variants and report
  source.py         targeted reading of the decompiled code
references/classes.md
tests/unit/, tests/lab/ (test_shake, test_launch, test_contents, test_actions, test_checks, test_robust, test_broken)
docs/lab.md         full JSON format, measurements, limits
```

## Format 2

Only the additions are listed. Any unknown key is still refused.

```json
{
  "id": "example",
  "placement": {"rotation": 90, "chunk": [15, 4]},
  "circuit": {"blocks": [
    {"pos": [0,0,0], "state": "minecraft:hopper[facing=down]",
     "items": [{"slot": 0, "item": "minecraft:stone", "count": 41}]},
    {"pos": [1,0,0], "state": "minecraft:comparator[facing=west,powered=true]", "nbt": "{OutputSignal:2}"}
  ]},
  "scenario": {"rest": true, "steps": [
    {"at": 5, "do": "insert", "port": "in", "item": "minecraft:stone", "count": 3},
    {"at": 5, "by": 30, "expect": "items", "port": "chest", "item": "minecraft:stone", "count": 3},
    {"at": 40, "until": 60, "expect": "rest"}
  ]}
}
```

- `placement` is optional: rotation 0, 90, 180 or 270 (clockwise), and position of the circuit's corner in its chunk. Default: 0 and `[2, 2]`.
- `items` and `nbt` exclude each other. `item` accepts components, as in `/give`.
- `rest: false` declares a machine without rest (clock). It then skips the resting checks and the shake. Any `rest` check is refused in it.
- `at` alone: checked at that tick. With `until`: true at each tick of the interval. With `by`: must become true at that tick at the latest, and the real tick is returned in `seen`. `until` and `by` exclude each other and must be greater than `at`.
- Each result gains `origin` (absolute position), `seen` (`{"1": 17}`) and, in `failure`, the `kind` `shake`. Positions remain those of the unrotated circuit.

---

### Task 1: No longer validate a circuit that runs away

**Files:** Create `Circuit.java`, `ShakeRun.java`, `tests/lab/test_shake.py`. Modify `Job.java`, `CaseRun.java`, `LabEngine.java`, `ResultWriter.java`.

**Interfaces:**
- Produces: `Circuit.parse(Job.Case, ServerLevel) -> Circuit`, `circuit.place(BlockPos origin)`, `circuit.firstDifference(BlockPos origin) -> Difference` or `null`; `ShakeRun.tick() -> boolean`, `ShakeRun.failure()`.

- [ ] **Step 1: Test in game**, five cases:

| `id` | Setup | Expected |
|---|---|---|
| `observers-face-to-face` | `observer[facing=east]` at (0,0,0) and `observer[facing=west]` at (1,0,0), plus a neighbouring lever and lamp, correct | `ok` false, `kind` = `shake` |
| `observer-healthy` | an observer that looks at a stone and powers a lamp | `ok` true |
| `toggle-healthy` | an observer at rest whose pulse would flip a T flip-flop with sticky piston and redstone block | `ok` true: the shake does not require a return to the declared state |
| `declared-clock` | the loop of five repeaters of `test_verdicts.py`, with `rest: false` | `ok` true |
| `clock-and-rest` | `rest: false` with an `expect: rest` step | `ok` false, `kind` = `invalid` |

- [ ] **Step 2: Run and see** that `observers-face-to-face` is declared good today.

- [ ] **Step 3: Extract `Circuit` from `CaseRun`** without changing the behaviour. The 20 existing tests in game must stay green.

- [ ] **Step 4: Write `ShakeRun`.** For each case, the engine places a **second copy** 64 blocks away from the first. Ten ticks after placing, it calls `Block.updateFromNeighbourShapes` then `updateOrDestroy` on each block. It succeeds after **200 ticks in a row** without a change of state or contents, and fails after **2,000 ticks**. The failure quotes the last block that moved. The scenario itself runs on the copy that is not shaken: an observer's pulse therefore distorts no result. A failure of the scenario takes precedence over that of the shake.

- [ ] **Step 5: Run everything again, then commit** `fix: refuse a circuit that runs away at the first update`

---

### Task 2: Reproducible and safe launch

**Files:** Modify `lab.py`, `build.gradle`, `LabEngine.java`, `ResultWriter.java`, `Trace.java`. Create `tests/lab/test_launch.py`. Modify `tests/unit/test_lab.py`.

**Interfaces:**
- Produces: `run_cases(..., wait_s: int = 600)`; `lab.lock(wait_s)`, a context manager on `lab/build/lab.lock`.

- [ ] **Step 1: Unit tests**
  - `timeout_s` or `startup_s` zero or negative: `ValueError`.
  - Identifiers `A` and `a`: `ValueError` (Windows confuses the two files).
  - Lock taken by another process: `LabError` after `wait_s=1`, message “already running”. Lock released when that process is killed.
- [ ] **Step 2: Tests in game**
  - Output folder named `a&b`, without a space: works.
  - Two `run_cases` launched together from two processes: both succeed.
  - Same job launched twice: same `origin` and same result.
  - Clock with a trace and a very long `max_ticks`, `timeout_s=5`: `LabError`, and the trace contains events from more than 100 distinct ticks.
- [ ] **Step 3: See the failure, then implement**
  - Path of the job passed through the environment variable `ORG_GRADLE_PROJECT_job`, no longer through the command line.
  - Lock through `msvcrt.locking`, which Windows releases if the process dies.
  - Fixed origin: cases placed from (0, y of the test, 0), and no longer around the random position of the GameTest. `randomTickSpeed` rule set to 0, so that no plant grows by itself.
  - `Trace`: flushed at each change of tick; beyond 200,000 events per case, a last line `{"type": "truncated"}`, then nothing more.
- [ ] **Step 4: Run everything again, then commit** `fix: reproducible launch, one server at a time`

---

### Task 3: Contents of containers and real resting state

**Files:** Create `SettleRun.java`, `tests/lab/test_contents.py`. Modify `Job.java`, `Circuit.java`, `LabEngine.java`, `ResultWriter.java`, `lab.py`.

**Interfaces:**
- Consumes: `Circuit`.
- Produces: `lab.settle(circuit: dict, out_dir: Path) -> dict`, which returns the same circuit with the states and contents read in the game, ready to serve as the declared state; `LabError` if the circuit does not calm down.

- [ ] **Step 1: Tests in game**

| Test | Expected |
|---|---|
| Chest placed with 41 stones and a renamed item | read back identically by `settle` |
| Unknown item, `slot` out of range, `items` on a stone, `items` with `nbt` | `invalid`, with the position |
| Full hopper above an empty chest, default `rest` | `kind` = `rest`: the contents move |
| Comparator reading a chest, placed with the right `OutputSignal` | `ok` true |
| Classic item filter (hopper with 41 items, comparator, repeater, torch, locked hopper), written without caring about wire connections or `OutputSignal`, put through `settle` then tested | `ok` true, and a second `settle` no longer changes anything |

- [ ] **Step 2: See the failure, then implement.** Contents loaded right after placing, before any wake-up. The comparison at rest covers the state and the items of each container (type, components, count, slot). `SettleRun` places, shakes, waits for calm with the same thresholds as `ShakeRun`, then writes `<id>.settled.json`.
- [ ] **Step 3: Run everything again, then commit** `feat: containers and reading of the resting state`

---

### Task 4: Actions

**Files:** Create `Actions.java`, `tests/lab/test_actions.py`. Modify `Job.java`, `CaseRun.java`.

**Interfaces:**
- Produces: `Actions.run(Job.Step, Circuit, ServerLevel, BlockPos origin) -> String`, `null` if the action took place, otherwise the reason. A reason gives a failure of `kind` `action`.

- [ ] **Step 1: Tests in game**, one successful case and one failing case per action:

| `do` | Extra keys | Effect | Expected failure |
|---|---|---|---|
| `pull` | | lever flipped | port without a lever |
| `press` | | `ButtonBlock.press`; stone button released 20 ticks later, wooden button 30 | port without a button |
| `set` | `state` | block placed with the normal updates of the game | unknown state: `invalid` |
| `remove` | | block replaced by air, with updates | cell already empty |
| `insert` | `item`, `count` | items added from the top, through `HopperBlockEntity.addItem` | no container; not **everything** fits |
| `grow` | | `randomTick` repeated, 1,000 times at most, until the block above changes or the crop is ripe | nothing grows |

Pressing a button that is already pressed is not a failure: it is what a player would do. For `grow`, the successful case is a sugar cane on sand beside water, watched by an observer that lights a lamp.

- [ ] **Step 2: See the failure, implement, run everything again, commit** `feat: actions of the lab`

---

### Task 5: Checks

**Files:** Create `Checks.java`, `tests/lab/test_checks.py`. Modify `Job.java`, `CaseRun.java`, `ResultWriter.java`.

**Interfaces:**
- Produces: `Checks.failure(Job.Step, Circuit, ServerLevel, BlockPos origin) -> Mismatch(expected, actual)` or `null`; `seen` in the result.

- [ ] **Step 1: Tests in game.** Each check has a true case and a false case, because a test that cannot fail proves nothing:

| `expect` | Keys | True if |
|---|---|---|
| `state` | `props` | as today |
| `block` | `is` | the block is that one; `minecraft:air` for an empty cell |
| `signal` | `power` (0 to 15) | `getBestNeighborSignal` at the port is exactly `power` |
| `items` | `item`, `count` | the container holds exactly this number |
| `rest` | none, no port | the whole circuit, contents included, is back to the declared state |
| `period` | `props`, `ticks`, with a mandatory `until` | at least three changes to true, all `ticks` apart |

Further cases to plan:
  - `until`: a lamp that turns off for a single tick in the middle of the interval makes it fail, with that tick.
  - `by`: the lever and the lamp give `seen` = 19 for the turn-off asked for between 15 and 30.
  - `until` equal to `at`, `by` with `until`, `power` at 16, unknown `is`: `invalid`.
  - `period` with only two edges: failure, not success.
  - `rest`: a T flip-flop left in the other position fails and quotes the block.

- [ ] **Step 2: See the failure, then implement.** At each tick: steps of that tick in the order of the file, then running intervals. The case ends when all the steps and all the intervals are closed.
- [ ] **Step 3: Run everything again, then commit** `feat: checks of the lab`

---

### Task 6: Robustness

**Files:** Create `scripts/redkit/robust.py`, `tests/unit/test_robust.py`, `tests/lab/test_robust.py`. Modify `Circuit.java`, `CaseRun.java`, `LabEngine.java`.

**Interfaces:**
- Consumes: `run_cases`, `placement`, `expect: rest`.
- Produces: `robust.variants(case, spam=None, cycles=3) -> list[dict]`; `robust.check(case, out_dir, spam=None, cycles=3) -> Report` with `ok`, `failures` and `summary() -> str`. `spam` is `{"port", "do", "wait", "rest": true}`.

- [ ] **Step 1: Unit tests.** `variants` produces 16 placements: four rotations, and for each one four positions in the chunk, computed so that the border goes **through the middle** of the circuit: none, in X, in Z, both. To these are added a “cycles” variant (scenario repeated three times) and, if `spam` is given, a “command too fast” variant. A circuit only one block wide cannot straddle on that axis: the variant is left out and the report says so. With a replaced `run_cases`, which only accepts rotation 0, `summary()` says “only works at 0°”.
- [ ] **Step 2: Tests in game**
  - Lever and lamp: everything passes.
  - Real positions: `origin` and the size confirm that the variants really straddle the chunk border.
  - Command too fast: button and lamp pass. A T flip-flop with `rest: true` fails; with `rest: false`, it passes if it calms down.
- [ ] **Step 3: Implement.** Rotation through `BlockPos.rotate` and `BlockState.rotate`. In `props` and `state`, the values of a step are written for the unrotated circuit: the engine rotates them too. A piston that pushes a block east, checked through `facing=east` and through the cell of arrival, must therefore pass in all four directions. Command too fast: 20 actions, at gaps of 1 to 7 ticks repeated in a fixed order, an even number so as to come back to the start with a lever, then `wait` ticks, then `expect: rest` if `rest` is true.
- [ ] **Step 4: Run everything again, then commit** `feat: robustness in orientation, position, cycles and speed`

---

### Task 7: Reading the game's code

**Files:** Create `scripts/redkit/source.py`, `references/classes.md`, `tests/unit/test_source.py`.

**Interfaces:**
- Produces: `python -m redkit.source LeverBlock pull` shows the method; without a method, the list of signatures; `source.ensure() -> Path`, path of the sources, decompiled when first needed.

- [ ] **Step 1: Unit tests** on a small archive written for the test (no game code): overloaded method shown in full in both its versions, braces in a string or a comment, ambiguous class name that lists the candidates, missing method that lists the close ones.
- [ ] **Step 2: Implement.** `ensure` requires 3 GB free, takes the lab's lock, launches `gradlew genSources`, then checks that 2 GB are left. The sources stay in the Gradle cache, never in the project.
- [ ] **Step 3: Run once for real**, in the background. Note the duration and the space used. `LeverBlock pull` must show a method that calls `setBlockAndUpdate`.
- [ ] **Step 4: Write `references/classes.md`**: one line per component (wire, repeater, comparator, torch, observer, piston, hopper, button, lever, lamp, rail, target, crafter), with its class and its useful methods. Each name is checked with the command.
- [ ] **Step 5: Commit** `feat: targeted reading of the game's code`

---

### Task 8: Final trial and report

**Files:** Create `tests/lab/test_broken.py`, `docs/lab.md`. Modify `tests/lab/measure.py`, `docs/feasibility.md` (reference to `lab.md`).

- [ ] **Step 1: Circuits broken on purpose.** Each one starts from a healthy circuit that passes `robust.check`, with **a single** defect:

| Defect | Expected |
|---|---|
| Reversed repeater | `expect` failure at the lamp |
| Repeater delay wrong by 1 | `expect` failure at the planned tick |
| Piston powered by quasi-connectivity, while the scenario wants it still | `expect` or `rest` failure on the piston |
| Item filter with one item missing in its hopper | `items` failure |
| Observer added facing another one | `shake` failure |

- [ ] **Step 2: Measure** 1 case, a full robustness check and the maximum memory. A simple check must stay **under 60 s**. Otherwise, find the cause before concluding.
- [ ] **Step 3: Write `docs/lab.md`**: full format, one sentence per action and check, measurements, limits.
- [ ] **Step 4: Commit** `docs: report on the full lab`, **independent review**, corrections, then **report to the user and stop**. The plan of step 3 waits for their agreement.

## Accepted limits

- A clock whose state does not change for more than 200 ticks gets through the shake.
- A machine declared `rest: false` escapes the shake: the delivery will have to say that it runs all the time.
- The check does not cover items dropped on the ground or creatures.
