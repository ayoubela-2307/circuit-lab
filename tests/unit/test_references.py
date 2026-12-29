"""The rule guides: short, and each rule points to its trial in game, or says it has none."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.append(str(ROOT / "tests"))

from rules import RULES

CARDS = ("signal", "ticks", "pistons", "comparators", "observers", "hoppers", "faults")


def lines(name: str) -> list[str]:
    return (ROOT / "references" / f"{name}.md").read_text(encoding="utf-8").splitlines()


class References(unittest.TestCase):
    def test_each_rule_has_its_trial(self):
        cited = set()
        for name in CARDS:
            rules = [line for line in lines(name) if line.startswith("- ")]
            with self.subTest(name):
                self.assertGreater(len(rules), 1)
                for rule in rules:
                    proof = re.search(r"\[trial: ([^]]+)\]$", rule)
                    self.assertTrue(proof or rule.endswith("Not proven in game."), rule)
                    cited |= set(proof[1].split(", ")) if proof else set()
        self.assertEqual(cited, set(RULES))

    def test_short_guides(self):
        for name in CARDS:
            with self.subTest(name):
                self.assertLessEqual(len(lines(name)), 80)

    def test_classes_already_checked(self):
        """A guide names the classes to read. The lab checks that those of classes.md exist."""
        known = set(re.findall(r"^\| [^|]+ \| `(\w+)`", "\n".join(lines("classes")), re.M))
        for name in CARDS:
            with self.subTest(name):
                named = set(re.findall(r"`([A-Z]\w+)`", "\n".join(lines(name))))
                self.assertTrue(named)
                self.assertEqual(named - known, set())


if __name__ == "__main__":
    unittest.main()
