# Pistons

In the game's code: `PistonBaseBlock`, `PistonStructureResolver`, `PistonMovingBlockEntity`.

## What moves

- **A piston pushes 12 blocks at most.** With 13, nothing moves. [trial: push-12, push-13]
- **Obsidian and chests do not move**, and the piston stays retracted. The game's code extends this to any block that stores data, such as the hopper or the dispenser. Keep containers out of the way. [trial: obsidian, chest]
- **Slime and honey drag the blocks they touch, but do not stick to each other.** Two neighbouring mechanisms can therefore brush past each other, one in slime, the other in honey. [trial: slime, honey]

## What commands it

- **It also reacts to power that would reach the cell above it**: this is quasi-connectivity. But it only notices when one of its neighbours changes. It then seems stuck, or fires late. [trial: quasi, quasi-no-neighbour]
- **A command of 2 ticks makes a sticky piston drop its block.** The next short pulse takes it back. It is a useful toggle, or a fault: for a safe round trip, hold the command longer. [trial: short-pulse]

To avoid quasi-connectivity, keep every unrelated line away from the cell above the piston. `link` and `bus` do it by themselves.
