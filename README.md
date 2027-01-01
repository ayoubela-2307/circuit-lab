# Circuit Lab

*Redstone circuits for Minecraft, tried in the real game*

> **NOT AN OFFICIAL MINECRAFT PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH MOJANG OR MICROSOFT.**

A [Claude Code](https://claude.com/claude-code) skill that designs Minecraft redstone circuits, **tries them in the real game**, and only then hands them over.

![A piston bridge seen through its walls: the signal runs from the button to the pistons, the two halves meet, then go back](docs/images/bridge.gif)

*A bridge it designed, replayed from its trial in the game. Slowed down, and without the wait between the two presses.*

Ask for a circuit in one sentence, in any language:

> Make me a hidden 2x2 door with a lever, in stone bricks.

You get a folder with a `.litematic`, a `.schem`, a `.nbt` and a page that shows the circuit in 3D, layer by layer, and replays its trial tick by tick, as the game played it. If the circuit does not pass, Claude says so, and the files are marked “NOT VALIDATED”.

It can also repair a schematic: it reproduces the fault, changes only what is needed, and lists every block to redo in your world.

Two circuits it designed, seen from outside, then from the mechanism:

| | |
|---|---|
| ![Two stone brick banks on either side of a ditch, with a button on each](docs/images/bridge.png) | ![The same bridge with see-through walls: pistons, slime, honey and repeaters](docs/images/bridge-inside.png) |
| **A piston bridge** over a ditch, with a button on each bank | The same one, through its walls |
| ![A stone brick wall with levers, signs and lamps](docs/images/mystery-number.png) | ![The redstone behind the wall](docs/images/mystery-number-inside.png) |
| **A mystery number game**: levers, signs and lamps on a wall | What the wall hides |

These pictures come from the 3D page delivered with each circuit, not from a game being played.

## What it needs

- **Windows.** The lab uses Windows locks and commands; it does not run on macOS or Linux.
- **Your own copy of Minecraft: Java Edition.** The lab downloads the game from Mojang's servers and runs it on your PC: by using it, you agree to the [Minecraft EULA](https://www.minecraft.net/en-us/eula).
- [Claude Code](https://claude.com/claude-code), Git and Python 3.11 or later. No Python package to install.
- A Java 25 JDK, found through `JAVA_HOME` or the `PATH`.
- About 3 GB free on `C:`, including a download of about 700 MB, and 2 GB of free memory while the lab runs.
- An internet connection the first time.

## Install

```powershell
git clone https://github.com/gablecraft/circuit-lab.git circuit-lab
cd circuit-lab
python install.py
```

The skill is called `redstone` in Claude Code, and goes into `~/.claude/skills/redstone`. The first launch downloads Gradle, Minecraft and Fabric from their own sites, then tries a lever and a lamp. It takes from two minutes to a quarter of an hour. Run `python install.py` again after each `git pull`: it never overwrites a file you changed.

The circuits arrive in `~/Redstone`. To have each `.litematic` copied into your game as well, create `~/Redstone/settings.json`:

```json
{"litematica": "C:/path/to/your/instance/schematics"}
```

## How a circuit is tested

A small Fabric mod starts the game's own test server, without a window. It places the circuit, pulls the levers, and checks each block at the expected tick. A delivery is tried in four orientations, across chunk borders, repeatedly, and with commands that come too fast. The files are then read again and tried again. What was not tried is written in the delivery.

## Limits

- Only vanilla **Minecraft Java 26.4.1**. Nothing is promised for another version, for Bedrock, or for servers that change redstone, such as Paper.
- The lab has no player, creature or minecart: mob farms and minecart machines cannot be verified.
- One delivered `.litematic`, a 2x2 door, has been loaded in Litematica 0.30.0 for Minecraft 26.4, where it displays correctly; it has not been pasted from there. No `.schem` has been opened in WorldEdit yet.
- In [the evaluation](docs/evaluation.md), eight requests out of eight passed with the skill, and also without it: the skill made the work shorter, not more often right. Each request was tried once.

## Find your way

| | |
|---|---|
| [SKILL.md](SKILL.md) | what Claude reads |
| [docs/redkit.md](docs/redkit.md) | the Python tool: describe, link, machines, deliver |
| [docs/lab.md](docs/lab.md) | the lab: scenarios, failures, repairs |
| [docs/catalogue.md](docs/catalogue.md) | circuits of the community, checked in 26.4.1 |
| [references/](references) | the rules of redstone, tried in the lab |
| [docs/superpowers/](docs/superpowers) | how it was designed, step by step |

Tests: `python -m unittest discover -s tests/unit` takes about a minute. `python -m unittest discover -s tests/lab` plays in the game and takes about an hour and a half.

## Credits

- No schematic, texture or code from anyone else's circuit is in this repository. The tool can search public archives; each module keeps its author and its link. The authors are listed in [docs/catalogue.md](docs/catalogue.md). Ask them before you republish their work.
- `plan.html` is drawn by this project, without any file of the game: you can share it and its pictures. `plan-game.html` takes its textures from your own copy of the game, and from a redstone resource pack if you have one: keep that one to yourself.
- The pictures on this page show Minecraft's textures, which belong to Mojang.
- No file of the game is in this repository. Do not share the game that the lab downloads, nor a version of it with the mod inside: the [usage guidelines](https://www.minecraft.net/en-us/usage-guidelines) forbid it.
- The lab is built with [Fabric](https://fabricmc.net) and [Gradle](https://gradle.org), whose wrapper is included.

## Contact

Circuit Lab is made and published by Ayoubela, who alone is responsible for it. For a question or a problem, use [the contact form](https://tally.so/r/aOBRx2) or [open an issue](https://github.com/gablecraft/circuit-lab/issues/new).

## License

Copyright (C) 2026 Ayoubela. [GPL 3](LICENSE): you may use, change and share this project; if you publish a changed version, publish its code under the same license. It comes without any warranty. The Gradle wrapper in `lab/` keeps its own license, Apache 2.0.

The license covers the project, not the circuits you make with it: those are yours. A module taken from an archive still belongs to its author.
