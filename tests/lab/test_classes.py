import re
import unittest

from helpers import ROOT

from redkit import source


class Classes(unittest.TestCase):
    def test_quoted_names_exist(self):
        jar = source._find_jar()
        if jar is None:
            self.skipTest("game not decompiled")
        rows = [line for line in (ROOT / "references" / "classes.md").read_text(encoding="utf-8").splitlines()
                if line.startswith("| ") and "`" in line]
        self.assertGreater(len(rows), 15)
        for row in rows:
            name, *methods = re.findall(r"`(\w+)`", row)
            for method in methods:
                with self.subTest(f"{name}.{method}"):
                    self.assertTrue(source.show(jar, name, method))


if __name__ == "__main__":
    unittest.main()
