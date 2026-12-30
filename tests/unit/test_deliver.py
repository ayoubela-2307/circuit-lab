import copy
import html
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
# At the end: modules of the two folders share names.
sys.path.append(str(ROOT / "tests" / "lab"))

from test_broken import delayed_lamp

from redkit import deliver, files, lab, nbt, plan, view
from redkit.circuit import Circuit
from redkit.deliver import deliver as run_delivery

CASE = delayed_lamp()
BROKEN = {"kind": "expect", "tick": 9, "step": 2, "pos": [2, 1, 0], "expected": "lit=true", "actual": "lit=false"}


def setUpModule():
    # The 3D view has its own tests, and opening the game jar takes a second per page.
    without = patch.object(view, "jar", return_value=None)
    without.start()
    unittest.addModuleCleanup(without.stop)


class Bench(unittest.TestCase):
    """A fake lab, and folders of its own."""
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dest = Path(folder.name) / "my gathered café circuits"
        self.temp = Path(folder.name) / "job"
        self.temp.mkdir()
        self.launches = []
        self.at_rest = lambda circuit: None
        self.recorded = ""

    def fake_game(self, cases, out_dir, **options):
        self.launches.append(copy.deepcopy(cases))
        self.options = options
        results = []
        for case in cases:
            ok = not self.fails(case)
            results.append({"id": case["id"], "ok": ok, "ticks": 1, "seen": {}, "origin": [0, 0, 0],
                            "failure": None if ok else BROKEN})
            if "settle" in case:
                circuit = {k: v for k, v in case["circuit"].items() if k != "ports"}
                circuit = copy.deepcopy(circuit)
                self.at_rest(circuit)
                results[-1]["settled"] = circuit
            if "record" in case:
                results[-1]["recorded"] = self.recorded
            if "structure" in case:
                self.assertTrue(Path(case["structure"]).is_absolute() and Path(case["structure"]).exists())
        return {"game_version": "26.4.1", "cases": results}

    def deliver(self, name="delay", fails=lambda case: False, scenario=None, **options):
        self.fails = fails
        with patch.object(lab, "run_cases", side_effect=self.fake_game), patch.object(tempfile, "tempdir", str(self.temp)):
            return run_delivery(Circuit.from_json(CASE["circuit"]), scenario or CASE["scenario"], name, self.dest, **options)


