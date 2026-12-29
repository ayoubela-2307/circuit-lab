"""Public schematics, written by other tools than ours and downloaded by ``tests/witnesses.py``."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

import witnesses
from redkit import blocks, files
from redkit.files import FileError

SIDES = {"north": (0, 0, -1), "south": (0, 0, 1), "west": (-1, 0, 0), "east": (1, 0, 0)}
ON_THE_GROUND = {"redstone_wire", "repeater", "comparator", "redstone_torch"}


@unittest.skipUnless(all((witnesses.FOLDER / name).exists() for name in witnesses.FILES),
                     "missing witnesses: run python tests/witnesses.py")
class Witnesses(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raws = {name: files.read(witnesses.FOLDER / name) for name in witnesses.FILES}

    def test_what_the_file_states(self):
        for name, raw in self.raws.items():
            with self.subTest(name):
                self.assertGreater(len(raw.states), 10)
                self.assertEqual(raw.size, raw.declared["size"])
                if name.endswith(".litematic"):
                    self.assertEqual(len(raw.states), raw.declared["blocks"])

    def test_each_content_falls_on_a_block_of_its_type(self):
        entities = {name: spec["entity"] for name, spec in blocks.data()["blocks"].items()}
        for name, raw in self.raws.items():
            with self.subTest(name):
                self.assertTrue(raw.contents)
                for pos, (kind, _) in raw.contents.items():
                    found = entities[raw.states[pos].split("[")[0]]
                    self.assertIn(found, (kind, found) if kind is None and found else (kind,), (pos, raw.states[pos]))

    def test_each_component_has_its_support(self):
        """A reversed axis would leave wires and wall torches in the void."""
        for name, raw in self.raws.items():
            floating = []
            for (x, y, z), state in raw.states.items():
                block, props = blocks.split(state)
                block = block.removeprefix("minecraft:")
                if block in ON_THE_GROUND and (x, y - 1, z) not in raw.states:
                    floating.append((x, y, z))
                if block == "redstone_wall_torch":
                    dx, _, dz = SIDES[props["facing"]]
                    if (x - dx, y, z - dz) not in raw.states:
                        floating.append((x, y, z))
            with self.subTest(name):
                # This file really has 16 repeaters placed on nothing, all at the same height.
                expected = 16 if name == "OTHERARITH001_coslut.schem" else 0
                self.assertEqual((len(floating), len({y for _, y, _ in floating})), (expected, min(expected, 1)), floating)

    def test_another_version_is_not_guessed(self):
        for name, raw in self.raws.items():
            with self.subTest(name), self.assertRaises(FileError) as caught:
                files.load(witnesses.FOLDER / name)
            self.assertIn(str(raw.data_version), str(caught.exception))


if __name__ == "__main__":
    unittest.main()
