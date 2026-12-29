# Comparators

In the game's code: `ComparatorBlock`, `DiodeBlock`, `CopperBulbBlock`.

## Computing

- **Compare mode: it outputs the back strength, or 0 if a side is stronger.** 8 against 5 gives 8; 5 against 8 gives 0. [trial: compare]
- **Subtract mode: it outputs the back minus the side, never less than 0.** 8 against 5 gives 3; 5 against 8 gives 0. With 15 at the back and a side at 0 or 15, it is a “not” that never burns out: with 14 on the side, it still outputs 1. [trial: subtract]

## Reading

- **It reads how full a container is**, and answers 2 ticks after a change. A hopper gives 1 with 22 stones, and 2 with 23. [trial: container]
- **It also reads through a solid block**, which hides it behind a wall. [trial: read-through-a-block]
- **A copper bulb changes each time its command turns on, not when it turns off.** Lit, it gives 15 to the comparator: a toggle in a single block. [trial: bulb]

Strength of a container: 0 if it is empty, otherwise the whole part of 1 + 14 × fullness. Fullness is the average of the slots, each one measured against its full stack. A hopper has 5 slots, so 320 stones: it goes to 2 from 320 ÷ 14, that is 23.
