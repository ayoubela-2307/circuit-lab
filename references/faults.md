# Faults

In the game's code: `RedstoneTorchBlock`, `RedstoneWireBlock`, `DispenserBlock`.

## Three traps

- **A torch turned off eight times in 60 ticks burns out.** It stays off for 160 ticks, that is 8 seconds, then lights again. Build a fast clock with repeaters or a comparator. [trial: burnt-torch]
- **Two inputs joined to the same wire mix**: each one also turns on what the other commands. A repeater on each input separates them. [trial: backfeed]
- **A dropper fires 4 ticks after it is powered, and only once.** Keeping it powered does nothing: it has to be turned off, then on again. The dispenser follows the same code. [trial: dropper]

## From the symptom to the rule

| Symptom | Probable cause | Guide |
|---|---|---|
| The line goes dark far away | more than 15 cells without a repeater | [signal](signal.md) |
| The lamp beside the wire stays off | the wire passes without pointing at it | [signal](signal.md) |
| Power does not go through the block | block weakly powered, by a wire | [signal](signal.md) |
| Power goes up, but does not come back down | glass support | [signal](signal.md) |
| The piston fires late, or stays extended | power near the cell above it | [pistons](pistons.md) |
| The piston leaves its block outside | command of 2 ticks, often an observer | [pistons](pistons.md) |
| The piston does not fire | more than 12 blocks, or a block that does not move | [pistons](pistons.md) |
| The hopper no longer moves anything | it is powered | [hoppers](hoppers.md) |
| The filter lets everything through, or nothing | not enough stones, or missing filler items | [hoppers](hoppers.md) |
| The comparator stays at 0 | a side is stronger than the back | [comparators](comparators.md) |
| The torch stays off for a few seconds | it burnt out | above |
| A toggle changes twice | the observer sees both the placing and the removal | [observers](observers.md) |

A doubt about a rule is settled in the lab, not from memory: see [lab.md](../docs/lab.md).
