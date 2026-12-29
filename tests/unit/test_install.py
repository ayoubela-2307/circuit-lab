"""The installed copy holds what it needs, nothing of the game, and never destroys what is not its own."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import install
from redkit import source


def git(folder: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=trial", "-c", "user.email=trial@example.org", "-c", "core.autocrlf=false",
                    *args], cwd=folder, check=True, capture_output=True)


class Wanted(unittest.TestCase):
    """What this repository would install."""

    def test_copies_only_what_is_useful(self):
        listed = install.wanted()
        for path in listed:
            with self.subTest(path):
                self.assertNotRegex(path, r"\.gradle/|superpowers|^docs/images/|(^|/)build/|-sources\.jar|^out/")
                self.assertLess((ROOT / path).stat().st_size, 1_000_000)
        for path in ("scripts/redkit/lab.py", "scripts/redkit/data/blocks.json", "lab/gradlew.bat", "lab/build.gradle",
                     "lab/gradle/wrapper/gradle-wrapper.jar", "LICENSE", "docs/redkit.md", "references/signal.md", "tests/catalogue.py"):
            self.assertIn(path, listed)
        self.assertNotIn("tests/unit/test_install.py", listed)

    def test_links_of_the_guides(self):
        listed = set(install.wanted())
        for path in sorted(name for name in listed if name.endswith(".md")):
            text = (ROOT / path).read_text(encoding="utf-8")
            for link in re.findall(r"\]\((?!https?://|#)([^)#]+)", text):
                target = ((ROOT / path).parent / link).resolve()
                with self.subTest(path, link=link):
                    self.assertIn(target.relative_to(ROOT).as_posix(), listed)

    def test_the_kept_test_modules_are_self_sufficient(self):
        """A guide points to them: they must import nothing that stayed in the repository."""
        listed = set(install.wanted())
        for path in sorted(name for name in listed if name.startswith("tests/")):
            for name in re.findall(r"^(?:from|import) (\w+)", (ROOT / path).read_text(encoding="utf-8"), re.M):
                if (ROOT / "tests" / f"{name}.py").exists():
                    self.assertIn(f"tests/{name}.py", listed, path)


class Install(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # A single model repository, copied for each test: git is slow to start on Windows.
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(folder.cleanup)
        cls.model = Path(folder.name) / "model"
        for path in ("SKILL.md", "docs/old.md", "docs/redkit.md", "docs/superpowers/plan.md", "lab/build.gradle",
                     "tests/catalogue.py", "tests/unit/test_x.py", "install.py", ".gitignore"):
            (cls.model / path).parent.mkdir(parents=True, exist_ok=True)
            (cls.model / path).write_text(f"{path}, first version", encoding="utf-8")
        git(cls.model, "init", "-q", "--template=")
        git(cls.model, "add", "-A")
        git(cls.model, "commit", "-qm", "trial")

    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.root, self.dest = Path(folder.name) / "project", Path(folder.name) / "my skills é" / "redstone"
        shutil.copytree(self.model, self.root)

    def write(self, path: str, text: str) -> None:
        (self.root / path).write_text(text, encoding="utf-8")

    def commit(self) -> None:
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "trial")

    def install(self) -> list[str]:
        return install.install(self.dest, self.root)

    def present(self) -> list[str]:
        return sorted(path.relative_to(self.dest).as_posix() for path in self.dest.rglob("*") if path.is_file())

    def test_first_installation(self):
        listed = self.install()
        self.assertEqual(listed, ["SKILL.md", "docs/old.md", "docs/redkit.md", "lab/build.gradle", "tests/catalogue.py"])
        self.assertEqual(self.present(), sorted([*listed, "installed.json"]))
        record = json.loads((self.dest / "installed.json").read_text(encoding="utf-8"))
        self.assertEqual(Path(record["project"]), self.root)
        self.assertRegex(record["commit"], r"^[0-9a-f]{40}$")

    def test_update_keeps_the_cache(self):
        self.install()
        cache = self.dest / "lab" / ".gradle" / "x"
        cache.parent.mkdir()
        cache.write_text("thirteen minutes of work")
        self.write("SKILL.md", "second version")
        (self.root / "docs/old.md").unlink()
        self.commit()
        self.install()
        self.assertEqual(cache.read_text(), "thirteen minutes of work")
        self.assertEqual((self.dest / "SKILL.md").read_text(encoding="utf-8"), "second version")
        self.assertFalse((self.dest / "docs/old.md").exists())

    def test_refuses_a_foreign_folder(self):
        self.dest.mkdir(parents=True)
        (self.dest / "SKILL.md").write_text("someone else's skill")
        with self.assertRaisesRegex(install.Refused, "does not come from this project"):
            self.install()
        self.assertEqual(self.present(), ["SKILL.md"])
        self.assertEqual((self.dest / "SKILL.md").read_text(), "someone else's skill")

    def test_refuses_changed_files(self):
        self.install()
        (self.dest / "docs/redkit.md").write_text("a note by hand")
        self.write("SKILL.md", "second version")
        self.write("docs/new.md", "one more guide")
        self.commit()
        (self.dest / "docs/new.md").write_text("already there, written by another")
        with self.assertRaises(install.Refused) as refused:
            self.install()
        self.assertIn("docs/redkit.md", str(refused.exception))
        self.assertIn("docs/new.md", str(refused.exception))
        self.assertIn("first version", (self.dest / "SKILL.md").read_text(encoding="utf-8"))

    def test_resumes_an_interrupted_copy(self):
        self.install()
        self.write("SKILL.md", "second version")
        self.commit()
        # Copied, but the register had no time to follow.
        (self.dest / "SKILL.md").write_bytes((self.root / "SKILL.md").read_bytes())
        (self.dest / "docs/redkit.md").unlink()
        self.install()
        self.assertTrue((self.dest / "docs/redkit.md").exists())

    def test_refuses_an_uncommitted_repository(self):
        self.write("SKILL.md", "being written")
        with self.assertRaisesRegex(install.Refused, "SKILL.md"):
            self.install()
        self.assertFalse(self.dest.exists())


class SharedSources(unittest.TestCase):
    """Decompiling the game takes a quarter of an hour: the copy reads the project's."""

    def test_reads_the_code_of_the_project(self):
        with tempfile.TemporaryDirectory() as folder:
            copy, project = Path(folder) / "copy", Path(folder) / "project"
            jar = project / "lab/.gradle/loom-cache/minecraftMaven/net/minecraft/a" / source.MINECRAFT / "a-sources.jar"
            jar.parent.mkdir(parents=True)
            jar.write_bytes(b"")
            (copy / "lab").mkdir(parents=True)
            with patch.object(source.lab, "LAB_DIR", copy / "lab"):
                self.assertIsNone(source._find_jar())
                (copy / "installed.json").write_text(json.dumps({"project": str(project)}), encoding="utf-8")
                self.assertEqual(source._find_jar(), jar)
                (copy / "installed.json").write_text("damaged", encoding="utf-8")
                self.assertIsNone(source._find_jar())


if __name__ == "__main__":
    unittest.main()
