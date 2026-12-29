# Shareable 3D View Implementation Plan, part 1: the look

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** `plan.html` shows a circuit in 3D with our own drawings, readable states, see-through walls and a button that saves a picture.

**Architecture:** `look.py` offers the same two methods as `view.Assets`, `faces(state)` and `texture(name)`, but draws everything itself. `view.py` keeps the page fragment and the viewer, whatever the source.

**Tech Stack:** Python 3.11 standard library (PNG written with `zlib`), WebGL2 without library.

**Spec:** docs/superpowers/specs/2026-12-29-shareable-view-design.md

## Global Constraints

- No Python package, no network, no file of the game in the shared page.
- Everything in English. Existing tests are never weakened.

## Review Focus

- A block with no drawing: a cube with its name, never a lost delivery.
- A state drawn wrong: each arrow must point where the game sends the signal or the item.
- A PC without the game: the shared page still has its 3D view, and `plan-game.html` is not written.
- An old `plan.html` holds textures of the game: the page itself must say whether it can be shared.
- Walls that move: made transparent like the others, they must stay visible enough to be understood.

### Task 1: `look.py`

**Interfaces:** produces `Look().faces(state: str) -> list[view.Face]`, `Look().texture(name: str) -> bytes`, `look.html(circuit) -> str`; `blocks.decor(state: str) -> bool`.

- [ ] Tests: every block of the game has faces with coordinates and uv from 0 to 1 and a PNG that decodes; two powers of a wire, two delays, two modes, lit and unlit differ; arrows point to the output in the six directions; drawing works with no game installed.
- [ ] Watch them fail, implement, watch them pass, commit.

### Task 2: the page

**Interfaces:** `plan.page(circuit, title, note="", game=False)`; `view.fragment(circuit, assets, origin)`.

- [ ] Tests: the shared page never opens the jar nor a pack and says it can be shared; the game page says to keep it; `deliver` and `draft` write `plan.html`, and `plan-game.html` only with the game; the viewer has the see-through box and the picture button.
- [ ] Implement `view.js` changes, look at both pages in a browser, commit.

### Task 3: guides and check

- [ ] `SKILL.md`, `README.md`, `docs/redkit.md` say which page can be shared. Full quick suite.
- [ ] Pages and pictures of the 3x3 door and the castle bridge, shown to the user.
