# Signal

How power goes from one block to another. In the game's code: `RedstoneWireBlock`, `DefaultRedstoneWireEvaluator`, `SignalGetter`; [classes.md](classes.md) says how to read them.

In all the guides, a rule ends with the name of its trial, replayed in Minecraft 26.4.1 by `tests/lab/test_references.py`. Paper changes some rules.

## The wire

- **It loses 1 strength per cell.** Starting at 15, it is at 1 on the 15th cell and at 0 on the 16th: put a repeater there at the latest. [trial: wire-15]
- **It only powers what it points at, and the block under it.** A straight wire passes beside a lamp without lighting it, and lights the one at the end. [trial: wire-beside]
- **A repeater connected to its side attracts it.** The wire turns towards it, and the block that was opposite its source no longer receives anything. `Circuit.link` refuses such a port. [trial: diverted-wire]
- **To take the power without changing anything, read the block under the wire.** A repeater against that block is enough, and the wire keeps its direction. [trial: under-the-wire]

## Through a solid block

- **Powered by a wire, a block is weakly powered**: it lights the lamp placed against it, but not the wire next to it. Two wires separated by a block therefore do not mix. [trial: weak-block]
- **Powered by a repeater, it is strongly powered**: the wire next to it starts again at 15. To go through a wall, point a repeater at the wall. [trial: strong-block]

## Going up and down

- **A wire climbs one cell, even on glass.** [trial: glass-up]
- **It only comes back down from a solid block.** From glass, nothing arrives below. Glass to insulate, a solid block at each step that goes down. [trial: glass-down]
- **A solid block above the lower wire cuts the step.** Leave that cell free. [trial: block-cuts]
