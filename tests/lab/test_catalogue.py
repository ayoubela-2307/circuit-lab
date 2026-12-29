"""The twenty schematics of the catalogue, from five archives and from 1.12 to 26.3, all tried at once."""
import sys
import unittest

from helpers import ROOT, out_dir

sys.path.insert(0, str(ROOT / "tests"))
import catalogue

from redkit import archives, blocks, library


def present() -> bool:
    try:
        return all(catalogue.described(module)[2].exists() for module in catalogue.FILES)
    except archives.ArchiveError:
        return False


@unittest.skipUnless(present(), "missing schematics: run python tests/catalogue.py")
class Twenty(unittest.TestCase):
    def test_a_resting_state_or_a_reason(self):
        out = out_dir(type(self))
        folder = out.parent / "library"
        items = catalogue.importable(list(catalogue.FILES), out)
        added = library.add(items, out, folder)
        self.assertEqual([module.name for module in added], list(catalogue.FILES))
        for module in added:
            with self.subTest(module.name):
                if module.circuit is None:
                    self.assertEqual(module.verdict, library.UNTESTABLE)
                    self.assertTrue(module.reason)
                else:
                    self.assertIsNone(module.verdict, module.reason)
                    self.assertIn(module.source.link, module.circuit.credit_line())
                    self.assertTrue((folder / "modules" / module.name / "plan.html").exists())
                    for block in module.circuit.blocks.values():
                        self.assertEqual(block.state, blocks.full(block.state))
                print(f"{module.name}: {module.circuit.size if module.circuit else module.reason} {module.notes}")


if __name__ == "__main__":
    unittest.main()
