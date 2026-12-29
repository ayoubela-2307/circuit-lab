"""A module from an archive, from the downloaded file to the reusable circuit, with the real game."""
import shutil
import sys
import unittest

from helpers import ROOT, out_dir
from test_shake import flip_flop

sys.path.insert(0, str(ROOT / "tests"))
import witnesses

from redkit import blocks, convert, library
from redkit.archives import Attachment, Entry
from redkit.circuit import Circuit

LATCH = witnesses.FOLDER / "LFF003_hex_d_latch.schem"
# The input comparator reads the cell in front of it; the output wire gives the strength kept.
PORTS = {"data": ((1, 1, 2), "north"), "store": ((0, 2, 0), None), "out": ((1, 1, 4), "south")}


def kept(at: int, power: int, until: int | None = None) -> dict:
    return {"at": at, **({"until": until} if until else {}), "expect": "state", "port": "out",
            "props": {"power": str(power)}}


def scenario(middle: int) -> dict:
    """Keeps a medium strength, then 15, then 0. A half-charged anchor gives 7 to a comparator."""
    source, press = {"port": "front of data"}, {"do": "press", "port": "store"}
    return {"max_ticks": 260, "steps": [
        kept(0, 0), {"at": 5, "do": "set", **source, "state": "respawn_anchor[charges=2]"}, kept(5, 0, until=9),
        {"at": 10, **press}, kept(60, middle), {"at": 61, "do": "remove", **source}, kept(62, middle, until=84),
        {"at": 85, "do": "set", **source, "state": "redstone_block"}, kept(86, middle, until=89),
        {"at": 90, **press}, kept(140, 15), {"at": 141, "do": "remove", **source}, kept(142, 15, until=164),
        {"at": 165, **press}, kept(215, 0), {"at": 215, "by": 240, "expect": "rest"}]}


@unittest.skipUnless(LATCH.exists(), "missing witnesses: run python tests/witnesses.py")
class FromFileToModule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = out_dir(cls)
        cls.folder = cls.out.parent / "library"
        file = Attachment(LATCH.name, f"attachments/{LATCH.name}", "", LATCH.stat().st_size, "1.21.8", (3, 3, 5))
        entry = Entry("logical-redstone", "mattbatwings/Logical-Redstone-Archive", "LFF003", "Hex Data (D) Latch",
                      "latches-flipflops", "Archive/LFF_latches-flipflops/LFF003", "HEAD", "", [], [], {}, None, [file], [])
        one, = convert.convert([LATCH], cls.out)
        origin = library.source(entry, file)
        pushed = convert.Imported(LATCH, Circuit.from_json(flip_flop()["circuit"]))
        cls.added, cls.pushed = library.add({"toggle-d": (one, origin), "pushed-block": (pushed, origin)}, cls.out,
                                            cls.folder)
        shutil.copytree(cls.folder, cls.folder.with_name("copy"))

    def listed(self, folder) -> library.Module:
        """By its name: the order of the list depends on it."""
        module, = (one for one in library.modules(folder) if one.name == "toggle-d")
        return module

    def test_validated_then_reusable(self):
        self.assertIsNone(self.added.verdict, self.added.reason)
        report = library.verify("toggle-d", PORTS, scenario(7), self.out, folder=self.folder,
                                spam={"port": "store", "do": "press", "wait": 60})
        self.assertTrue(report.ok, report.summary())
        module = self.listed(self.folder)
        self.assertEqual((module.verdict, module.game_version), ("validated", blocks.data()["game_version"]))
        circuit = library.load("toggle-d", folder=self.folder)
        self.assertEqual(circuit.ports["data"].side, "north")
        self.assertIn("Hex Data (D) Latch (logical-redstone/LFF003)", circuit.credit_line())
        self.assertIn("https://github.com/mattbatwings/", circuit.credit_line())
        print(f"\n{report.summary()}")

    def test_import_without_setting_off_an_observer(self):
        self.assertEqual(self.pushed.notes, [])

    def test_scenario_off_by_one(self):
        """Without a verdict: the mistake may come from the scenario, and here it does."""
        copy = self.folder.with_name("copy")
        report = library.verify("toggle-d", PORTS, scenario(8), self.out, cycles=0, folder=copy)
        self.assertFalse(report.ok)
        self.assertEqual({(failure["kind"], failure["expected"]) for failure in report.failures.values()},
                         {("expect", "power=8")})
        with self.assertRaises(library.LibraryError):
            library.load("toggle-d", folder=copy)
        self.assertIsNone(self.listed(copy).verdict)


if __name__ == "__main__":
    unittest.main()
