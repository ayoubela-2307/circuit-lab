"""The adder, register and display from the archives: each alone, then two by two, then all three."""
import shutil
import sys
import unittest

from helpers import ROOT, out_dir

sys.path.append(str(ROOT / "tests"))
import chain

from redkit import calc, lab, library, robust
from redkit.circuit import near, settle_all

CUT = 3  # The bit of the line cut on purpose.


def present() -> bool:
    try:
        ready = {module.name for module in library.modules() if module.verdict == library.VALID}
    except library.LibraryError:
        return False
    return ready >= set(chain.ORIGINALS.values())


@unittest.skipUnless(present(), "modules missing from the library: run python tests/catalogue.py")
class Chain(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out, cls.tried = out_dir(cls), calc.values([8, 8])
        # A copy: the trial does not touch the user's library.
        cls.folder = out.parent / "library"
        for name in chain.ORIGINALS.values():
            shutil.copytree(library.LIBRARY / "modules" / name, cls.folder / "modules" / name)
        chain.prepare(out, cls.folder)
        cls.whole = chain.assembled(folder=cls.folder)
        broken = cls.whole.moved(0, 0, 0)
        broken.remove(near(broken.ports.pop(f"reg.q{CUT}").pos, "east"))
        table = chain.table(cls.tried).scenario
        listed = {"memory": (chain.assembled(("add", "reg"), cls.folder), chain.stored(cls.tried).scenario),
                  "screen": (chain.assembled(("reg", "disp"), cls.folder), chain.displayed((0, 1, 85, 170, 255)).scenario),
                  "chain": (cls.whole, table), "cut": (broken, table)}
        cases = {name: {"id": name, "circuit": found.to_json(), "scenario": scenario} for (name, (_, scenario)), found
                 in zip(listed.items(), settle_all([circuit for circuit, _ in listed.values()], out))}
        cls.groups = {name: robust.variants(case, chain.SPAM) if name == "chain" else [case]
                      for name, case in cases.items()}
        found = lab.run_cases([one for group in cls.groups.values() for one in group], out, timeout_s=3600)["cases"]
        cls.results = {result["id"]: result for result in found}

    def judge(self, name: str) -> None:
        for one in self.groups[name]:
            with self.subTest(one["id"]):
                result = self.results[one["id"]]
                self.assertTrue(result["ok"], result["failure"])

    def test_adapted_modules(self):
        """Checked alone by ``prepare``, with their author and what changed."""
        for name, changes in chain.CHANGES.items():
            with self.subTest(name):
                original = library.load(chain.ORIGINALS[name], folder=self.folder)
                credit, = library.load(name, folder=self.folder).credits
                self.assertEqual(credit, f"{original.credits[0]}, modified: {changes}")
                self.assertIn(credit, self.whole.credits)
        tall = library.load(chain.ORIGINALS[chain.ADDER], folder=self.folder).size[1]
        self.assertLessEqual(library.load(chain.ADDER, folder=self.folder).size[1], (tall + 1) // 2)

    def test_each_sum_stays_in_memory(self):
        self.judge("memory")

    def test_the_screen_reads_the_memory(self):
        self.judge("screen")

    def test_each_sum_can_be_read(self):
        self.judge("chain")

    def test_a_cut_line(self):
        failure, period = self.results["cut"]["failure"], chain.READ + chain.HOLD + 1
        first = next(n for n, (a, b) in enumerate(self.tried.listed) if a + b >> CUT & 1)
        self.assertEqual((failure["kind"], failure["tick"]), ("expect", 5 + first * period + chain.READ))


if __name__ == "__main__":
    unittest.main()