class Deliver(Bench):
    def test_success(self):
        delivery = self.deliver(title="Delay sét", spam={"port": "lever", "do": "pull", "wait": 40}, timeout_s=77)
        self.assertTrue(delivery.ok, delivery.summary())
        self.assertEqual(delivery.folder, self.dest / "delay")
        self.assertEqual(sorted(path.name for path in delivery.folder.iterdir()),
                         ["delay.litematic", "delay.nbt", "delay.schem", "plan.html"])
        self.assertEqual(sorted(path.name for path in delivery.files), ["delay.litematic", "delay.nbt", "delay.schem"])
        for path in delivery.files:
            self.assertEqual(files.load(path)[0].to_json()["blocks"], Circuit.from_json(CASE["circuit"]).to_json()["blocks"])
        page = (delivery.folder / "plan.html").read_text(encoding="utf-8")
        self.assertIn("<title>Delay sét</title>", page)
        self.assertIn("26.4.1", page)
        self.assertEqual(self.options, {"timeout_s": 77})
        self.assertEqual(list(self.temp.iterdir()), [], "working folder left behind")

    def test_the_page_replays_the_delivered_file(self):
        lever, = (block for block in CASE["circuit"]["blocks"] if "lever" in block["state"])
        self.recorded = json.dumps({"t": 5, "n": 0, "type": "block", "pos": lever["pos"], "old": "minecraft:lever[face=floor]",
                                    "new": "minecraft:lever[face=floor,powered=true]"}) + "\n"
        delivery = self.deliver()
        self.assertTrue(delivery.ok, delivery.summary())
        self.assertEqual([case["id"] for case in self.launches[-1] if case.get("record")], ["delay-game"])
        self.assertIn('"replay":{"changes":[[5,', (delivery.folder / "plan.html").read_text(encoding="utf-8"))
        self.assertEqual(delivery.notes, [])

    def test_a_damaged_record_does_not_lose_the_delivery(self):
        self.recorded = '{"t": 5, "type": "blo'
        delivery = self.deliver()
        self.assertTrue(delivery.ok, delivery.summary())
        self.assertNotIn('"replay":', (delivery.folder / "plan.html").read_text(encoding="utf-8"))
        self.assertIn("no replay in the 3D view", delivery.summary())

    def test_credits_everywhere(self):
        """The reused module is credited everywhere it goes, without anyone having to think of it."""
        module = Circuit.from_json({**CASE["circuit"], "ports": {}})
        module.credits = ["Delay (one/A1), by Alice, https://github.com/o/one"]
        c = Circuit()
        c.add(module, "a")
        c.ports = Circuit.from_json(CASE["circuit"]).ports
        self.fails = lambda case: False
        with patch.object(lab, "run_cases", side_effect=self.fake_game), patch.object(tempfile, "tempdir", str(self.temp)):
            delivery = run_delivery(c, CASE["scenario"], "delay", self.dest)
        line = "Credits: Delay (one/A1), by Alice, https://github.com/o/one"
        self.assertEqual(delivery.summary().count(line), 1)
        page = (delivery.folder / "plan.html").read_text(encoding="utf-8")
        self.assertEqual(page.count("Credits: Delay (one/A1), by Alice"), 1)
        # Each file can be shared on its own.
        for path in delivery.files:
            self.assertEqual(files.load(path)[0].credits, module.credits, path.name)
        root = nbt.loads((delivery.folder / "delay.litematic").read_bytes())
        self.assertEqual(root["Metadata"]["Description"], line)
        self.assertNotIn("Credits", self.deliver("without").summary())

    def test_one_reading_then_a_single_launch(self):
        self.deliver()
        settle, tested = self.launches
        self.assertEqual([case.get("settle") for case in settle], [True])
        from_files = {case["id"]: case for case in tested if "placement" not in case and not case["id"].endswith("-cycles")}
        self.assertEqual(len(from_files), 4)
        self.assertEqual(sum("structure" in case for case in tested), 1)
        for case in from_files.values():
            self.assertEqual(case["scenario"], CASE["scenario"])
            self.assertEqual(case["circuit"]["ports"], CASE["circuit"]["ports"])
        self.assertTrue(any(case["id"].endswith("-cycles") for case in tested))

    def test_summary_of_a_success(self):
        summary = self.deliver().summary()
        for text in ("26.4.1", "delay.litematic", "delay.schem", "delay.nbt", "commands too fast: not tested",
                     "not opened in Litematica or WorldEdit", "/place template delay ~ ~ ~ none none 1 0 strict",
                     # The game remembers a file it already looked for, and restricts the command.
                     "/reload", "commands allowed"):
            self.assertIn(text, summary)
        self.assertNotIn("not delivered", summary)
        self.assertNotIn("at rest", summary)

    def test_states_the_values_tried(self):
        delivery = self.deliver(coverage="57 combinations out of 65,536: edge cases and 32 random draws, seed 1")
        said = "values tried: 57 combinations out of 65,536: edge cases and 32 random draws, seed 1"
        self.assertIn(said, delivery.summary().splitlines())
        self.assertIn(said, (delivery.folder / "plan.html").read_text(encoding="utf-8"))
        self.assertNotIn("values tried", self.deliver("without").summary())
        failed = self.deliver("failed", coverage="all 16 combinations", fails=lambda case: "-r90" in case["id"])
        self.assertNotIn("values tried", failed.summary())

    def test_a_single_failing_file(self):
        for suffix, named in (("litematic", "delay.litematic"), ("schem", "delay.schem"), ("game", "delay.nbt")):
            with self.subTest(suffix):
                delivery = self.deliver(fails=lambda case: case["id"].endswith(suffix))
                self.assertFalse(delivery.ok)
                self.assertFalse(self.dest.exists())
                self.assertIsNone(delivery.folder)
                self.assertEqual(delivery.files, [])
                self.assertIn("not delivered", delivery.summary())
                self.assertIn(named, delivery.summary())
                self.assertIn("lit=true", delivery.summary())
                self.assertEqual(list(self.temp.iterdir()), [])

    def test_failing_robustness(self):
        delivery = self.deliver(fails=lambda case: "-r90" in case["id"])
        self.assertFalse(delivery.ok)
        self.assertFalse(self.dest.exists())
        self.assertIn("only works at 0°, 180°, 270°", delivery.summary())

    def test_circuit_without_a_resting_state(self):
        """It is a verdict on the circuit, not a failure of the lab."""
        delivery = self.deliver(fails=lambda case: "settle" in case)
        self.assertFalse(delivery.ok)
        self.assertEqual(len(self.launches), 1, "no point in trying the rest")
        self.assertFalse(self.dest.exists())
        for text in ("not delivered", "26.4.1", "resting state", "[2, 1, 0]", "lit=true", "lit=false"):
            self.assertIn(text, delivery.summary())
        self.assertNotIn("not read", delivery.summary())

    def test_component_lost_during_the_reading(self):
        """The game drops what does not hold: delivering the rest would hide the loss."""
        def drops(circuit):
            circuit["blocks"] = [block for block in circuit["blocks"] if "repeater" not in block["state"]]

        self.at_rest = drops
        delivery = self.deliver()
        self.assertFalse(delivery.ok)
        self.assertEqual(len(self.launches), 1)
        self.assertFalse(self.dest.exists())
        for text in ("not delivered", "(1, 1, 0)", "minecraft:repeater[", "minecraft:air"):
            self.assertIn(text, delivery.summary().replace("[1, 1, 0]", "(1, 1, 0)"))

    def test_states_what_rest_changed(self):
        """Nothing is lost, but the delivered circuit is no longer quite the one described."""
        circuit = Circuit.from_json(CASE["circuit"])
        circuit.set((3, 0, 0), "piston[facing=south]")
        circuit.set((3, 0, 1), "air")
        circuit.set((4, 0, 0), "chest")
        circuit.set((4, 1, 0), "hopper", items=[{"slot": 0, "item": "stone", "count": 3}])
        circuit.set((6, 0, 0), "hopper", items=[{"slot": 1, "item": 'stick[custom_name="filter"]', "count": 1}])

        def moves(found):
            blocks = {tuple(block["pos"]): block for block in found["blocks"]}
            blocks[3, 0, 0]["state"] = "minecraft:piston[extended=true,facing=south]"
            found["blocks"].append({"pos": [3, 0, 1], "state": "minecraft:piston_head[facing=south]"})
            del blocks[4, 1, 0]["items"], blocks[6, 0, 0]["items"]
            blocks[4, 0, 0]["nbt"] = '{Items:[{Slot:0b,count:3,id:"minecraft:stone"}]}'
            blocks[6, 0, 0]["nbt"] = ('{Items:[{Slot:1b,components:{"minecraft:custom_name":"filter"},count:1,'
                                      'id:"minecraft:stick"}],TransferCooldown:0}')

        self.at_rest = moves
        with patch.object(lab, "run_cases", side_effect=self.fake_game):
            self.fails = lambda case: False
            delivery = run_delivery(circuit, CASE["scenario"], "delay", self.dest)
        self.assertTrue(delivery.ok, delivery.summary())
        changed = [line for line in delivery.summary().splitlines() if "at rest" in line]
        self.assertEqual(len(changed), 3, delivery.summary())
        self.assertIn("(3, 0, 1), meant to stay empty, holds minecraft:piston_head[", changed[0])
        self.assertIn("chest (4, 0, 0)", changed[1])
        self.assertIn("hopper (4, 1, 0)", changed[2])
        self.assertIn("piston_head", (delivery.folder / "plan.html").read_text(encoding="utf-8"))

    def test_command_wanted_by_the_user(self):
        """The readback compares, it does not filter: this circuit comes from here, not from a stranger."""
        circuit = Circuit.from_json(CASE["circuit"])
        circuit.set((0, 2, 0), "oak_sign", nbt='{front_text:{messages:[{text:"Open",click_event:{action:"run_command",'
                                               'command:"/time set day"}},"","",""]}}')
        circuit.set((1, 2, 0), "command_block")
        self.fails = lambda case: False
        with patch.object(lab, "run_cases", side_effect=self.fake_game), patch.object(tempfile, "tempdir", str(self.temp)):
            delivery = run_delivery(circuit, CASE["scenario"], "delay", self.dest)
        self.assertTrue(delivery.ok, delivery.summary())

    def test_file_read_back_different(self):
        real = files.read

        def altered(path):
            raw = real(path)
            if path.suffix == ".schem":
                del raw.states[1, 1, 0]
            return raw

        with patch.object(files, "read", side_effect=altered):
            delivery = self.deliver()
        self.assertFalse(delivery.ok)
        self.assertEqual(len(self.launches), 1, "no point in launching the game")
        self.assertFalse(self.dest.exists())
        for text in ("not delivered", "delay.schem", "(1, 1, 0)", "minecraft:repeater"):
            self.assertIn(text, delivery.summary())

    def test_name_already_taken(self):
        (self.dest / "delay").mkdir(parents=True)
        (self.dest / "delay" / "to kéep.txt").write_text("x")
        with self.assertRaises(FileExistsError):
            self.deliver()
        self.assertEqual(self.launches, [])
        self.assertEqual([path.name for path in (self.dest / "delay").iterdir()], ["to kéep.txt"])

    def test_impossible_destination(self):
        """To be said at once, not after several minutes of game."""
        (self.dest.parent / "file").write_text("x")
        missing = next(letter for letter in "QRSTUVWXYZ" if not Path(f"{letter}:/").exists())
        for dest in (self.dest.parent / "file", self.dest.parent / "file" / "below", Path(f"{missing}:/a")):
            self.dest = dest
            with self.subTest(dest), self.assertRaises(OSError):
                self.deliver()
        self.assertEqual(self.launches, [])

    def test_impossible_page(self):
        """Said before opening the game, not after several minutes of trials."""
        with patch.object(plan, "page", side_effect=ValueError("malformed contents")):
            with self.assertRaisesRegex(ValueError, "malformed contents"):
                self.deliver()
        self.assertEqual(self.launches, [])
        self.assertFalse(self.dest.exists())

    def test_interrupted_copy(self):
        """All or nothing: neither an incomplete folder nor a blocked name for the next try."""
        def half(source, target, **options):
            Path(target).mkdir(parents=True, exist_ok=True)
            (Path(target) / "delay.nbt").write_bytes(b"")
            raise OSError("disk full")

        with patch.object(deliver.shutil, "copytree", side_effect=half), self.assertRaisesRegex(OSError, "disk full"):
            self.deliver()
        self.assertFalse((self.dest / "delay").exists())
        self.assertTrue(self.deliver().ok)
        self.assertEqual([path.name for path in self.dest.iterdir()], ["delay"])

    def test_name_taken_during_the_trials(self):
        """Another session may have delivered under this name in the meantime: its folder is not to be erased."""
        def taken(circuit):
            (self.dest / "delay").mkdir(parents=True)
            (self.dest / "delay" / "to kéep.txt").write_text("x")

        self.at_rest = taken
        with self.assertRaises(FileExistsError):
            self.deliver()
        self.assertEqual([path.name for path in (self.dest / "delay").iterdir()], ["to kéep.txt"])

    def test_name_the_game_would_refuse(self):
        for name in ("Filter", "my filter", "filtré", "", "../x", "a/b", "filter\n"):
            with self.subTest(name), self.assertRaises(ValueError):
                self.deliver(name)
        self.assertEqual(self.launches, [])

    def test_clock_delivered_as_described(self):
        scenario = {"max_ticks": 20, "rest": False, "steps": [
            {"at": 0, "expect": "state", "port": "lamp", "props": {"lit": "false"}}]}
        delivery = self.deliver(scenario=scenario)
        self.assertTrue(delivery.ok)
        self.assertEqual(len(self.launches), 1)
        self.assertIn("resting state: not read", delivery.summary())

    def test_clock_with_items(self):
        """Without a resting state, nothing reads the items: the message must say what to do."""
        circuit = Circuit()
        circuit.set((0, 0, 0), "hopper", items=[{"slot": 0, "item": "stone", "count": 1}])
        scenario = {"max_ticks": 20, "rest": False, "steps": []}
        with self.assertRaisesRegex(files.FileError, "nbt"):
            run_delivery(circuit, scenario, "clock", self.dest)
        self.assertFalse(self.dest.exists())

    def test_the_log_stays_if_the_lab_does_not_conclude(self):
        def stopped(cases, out_dir, **options):
            Path(out_dir).mkdir(parents=True, exist_ok=True)
            (Path(out_dir) / "gradle.log").write_text("fault")
            raise lab.LabError("fault")

        with patch.object(lab, "run_cases", side_effect=stopped), patch.object(tempfile, "tempdir", str(self.temp)):
            with self.assertRaises(lab.LabError):
                run_delivery(Circuit.from_json(CASE["circuit"]), CASE["scenario"], "delay", self.dest)
        self.assertEqual(len(list(self.temp.rglob("gradle.log"))), 1)
        self.assertFalse(self.dest.exists())


