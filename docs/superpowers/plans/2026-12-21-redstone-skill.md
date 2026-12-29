# `redstone` skill: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

Status: **to be approved by the user**. Nothing is built.

**Goal:** Prove that a circuit described in JSON can be placed, operated, checked and traced tick by tick in Minecraft Java 26.4.1, in an acceptable time.

**Architecture:** A Fabric mod contains a single GameTest, which reads a JSON job file and runs all its cases itself, without recompiling. Mixins that only observe write the trace. A small Python tool prepares the job, launches the game without a window and reads the result.

**Tech Stack:** Java 25, Gradle 9.9.0, Loom 1.20.2, Fabric Loader 0.20.1, Fabric API 0.170.0, Python 3.11 (standard library, `unittest`).

**Spec:** `docs/superpowers/specs/2026-12-21-redstone-skill-design.md`

## Scope

The design document has six steps, and says to review everything if the first one fails. This plan therefore has two parts:

- **Part A:** step 1, detailed and ready to execute.
- **Part B:** the roadmap of steps 2 to 6. Each one will have its own detailed plan, written with what step 1 will have taught (real time, shape of the engine, JSON format).

## Global Constraints

- Minecraft Java **26.4.1**, vanilla and Fabric. No test on Paper.
- **No download before the user's go-ahead.** After that, stop if C: has less than 2 GB free. Never delete anything to make room.
- Game server limited to 1 GB of memory, only one launched at a time.
- No code from Mojang copied into the project.
- Do not modify `gablecraft` or any other project.
- Never weaken a test to make it pass. If the game contradicts an expected value, understand why before touching the test.
- No acceptance of the EULA on the user's behalf.
- All paths are relative to the project folder. The Python tests are run from that folder.

## Review Focus

