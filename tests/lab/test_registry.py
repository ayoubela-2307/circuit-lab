"""The blocks and rotations Python knows are those of the game, for each state of each block."""
import itertools
import unittest

from helpers import out_dir

from redkit import blocks, lab


def states(name: str, block: dict) -> list[str]:
    keys = sorted(block["properties"])
    if not keys:
        return [name]
    return [f"{name}[{','.join(map('='.join, zip(keys, values)))}]"
            for values in itertools.product(*(block["properties"][key] for key in keys))]


class Registry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.game = lab.registry(out_dir(cls))
        cls.rotated = cls.game.pop("rotated")

    def test_data_up_to_date(self):
        known = blocks.data()
        self.assertEqual((known["game_version"], known["data_version"]),
                         (self.game["game_version"], self.game["data_version"]))
        changed = [name for name in {**known["blocks"], **self.game["blocks"]}
                   if known["blocks"].get(name) != self.game["blocks"].get(name)]
        self.assertEqual(changed, [], "run again: python -m redkit.blocks")
        for key in blocks.LISTS:
            self.assertEqual(known[key], sorted(self.game[key]), "run again: python -m redkit.blocks")

    def test_walls(self):
        """What a door can be made of: what a piston moves alone, without anything else happening."""
        walls = {name.removeprefix("minecraft:") for name in self.game["walls"]}
        self.assertLess({"smooth_stone", "oak_planks", "oak_log", "white_concrete", "deepslate", "copper_block"}, walls)
        refused = {"obsidian", "bedrock", "reinforced_deepslate", "chest", "barrel", "white_glazed_terracotta", "sand",
                   "white_concrete_powder", "suspicious_sand", "slime_block", "honey_block", "redstone_block", "observer",
                   "target", "tnt", "redstone_lamp", "note_block", "waxed_copper_bulb", "redstone_ore", "glass", "ice",
                   "oak_leaves", "oak_slab", "carved_pumpkin", "melon", "moving_piston", "piston", "sticky_piston", "air"}
        self.assertEqual(refused & walls, set())
        self.assertLessEqual(refused, {name.removeprefix("minecraft:") for name in self.game["blocks"]})

    def test_behaviours(self):
        """What it takes to follow a piston and a wire without launching the game."""
        found = {key: {name.removeprefix("minecraft:") for name in self.game[key]} for key in blocks.LISTS}
        stays = {"obsidian", "bedrock", "chest", "hopper", "dispenser", "piston_head", "redstone_wire", "repeater", "lever",
                 "redstone_torch", "air", "cave_air"}
        moves = {"stone", "glass", "slime_block", "honey_block", "observer", "redstone_lamp", "redstone_block", "piston",
                 "sticky_piston", "target", "white_glazed_terracotta"}
        self.assertEqual((stays - found["fixed"], moves & found["fixed"]), (set(), set()))
        pulls = {"redstone_wire", "repeater", "comparator", "observer", "lever", "stone_button", "redstone_torch",
                 "redstone_block", "target", "daylight_detector", "trapped_chest", "oak_pressure_plate"}
        self.assertEqual((pulls - found["sources"], {"stone", "piston", "redstone_lamp", "air"} & found["sources"]),
                         (set(), set()))
        # Slime lets light through, but it is a full cube: power goes through it. Not honey, which is narrower.
        conducts = {"stone", "redstone_lamp", "target", "dispenser", "note_block", "slime_block"}
        self.assertLess(conducts | found["walls"], found["conductors"])
        self.assertEqual({"glass", "piston", "oak_slab", "observer", "redstone_block", "honey_block", "air"}
                         & found["conductors"], set())

    def test_rotations(self):
        every = [state for name, block in self.game["blocks"].items() for state in states(name, block)]
        # Without this bound, an empty export would pass the test.
        self.assertGreater(len(every), 25000)
        self.assertGreater(len(self.rotated["90"]), 5000)
        wrong = [(state, degrees, blocks.rotated(state, degrees), self.rotated[str(degrees)].get(state, state))
                 for degrees in (90, 180, 270) for state in every
                 if blocks.rotated(state, degrees) != self.rotated[str(degrees)].get(state, state)]
        names = sorted({state.split("[")[0] for state, *_ in wrong})
        self.assertEqual(wrong[:5], [], f"{len(wrong)} differences on {names}")


if __name__ == "__main__":
    unittest.main()
