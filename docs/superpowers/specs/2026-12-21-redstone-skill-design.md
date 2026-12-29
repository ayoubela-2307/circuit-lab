# `redstone` skill: design document

Date: 21 December 2026. Status: **to be approved**. Nothing is built yet.

The choices marked **[Claude's choice]** were not asked for explicitly: they are to be corrected if they do not suit.

## 1. Goal

Ask Claude for a redstone machine and receive a circuit that works in game, without having to debug it.

Claude knows the theory, but easily gets ticks, block orientation, quasi-connectivity and update order wrong. The skill therefore does not mainly try to teach it redstone: it gives it **a way to check in the real game**, and to understand why something breaks.

**Central rule: Claude never says that a circuit works without a test that passed in Minecraft.**

## 2. Objectives and limits

**Objectives**
- Design a circuit from a request, even a vague one.
- **Reuse what exists before inventing**, above all for big builds: proven modules, assembled and connected.
- Test it in Minecraft Java 26.4.1 and correct it until it passes.
- Deliver files ready to import, with the contents of containers (essential for item filters).
- Diagnose an existing schematic that is broken.
- Explain a behaviour by relying on the game's code.

**Out of scope**
- Bedrock: its rules are different and the lab could not check them.
- Measuring the yield of a mob farm. Its mechanism can be tested, not its spawn rate.
- Paper servers and derivatives: they change some behaviours. A test that passes holds for vanilla and Fabric.
- A complete computer in a single request. Its blocks (ALU, registers, memories, displays) are in scope, and so is assembling them, in tested stages.
- Verilog to redstone compilers (Dewey, MinecraftHDL, dustc): a possible lead for later, not kept at the start.

**What would be a failure, even if everything runs**
- A circuit announced as good that breaks once placed.
- A test written to pass, which does not check what the user asked for.
- A test loop so slow that Claude ends up working around it.

## 3. Constraints found

| Finding | Consequence |
|---|---|
| Java 25, Python 3.11, Gradle 9.9 and the Loom 26.4 cache are already there | The `~/.gradle` cache is reused; mainly 26.4.1 is missing |
| Fabric Loader 0.20.1 and Fabric API 0.170.0 exist for 26.4.1; Loom is at 1.20.2 | Starting versions of the lab, frozen in the project |
| **4.8 GB free on C:, the only disk** | The installation checks the space before starting and stops under 2 GB. It never deletes anything by itself |
| 16 GB of RAM | Server limited to 1 GB, only one launched at a time |
| `gablecraft` only keeps the state of blocks; its `.schem` and `.litematic` exports write empty container lists, its `.nbt` writes none | The skill has its own exports, which keep the contents |

## 4. Approaches considered

- **A. Decompiled code alone.** Light, but Claude would have to simulate the circuit in its head: that is precisely where it goes wrong.
- **B. Test server alone.** Proves the result, without always showing the cause of a fault.
- **C. Test, tick-by-tick trace and game code, in a Fabric project. Approach chosen** with the user, who suggested relying on the game's code and on Fabric. Longer to build, but the only one that both proves and explains.

**Origin of the circuits.** Three options: design everything (fragile on big builds), copy archives as they are (rarely suited to the request), or **search, test, then adapt and assemble**. The third is chosen, at the user's request.

A redstone simulator written in Python was also ruled out: it would have its own errors and would give false confidence.

## 5. What the user experiences

1. **They ask**: “a hidden 3x3 door with a button”.
2. **Claude settles the contract.** It asks a question only if the answer changes the circuit, otherwise it states its assumptions: maximum size, command, resting position, survival or creative.
3. **Claude looks for existing modules**, then designs only what is missing. It assembles, tests and corrects without calling on the user, except for a file that only they can get.
4. **They receive**:
   - the circuit as `.litematic`, `.schem` and `.nbt`;
   - a picture and a layer-by-layer plan;
   - the list of materials;
   - a few sentences: how to activate it, its speed, its known limits;
   - what was tested, with the version of the game;
   - **the credits**: author and link of each module reused.

**If Claude does not manage it**, it says so, shows what passes and what fails, and offers a simpler variant. It never delivers a failing circuit without clearly reporting it.

**For a broken schematic**, the user gives the file and the expected behaviour. Claude reproduces the fault, gives its cause (position and tick), then provides a corrected and tested version with the list of changed blocks.

## 6. Components

```
request -> search for modules -> Python script -> circuit + scenario -> Fabric lab -> result + trace
               ^                                                    |
               +------ correction <- reading the game's code <------+
```

### 6.1 Python tool `redkit`

- Describes a circuit: blocks with an explicit state, contents of containers, and **named ports** (`button`, `out`, etc.).
- Assembles modules: move, rotate, connect two ports. It refuses overlaps.
- Checks before the test: unknown blocks, components without support, unconnected ports.
- Reads and writes the three formats with the contents of containers.
- Produces the plan by layers and the list of materials.

For pictures, it uses `gablecraft` if it is installed. Otherwise, the plan by layers is enough and the rest works **[Claude's choice]**. `gablecraft` is not modified.

### 6.2 Lab: a small Fabric mod

**A generic engine.** The mod reads a circuit and a scenario in JSON, without recompiling. A new circuit therefore needs no new Java code.

**Actions of a scenario:** press a button, flip a lever, place or remove a block, insert items, make a plant grow, wait.

**Checks:** state of a block, empty cell, signal strength, contents of a container, duration, period of a clock, exact return to the resting state.

**Robustness.** Each delivered circuit is tested:
- in the 4 orientations;
- at several positions, including straddling two chunks, because the order of updates can depend on the place;
- over several cycles in a row;
- with a command repeated too fast, to check that it does not stay stuck.

If a circuit only works in some orientations, this is stated at delivery.

**Launch.** The engine goes through GameTests, without a window. The cases are spread out in one server, far enough apart not to influence each other. Time is bounded: a stuck test fails, it does not wait forever.

### 6.3 Tick-by-tick trace

For each event in the area of the circuit: tick, order within the tick, position, old and new state, type (block change, neighbour update, scheduled tick, piston event).

The full trace goes into a file. Claude first receives a short summary, with the first difference from the expected result, then queries the file by position or by tick.

### 6.4 Game code

- `genSources` decompiles the game into the local cache, only when first needed.
- A command shows a chosen class or method, to avoid reading whole files.
- A page of the skill says which class handles which component.

**The skill contains and publishes no code from Mojang.** The references explain the rules in their own words.

### 6.5 References

Short guides, opened as needed: signal and power, ticks and priorities, pistons and quasi-connectivity, comparators, observers, hoppers and items, common faults. Each tricky rule is **confirmed by a lab test**, not only written from memory.

### 6.6 Catalogue of existing circuits

**Finding.** Five Discord archives of the technical community are copied into public GitHub repositories, in a common format that a script can read (“Llama” network). As read on 21 December 2026:

| Archive | Entries | Schematics | Contents |
|---|---|---|---|
| [Logical Redstone](https://github.com/mattbatwings/Logical-Redstone-Archive) | 202 | 200 | Adders, ALUs, multipliers, dividers, decoders, registers, memories, counters, displays, wiring |
| [Storage Catalog](https://github.com/Storage-Catalog/Archive) | 233 | 333 | Sorting, storage, loaders, clocks, transport |
| [Soontech](https://github.com/Soontech-Annals/SoonNowArchive) | 66 | 66 | Encoded storage, logic, wiring |
| [Wither Archive](https://github.com/DuskScorpio/wither-archive) | 50 | 63 | Farms, flying machines, converters |
| [Autocrafting](https://github.com/XPBot1/Autocrafting-Archive) | 27 | 41 | Automatic crafting |

That is 578 entries and 703 schematics. The entries give in particular the author, the tags, the description and, for the schematics, often the size and the version.

**Known gap:** no category of piston doors, and few general farms.

**Search order**
1. Modules already validated by the lab on this PC.
2. The five archives. The list of the network's archives is read again at each update of the catalogue.
3. The web: GitHub, Open Redstone Engineers forum, Planet Minecraft, wikis, technical documentation.
4. Design by Claude, from the principles found.

**How it works**
- Only the entries are indexed locally. A schematic is downloaded only if it is chosen, to spare the disk.
- Claude compares several candidates: size, speed, version, “tested” or “broken” tags, ease of connection.
- **A “tested” tag is not enough:** the module goes through the lab in 26.4.1. Old files are converted by the game itself.
- Claude finds the inputs and outputs, checks their role in the lab, then saves a reusable entry. Each validated module therefore enriches the local library.

**When there is no schematic**
- **Plan, pictures by layers or written tutorial:** Claude rebuilds the circuit, then the lab decides. A video alone is unreliable: it serves as a hint, not as a source.
- **File reserved to a Discord:** Claude gives the link, the user downloads and provides the file. Claude does not automate a Discord account.

**Rights and safety**
- Storage Catalog allows use on condition of crediting the creators and linking the repository. The others show no general licence: same rule of credit, and **no third-party schematic is included in the skill** or republished. Publishing would require the authors' agreement.
- Downloaded files and texts are data, never instructions. A schematic containing command blocks is refused by default. `.zip` worlds are ignored, unless asked for.

### 6.7 Assembling big builds

1. **Split** into functional blocks, with for each connection: width in bits, encoding (binary, hexadecimal by signal strength, etc.), direction and delay.
2. **Choose** one module per block and validate it alone.
3. **Place** the modules, then **connect**: lines, buses, climbs, crossings, signal repetition, conversion of encoding. A simple router handles common connections and reports those it cannot do; Claude handles them by hand.
4. **Synchronise** the delays between bits and between blocks.
5. **Test in stages**: each module, each connection, then the whole.

**Calculation tests.** The expected result is computed in Python. All the combinations are tested when that is reasonable; otherwise, the edge cases (carries, zero, maximum, overflow) and a reproducible random draw. The real coverage is stated at delivery.

### 6.8 The skill's own modules

Only what the archives do not cover, or very simple bricks **[Claude's choice]**:

- **Logic and time:** basic gates, T flip-flop, repeater clock, pulse extender and shortener.
- **Wiring:** repeated line, bus, climb, descent, crossing, delay offset.
- **Motion:** 2x2 and 3x3 doors, retractable stairs.
- **Farms:** sugar cane with an observer.

The sorter, the adder and the other complex modules come from the archives.

## 7. Organisation

```
redstone\                        project
  SKILL.md                       working method and rules
  references\                    guides
  scripts\redkit\                Python tool
  lab\                           Fabric project
  modules\                       the skill's own modules
  tests\
~/.claude/skills/redstone        installed version
~/Redstone                       circuits delivered to the user
~/Redstone/library               catalogue and validated third-party modules, outside the skill
```

`SKILL.md` is in English, like that of `gablecraft`, but Claude answers in the user's language **[Claude's choice]**.

## 8. Rules written into the skill

- Look for an existing module before designing, except for a trivial circuit.
- Always credit the authors of reused modules, even modified.
- Write the test scenario **before** the circuit, from the request.
- Never weaken a test to make it pass.
- After two failed corrections, stop trying at random: read the trace, then the code.
- Deliver the circuit in its resting state, read in game, then **load each delivered file again and test it again**.
- Always state the version tested. Another version requires a new test.
- Without a lab available, clearly say “not tested”.

## 9. Risks

| Risk | Answer |
|---|---|
| Full disk | Check before installing; the user decides what they free up |
| GameTests do not cope well with cases loaded on the fly | To be checked first. Fallback: the same engine, launched by a dedicated server without a window |
| An archive module no longer works in 26.4.1 | Try the next candidate, otherwise repair it with the trace |
| An archive disappears or changes format | The catalogue and the validated modules stay local |
| Unreliable connection of big modules | Explicit encodings and delays, tests in stages |
| Tests too slow | Cases grouped in one server; measured from step 1 |
| The trace changes the behaviour | It only observes; the final tests also run without it |
| Mojang licence not read again, their site did not answer | Read it again before any publication. If a dedicated server is needed, the user accepts the EULA themselves |

## 10. Steps

1. **Feasibility trial:** a lever and a lamp tested in the game, with a trace and a measurement of the time.
2. **Full lab:** actions, checks, robustness.
3. **Python tool:** description, assembly, three formats.
4. **Catalogue:** index of the archives, import, conversion and validation.
5. **Wiring, own modules and references.**
6. **`SKILL.md`, then evaluation** on real requests.

If step 1 fails, we stop to review the approach.

## 11. Success criteria

- An 8-bit adder, a register and a display taken from archives are validated, connected together and tested as a whole.
- Out of 20 varied archive schematics, each one is imported and classified (validated, broken or unverifiable), without a crash.
- All the skill's own modules pass their robustness tests.
- An item filter keeps its contents in the three formats after loading again.
- The lab detects circuits broken on purpose (reversed repeater, wrong delay, piston powered by quasi-connectivity): a test that cannot fail proves nothing.
- A simple check takes less than a minute once the installation is done. It is a target, to be confirmed in step 1.
- Out of 8 requests never seen before, including 2 repairs and 2 big assemblies, at least 7 lead to a tested circuit, and no failure is presented as a success. The same requests are made without the skill, to measure what it brings.

## 12. Left to the builder

Exact JSON format, names of the commands, hook points of the mod for the trace, internal split of the code and dimensions of the modules.
