# Feasibility trial: result

Date: 21 December 2026. Minecraft 26.4.1, Fabric Loader 0.20.1, Fabric API 0.170.0, Loom 1.20.2.

**Proposed decision: step 1 is a success.** All the tests pass and a simple check takes 32 s, under the target of one minute.

## What is proven

- A circuit and a scenario in JSON are placed, operated and checked in the real game, without a window and without recompiling the mod.
- The lab tells a healthy circuit from one that is broken, badly written or too long.
- It refuses a scenario that checks nothing, a component without support and a circuit that moves by itself before the first action (tried with a lamp lit without power and a repeater clock).
- The lamp turns off exactly 4 ticks after the lever, and the trace shows the whole chain.
- The trace does not change the results on the three circuits compared (lamp, isolated lamp, piston).
- A game that exceeds its limit, during startup or during the tests, is closed with no process left behind.

## Measurements

| Measurement | Result |
|---|---|
| 1 case, Gradle stopped | 42.5 s |
| 1 case, warm Gradle (median of 31.6, 32.9 and 30.8) | 31.6 s |
| 50 cases in one launch, without trace | 38.9 s |
| 50 cases in one launch, with trace | 41.6 s |
| Maximum memory of the server | 1,014 MB |
| Free space on C: | 4.75 GB before, 4.4 GB after |

- Almost all the time is the startup of the game: grouping the cases therefore pays off a lot.
- The series of 50 cases were measured only once.
- The 1 GB limit applies to the Java heap. During a first measurement, the whole process went up to 1.3 GB.

## Departures from the plan

- **Loading of chunks.** The game runs scheduled ticks only if the entities of the chunk are loaded too. Without that wait, a lamp stayed lit forever. The engine now waits for both.
- **Moment of the action.** The lab acts after the block events of the tick, like a player. A piston commanded at tick 5 therefore starts at tick 6.
- **EULA.** The game itself creates an `eula.txt` set to `false`. Nothing was accepted.
- **End of the game.** The game stops as soon as the result is written, without saving its throwaway world, erased before each launch. The 50 cases went from 73 to 39 s.
- **Format of the job.** Two fields added: `run_id`, copied into the result to rule out that of another launch, and `startup_s`, the startup limit. A `rest` failure can have a negative tick: it happens before tick 0.

## Limits

- **Observers.** Two observers face to face do not start in the lab, although they oscillate as soon as they are placed in game. The current wake-up does not reach them. To be handled first in step 2.
- A clock that runs all the time is judged unstable. Step 2 will have to allow declaring that a circuit has no resting state.
- The place of the circuits changes at each launch and is not noted in the result.
- Only the lever can be operated, and only the state of a block can be checked. The rest is step 2.
- Nothing yet prevents two servers from being launched at once (step 2).
- Not tested yet: orientations, positions straddling two chunks, contents of containers, old schematics.
- Reading the game's code with `genSources` was not tried.
