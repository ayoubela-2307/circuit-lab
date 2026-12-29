"""The game's real converter, in a single launch, without a server."""
import sys
import unittest

from helpers import ROOT, out_dir

sys.path.insert(0, str(ROOT / "tests"))

import witnesses
from samples import structure

from redkit import convert, files, nbt
from redkit.nbt import Byte, Int, Short

CLICK = '{"text":"Click","clickEvent":{"action":"run_command","value":"/say hello"}}'
NAMED = {"Slot": Byte(0), "id": "minecraft:stick", "count": Int(1),
         "components": {"minecraft:custom_name": '"filter"'}}
OLD = {
    "1.12.2.nbt": structure(
        1343, ((0, 0, 0), "minecraft:unpowered_repeater[delay=2,facing=north,locked=false]"),
        ((1, 0, 0), "minecraft:hopper[enabled=true,facing=down]", {"id": "minecraft:hopper", "Items": [
            {"Slot": Byte(0), "id": "minecraft:wool", "Count": Byte(3), "Damage": Short(14)}]}),
        ((2, 0, 0), "minecraft:silver_shulker_box[facing=up]", {"id": "minecraft:shulker_box"})),
    "1.21.4.nbt": structure(4189, ((0, 0, 0), "minecraft:hopper[enabled=true,facing=down]",
                                   {"id": "minecraft:hopper", "Items": [NAMED]})),
    "1.20.4.nbt": structure(3700, ((0, 0, 0), "minecraft:oak_sign[rotation=4,waterlogged=false]", {
        "id": "minecraft:sign", "is_waxed": Byte(0),
        "front_text": {"messages": [CLICK, '"two"', '""', '""'], "color": "black", "has_glowing_text": Byte(0)},
        "back_text": {"messages": ['""'] * 4, "color": "black", "has_glowing_text": Byte(0)}})),
}


class ConvertByTheGame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = out_dir(cls)
        folder.mkdir()
        paths = []
        for name, root in OLD.items():
            paths.append(folder / name)
            paths[-1].write_bytes(nbt.dumps(root))
        broken = folder / "damagé.nbt"
        broken.write_bytes(paths[0].read_bytes()[:-30])
        paths.insert(1, broken)
        cls.witnesses = [path for path in map(witnesses.FOLDER.joinpath, witnesses.FILES) if path.exists()]
        cls.found = {one.path.name: one for one in convert.convert(paths + cls.witnesses, folder)}

    def circuit(self, name: str):
        self.assertIsNone(self.found[name].refusal)
        return self.found[name].circuit

    def test_blocks_and_items_of_1_12(self):
        blocks = self.circuit("1.12.2.nbt").blocks
        self.assertEqual(blocks[0, 0, 0].state, "minecraft:repeater[delay=2,facing=north,locked=false,powered=false]")
        items, = nbt.parse(blocks[1, 0, 0].nbt)["Items"]
        self.assertEqual((items["id"], items["count"]), ("minecraft:red_wool", 3))
        self.assertEqual(blocks[2, 0, 0].state, "minecraft:light_gray_shulker_box[facing=up]")
        self.assertRegex("\n".join(self.found["1.12.2.nbt"].notes), "1.13")

    def test_item_name_of_1_21_4(self):
        """Read without conversion, it would keep its quotes and the filter would no longer filter."""
        item, = nbt.parse(self.circuit("1.21.4.nbt").blocks[0, 0, 0].nbt)["Items"]
        self.assertEqual(item["components"]["minecraft:custom_name"], "filter")

    def test_command_of_an_old_sign(self):
        found = self.circuit("1.20.4.nbt").blocks[0, 0, 0].nbt
        self.assertNotRegex(found, "click|allow_op|/say")
        self.assertIn("Click", found)
        self.assertIn("two", found)
        self.assertIn("1 clickable command removed", self.found["1.20.4.nbt"].notes)

    def test_a_damaged_file_does_not_disturb_the_others(self):
        self.assertIsNone(self.found["damagé.nbt"].circuit)
        self.assertEqual([name for name, one in self.found.items() if one.refusal], ["damagé.nbt"])

    def test_the_real_schematics(self):
        if len(self.witnesses) < len(witnesses.FILES):
            self.skipTest("missing witnesses: run python tests/witnesses.py")
        for path in self.witnesses:
            with self.subTest(path.name):
                self.assertEqual(set(self.circuit(path.name).blocks), set(files.read(path).states))


if __name__ == "__main__":
    unittest.main()