class Repaired(Bench):
    """A repaired schematic: the list of what changed, and separately what the conversion lost."""

    def repaired(self, name="repaired", **options):
        original = Circuit.from_json(CASE["circuit"])
        pos = next(pos for pos, block in original.blocks.items() if "repeater" in block.state)
        state = original.blocks[pos].state
        original.remove(pos)
        original.set(pos, state.replace("delay=2", "delay=1"))
        return pos, self.deliver(name, original=original, **options)

    def test_repair_states_the_changed_blocks(self):
        # At rest, the game added a block: that is not a repair.
        self.at_rest = lambda circuit: circuit["blocks"].append({"pos": [2, 0, 0], "state": "minecraft:glass"})
        pos, delivery = self.repaired()
        page = html.unescape((delivery.folder / "plan.html").read_text(encoding="utf-8"))
        for text in (delivery.summary(), page):
            self.assertIn(f"1 block changed:\n{pos}: repeater, delay 1 → 2\nat rest, (2, 0, 0)", text)

    def test_conversion_is_not_a_repair(self):
        lost = "entities lost: 1 minecart"
        pos, delivery = self.repaired(notes=[lost])
        lines = delivery.summary().splitlines()
        self.assertLess(lines.index(lost), lines.index("1 block changed:"))
        self.assertEqual(sum("→" in line for line in lines), 1)
        self.assertIn(lost, (delivery.folder / "plan.html").read_text(encoding="utf-8"))

    def test_without_a_change_it_says_so(self):
        delivery = self.deliver(original=Circuit.from_json(CASE["circuit"]))
        self.assertIn("no block changed", delivery.summary())
        self.assertNotIn("changed", self.deliver("without").summary())

    def test_a_failure_keeps_the_remarks(self):
        """To tell the user what was tried."""
        _, delivery = self.repaired(fails=lambda case: "-r90" in case["id"], notes=["entities lost: 1 minecart"])
        self.assertFalse(delivery.ok)
        for text in ("entities lost", "1 block changed"):
            self.assertIn(text, delivery.summary())


