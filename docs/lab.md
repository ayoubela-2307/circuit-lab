# The lab

A circuit and a scenario in JSON, the real Minecraft 26.4.1, a verdict. From Python, with `scripts/` in `sys.path`:

```python
from redkit import lab, robust, trace

lab.run_cases([case], folder)            # verdicts, in the order of the cases
lab.settle(case["circuit"], folder)      # the same circuit in its real resting state
robust.check(case, folder, spam={"port": "lever", "do": "pull", "wait": 40}).summary()
```

To describe a circuit, assemble it and deliver it, see [redkit.md](redkit.md).

**Group the cases in a single launch**: starting up costs more than the cases themselves. The lab places them in waves, as many as memory allows: hundreds of cases go through at once. `timeout_s`, 1,800 s by default, covers all the cases together; raise it for a big launch.

`LabError` means that the lab could not conclude. It is **never** a verdict on the circuit. To know whether the lab works on this PC, run from `scripts/`:

```powershell
python -X utf8 -m redkit.lab
```

It answers “lab ready”, or “lab unavailable” with the reason.

**One launch at a time on the PC.** If another session is testing, “lab busy” appears, and the command waits for its turn, an hour at most (`wait_s`). It is not a fault: let it wait.

**“limit of 1800 s exceeded”**: the PC is too loaded (a game open, other agents), or the game is frozen. Run again when the PC is quieter, with fewer cases at a time.

`settle` raises `NoRest` if the circuit does not hold at rest: that is a verdict.

## A case

```json
{
  "id": "example",
  "placement": {"rotation": 90, "chunk": [15, 4]},
  "circuit": {
    "size": [2, 2, 1],
    "blocks": [
      {"pos": [0, 0, 0], "state": "minecraft:redstone_lamp"},
      {"pos": [0, 1, 0], "state": "minecraft:lever[face=floor]"},
      {"pos": [1, 0, 0], "state": "minecraft:hopper",
       "items": [{"slot": 0, "item": "minecraft:stone", "count": 41}]}
    ],
    "ports": {"lamp": [0, 0, 0], "lever": [0, 1, 0]}
  },
  "scenario": {
    "max_ticks": 60,
    "rest": true,
    "steps": [
      {"at": 5, "do": "pull", "port": "lever"},
      {"at": 5, "expect": "state", "port": "lamp", "props": {"lit": "true"}}
    ]
  }
}
```

- `id`: letters, digits, `-` and `_`. It names the output files.
- `state`: the full state of the block **at rest**. `settle` finds it for you: connected wires, strengths, locked hoppers.
- `ports`: named positions, always inside `size`. An empty cell can be a port.
- `items` or `nbt`: contents of the block, one or the other. Data the game would ignore is refused. `item` accepts components, as in `/give`. A lit comparator needs its `nbt` `{OutputSignal:n}`.
- `placement`: optional. Clockwise rotation, and place of the circuit's corner in its chunk.
- `rest: false`: a machine that runs all the time. It is exempt from the resting checks.
- `structure`: optional, next to `circuit`. Absolute path of a `.nbt`, which the game loads and places instead of `blocks`. The lab at once compares the result with `blocks`: states, items, other data, and cells that should be empty. No rotation, no `settle`.
- `record`: optional, `true` or `false`. Records this case even without `trace=True`, but only the changes of state and the block events, which include those of pistons. The result of the case then holds the text of `<id>.trace.jsonl` in `recorded`: `replay.read` makes a replay of it.
- An unknown key, an ambiguous step or a scenario without any check is refused.

## Actions (`do`)

| Action | Keys | Effect |
|---|---|---|
| `pull` | | flips a lever |
| `press` | | presses a button; no effect if it is already pressed |
| `set` | `state` | places a block, with the game's updates |
| `remove` | | removes a block |
| `insert` | `item`, `count` | adds items from the top; fails if they do not all fit |
| `grow` | | makes a plant grow until a new block appears, or until it is mature |

## Checks (`expect`)

| Check | Keys | True if |
|---|---|---|
| `state` | `props` | the block has these properties |
| `block` | `is` | it is this block; `air` for an empty cell |
| `signal` | `power` | the cell receives exactly this strength from its neighbours |
| `items` | `item`, `count` | the container holds exactly this number |
| `rest` | no port | the whole circuit is back to the declared state: blocks, contents, and empty cells up to 13 blocks around |
| `calm` | no port, `until` | nothing changes during the interval |
| `period` | `props`, `ticks`, `until` | at least three starts, all `ticks` apart, from the beginning to the end of the interval |

- `at` alone: at that tick, in the order of the file.
- `until`: at each tick of the interval.
- `by`: at that tick at the latest; the real tick is returned in `seen`.
- An interval is judged after all the steps of the tick.

The lab acts after the block events of the tick, like a player: a piston commanded at tick 5 starts at tick 6.

It places all the blocks in the written state, without any reaction. Only then, at tick -10, does each one react to its placing and to its neighbours. Nothing may move until the first action.

## Verdict

`failure.kind` says what failed:

