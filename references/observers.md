# Observers

In the game's code: `ObserverBlock`.

- **It answers 2 ticks after the change, with a pulse of 2 ticks.** Placing a block counts, removing it too: two pulses for a round trip. [trial: pulse]
- **It sees the state of a block, not its contents.** A wire going from 0 to 1 is enough; a barrel filling up is not. For contents, use a comparator. [trial: sees-a-state]
- **Pasting a structure can wake it**, even if nothing changed in front of it: the game works out the shape of the placed blocks again. A door with observers can then get out of step. Read in the game's code. Not proven in game.

A pulse of 2 ticks makes a sticky piston drop its block: see [pistons.md](pistons.md).