class Draft(unittest.TestCase):
    """A circuit nothing validated can be returned, provided that it shows everywhere."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dest = Path(folder.name) / "my circuits"

    def draft(self, name="door", why="lab unavailable: Java not found\nline 2", **options):
        with patch.object(lab, "run_cases", side_effect=AssertionError("the game must not be launched")):
            return deliver.draft(Circuit.from_json(CASE["circuit"]), name, why, self.dest, **options)

    def test_draft_says_not_validated_everywhere(self):
        folder = self.draft(title="Hiddén door")
        self.assertEqual(folder, self.dest / "door-not-validated")
        self.assertEqual(sorted(path.name for path in folder.iterdir()),
                         ["door-not-validated.litematic", "door-not-validated.nbt", "door-not-validated.schem",
                          "plan.html"])
        said = "NOT VALIDATED: lab unavailable: Java not found"
        page = (folder / "plan.html").read_text(encoding="utf-8")
        self.assertIn(f"<h1>{said} · Hiddén door</h1>", page)
        self.assertIn("line 2", page)
        self.assertEqual(nbt.loads((folder / "door-not-validated.litematic").read_bytes())["Metadata"]["Name"],
                         f"{said} · Hiddén door")
        self.assertIn(said, str(nbt.loads((folder / "door-not-validated.schem").read_bytes())))
        blocks = files.load(folder / "door-not-validated.nbt")[0].to_json()["blocks"]
        self.assertEqual(blocks, Circuit.from_json(CASE["circuit"]).to_json()["blocks"])

    def test_draft_keeps_items_and_credits(self):
        circuit = Circuit()
        circuit.set((0, 0, 0), "hopper", items=[{"slot": 0, "item": "stone", "count": 41}])
        circuit.credits = ["Filter, by Alice, https://example.org/f"]
        folder = deliver.draft(circuit, "filter", "a trial fails", self.dest)
        for path in folder.glob("filter-not-validated.*"):
            loaded = files.load(path)[0]
            self.assertEqual((loaded.blocks[0, 0, 0].stacks(), loaded.credits), ([(0, 41, "stone")], circuit.credits), path)

    def test_a_reason_is_required(self):
        with self.assertRaisesRegex(ValueError, "why"):
            self.draft(why="  ")
        self.assertFalse(self.dest.exists())


class Home(Bench):
    """The user's folder, ~/Redstone: its reserved names, and the copy to their game."""

    def setUp(self):
        super().setUp()
        self.home, self.game = self.dest.parent / "Redstone", self.dest.parent / "schematics"
        self.home.mkdir()
        self.game.mkdir()
        patched = patch.object(deliver, "DELIVERIES", self.home)
        patched.start()
        self.addCleanup(patched.stop)
        self.dest = None

    def settings(self, text: str):
        (self.home / "settings.json").write_text(text, encoding="utf-8")

    def test_default_folder(self):
        self.assertEqual(self.deliver().folder, self.home / "delay")

    def test_reserved_names(self):
        for name in ("library", "packs", "scripts"):
            with self.subTest(name), self.assertRaisesRegex(ValueError, "reserved"):
                self.deliver(name)
        self.assertEqual(self.launches, [])

    def test_litematica_copy_without_replacing_anything(self):
        self.settings(json.dumps({"litematica": str(self.game)}))
        delivery, copied = self.deliver(), self.game / "delay.litematic"
        self.assertEqual(copied.read_bytes(), (delivery.folder / "delay.litematic").read_bytes())
        self.assertIn(f"copied for Litematica: {copied}", delivery.summary())
        # A page gets shared: it does not have to say where the user keeps their files.
        self.assertNotIn("copied for", (delivery.folder / "plan.html").read_text(encoding="utf-8"))

        (self.game / "other.litematic").write_bytes(b"their own")
        delivery = self.deliver("other")
        self.assertTrue(delivery.ok)
        self.assertEqual((self.game / "other.litematic").read_bytes(), b"their own")
        self.assertIn("already exists", delivery.summary())

    def test_a_trial_does_not_go_into_the_game(self):
        self.settings(json.dumps({"litematica": str(self.game)}))
        self.dest = self.home.parent / "tries"
        self.assertNotIn("Litematica:", self.deliver().summary())
        self.assertEqual(list(self.game.iterdir()), [])

    def test_damaged_settings_or_missing_folder(self):
        """The delivery succeeded: a wrong setting is reported, it does not lose it."""
        for number, text in enumerate(("{", "[]", '{"litematica": 3}', '{"litematica": "Z:/no/where"}')):
            self.settings(text)
            with self.subTest(text):
                delivery = self.deliver(f"delay-{number}")
                self.assertTrue(delivery.ok)
                self.assertIn("not copied for Litematica", delivery.summary())
        self.settings("{}")
        self.assertNotIn("copied", self.deliver("delay").summary())


if __name__ == "__main__":
    unittest.main()