| `kind` | Meaning |
|---|---|
| `invalid` | badly written case, nothing was placed |
| `structure` | what the game placed from the file differs from `blocks` |
| `rest` | missing support, or circuit that moves before the first action (negative tick: before tick 0) |
| `shake` | a copy of the circuit runs away at the first update |
| `action` | impossible gesture |
| `expect` | failed check |
| `timeout` | `max_ticks` reached before the end |

Positions are those of the **unrotated** circuit. `origin` gives its real place in the world.

## Robustness

`robust.check` runs the case in 4 orientations and up to 4 positions (inside a chunk, straddling in X, in Z, both), then three times in a row, then with a command that comes too fast if `spam` is given. The summary also says what was **not** tested.

- `rest_wait`: ticks left for the return to rest between two cycles, 100 by default.
- `cycles=0` for a circuit that does not come back to its starting state (sorter, toggle). `cycles=1` proves that it comes back, not that it starts again: the summary then says “repeated cycles: not tested”.
- `"rest": False` in `spam` for a toggle, which may end in the other position. Then add `"then"`, a list of steps that proves it still answers; otherwise, the summary reports that this is not checked.

## Repairing a schematic

First write what the circuit must do, then see it fail. Look for the cause afterwards.

```python
from redkit import convert, lab, trace
from redkit.deliver import deliver

received, = convert.convert(["C:/path/my-door.litematic"], "out/fault")
original = received.circuit                  # None if the file is refused: received.refusal says why
original.port("lever", (0, 1, 0))
original.port("lamp", (2, 1, 0))
print(received.notes, original.problems())   # what the import lost, missing supports

case = {"id": "fault", "circuit": original.to_json(unchecked=True), "scenario": scenario}
failure = lab.run_cases([case], "out/fault", trace=True)["cases"][0]["failure"]
print(trace.summary(trace.load("out/fault/fault.trace.jsonl"), failure))

repaired = original.moved(0, 0, 0)           # a copy, in the same frame
repaired.remove((1, 1, 0))
repaired.set((1, 1, 0), "repeater[facing=west,delay=2]")
print(deliver(repaired, scenario, "my-door-repaired", original=original, notes=received.notes).summary())
```

- **The scenario passes at the first try:** the fault is not reproduced. Read again what the user says, then try the repeated command, the command that comes too fast, or another orientation, with `robust.check`.
- **One cause at a time.** Change one block, run again, and keep only what changes the result.
- **Give the cause with its position and its tick,** taken from the trace.
- **Change nothing else.** An improvement is offered, it is not slipped into a repair.

## First launch on a PC

The first launch downloads Gradle, Minecraft and Fabric from their own sites if they are missing. The next ones work offline, until a version changes in `lab/gradle.properties`. `python install.py` does this first launch.

## Reading the game's code

```powershell
$env:PYTHONPATH="scripts"; python -m redkit.source LeverBlock pull
```

The game is decompiled at the first use, in `lab/.gradle/`, which git ignores. An installed copy reads the one of the project it comes from. That folder must be neither copied nor published. See [classes.md](../references/classes.md) to know which class to open.

## Reading the game's blocks

`lab.registry(folder)` returns the list of blocks, with their properties, their contents, their item, and the states the game changes when it rotates them. It also says which ones make a wall that a piston can move, which ones a piston does not move, which ones attract a wire and which ones conduct power: the routing of lines uses it. `scripts/redkit/data/blocks.json` comes from it. To do again if the game version changes:

```powershell
$env:PYTHONPATH="scripts"; python -m redkit.blocks
```

## Limits

- The shake waits for 200 ticks without a change, for 2,000 ticks at most. An even slower clock goes unnoticed.
- A machine declared `rest: false` is never shaken.
- It is always noon, in fair weather. A daylight detector therefore keeps the same strength.
- The circuits of one launch are 32 blocks from each other. A flying machine or TNT can reach the neighbour: try it alone.
- Items dropped on the ground and creatures are not checked.
- `settle` reads the circuit once placed and calmed, and only then shakes it. An observer still reacts if it looks at a badly described block, such as a wire of another strength: for it, the correction is a real change.
- In the trace of a rotated circuit, positions are those of the unrotated circuit, but states and directions remain those of the world.
- One server at a time on the PC. A second launch waits for its turn, an hour at most.
- The circuit floats two blocks above a single layer of sandstone: whatever falls stops there.

## Measurements

Taken on 21 December 2026 with Minecraft and Chrome open alongside, the lab in low priority.

| Measurement | Result |
|---|---|
| 1 case, Gradle stopped | 259 s |
| 1 case, warm Gradle (median of 3) | 137 s |
| Full robustness of a piston, 18 variants in one launch | 240 s |
| 50 cases in one launch | 371 s |
| Maximum memory of the server | 889 MB |
| Decompiling the game, only once | 17 min 36 s |
| Reading a decompiled method | 5.5 s |

On an idle PC, on 23 December 2026, warm Gradle:

| Measurement | Result |
|---|---|
| A small launch, 5 tests on the lever and the lamp | 31 s |
| A case of 60,000 ticks, trace included | 52 s |
| The 42 rules of the guides, in four orientations | 170 s |
| The machines: door, stairs, farm and guards, 128 cases | 164 s |
| The bricks, 442 cases | 512 s |
| The adder, the register and the display linked together, 5 tests | 382 s |
| Full in-game suite, 111 tests | 1 h 29 |
