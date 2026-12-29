# Hoppers

In the game's code: `HopperBlock` for the lock, `HopperBlockEntity` for the transfers.

- **It moves one item every 8 ticks**, that is 2.5 per second. A stack of 64 takes 26 seconds. To go faster, put several side by side. [trial: rate]
- **Powered, it stops dead**: it no longer gives, and no longer takes. [trial: lock]
- **A wire pointing at a solid block is enough** to stop a hopper attached to that block, or placed on it. [trial: wire-lock]
- **An item filter keeps 41 stones and lets the next ones through**, with one renamed item in each of the four other slots. With 40, one is missing and the first to arrive stays there: always deliver a filled filter. [trial: filter-41]

A locked hopper keeps its contents. Read at rest, a circuit can therefore hold items: `settled` keeps them.
