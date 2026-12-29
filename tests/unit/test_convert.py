"""The conversion, without Java: a fake converter takes the place of the game."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

from samples import structure

from redkit import convert, files, lab, library, nbt, view
from redkit.circuit import Circuit
from redkit.nbt import Byte, Int

STONE, HOPPER = "minecraft:stone", "minecraft:hopper[enabled=true,facing=down]"
CLICK = {"text": "Open", "click_event": {"action": "run_command", "command": "/op me"}}
SIGN = {"id": "minecraft:sign", "allow_op_features": Byte(1),
        "front_text": {"messages": [CLICK, "two", "", ""], "color": "black"}}
BOOK = {"id": "minecraft:lectern", "Book": {"id": "minecraft:written_book", "count": Int(1), "components": {
    "minecraft:written_book_content": {"title": "Notice", "author": "me", "pages": [{"raw": CLICK}]}}}}


class Convert(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.sent = {}
        patcher = patch.object(lab, "LOCK_PATH", self.folder / "lab.lock")
        patcher.start()
        self.addCleanup(patcher.stop)

    def file(self, version: int, *placed: tuple, name: str = "old.nbt") -> Path:
        path = self.folder / name
        path.write_bytes(nbt.dumps(structure(version, *placed)))
        return path

    def game(self, change=lambda root: None, code: int = 0, skipped=(), errors=()):
        """Does as the game: same structure, in 5141, palette renamed. Keeps what it received."""
        def gradle(task, env, log, timeout_s):
            self.assertEqual(task, "convert")
            work = Path(env["ORG_GRADLE_PROJECT_job"])
            for path in (work / "before").iterdir():
                root = self.sent[path.name] = nbt.loads(path.read_bytes())
                if path.stem in errors:
                    (work / "after" / f"{path.stem}.error").write_text("java.lang.Oups: too old", encoding="utf-8")
                if path.stem in (*skipped, *errors):
                    continue
                root = {**root, "DataVersion": Int(5141), "palette": [
                    {"id": tag.get("Name", tag.get("id")), "properties": tag.get("Properties", tag.get("properties", {}))}
                    for tag in root["palette"]]}
                change(root)
                (work / "after" / path.name).write_bytes(nbt.dumps(root))
            log.write_text("log", encoding="utf-8")
            return code
        return patch.object(lab, "gradle", side_effect=gradle)

    def one(self, path: Path, game=None, **options) -> convert.Imported:
        with game or self.game():
            found, = convert.convert([path], self.folder / "out", **options)
        self.assertEqual(found.path, path)
        self.assertEqual(found.circuit is None, found.refusal is not None)
        return found

    def test_gradle_uses_the_same_folders(self):
        """The fake converter of these tests would not notice."""
        task = (ROOT / "lab" / "build.gradle").read_text(encoding="utf-8").partition('tasks.register("convert"')[2]
        self.assertEqual(re.findall(r"property\('job'\)}/(\w+)", task), ["before", "after"])

    def test_palette_depends_on_the_version(self):
        """The converter only reads the writing of the stated version."""
        for version, name, properties in ((4189, "Name", "Properties"), (5005, "Name", "Properties"),
                                          (5006, "id", "properties")):
            with self.subTest(version):
                found = self.one(self.file(version, ((1, 0, 2), HOPPER, {"id": "minecraft:hopper", "Items": []})))
                sent = self.sent["0.nbt"]
                self.assertEqual(sent["DataVersion"], version)
                self.assertEqual(sent["palette"], [{name: "minecraft:hopper",
                                                    properties: {"enabled": "true", "facing": "down"}}])
                self.assertEqual(sent["blocks"][0]["nbt"], {"id": "minecraft:hopper", "Items": []})
                self.assertEqual((found.data_version, found.circuit.blocks[1, 0, 2].state), (version, HOPPER))

    def test_contents_without_a_stated_type(self):
        """Without its type, the game would leave the contents in the old writing."""
        self.one(self.file(4189, ((0, 0, 0), HOPPER, {"Items": []}), ((1, 0, 0), STONE)))
        self.assertEqual(self.sent["0.nbt"]["blocks"][0]["nbt"], {"id": "minecraft:hopper", "Items": []})

    def test_contents_without_a_type_on_a_block_of_old(self):
        found = self.one(self.file(1343, ((0, 0, 0), "minecraft:silver_shulker_box", {"Items": []})),
                         self.game(lambda root: root["palette"][0].update(id="minecraft:light_gray_shulker_box")))
        self.assertRegex("\n".join(found.notes), r"\(0, 0, 0\).*without a type")

    def test_hidden_commands_removed(self):
        path = self.file(5141, ((0, 0, 0), "minecraft:oak_sign", SIGN), ((1, 0, 0), "minecraft:lectern", BOOK))
        found = self.one(path)
        contents = [found.circuit.blocks[x, 0, 0].nbt for x in (0, 1)]
        for content in contents:
            self.assertNotRegex(content, "click_event|allow_op_features|/op")
            self.assertIn("Open", content)
        self.assertIn("two", contents[0])
        self.assertIn("2 clickable commands removed", found.notes)

    def test_nothing_to_remove_is_not_reported(self):
        sign = {key: value for key, value in SIGN.items() if key != "front_text"}
        found = self.one(self.file(5141, ((0, 0, 0), "minecraft:oak_sign", sign)))
        self.assertEqual((found.notes, found.circuit.blocks[0, 0, 0].nbt), ([], None))

    def test_placed_command_block(self):
        for block in ("command_block", "chain_command_block", "repeating_command_block", "structure_block", "jigsaw",
                      "test_block", "test_instance_block", "spawner", "trial_spawner"):
            with self.subTest(block):
                path = self.file(5141, ((0, 0, 0), STONE), ((1, 0, 2), f"minecraft:{block}"))
                self.assertRegex(self.one(path).refusal, rf"minecraft:{block}\b.*\(1, 0, 2\)")
                self.assertIn((1, 0, 2), self.one(path, operator_blocks=True).circuit.blocks)

    def test_command_block_as_an_item(self):
        """It serves as a filter item in real hoppers, and does nothing there."""
        item = {"Slot": Byte(1), "id": "minecraft:chain_command_block", "count": Int(1)}
        found = self.one(self.file(5141, ((0, 0, 0), HOPPER, {"id": "minecraft:hopper", "Items": [item]})))
        self.assertIn("chain_command_block", found.circuit.blocks[0, 0, 0].nbt)

    def test_unknown_block_after_conversion(self):
        for left in ("minecraft:unknown_block", "%%FILTER_ME%%"):
            with self.subTest(left):
                found = self.one(self.file(1343, ((0, 0, 0), STONE), ((1, 0, 0), "minecraft:truc")),
                                 self.game(lambda root: root["palette"][1].update(id=left)))
                self.assertIn(left, found.refusal)

    def test_current_version_without_java(self):
        with self.game() as game:
            found, = convert.convert([self.file(5141, ((0, 0, 0), HOPPER))], self.folder / "out")
        game.assert_not_called()
        self.assertEqual((found.refusal, found.notes, found.data_version), (None, [], 5141))
        self.assertEqual(found.circuit.blocks[0, 0, 0].state, HOPPER)

    def test_newer_version(self):
        with self.game() as game:
            found, = convert.convert([self.file(5200, ((0, 0, 0), STONE))], self.folder / "out")
        game.assert_not_called()
        self.assertRegex(found.refusal, "5200.*newer.*26.4.1")

    def test_what_1_13_lost(self):
        self.assertRegex("\n".join(self.one(self.file(1343, ((0, 0, 0), STONE))).notes), "1.13.*beds")
        self.assertEqual(self.one(self.file(1451, ((0, 0, 0), STONE))).notes, [])

    def test_each_file_has_its_own_fate(self):
        """The order is kept, a bad file does not disturb the others, and no received name reaches the disk."""
        paths = [self.file(4189, ((0, 0, 0), STONE), name="one & two.nbt"),
                 self.file(4189, ((0, 0, 0), STONE), name="damagé.nbt"),
                 self.file(5141, ((0, 0, 0), STONE), name="current.nbt"),
                 self.file(4189, ((0, 0, 0), "minecraft:dirt"), name="refusé.nbt"),
                 self.file(4189, ((0, 0, 0), "minecraft:sand"), name="last.nbt"), self.folder / "missing.schem"]
        paths[1].write_bytes(paths[1].read_bytes()[:-20])
        with self.game(errors=["3"]) as game:
            found = convert.convert(paths, self.folder / "out")
        game.assert_called_once()
        self.assertEqual(sorted(self.sent), ["0.nbt", "3.nbt", "4.nbt"])
        self.assertEqual([one.path for one in found], paths)
        self.assertEqual([one.refusal is None for one in found], [True, False, True, False, True, False])
        self.assertIn("too old", found[3].refusal)
        self.assertEqual(found[4].circuit.blocks[0, 0, 0].state, "minecraft:sand")

    def test_trapped_file_in_the_middle(self):
        """Half an emoji or bottomless data: this file is refused, the others go all the way to the library."""
        half, deep = "Station \ud83d", {"end": Int(1)}
        for _ in range(300):
            deep = {"a": deep}
        chest = {"id": "minecraft:chest", "Items": [{"Slot": Byte(0), "id": STONE, "count": Int(1),
                                                     "components": {"minecraft:custom_name": half}}]}
        traps = {"contents": structure(5141, ((0, 0, 0), "minecraft:chest", chest)),
                 "old": structure(4189, ((0, 0, 0), "minecraft:chest", chest)),
                 "block": {**structure(5141, ((0, 0, 0), STONE)), "palette": [{"Name": half}]},
                 "entity": {**structure(5141, ((0, 0, 0), STONE)), "entities": [{"nbt": {"id": half}}]},
                 "deep": structure(5141, ((0, 0, 0), "minecraft:oak_sign", {"id": "minecraft:sign", **deep})),
                 "deep-old": structure(4189, ((0, 0, 0), "minecraft:oak_sign", {"id": "minecraft:sign", **deep}))}
        paths = [self.file(5141, ((0, 0, 0), STONE), name="first.nbt")]
        for name, root in traps.items():
            paths.append(self.folder / f"{name}.nbt")
            paths[-1].write_bytes(nbt.dumps(root))
        paths.append(self.file(4189, ((0, 0, 0), STONE), name="last.nbt"))
        with self.game():
            found = convert.convert(paths, self.folder / "out")
        self.assertEqual([one.refusal is None for one in found], [True, *[False] * len(traps), True])
        source = library.Source("Trial", [], "")
        with patch.object(lab, "launch", side_effect=self.settled), patch.object(view, "jar", return_value=None):
            added = library.add({f"m{i}": (one, source) for i, one in enumerate(found)}, self.folder / "out",
                                self.folder / "library")
        self.assertEqual([module.circuit is None for module in added], [False, *[True] * len(traps), False])

    @staticmethod
    def settled(job_path: Path, *_) -> int:
        """A lab where each circuit holds at rest as it is. The real job file was written."""
        job = json.loads(job_path.read_text(encoding="utf-8"))
        for case in job["cases"]:
            circuit = {key: value for key, value in job["circuits"][case["circuit"]].items() if key != "ports"}
            (job_path.parent / f"{case['id']}.settled.json").write_text(json.dumps(circuit), encoding="utf-8")
        (job_path.parent / "result.json").write_text(json.dumps({
            "run_id": job["run_id"], "game_version": "26.4.1",
            "cases": [{"id": case["id"], "ok": True, "failure": None} for case in job["cases"]]}), encoding="utf-8")
        return 0

    def test_author_written_in_an_old_file(self):
        c = Circuit()
        c.set((0, 0, 0), STONE)
        for extension, version in (("litematic", "MinecraftDataVersion"), ("schem", "DataVersion")):
            path = self.folder / f"old.{extension}"
            files.save(c, path, "Door 3x3")
            root = nbt.loads(path.read_bytes())
            root[version] = Int(4189)
            root["Metadata"]["Author"] = "Alice"
            path.write_bytes(nbt.dumps(root))
            with self.subTest(extension):
                self.assertEqual(self.one(path).circuit.credits, ["“Door 3x3”, by Alice"])

    def test_too_large(self):
        path = self.file(4189, ((0, 0, 0), STONE), ((500, 1, 1000), STONE))
        with self.game() as game:
            found, = convert.convert([path], self.folder / "out")
        game.assert_not_called()
        self.assertRegex(found.refusal, r"501 × 2 × 1001.*500000")

    def test_contents_in_the_void_reported(self):
        path = self.folder / "old.nbt"
        root = structure(4189, ((0, 0, 0), STONE), ((1, 0, 0), "minecraft:air", {"id": "minecraft:chest", "Items": []}))
        path.write_bytes(nbt.dumps(root))
        self.assertRegex("\n".join(self.one(path).notes), r"\(1, 0, 0\).*minecraft:chest.*empty")

    def test_java_fails(self):
        path = self.file(4189, ((0, 0, 0), STONE))
        for game, said in ((self.game(code=1), "log"), (self.game(skipped=["0"]), "old.nbt")):
            with self.subTest(said), game, self.assertRaisesRegex(lab.LabError, re.escape(said)):
                convert.convert([path], self.folder / "out")

    def test_java_stops_answering(self):
        path = self.file(4189, ((0, 0, 0), STONE))
        with patch.object(lab, "gradle", side_effect=subprocess.TimeoutExpired("gradle", 5)), \
                patch.object(lab, "kill_game") as kill, self.assertRaisesRegex(lab.LabError, "stopped answering"):
            convert.convert([path], self.folder / "out")
        kill.assert_called_once()


if __name__ == "__main__":
    unittest.main()
