import io
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from redkit import disk, source

DOOR = '''package a.b;

/** A door { with a brace. */
public class Door extends Block {
    private static final String TEXT = "open(}";

    public Door(int size) {
        this.open(size);
    }

    /** Opens. */
    @Override
    public void open(int size) {
        if (size > 1) { // }
            log("}" + '}');
        }
    }

    protected <T extends Comparable<T>> boolean open(
            T value, String name) throws Exception {
        return open(2) || new Helper().open(name);
    }

    abstract int width();

    record Hinge(int x) {
        int side() {
            return x;
        }
    }
}
'''


class Source(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.jar = Path(tmp.name) / "sources.jar"
        with zipfile.ZipFile(self.jar, "w") as jar:
            jar.writestr("a/b/Door.java", DOOR)
            jar.writestr("a/c/Lamp.java", "package a.c;\nclass Lamp {\n    void lit() {\n    }\n}\n")
            jar.writestr("a/d/Lamp.java", "package a.d;\nclass Lamp {\n}\n")

    def test_overloaded_method_in_full(self):
        text = source.show(self.jar, "Door", "open")
        self.assertIn("/** Opens. */\n    @Override\n    public void open(int size) {", text)
        self.assertIn("""log("}" + '}');\n        }\n    }""", text)
        self.assertIn("return open(2) || new Helper().open(name);\n    }", text)
        self.assertNotIn("this.open(size)", text)
        self.assertNotIn("width", text)

    def test_constructor_abstract_and_inner_class(self):
        self.assertIn("this.open(size);", source.show(self.jar, "Door", "Door"))
        self.assertEqual(source.show(self.jar, "Door", "width").strip(), "abstract int width();")
        self.assertIn("return x;", source.show(self.jar, "Door", "side"))

    def test_list_of_signatures(self):
        self.assertEqual(source.show(self.jar, "Door").splitlines(), [
            "public Door(int size)", "public void open(int size)",
            "protected <T extends Comparable<T>> boolean open( T value, String name) throws Exception",
            "abstract int width()", "int side()"])

    def test_ambiguous_name(self):
        with self.assertRaisesRegex(source.NotFound, r"a\.c\.Lamp, a\.d\.Lamp"):
            source.show(self.jar, "Lamp")
        self.assertIn("lit()", source.show(self.jar, "a.c.Lamp"))

    def test_missing_name(self):
        with self.assertRaisesRegex(source.NotFound, "open"):
            source.show(self.jar, "Door", "opne")
        with self.assertRaisesRegex(source.NotFound, r"a\.b\.Door"):
            source.show(self.jar, "Dor")

    def test_no_decompiling_without_room(self):
        with patch.object(source, "_labs", return_value=[self.jar.parent / "missing"]), \
                patch.object(disk, "require_free", side_effect=disk.DiskFull("full")) as check, \
                patch.object(source.subprocess, "run") as run:
            with self.assertRaises(disk.DiskFull):
                source.ensure()
        self.assertEqual(check.call_args.args[1], 3)
        run.assert_not_called()

    def test_command_line(self):
        shown = io.StringIO()
        with patch.object(source, "ensure", return_value=self.jar), redirect_stdout(shown):
            self.assertEqual(source.main(["Door", "width"]), 0)
            self.assertEqual(source.main(["Dor"]), 1)
        self.assertIn("abstract int width();", shown.getvalue())


if __name__ == "__main__":
    unittest.main()
