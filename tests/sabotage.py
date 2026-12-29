"""Breaks a working circuit with a single random change, to try repairs."""
import random
from pathlib import Path

from redkit import blocks, lab, nbt
from redkit.circuit import Block, Circuit, Pos, differences

DRAWS = 12
TURNED = {"repeater", "comparator", "observer", "piston", "sticky_piston", "hopper"}
REMOVED = {"redstone_wire", "redstone_torch", "redstone_wall_torch"}
OTHER_MODE = {"compare": "subtract", "subtract": "compare"}


def draw(circuit: Circuit, chance: random.Random) -> Circuit:
    """A copy with a single fault. Cells with a name stay untouched: the player points at them."""
    named = {port.pos for port in circuit.ports.values()}
    faults: dict[str, list[tuple[Pos, Block | None]]] = {}
    for pos, block in sorted(circuit.blocks.items()):
        if pos not in named:
            for kind, spoiled in _spoiled(block):
                faults.setdefault(kind, []).append((pos, spoiled))
    if not faults:
        raise ValueError("nothing to break in this circuit")
    # The kind first: otherwise, a circuit full of wires would almost always lose a wire.
    pos, spoiled = chance.choice(faults[chance.choice(sorted(faults))])
    result = circuit.moved(0, 0, 0)
    result.remove(pos)
    if spoiled:
        result.set(pos, spoiled.state, nbt=spoiled.nbt)
    return result


def _spoiled(block: Block) -> list[tuple[str, Block | None]]:
    """What this block can become, with the kind of fault."""
    name, props = blocks.split(block.state)
    name = name.removeprefix("minecraft:")
    found = []
    if name in REMOVED:
        found.append(("block removed", None))
    changed = []
    if name in TURNED:
        sides = blocks.data()["blocks"][f"minecraft:{name}"]["properties"]["facing"]
        changed += [("direction", {"facing": side}) for side in sides]
    if name == "repeater":
        changed += [("delay", {"delay": delay}) for delay in "1234"]
    if name == "comparator":
        changed.append(("mode", {"mode": OTHER_MODE[props["mode"]]}))
    for kind, change in changed:
        if not change.items() <= props.items():
            state = ",".join(f"{key}={value}" for key, value in {**props, **change}.items())
            found.append((kind, Block(f"minecraft:{name}[{state}]", nbt=block.nbt)))
    return found + [("contents", Block(block.state, nbt=text)) for text in _other_contents(block)]


def _other_contents(block: Block) -> list[str]:
    """One stack fewer, or one stack cut in half."""
    tag = nbt.parse(block.nbt) if block.nbt else {}
    stacks = tag.get("Items", [])
    found = []
    for number, stack in enumerate(stacks):
        found.append([*stacks[:number], *stacks[number + 1:]])
        if stack["count"] > 1:
            found.append([*stacks[:number], {**stack, "count": nbt.Int(stack["count"] // 2)}, *stacks[number + 1:]])
    return [nbt.text({**tag, "Items": kept}) for kept in found]


def broken(case: dict, seed: int, out_dir: Path) -> tuple[Circuit, str]:
    """The broken circuit, at rest as in a saved schematic, and what was changed.

    ``case``: a circuit already read at rest. Of twelve draws tried in one launch, keeps the first one that makes the
    scenario fail.
    """
    whole, chance = Circuit.from_json(case["circuit"]), random.Random(seed)
    drawn = [draw(whole, chance) for _ in range(DRAWS)]
    circuits = [circuit.to_json(unchecked=True) for circuit in drawn]
    cases = [{**case, "id": "intact"}, *({**case, "id": f"fault-{n}", "circuit": one} for n, one in enumerate(circuits))]
    if case["scenario"].get("rest", True):
        cases += [{"id": f"rest-{n}", "circuit": one, "settle": True} for n, one in enumerate(circuits)]
    results = {result["id"]: result for result in lab.run_cases(cases, out_dir)["cases"]}
    if not results["intact"]["ok"]:
        raise ValueError(f"the original already fails: {results['intact']['failure']}")
    for n, one in enumerate(drawn):
        rest = results.get(f"rest-{n}")
        if results[f"fault-{n}"]["ok"] or rest and not rest["ok"]:
            continue
        return Circuit.from_json({**(rest["settled"] if rest else circuits[n]), "ports": case["circuit"]["ports"]}), \
            "\n".join(differences(whole, one))
    raise LookupError(f"none of the {DRAWS} faults drawn makes the scenario fail")
