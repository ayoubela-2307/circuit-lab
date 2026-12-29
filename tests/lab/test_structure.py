"""The game itself loads the ``.nbt`` written by redkit: reading back its own file would prove nothing."""
import sys
import unittest

from helpers import ROOT, out_dir
from test_broken import FILTER_SCENARIO
from test_contents import item_filter

# At the end: modules of the two folders share names.
sys.path.append(str(ROOT / "tests" / "unit"))
from test_files import painful_chest

from redkit import files, lab, nbt
from redkit.circuit import Circuit
from redkit.nbt import Int

HOPPER = (0, 3, 0)
CHEST_CHECK = {"max_ticks": 20, "steps": [
    {"at": 0, "expect": "state", "port": "chest", "props": {"facing": "east"}}]}


def old_palette(root: dict) -> None:
    root["palette"] = [{"Name": tag["id"], "Properties": tag.get("properties", {})} for tag in root["palette"]]


def fewer_stones(root: dict) -> None:
    held, = [block["nbt"] for block in root["blocks"] if tuple(block["pos"]) == HOPPER]
    held["Items"][0]["count"] = Int(40)


def weaker_comparator(root: dict) -> None:
    held, = [block["nbt"] for block in root["blocks"] if "OutputSignal" in block.get("nbt", {})]
    held["OutputSignal"] = Int(held["OutputSignal"] + 1)


def extra_stone(root: dict) -> None:
    stone = [tag["id"] for tag in root["palette"]].index("minecraft:stone")
    cell, = [block for block in root["blocks"] if tuple(block["pos"]) == (4, 0, 0)]
    cell["state"] = Int(stone)


def too_large(root: dict) -> None:
    root["size"][0] = Int(root["size"][0] + 1)


class Structure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = out_dir(cls)
        found = {c["id"]: c for c in lab.run_cases([
            {"id": "filter", "circuit": item_filter()["circuit"], "settle": True},
            {"id": "chest", "circuit": painful_chest().to_json(), "settle": True}], out)["cases"]}
        ports = {"filter": item_filter()["circuit"]["ports"], "chest": {"chest": [0, 0, 0]}}
        cls.settled = {name: {**c["settled"], "ports": ports[name]} for name, c in found.items()}
        folder = out.parent / "files to place"
        folder.mkdir()
        cases = []

        def add(new_id, name, scenario, change=None, **more):
            path = folder / f"{new_id}.nbt"
            files.save(Circuit.from_json(cls.settled[name]), path)
            if change:
                root = nbt.loads(path.read_bytes())
                change(root)
                path.write_bytes(nbt.dumps(root))
            cases.append({"id": new_id, "circuit": cls.settled[name], "scenario": scenario, "structure": str(path), **more})

        scenario = FILTER_SCENARIO
        add("filter", "filter", scenario)
        add("chest", "chest", CHEST_CHECK)
        for new_id, change in (("old-palette", old_palette), ("forty", fewer_stones),
                               ("comparator", weaker_comparator), ("extra-stone", extra_stone),
                               ("too-large", too_large)):
            add(new_id, "filter", scenario, change)
        add("turned", "filter", scenario, placement={"rotation": 90, "chunk": [2, 2]})
        add("missing", "filter", scenario)
        (folder / "missing.nbt").unlink()
        add("damaged", "filter", scenario)
        (folder / "damaged.nbt").write_bytes(b"not NBT")
        add("relative", "filter", scenario)
        cases[-1]["structure"] = "relative.nbt"
        cls.cases = {c["id"]: c for c in lab.run_cases(cases, out)["cases"]}

    def assert_failure(self, name, kind, pos=None, expected="", actual=""):
        c = self.cases[name]
        self.assertFalse(c["ok"], c)
        self.assertEqual((c["failure"]["kind"], c["failure"]["pos"]), (kind, pos and list(pos)), c)
        self.assertIn(expected, c["failure"]["expected"])
        self.assertIn(actual, c["failure"]["actual"])

    def test_the_filter_placed_by_the_game_works(self):
        self.assertTrue(self.cases["filter"]["ok"], self.cases["filter"])

    def test_awkward_contents_arrive_intact(self):
        self.assertTrue(self.cases["chest"]["ok"], self.cases["chest"])

    def test_file_the_game_reads_as_empty(self):
        self.assert_failure("old-palette", "structure", (0, 0, 0), "minecraft:stone", "minecraft:air")

    def test_different_contents(self):
        self.assert_failure("forty", "structure", HOPPER, "slot 0: 41", "slot 0: 40")
        self.assert_failure("comparator", "structure", (1, 3, 0), "OutputSignal", "OutputSignal")

    def test_extra_block(self):
        self.assert_failure("extra-stone", "structure", (4, 0, 0), "minecraft:air", "minecraft:stone")

    def test_what_cannot_be_placed(self):
        for name, expected, actual in (("too-large", "5, 4, 1", "6, 4, 1"), ("turned", "", "rotation"),
                                       ("missing", "the game can read", "missing.nbt"), ("damaged", "the game can read", "GZIP"),
                                       ("relative", "", "absolute")):
            with self.subTest(name):
                self.assert_failure(name, "invalid", None, expected, actual)

    def test_text_of_contents_identical_to_the_game_s(self):
        texts = [block["nbt"] for circuit in self.settled.values() for block in circuit["blocks"] if "nbt" in block]
        self.assertGreater(len(texts), 4)
        for text in texts:
            self.assertEqual(nbt.text(nbt.parse(text)), text)


if __name__ == "__main__":
    unittest.main()
