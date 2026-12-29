"""Small game structures written by hand, shared by the quick tests and the in-game tests."""
from redkit import blocks
from redkit.nbt import Int


def structure(version: int, *placed: tuple) -> dict:
    """A structure of this version: ``(position, state)`` or ``(position, state, contents)`` for each block."""
    def tag(state: str) -> dict:
        name, props = blocks.split(state)
        return {"Name": name, **({"Properties": props} if props else {})}

    size = [Int(max(pos[axis] for pos, *_ in placed) + 1) for axis in range(3)]
    listed = [{"pos": list(map(Int, pos)), "state": Int(i), **({"nbt": data[0]} if data else {})}
              for i, (pos, _, *data) in enumerate(placed)]
    return {"DataVersion": Int(version), "size": size, "entities": [], "blocks": listed,
            "palette": [tag(state) for _, state, *_ in placed]}
