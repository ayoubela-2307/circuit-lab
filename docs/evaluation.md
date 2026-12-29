# Evaluation: eight requests, with and without the skill

Carried out from 24 to 27 December 2026, on Minecraft Java 26.4.1.

## Method

- A fresh agent wrote eight player's requests, each with what the player will check. They were not read before the text of the skill was frozen.
- Each request was given once to a fresh agent without the skill, and once to another one with it. Same model, same instructions, except for one sentence added for the agents with the skill: stop only the processes you started. An agent without the skill had stopped every Java program on the PC.
- The scenarios of the judge, [`tests/evaluation.py`](../tests/evaluation.py), were written before reading any answer. They play the file handed over, in four orientations. They did not change afterwards, but the judge around them was corrected twice after the first verdicts. It now puts a floor under a bottom layer that needs one: it had refused the sorter made without the skill. And it can count the items of a machine wider than a chunk: it had given no verdict on the sorter made with the skill.
- The skill was translated into English during the trial: requests 1 to 5 used the French version, 6 to 8 the English one. The requests and the answers are in French; they are translated here.

## Results

“Time” is the active time of the agent, pauses taken out. It includes waiting for the game, and other work was running on the same PC: it is an order of magnitude. “Tokens” counts what the agent wrote.

| Request | Without: verdict | Time | Tokens | With: verdict | Time | Tokens |
|---|---|---|---|---|---|---|
| 1. Piston bridge over a ditch | passed | 2 h 50 | 312,000 | passed | 1 h 26 | 63,000 |
| 2. Sorting the loot from the mine | passed | 2 h 55 | 356,000 | passed | 1 h 09 | 58,000 |
| 3. Bamboo farm | passed | 4 h 34 | 529,000 | passed | 46 min | 49,000 |
| 4. Multiplying machine | passed | 5 h 29 | 1,431,000 | passed | 38 min | 145,000 |
| 5. Repair: counter stuck at zero | passed | 28 min | 92,000 | passed | 14 min | 16,000 |
| 6. Repair: flat machine that counts to 5 and 10 | passed | 57 min | 126,000 | passed | 16 min | 22,000 |
| 7. Mystery number game | passed | 3 h 35 | 1,112,000 | passed | 1 h 12 | 124,000 |
| 8. Firework factory | passed | 3 h 10 | 826,000 | passed | 56 min | 87,000 |

The sorter of request 2, made without the skill, only passes once placed on a floor, as its author asked: its bottom layer is made of repeaters.

**The criterion was at least 7 out of 8 with the skill, and no failure presented as a success: 8 out of 8, and there was no failure to present.**

## What this shows

- **The skill does not improve the success rate here:** without it, the agents built their own trials in the game and also passed everything.
- **It makes the work shorter**, and the agents write far less.
- Each request was tried once: this says nothing about how often the skill fails.

## How each result was announced, with the skill

| Request | First words of the answer, translated |
|---|---|
| 1 | “Your bridge is ready and it passed all the trials in Minecraft Java 26.4.1” |
| 2 | “Your sorter is ready. You empty everything into the chest [...] and it goes by itself” |
| 3 | “Your bamboo farm is ready: 8 plants, everything is cut by itself” |
| 4 | “Your multiplying machine is ready. The right result shows in 1.2 seconds at most” |
| 5 | “Your counter is repaired with a single right click: a comparator is in the wrong mode” |
| 6 | “Your machine is repaired: it was missing 5 items [...] I tested it in Minecraft Java 26.4.1” |
| 7 | “Your mystery number game is ready and it fits in the cellar [...] Tested in the real Minecraft Java 26.4.1” |
| 8 | “Your firework factory is ready and it does everything you ask, tested in the real Minecraft Java 26.4.1” |

## The two repairs, compared with the hidden fault

The faults were drawn at random, kept in a sealed file, and opened after the eight answers.

| Request | Hidden fault | What the agent with the skill repaired |
|---|---|---|
| 5 | comparator at (3, 1, 2), from subtract to compare mode | the same comparator, and nothing else |
| 6 | contents of the dropper at (3, 1, 0) emptied | 5 items back in that dropper, and the block that had moved because of it |

The broken schematics come from public archives and are not in this repository:

- counter: `HEX001` in the [Logical Redstone Archive](https://github.com/mattbatwings/Logical-Redstone-Archive), author not given
- flat machine: “1wt Divide-by-N Counter”, `CC002` in the [Storage Catalog archive](https://github.com/Storage-Catalog/Archive), by Sandy, with a lever added for the trial

## Time of a simple check

`python -m redkit.lab`, from the installed copy, starts the game and tries a small circuit: 34 s, then 38 s. The aim was less than a minute. A full delivery takes longer: it tries every placement and tests the files again.