1. **Badly written block state** (`minecraft:levver`, `lit=yes`): a refusal that names the block and its position, never a silent replacement. Task 2.
2. **Old result left on the disk** while the game crashed: a lab error, never a success. Task 2.
3. **Circuit unstable at rest** (it changes by itself after being placed): failure reported before any action. Task 3.
4. **Stuck test or frozen game**: stop bounded in time and server really closed. Task 3.
5. **Path with spaces and accents** (`C:\...\trial of the café door\`): works. Task 2.

---

# Part A: feasibility trial

## What is already checked on this PC

Found by reading the classes of the 26.4 cache (26.4.1 is not downloaded yet):

| Finding | Use in the plan |
|---|---|
| Loom provides `fabricApi.configureTests` and the `runGameTest` task | No launcher to write |
| With `-Dfabric-api.gametest`, Fabric API launches a server without a window and does not look at `eula.txt` | No EULA file to create for the trial |
| `@GameTest` accepts `maxTicks`, and `GameTestHelper` offers `onEachTick`, `getLevel`, `absolutePos`, `succeed` | A single test can host the engine: no need to register tests on the fly |
| `BlockStateParser.parseForBlock` reads `minecraft:lever[face=floor]` and rejects unknown states | No state reader to write |
| The lamp turns off through `scheduleTick(..., 4)` | Expected value of the trial: 4 ticks |
| Another local Fabric project has a Gradle 9.9.0 wrapper and a 26.4 configuration | Starting model |
| `pytest` is not installed | `unittest` |

## Files

```
.gitignore
lab/
  build.gradle, settings.gradle, gradle.properties, gradlew, gradlew.bat, gradle/wrapper/
  src/main/resources/fabric.mod.json, redstonelab.mixins.json
  src/main/java/redstonelab/
    LabTest.java        GameTest entry point, connected to the engine
    Job.java            reads the JSON into records
    LabEngine.java      placing of the cases, loop per tick, end
    CaseRun.java        one case: placing, rest, actions, checks
    ResultWriter.java   result.json
    Watchdog.java       forced stop after a real delay
    trace/Trace.java    watched areas, JSONL writing
    mixin/              LevelChunkMixin, NeighborUpdaterMixin, LevelTicksMixin, ServerLevelMixin
scripts/redkit/
  __init__.py, disk.py, lab.py, trace.py
tests/unit/             without the game
tests/lab/              launches the game
  data/                 circuits and scenarios of the trial
docs/feasibility.md     measurements and decision
```

## Exchange formats (version 1)

**Job**, written by Python, read by the mod:

```json
{
  "format": 1,
  "trace": true,
  "timeout_s": 120,
  "out_dir": "C:/.../output",
  "cases": [{
    "id": "lever-lamp",
    "circuit": {
      "size": [1, 2, 1],
      "blocks": [
        {"pos": [0, 0, 0], "state": "minecraft:redstone_lamp[lit=false]"},
        {"pos": [0, 1, 0], "state": "minecraft:lever[face=floor,facing=north,powered=false]"}
      ],
      "ports": {"lamp": [0, 0, 0], "lever": [0, 1, 0]}
    },
    "scenario": {
      "max_ticks": 40,
      "steps": [
        {"at": 5,  "do": "pull", "port": "lever"},
        {"at": 5,  "expect": "state", "port": "lamp", "props": {"lit": "true"}},
        {"at": 15, "do": "pull", "port": "lever"},
        {"at": 18, "expect": "state", "port": "lamp", "props": {"lit": "true"}},
        {"at": 19, "expect": "state", "port": "lamp", "props": {"lit": "false"}}
      ]
    }
  }]
}
```

`at` counts game ticks from tick 0 of the scenario. At the same tick, the steps follow the order of the file.

**Result**, `out_dir/result.json`:

```json
{"format": 1, "game_version": "26.4.1", "cases": [
  {"id": "lever-lamp", "ok": true, "ticks": 19, "failure": null}
]}
```

`failure` is `{"kind", "tick", "step", "pos", "expected", "actual"}`. `kind` is `invalid` (unreadable circuit), `rest` (unstable at rest), `expect` (failed check) or `timeout` (`max_ticks` exceeded). `step` is the index of the step, or `null`.

**Trace**, `out_dir/<id>.trace.jsonl`, one line per event:

```json
{"t": 5, "n": 0, "type": "block", "pos": [0, 1, 0], "old": "minecraft:lever[...]", "new": "minecraft:lever[...]"}
```

`t` has the same origin as `at`, `n` is the order within the tick, `pos` is relative to the circuit. Types: `block`, `neighbor`, `shape`, `scheduled` (with `delay` and `priority`), `ran`, `block_event` (with `a`, `b`).

---

### Task 1: Fabric project that starts in 26.4.1

**Files:**
- Create: `.gitignore`, `scripts/redkit/__init__.py`, `scripts/redkit/disk.py`, `tests/unit/test_disk.py`
- Create: `lab/` (Gradle files, `fabric.mod.json`, `LabTest.java`)

**Interfaces:**
- Produces: `disk.require_free(path: str, min_gb: float) -> float` (returns the free GB, raises `disk.DiskFull`); the Gradle task `runGameTest`, which accepts `-Pjob=<path>` and passes it on as `-Dredstone.job`; the `redstonelab` mod.

- [ ] **Step 1: Go-ahead from the user.** Ask for confirmation that there is room on the disk and that the download (game 26.4.1, Fabric API) can start. Without that yes, stop here.

- [ ] **Step 2: Create the local repository.** `git init` in the project folder. `.gitignore` contains `lab/build/`, `lab/run/`, `lab/.gradle/`, `__pycache__/`, `out/`. Commit the existing documents.

- [ ] **Step 3: Test of the disk check**

```python
def test_refuses_below_the_threshold(self):
    with patch("shutil.disk_usage", return_value=(0, 0, int(1.9 * 1024**3))):
        with self.assertRaises(disk.DiskFull) as e:
            disk.require_free("C:\\", 2)
    self.assertIn("1.9", str(e.exception))

def test_returns_the_free_gigabytes(self):
    with patch("shutil.disk_usage", return_value=(0, 0, 5 * 1024**3)):
        self.assertEqual(disk.require_free("C:\\", 2), 5.0)
```

- [ ] **Step 4: Write `disk.py`, then run** `python -m unittest discover -s tests/unit -v`. Expected: 2 tests OK. Each test file adds `scripts/` to `sys.path`.

- [ ] **Step 5: Write the Gradle project.** Copy the wrapper from an existing Fabric project. Versions frozen in `gradle.properties`: `minecraft_version=26.4.1`, `loader_version=0.20.1`, `loom_version=1.20.2`, `fabric_api_version=0.170.0+26.4.1` (suffix to be confirmed on `maven.fabricmc.net`), `org.gradle.jvmargs=-Xmx1G`. In `build.gradle`:

```groovy
fabricApi {
    configureTests {
        createSourceSet = false
        enableGameTests = true
        enableClientGameTests = false
        eula = false
    }
}
loom.runs.named("gameTest") {
    vmArg "-Xmx1G"
    if (project.hasProperty("job")) vmArg "-Dredstone.job=${project.property('job')}"
}
```

`fabric.mod.json` declares the `fabric-gametest` entry point to `redstonelab.LabTest`.

- [ ] **Step 6: Write `LabTest`**, with `@GameTest(maxTicks = 72000) public void run(GameTestHelper helper)`. For now, it logs the version of the game and calls `helper.succeed()`.

- [ ] **Step 7: Check the disk, then launch in the background** (first download):

```powershell
cd lab; .\gradlew.bat runGameTest
```

Expected: `BUILD SUCCESSFUL`, one required test passed, version `26.4.1` in the log, no `eula.txt` created by us. Note the disk space used.

- [ ] **Step 8: Commit** `feat: Fabric test project on 26.4.1`

---

### Task 2: Place a circuit and read its result

**Files:**
- Create: `Job.java`, `LabEngine.java`, `CaseRun.java`, `ResultWriter.java`, `scripts/redkit/lab.py`
- Create: `tests/unit/test_lab.py`, `tests/lab/test_lever_lamp.py`, `tests/lab/data/lever-lamp.json`, `tests/lab/data/isolated-lamp.json`
- Modify: `LabTest.java`

**Interfaces:**
- Consumes: `disk.require_free`, `runGameTest -Pjob`.
- Produces (Python, `redkit.lab`):
  - `run_cases(cases: list[dict], out_dir: Path, trace: bool = False, timeout_s: int = 120) -> dict`: writes `job.json`, launches the game, returns `result.json` as read.
  - `launch(job_path: Path, timeout_s: int) -> int`: launches Gradle, returns the exit code.
  - `class LabError(Exception)`: the lab could not conclude. Not to be confused with a failing circuit.
- Produces (Java): `Job.read(Path) -> Job`; `new LabEngine(Job, ServerLevel, BlockPos origin)`, `boolean tick()` (true when everything is finished); `CaseRun.tick()`, `CaseRun.result()`.

- [ ] **Step 1: Unit tests of `lab.py`**, with `launch` replaced:

```python
def test_old_result_never_reused(self):
    (self.out / "result.json").write_text('{"format":1,"cases":[{"id":"x","ok":true}]}')
    with patch.object(lab, "launch", return_value=1):
        with self.assertRaises(lab.LabError):
            lab.run_cases([CASE], self.out)

def test_case_missing_from_the_result(self):
    # launch writes a valid result whose "cases" is empty
    with patch.object(lab, "launch", side_effect=self.writes_an_empty_result):
        with self.assertRaises(lab.LabError):
            lab.run_cases([CASE], self.out)
```

- [ ] **Step 2: Tests in game.** A single launch (`setUpClass`), in an output folder named `trial of the café door`, with four cases:

| `id` | Circuit | Expected |
|---|---|---|
| `lever-lamp` | the one of the format above | `ok` true, `ticks` = 19 |
| `isolated-lamp` | stone at (0,0,0), lever at (0,1,0), lamp at (3,0,0), same scenario | `ok` false, `kind` = `expect`, `tick` = 5, `step` = 1, `pos` = [3,0,0] |
| `unknown-block` | block `minecraft:levver` | `ok` false, `kind` = `invalid`, message containing `minecraft:levver` and its position |
| `unknown-state` | `minecraft:redstone_lamp[lit=yes]` | `ok` false, `kind` = `invalid` |

Also check `game_version == "26.4.1"`. The second case is essential: a lab that cannot fail proves nothing.

- [ ] **Step 3: Run both series, see the failure** (`redkit.lab` missing).

- [ ] **Step 4: Write `Job`, `CaseRun`, `LabEngine`, `ResultWriter`.** Decisions:
  - `LabTest` creates the engine and calls it in `helper.onEachTick`. When `tick()` returns true, the result is written, then `helper.succeed()`, **even if cases failed**: it is `result.json` that judges the circuits. Without `redstone.job`, `helper.fail`.
  - Cases lined up on the X axis, 64 blocks between the end of one and the start of the next, from 64 blocks away from the origin of the test.
  - Force the chunks of the case (`setChunkForced`) and wait for `shouldTickBlocksAt` before placing.
  - Place by increasing `y` with `Block.UPDATE_CLIENTS | Block.UPDATE_KNOWN_SHAPE`, so that no component falls while being placed.
  - Tick 0 of the scenario: 10 ticks after the placing.
  - `pull` calls `LeverBlock.pull` with a `null` player, like `GameTestHelper.pullLever`.
  - A case ends at its last step or at its first failure. `ticks` is the tick of the end.

- [ ] **Step 5: Write `lab.py`.** `run_cases` calls `require_free("C:\\", 2)`, deletes the old `result.json`, writes `job.json` in UTF-8, launches, then checks that each requested `id` is present. `launch` calls `lab\gradlew.bat runGameTest --offline -Pjob=...` through a list of arguments, without a shell, and keeps the output in `out_dir/gradle.log`. `LabError` quotes that log.

- [ ] **Step 6: Run** `python -m unittest discover -s tests/unit -v`, then `python -m unittest discover -s tests/lab -v`. Expected: everything passes.

- [ ] **Step 7: Commit** `feat: JSON circuit placed and checked in the game`

---

### Task 3: Rest, blocking and guaranteed stop

**Files:**
- Create: `Watchdog.java`, `tests/lab/test_robustness.py`
- Modify: `CaseRun.java`, `LabEngine.java`, `LabTest.java`, `scripts/redkit/lab.py`

**Interfaces:**
- Consumes: `run_cases`, `LabError`.
- Produces: `Watchdog.start(int seconds)`, a daemon thread that calls `Runtime.getRuntime().halt(3)` when the delay is over; `Watchdog.stop()`.

- [ ] **Step 1: Tests in game**

| Test | Setup | Expected |
|---|---|---|
| `test_unstable_at_rest` | a lamp alone, placed with `lit=true`, without power | `ok` false, `kind` = `rest`, `pos` = [0,0,0], `expected` contains `lit=true`, `actual` contains `lit=false` |
| `test_max_ticks` | lever and lamp, `max_ticks` = 10, a step at `at` = 30 | `kind` = `timeout`, `tick` = 10 |
| `test_frozen_game` | `timeout_s` = 1, a case whose last step is at `at` = 60000 with `max_ticks` = 70000 | `LabError` in less than 120 s, and no Java process whose command line contains `redstone.job` remains |

Placing without an update would leave this lamp lit forever: the engine must therefore wake each block after placing.

- [ ] **Step 2: Run, see the three tests fail.**

- [ ] **Step 3: Implement.**
  - After placing, `level.neighborChanged(pos, state.getBlock(), null)` on each block of the circuit, in placing order. The lamp turns off 4 ticks later, so before tick 0.
  - At tick 0, compare each block with the requested state. The first difference gives `rest`.
  - `Watchdog.start(timeout_s)` at the start of `LabTest.run`, `stop()` after writing the result. It acts **inside** the game, because killing Gradle from Python would leave the server open.
  - `launch` waits at most `timeout_s + 300` seconds, to cover compilation.

- [ ] **Step 4: Run the whole `tests/lab` series again.** Expected: everything passes, `lever-lamp` included. If the wake-up update changes a result of task 2, find the cause before going on.

- [ ] **Step 5: Commit** `feat: resting check and bounded stop`

---

### Task 4: Tick-by-tick trace

**Files:**
- Create: `trace/Trace.java`, the four mixins, `redstonelab.mixins.json`, `scripts/redkit/trace.py`
- Create: `tests/unit/test_trace.py`, `tests/lab/test_trace.py`
- Modify: `fabric.mod.json`, `CaseRun.java`

**Interfaces:**
- Consumes: `run_cases(..., trace=True)`.
- Produces (Java): `Trace.watch(ServerLevel, BoundingBox, BlockPos origin, Path file)`, `Trace.setStart(long gameTime)`, `Trace.close()`, and `Trace.record(...)`, which returns at once if no area is watched.
- Produces (Python, `redkit.trace`): `load(path) -> list[dict]`; `at(events, pos=None, t=None, type=None) -> list[dict]`; `summary(events, failure=None, limit=20) -> str`.

- [ ] **Step 1: Test in game** on `lever-lamp` with a trace:

```python
blocks = [(e["t"], e["pos"]) for e in trace.at(ev, type="block") if e["t"] >= 0]
self.assertEqual(blocks, [(5, [0,1,0]), (5, [0,0,0]), (15, [0,1,0]), (19, [0,0,0])])

planned = trace.at(ev, pos=[0,0,0], type="scheduled")
self.assertEqual({(e["t"], e["delay"]) for e in planned}, {(15, 4)})
self.assertEqual([e["t"] for e in trace.at(ev, pos=[0,0,0], type="ran")], [19])
self.assertTrue(trace.at(ev, pos=[0,0,0], t=5, type="neighbor"))
```

The set is deliberate: the lever notifies its neighbours twice, and the request for a tick can therefore appear twice, even if the game keeps only one.

Second test: a sticky piston powered by a lever. It must produce at least one `block_event`. Third test: the same cases with `trace=False` give an identical `result.json`, and no trace file.

- [ ] **Step 2: Unit tests of `trace.py`** on a list written by hand: filters by position, tick and type; `summary` does not exceed `limit` event lines, and puts first the tick, the position, the expected and the actual of `failure`.

- [ ] **Step 3: Run, see the failure.**

- [ ] **Step 4: Write the mixins.** They observe without changing or cancelling anything:

| Type | Hook |
|---|---|
| `block` | `LevelChunk.setBlockState`, on return; a `null` value = no change, ignored |
| `neighbor` | `NeighborUpdater.executeUpdate`, at the start (updates really executed, not only queued) |
| `shape` | `NeighborUpdater.executeShapeUpdate`, at the start (`NeighborUpdater` is an interface: if Mixin refuses to inject there, target the calls in the inner classes of `CollectingNeighborUpdater`) |
| `scheduled` | `LevelTicks.schedule`, at the start, only if `this` is `level.getBlockTicks()` of the watched world; `delay` = `triggerTick` minus the game time |
| `ran` | `ServerLevel.tickBlock`, at the start |
| `block_event` | `ServerLevel.doBlockEvent`, at the start |

The watched area is the circuit widened by 2 blocks. Buffered writing, closed at the end of the case.

- [ ] **Step 5: Run all the series.** Expected: everything passes.

- [ ] **Step 6: Commit** `feat: tick-by-tick trace`

---

### Task 5: Measurements and decision

**Files:**
- Create: `tests/lab/measure.py`, `docs/feasibility.md`

**Interfaces:**
- Consumes: `run_cases`.
- Produces: the decision that opens step 2 or not.

- [ ] **Step 1: Write `measure.py`.** It measures the total time of a `run_cases` and prints a table: 1 case after `gradlew --stop`, 1 case three times in a row with Gradle already warm (median), 50 cases in one launch, with and without trace.

- [ ] **Step 2: Run in the background, then fill in `docs/feasibility.md`**: times, disk space used, maximum memory of the server, differences found from this plan, limits.

- [ ] **Step 3: Apply the decision rule**

| Finding | Decision |
|---|---|
| Tests green, one warm case in less than 60 s | Step 1 is a success |
| Tests green, but 60 s or more | Try launching Java directly without Gradle (arguments taken from `runGameTest`), measure again, then present the figures |
| GameTests are not suitable | Same engine on a dedicated server without a window. **The user accepts the EULA themselves** |
| The game cannot be driven or traced reliably | Stop, back to the design document |

- [ ] **Step 4: Commit** `docs: result of the feasibility trial`, then **present the report to the user and wait for their agreement** before writing the plan of step 2.

---

# Part B: roadmap

One detailed plan per step, written when the previous one is finished. Steps 2 and 3 share the JSON format: step 3 starts when step 2 has frozen it.

### Step 2: full lab (document: 6.2, 6.3, 6.4)

- Actions: button, lever, place or remove a block, insert items, make grow, wait.
- Checks: state, empty cell, signal strength, contents, duration, period, return to rest.
- Contents of containers in the JSON format.
- Robustness: 4 orientations, several positions including straddling two chunks, repeated cycles, command that comes too fast.
- Lock that prevents two servers at the same time.
- `genSources` when first needed, with a disk check; a command that shows a class or a method.
- **Finished when** the circuits broken on purpose (reversed repeater, wrong delay, piston in quasi-connectivity) are all detected, and a healthy circuit passes the whole robustness check.

### Step 3: Python tool `redkit` (6.1)

- Description, named ports, moving, rotation, connection, refusal of overlaps.
- Checks before the test: unknown blocks, missing supports, unconnected ports.
- Reading and writing `.litematic`, `.schem` and `.nbt`, with contents of containers.
- Plan by layers, list of materials, picture by `gablecraft` if present.
- **Finished when** an item filter keeps its contents in the three formats after loading again, and passes its test in the game again.

### Step 4: catalogue (6.6)

- Local index of the entries of the five archives and of the list of the Llama network; a schematic is downloaded only if it is chosen.
- Conversion of old files by the game, refusal of command blocks, entry with author and link.
- Local library in `~/Redstone/library`, outside the skill.
- **Finished when** 20 varied schematics are imported and classified (validated, broken, unverifiable) without a crash.

### Step 5: wiring, own modules and references (6.5, 6.7, 6.8)

- Simple router: line, bus, climb, descent, crossing, delay offset; it reports what it cannot connect.
- Calculation tests: expected result computed in Python, exhaustive if reasonable, otherwise edge cases and a reproducible draw.
- Modules of 6.8 and reference guides, each tricky rule confirmed by a lab test.
- **Finished when** an 8-bit adder, a register and a display from archives are validated, connected and tested together, and all the skill's own modules pass the robustness check.

### Step 6: `SKILL.md` and evaluation (5, 7, 8, 11)

- Writing with `superpowers:writing-skills`, installation in `~/.claude/skills/redstone`, deliveries in `~/Redstone`.
- Procedure for repairing a broken schematic and a clear message in case of failure.
- Read Mojang's licence again before any publication.
- **Finished when** at least 7 new requests out of 8 (including 2 repairs and 2 big assemblies) lead to a tested circuit, without a failure presented as a success, with a comparison without the skill.
