"""SKILL.md loads, stays within its size, and only quotes what exists in the installed copy."""
import importlib
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import install

MODULES = "|".join(sorted(path.stem for path in (ROOT / "scripts" / "redkit").glob("[a-z]*.py")))


class Skill(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = (ROOT / "SKILL.md").read_bytes()
        cls.text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        head = re.match(r"---\n(.*?)\n---\n", cls.text, re.S)
        cls.head = dict(line.split(": ", 1) for line in head[1].splitlines()) if head else {}

    def test_header(self):
        self.assertEqual(list(self.head), ["name", "description"])
        self.assertEqual(self.head["name"], "redstone")
        self.assertRegex(self.head["description"], r"^Use when ")
        self.assertLessEqual(len(self.head["description"]), 500)
        # Without quotes, YAML would read “: ” as one more key.
        self.assertNotIn(": ", self.head["description"])

    def test_size(self):
        self.assertLess(len(self.data), 20_000)

    def test_links(self):
        installed = set(install.wanted())
        self.assertIn("SKILL.md", installed)
        links = re.findall(r"\]\((?!https?://)([^)#]+)(?:#([^)]+))?\)", self.text)
        self.assertTrue(links)
        for path, anchor in links:
            with self.subTest(path, anchor=anchor):
                self.assertIn(path, installed)
                if anchor:
                    titles = re.findall(r"^#+ (.+)$", (ROOT / path).read_text(encoding="utf-8"), re.M)
                    self.assertIn(anchor, [re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-") for title in titles])

    def test_what_is_quoted_exists(self):
        cited = set(re.findall(rf"\b({MODULES})\.([A-Za-z_]\w*)", self.text))
        cited = {(module, name) for module, name in cited if name not in ("py", "md")}
        self.assertTrue(cited)
        for module, name in sorted(cited):
            with self.subTest(f"{module}.{name}"):
                found = importlib.import_module(f"redkit.{module}")
                # In an example, “circuit” is also the name of a Circuit: the quoted method must exist.
                self.assertTrue(hasattr(found, name) or module == "circuit" and hasattr(found.Circuit, name))

    def test_the_examples_compile(self):
        for number, code in enumerate(re.findall(r"```python\n(.*?)```", self.text, re.S)):
            with self.subTest(number):
                compile(code, f"example {number}", "exec")


class Publishable(unittest.TestCase):
    def test_nothing_personal(self):
        """The project is meant for others: no address, no path of the PC it was written on."""
        listed = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True, encoding="utf-8").stdout
        for path in filter(None, listed.split("\0")):
            text = (ROOT / path).read_bytes().decode("utf-8", errors="ignore")
            with self.subTest(path):
                self.assertNotRegex(text, r"[\w.+-]+@(?!example\.)[\w-]+\.(com|net|fr|org)\b")
                self.assertNotRegex(text, r"(?i)C:[\\/]+(Dev|Users)[\\/]+\w")


if __name__ == "__main__":
    unittest.main()
