# A 3D view made for redstone, that can be shared

**Why.** `plan.html` takes its shapes and textures from the user's own copy of Minecraft, so neither the page nor its pictures can be published. The user wants to show circuits to a community, and to understand one at a glance.

## Goals

- Every shape and picture of the view is drawn by our own code. Nothing in the page comes from a file of the game or of a resource pack.
- The state of each component can be read: strength of a wire from 0 to 15, delay, direction and lock of a repeater, mode of a comparator, output of a hopper, observer, piston, dispenser, dropper or crafter, lamps, torches and levers on or off.
- Walls and floors are calm, and one button makes them transparent.
- One button saves a picture.
- Later, in a second part: a “play” button that replays a trial recorded in the real game, tick by tick.

**Not goals.** Looking exactly like Minecraft. Drawing all 1,311 blocks with care: about forty matter, and a rare block is a cube that carries its name. Copying code or textures from Gablecraft.

**It would be a failure if** a page said it can be shared while holding a file of the game, or if the view showed a state the game did not give.

## Approaches

1. **The free textures of Gablecraft** (Pixel Perfection, CC BY-SA 4.0). Quick, but they show no state, and the shapes would still be read from the game.
2. **Our own drawing** (chosen by the user). More work, but it is free of rights and says what a player needs.

## Decisions

- `plan.html` becomes the page to share. The view with the game's textures goes to `plan-game.html`, written beside it when the game is there, and still says to keep it private. Our call: the page people open first must be the one they may send.
- Same viewer for both: only the source of shapes and pictures changes.
- The states drawn are those of the circuit, read in the game after settling. A draft keeps saying that its states are only described.
- The first part ends with two real circuits, the 3x3 door and the castle bridge, shown to the user before the animation starts.
- Nothing goes to GitHub without the user's agreement.
