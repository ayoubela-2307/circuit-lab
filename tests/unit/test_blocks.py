import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from redkit import blocks
from redkit.blocks import BlockError


class Full(unittest.TestCase):
    def test_completed_with_default_values(self):
        lever = "minecraft:lever[face=floor,facing=north,powered=false]"
        self.assertEqual(blocks.full("lever[face=floor]"), lever)
        self.assertEqual(blocks.full("minecraft:lever[powered=false, face=floor]"), lever)
        self.assertEqual(blocks.full(lever), lever)

    def test_without_properties(self):
        self.assertEqual(blocks.full("stone"), "minecraft:stone")
        self.assertEqual(blocks.full("minecraft:stone[]"), "minecraft:stone")

    def assert_refused(self, state, *cited):
        with self.assertRaises(BlockError) as caught:
            blocks.full(state)
        for text in cited:
            self.assertIn(text, str(caught.exception))

    def test_unknown_block(self):
        self.assert_refused("minecraft:levver", "minecraft:levver", "minecraft:lever")

    def test_unknown_property(self):
        self.assert_refused("minecraft:lever[power=1]", "power", "face, facing, powered")

    def test_unknown_value(self):
        self.assert_refused("minecraft:lever[face=ground]", "ground", "floor, wall, ceiling")

    def test_unreadable_state(self):
        for state in ("", "Lever", "lever[face=floor", "lever[face]", "lever[face=floor,face=wall]", "lever{a:1}",
                      "mod:lever"):
            with self.subTest(state):
                self.assert_refused(state)


class Rotated(unittest.TestCase):
    def test_a_quarter_turn(self):
        for state, expected in (
                ("repeater[facing=north]", "facing=east"),
                ("hopper[facing=down]", "facing=down"),
                ("rail[shape=ascending_east]", "shape=ascending_south"),
                ("rail[shape=east_west]", "shape=north_south"),
                ("rail[shape=south_east]", "shape=south_west"),
                ("oak_stairs[facing=west,shape=inner_left]", "facing=north,half=bottom,shape=inner_left"),
                ("crafter[orientation=north_up]", "orientation=east_up"),
                ("crafter[orientation=up_north]", "orientation=up_east"),
                ("oak_sign[rotation=14]", "rotation=2"),
                ("oak_log[axis=x]", "axis=z"),
                ("oak_log[axis=y]", "axis=y"),
                ("redstone_wire[north=up,east=side]", "east=up,north=none,power=0,south=side,west=none"),
                ("fire[north=true]", "east=false,north=true")):
            with self.subTest(state):
                self.assertIn(expected, blocks.rotated(state, 90))

    def test_full_turn(self):
        state = blocks.full("redstone_wire[north=up,east=side,power=7]")
        self.assertEqual(blocks.rotated(blocks.rotated(state, 270), 90), state)
        self.assertEqual(blocks.rotated(blocks.rotated(state, 180), 180), state)
        self.assertEqual(blocks.rotated(state, 0), state)

    def test_impossible_angle(self):
        with self.assertRaises(ValueError):
            blocks.rotated("lever", 45)


class Lookup(unittest.TestCase):
    def test_contents_and_item(self):
        self.assertEqual(blocks.entity("hopper"), "minecraft:hopper")
        self.assertEqual(blocks.entity("oak_sign[rotation=3]"), "minecraft:sign")
        self.assertIsNone(blocks.entity("stone"))
        self.assertEqual(blocks.item("redstone_wire[power=3]"), "minecraft:redstone")
        self.assertEqual(blocks.item("redstone_wall_torch"), "minecraft:redstone_torch")
        self.assertIsNone(blocks.item("water"))

    def test_version(self):
        self.assertEqual(blocks.data()["game_version"], "26.4.1")
        self.assertEqual(blocks.data()["data_version"], 5141)


if __name__ == "__main__":
    unittest.main()
