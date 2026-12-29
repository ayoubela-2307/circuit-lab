import gzip
import itertools
import random
import sys
import tempfile
import tracemalloc
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from redkit import files, nbt
from redkit.circuit import Circuit, CircuitError
from redkit.files import FileError
from redkit.nbt import Byte, ByteArray, Int, IntArray, Long, LongArray, Short

FORMATS = ("nbt", "litematic", "schem")
VERSION = Int(5141)
AIR, STONE = "minecraft:air", "minecraft:stone"
HOPPER = "minecraft:hopper[enabled=true,facing=down]"
NAME = "Swörd of \"Éloïse\" 😀"
PAINFUL = nbt.text({"Items": [
    {"Slot": Byte(0), "count": Int(1), "id": "minecraft:shulker_box", "components": {"minecraft:container": [
        {"slot": Int(0), "item": {"id": STONE, "count": Int(3)}}]}},
    {"Slot": Byte(26), "count": Int(1), "id": "minecraft:diamond_sword",
     "components": {"minecraft:custom_name": NAME}}]})


def note(i: int) -> str:
    """A different state for each i, up to 1,000."""
    instruments = ("harp", "basedrum", "snare", "hat", "bass", "flute", "bell", "guitar", "chime", "xylophone",
                   "iron_xylophone", "cow_bell", "didgeridoo", "bit", "banjo", "pling", "zombie", "skeleton", "creeper",
                   "dragon")
    return f"minecraft:note_block[instrument={instruments[i // 50]},note={i % 25},powered={['false', 'true'][i // 25 % 2]}]"


def painful_chest() -> Circuit:
    c = Circuit()
    c.set((0, 0, 0), "chest[facing=east]", nbt=PAINFUL)
    c.port("chest", (0, 0, 0))
    return c


def distinct() -> Circuit:
    """3 × 4 × 5 cells, all different: a reversed axis cannot go unnoticed."""
    c = Circuit()
    for i, (y, z, x) in enumerate(itertools.product(range(4), range(5), range(3))):
        if (x, y, z) == (1, 2, 3):
            c.set((x, y, z), "chest[facing=east]", nbt=PAINFUL)
        else:
            c.set((x, y, z), note(i))
    return c


def row(states: list[str]) -> Circuit:
    c = Circuit()
    for x, state in enumerate(states):
        c.set((x, 0, 0), state)
    return c


def state_tag(state: str, name: str = "Name", properties: str = "Properties") -> dict:
    block, _, rest = state.rstrip("]").partition("[")
    return {name: block, **({properties: dict(p.split("=") for p in rest.split(","))} if rest else {})}


def pos_tag(x: int, y: int, z: int) -> dict:
    return {"x": Int(x), "y": Int(y), "z": Int(z)}


def region(position, size, palette, cells, bits, **more) -> dict:
    """A region written by hand; ``cells`` fits in a single 64-bit integer."""
    packed = sum(cell << bits * i for i, cell in enumerate(cells))
    assert packed < 2 ** 63
    return {"Position": pos_tag(*position), "Size": pos_tag(*size), "BlockStates": LongArray([packed]),
            "BlockStatePalette": [state_tag(state) for state in palette],
            "TileEntities": [], "Entities": [], "PendingBlockTicks": [], "PendingFluidTicks": [], **more}


def litematic(version: int = 7, blocks: int = 8, **regions) -> dict:
    return {"MinecraftDataVersion": VERSION, "Version": Int(version), "SubVersion": Int(1), "Regions": regions,
            "Metadata": {"TotalBlocks": Int(blocks), "EnclosingSize": pos_tag(4, 2, 2)}}


def sponge3() -> dict:
    return {"Schematic": {
        "Version": Int(3), "DataVersion": VERSION, "Width": Short(3), "Height": Short(1), "Length": Short(2),
        "Offset": IntArray([-5, 0, 9]), "Entities": [{"Id": "minecraft:item", "Pos": [], "Data": {}}],
        "Blocks": {"Palette": {HOPPER: Int(2), AIR: Int(0), STONE: Int(1)}, "Data": ByteArray([0, 1, 0, 1, 0, 2]),
                   "BlockEntities": [{"Id": "minecraft:hopper", "Pos": IntArray([2, 0, 1]),
                                      "Data": {"TransferCooldown": Int(3), "components": {}}}]}}}


def structure(**changes) -> dict:
    return {"DataVersion": VERSION, "size": [Int(2), Int(1), Int(3)], "entities": [],
            "palette": [state_tag(STONE, "id", "properties"), state_tag(HOPPER, "id", "properties")],
            "blocks": [{"pos": [Int(1), Int(0), Int(0)], "state": Int(0)},
                       {"pos": [Int(0), Int(0), Int(2)], "state": Int(1),
                        "nbt": {"id": "minecraft:hopper", "TransferCooldown": Int(3)}}], **changes}


class Files(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def saved(self, circuit: Circuit, extension: str, **options) -> Path:
        path = self.folder / f"trial.{extension}"
        files.save(circuit, path, **options)
        return path

    def raw(self, circuit: Circuit, extension: str, **options) -> dict:
        return nbt.loads(self.saved(circuit, extension, **options).read_bytes())

    def by_hand(self, extension: str, root: dict) -> Path:
        path = self.folder / f"witnéss.{extension}"
        path.write_bytes(nbt.dumps(root))
        return path

    def assert_refused(self, call, *cited):
        with self.assertRaises(FileError) as caught:
            call()
        for text in cited:
            self.assertIn(str(text), str(caught.exception))


class Written(Files):
    """What is written, compared with values computed separately."""

    def test_litematic_bits(self):
        c = row([AIR if i % 5 == 0 else note(i % 5) for i in range(24)])
        region = self.raw(c, "litematic", title="Wéighing")["Regions"]["Wéighing"]
        self.assertEqual(list(region["BlockStates"]), [-8588063626344774008, 104])
        region = self.raw(row([AIR, STONE, STONE, AIR]), "litematic")["Regions"]["trial"]
        self.assertEqual(list(region["BlockStates"]), [20])

    def test_litematic_header(self):
        root = self.raw(distinct(), "litematic", title="Wéighing")
        meta = root["Metadata"]
        self.assertEqual(sorted(root), ["Metadata", "MinecraftDataVersion", "Regions", "SubVersion", "Version"])
        self.assertEqual([root[k] for k in ("Version", "SubVersion", "MinecraftDataVersion")], [7, 1, 5141])
        self.assertGreater(meta["TimeCreated"], 1_700_000_000_000)
        self.assertEqual(nbt.text({k: v for k, v in meta.items() if not k.startswith("Time")}),
                         '{Author:"redkit",Description:"",EnclosingSize:{x:3,y:4,z:5},Name:"Wéighing",RegionCount:1,'
                         'TotalBlocks:60,TotalVolume:60}')
        (name, region), = root["Regions"].items()
        self.assertEqual(name, "Wéighing")
        self.assertEqual(nbt.text([region["Position"], region["Size"], region["Entities"], region["PendingBlockTicks"],
                                   region["PendingFluidTicks"]]), "[{x:0,y:0,z:0},{x:3,y:4,z:5},[],[],[]]")
        self.assertEqual(nbt.text(region["TileEntities"][0]),
                         PAINFUL[:-1] + ',id:"minecraft:chest",x:1,y:2,z:3}')

    def test_schem_varint(self):
        c = row([AIR] + [note(i) for i in range(1, 301)])
        root = self.raw(c, "schem")
        data = bytes(value & 0xFF for value in root["BlockData"])
        self.assertEqual(data[:128], bytes(range(128)))
        self.assertEqual((data[128:130].hex(), data[472:474].hex(), len(data)), ("8001", "ac02", 128 + 173 * 2))
        self.assertEqual(root["Palette"][note(300)], 300)
        self.assertEqual(root["PaletteMax"], 301)

    def test_schem_header(self):
        root = self.raw(distinct(), "schem", title="Wéighing")
        self.assertEqual(nbt.text([root[k] for k in ("Version", "DataVersion", "Width", "Height", "Length", "Offset")]),
                         "[2,5141,3s,4s,5s,[I;0,0,0]]")
        self.assertEqual(root["Metadata"]["Name"], "Wéighing")
        self.assertEqual(nbt.text(root["BlockEntities"]),
                         '[{Id:"minecraft:chest",' + PAINFUL[1:-1] + ",Pos:[I;1,2,3]}]")
        # WorldEdit recognises version 2 by the name of the root.
        self.assertEqual(gzip.decompress((self.folder / "trial.schem").read_bytes())[:12], b"\x0a\x00\x09Schematic")

    def test_nbt_palette_of_the_game(self):
        root = self.raw(row(["lever[face=floor]", AIR, "stone"]), "nbt")
        self.assertEqual(nbt.text(root["size"]), "[3,1,1]")
        self.assertEqual(nbt.text(sorted(root["palette"], key=nbt.text)),
                         '[{id:"minecraft:air"},{id:"minecraft:lever",properties:{face:"floor",facing:"north",'
                         'powered:"false"}},{id:"minecraft:stone"}]')
        cells = {tuple(block["pos"]): root["palette"][block["state"]]["id"] for block in root["blocks"]}
        # Air is written: the file also empties the cells that must be empty.
        self.assertEqual(cells, {(0, 0, 0): "minecraft:lever", (1, 0, 0): AIR, (2, 0, 0): STONE})

    def test_nbt_contents(self):
        block, = [b for b in self.raw(distinct(), "nbt")["blocks"] if "nbt" in b]
        self.assertEqual(nbt.text(block["pos"]), "[1,2,3]")
        self.assertEqual(nbt.text(block["nbt"]), PAINFUL[:-1] + ',id:"minecraft:chest"}')


class RoundTrip(Files):
    def check(self, circuit: Circuit):
        for extension in FORMATS:
            with self.subTest(extension):
                loaded, notes = files.load(self.saved(circuit, extension))
                self.assertEqual(loaded.to_json()["blocks"], circuit.to_json()["blocks"])
                self.assertEqual(notes, [])

    def test_axes_and_awkward_contents(self):
        self.check(distinct())

    def test_two_hundred_states(self):
        c = Circuit()
        for i, (y, z, x) in enumerate(itertools.product(range(5), range(5), range(8))):
            c.set((x, y, z), note(i))
        self.check(c)

    def test_a_single_block_and_gaps(self):
        c = Circuit()
        c.set((2, 1, 3), HOPPER)
        self.check(c)


class Read(Files):
    """Files written by hand, with what the other tools produce and redkit does not write."""

    PALETTE = [AIR, note(1), note(2), note(3), HOPPER]

    def test_litematic_negative_size_and_two_regions(self):
        hopper = {"id": "minecraft:hopper", "TransferCooldown": Int(3), "components": {}, **pos_tag(1, 1, 0)}
        root = litematic(
            # Takes x from 8 to 10, y from 5 to 6, z from 6 to 7.
            a=region((10, 5, 7), (-3, 2, -2), self.PALETTE, [i % 5 for i in range(6)] + [0, 4, 0, 0, 0, 1], 3,
                     TileEntities=[hopper]),
            b=region((11, 5, 6), (1, 1, 1), [AIR, STONE], [1], 2))
        raw = files.read(self.by_hand("litematic", root))
        self.assertEqual(raw.states, {(1, 0, 0): note(1), (2, 0, 0): note(2), (0, 0, 1): note(3), (1, 0, 1): HOPPER,
                                      (1, 1, 0): HOPPER, (2, 1, 1): note(1), (3, 0, 0): STONE})
        self.assertEqual(raw.size, (4, 2, 2))
        self.assertEqual(nbt.text(raw.contents[1, 1, 0][1]), "{TransferCooldown:3}")
        self.assertEqual(raw.contents[1, 1, 0][0], "minecraft:hopper")
        self.assertEqual(raw.declared, {"blocks": 8, "size": (4, 2, 2)})

    def test_sponge_3(self):
        circuit, notes = files.load(self.by_hand("schem", sponge3()))
        self.assertEqual({pos: block.state for pos, block in circuit.blocks.items()},
                         {(1, 0, 0): STONE, (0, 0, 1): STONE, (2, 0, 1): HOPPER})
        self.assertEqual(circuit.blocks[2, 0, 1].nbt, "{TransferCooldown:3}")
        self.assertEqual(len(notes), 1)
        self.assertIn("minecraft:item", notes[0])

    def test_sponge_2_with_the_old_contents_key(self):
        root = self.raw(painful_chest(), "schem")
        root["TileEntities"] = root.pop("BlockEntities")
        self.assertEqual(files.load(self.by_hand("schem", root))[0].blocks[0, 0, 0].nbt, PAINFUL)

    def test_new_and_old_game_structure(self):
        old = [state_tag(STONE), state_tag(HOPPER)]
        without = {k: v for k, v in structure().items() if k != "palette"}
        for name, root in (("current", structure()), ("old", structure(palette=old)),
                           ("palettes to choose from", {**without, "palettes": [old, [state_tag(AIR), state_tag(AIR)]]})):
            with self.subTest(name):
                circuit, notes = files.load(self.by_hand("nbt", root))
                self.assertEqual({pos: (b.state, b.nbt) for pos, b in circuit.blocks.items()},
                                 {(1, 0, 0): (STONE, None), (0, 0, 2): (HOPPER, "{TransferCooldown:3}")})
                self.assertEqual(len(notes), name == "palettes to choose from")

    def test_entities_and_ticks_reported(self):
        ticks = [{"Block": "minecraft:repeater", "Time": Int(2), **pos_tag(0, 0, 0)}] * 3
        root = litematic(blocks=1, a=region((0, 0, 0), (1, 1, 1), [AIR, STONE], [1], 2, PendingBlockTicks=ticks, Entities=[
            {"id": "minecraft:item_frame"}, {"id": "minecraft:hopper_minecart"}, {"id": "minecraft:item_frame"}]))
        _, notes = files.load(self.by_hand("litematic", root))
        self.assertEqual(len(notes), 2, notes)
        self.assertIn("3 entities", notes[0])
        self.assertIn("2 minecraft:item_frame", notes[0])
        self.assertIn("1 minecraft:hopper_minecart", notes[0])
        self.assertIn("3 minecraft:repeater", notes[1])

    def test_stated_number_of_blocks(self):
        """A damaged file may stay readable: if it says it has 8 blocks, finding only one is reported."""
        root = self.raw(row([STONE, AIR, AIR]), "litematic")
        self.assertEqual(files.load(self.by_hand("litematic", root))[1], [])
        root["Metadata"]["TotalBlocks"] = Int(8)
        (note,) = files.load(self.by_hand("litematic", root))[1]
        self.assertIn("8", note)
        self.assertIn("1 ", note)

    def test_contents_without_a_block_reported(self):
        blocks = structure()["blocks"]
        for data in ({"id": "minecraft:chest", "Items": []}, {"Items": []}):
            blocks[0]["nbt"] = data
            circuit, notes = files.load(self.by_hand("nbt", structure(blocks=blocks)))
            self.assertIsNone(circuit.blocks[1, 0, 0].nbt)
            self.assertEqual(circuit.blocks[0, 0, 2].nbt, "{TransferCooldown:3}")
            self.assertEqual(len(notes), 1)
            self.assertIn("(1, 0, 0)", notes[0])


class Credited(Files):
    """The author written in a file is not lost when converting it, nor when delivering it again."""

    def test_author_of_the_file(self):
        litematica = litematic(a=region((0, 0, 0), (1, 1, 1), [AIR, STONE], [1], 2))
        litematica["Metadata"].update(Name="Door 3x3", Author="Alice\nBob")
        schem = sponge3()
        schem["Schematic"]["Metadata"] = {"Name": "Door 3x3", "Author": "Alice\nBob"}
        for extension, root in (("litematic", litematica), ("schem", schem)):
            with self.subTest(extension):
                circuit, _ = files.load(self.by_hand(extension, root))
                self.assertEqual(circuit.credits, ["“Door 3x3”, by Alice Bob"])
                self.assertEqual(self.raw(circuit, "litematic")["Metadata"]["Description"],
                                 "Credits: “Door 3x3”, by Alice Bob")

    def test_credits_read_back(self):
        c = row([STONE])
        c.credits = ["One, by Alice", "Two, by Bob"]
        for extension in FORMATS:
            with self.subTest(extension):
                self.assertEqual(files.load(self.saved(c, extension))[0].credits, c.credits)
                self.assertEqual(files.load(self.saved(row([STONE]), extension))[0].credits, [])

    def test_author_of_an_old_structure(self):
        for author, credits in (("Alice", ["by Alice"]), ("?", []), ("", []), (Int(3), [])):
            with self.subTest(author):
                self.assertEqual(files.load(self.by_hand("nbt", structure(author=author)))[0].credits, credits)

    def test_without_credit_nothing_changes(self):
        self.assertNotIn("Description", self.raw(row([STONE]), "schem")["Metadata"])
        self.assertNotIn("author", self.raw(row([STONE]), "nbt"))

    def test_missing_or_unreadable_author(self):
        for changes in ({}, {"Author": ""}, {"Author": Int(3)}, {"Name": "Without author"}):
            root = litematic(a=region((0, 0, 0), (1, 1, 1), [AIR, STONE], [1], 2))
            root["Metadata"].update(changes)
            with self.subTest(changes):
                self.assertEqual(files.load(self.by_hand("litematic", root))[0].credits, [])


class Commands(Files):
    """A file of the current version does not go through the conversion: it must be checked the same way."""

    def test_operator_only_block(self):
        c = row([STONE, "command_block"])
        for extension in FORMATS:
            path = self.saved(c, extension)
            with self.subTest(extension):
                self.assert_refused(lambda: files.load(path), path.name, "minecraft:command_block at (1, 0, 0)")
                self.assertEqual(files.load(path, operator_blocks=True)[0].blocks, c.blocks)

    def test_clickable_command(self):
        c = Circuit()
        c.set((0, 0, 0), "oak_sign", nbt='{front_text:{messages:[{text:"Open",click_event:{action:"run_command",'
                                         'command:"/op me"}},"","",""]}}')
        circuit, notes = files.load(self.saved(c, "nbt"))
        self.assertIn("Open", circuit.blocks[0, 0, 0].nbt)
        self.assertNotIn("/op", circuit.blocks[0, 0, 0].nbt)
        self.assertEqual(notes, ["1 clickable command removed"])


class Refused(Files):
    def test_items_not_read_yet(self):
        c = Circuit()
        c.set((0, 0, 0), "chest", items=[{"slot": 0, "item": "stone", "count": 1}])
        for extension in FORMATS:
            self.assert_refused(lambda: self.saved(c, extension), "(0, 0, 0)", "settled", f"trial.{extension}")

    def test_negative_coordinates(self):
        with self.assertRaises(CircuitError):
            self.saved(distinct().moved(-1, 0, 0), "nbt")

    def test_unknown_extension(self):
        self.assert_refused(lambda: self.saved(distinct(), "schematic"), "trial.schematic", ".litematic")
        (self.folder / "x.zip").write_bytes(b"")
        self.assert_refused(lambda: files.load(self.folder / "x.zip"), "x.zip")

    def test_other_game_version(self):
        for extension, root in (("nbt", structure(DataVersion=Int(3953))),
                                ("litematic", {**litematic(a=region((0, 0, 0), (1, 1, 1), [AIR, STONE], [1], 2)),
                                               "MinecraftDataVersion": Int(3953)})):
            path = self.by_hand(extension, root)
            self.assert_refused(lambda: files.load(path), path.name, "3953", "5141")
            self.assertEqual(files.read(path).data_version, 3953)

    def test_damaged_file(self):
        for extension in FORMATS:
            path = self.saved(distinct(), extension)
            whole = path.read_bytes()
            for name, data in (("truncated", whole[:-40]), ("empty", b""), ("something else", b"hello"),
                               ("with nothing inside", nbt.dumps({}))):
                with self.subTest((extension, name)):
                    path.write_bytes(data)
                    self.assert_refused(lambda: files.load(path), path.name)

    def test_random_alterations(self):
        """Whatever happens to the file, it is read or refused: never an error of another kind."""
        root = litematic(a=region((0, 0, 0), (3, 2, 1), [AIR, STONE, HOPPER], [0, 1, 2, 1, 0, 1], 2, TileEntities=[
            {"id": "minecraft:hopper", "Items": [], **pos_tag(2, 0, 0)}]))
        whole, dice, path = gzip.decompress(nbt.dumps(root)), random.Random(5141), self.folder / "damagé.litematic"
        refused = 0
        for turn in range(300):
            data = bytearray(whole)
            kind, at = turn % 3, dice.randrange(len(data) - 4)
            if kind == 0:
                del data[at:]
            elif kind == 1:
                data[at] = dice.randrange(256)
            else:
                data[at:at + 4] = dice.choice((b"\x7f\xff\xff\xff", b"\xff\xff\xff\xff", b"\0\x10\0\0"))
            path.write_bytes(data)
            with self.subTest(turn):
                try:
                    files.read(path)
                except FileError:
                    refused += 1
        self.assertGreater(refused, 100)

    def test_values_of_the_wrong_type(self):
        for changes in ({"size": [nbt.Double(1e999), Int(1), Int(1)]}, {"DataVersion": "new"}, {"DataVersion": [Int(1)]},
                        {"palette": Int(3)}, {"size": []}):
            path = self.by_hand("nbt", structure(**changes))
            with self.subTest(str(changes)):
                self.assert_refused(lambda: files.read(path), path.name)

    def test_file_that_swells(self):
        """A small file can hide a huge one: we stop before having decompressed everything."""
        path = self.folder / "bomb.litematic"
        path.write_bytes(gzip.compress(bytes(300 << 20), compresslevel=1))
        self.assertLess(path.stat().st_size, 2 << 20)
        self.assert_refused(lambda: files.read(path), path.name, "over 32 MB once decompressed")
        (self.folder / "raw.nbt").write_bytes(bytes(33 << 20))
        self.assert_refused(lambda: files.read(self.folder / "raw.nbt"), "over 32 MB")
        with patch.object(nbt, "MAX_BYTES", 1 << 20):
            tracemalloc.start()
            self.assert_refused(lambda: files.read(path), "over 1 MB")
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
        self.assertLess(peak, 10 << 20)

    def test_frame_too_large(self):
        """Refused by its size, before reading the cells."""
        big = region((0, 0, 0), (1000, 1, 501), [AIR, STONE], [1], 2)
        far = {"a": region((0, 0, 0), (1, 1, 1), [AIR, STONE], [1], 2),
               "b": region((1000, 0, 500), (1, 1, 1), [AIR, STONE], [1], 2)}
        many = {f"r{i}": region((0, 0, 0), (1000, 1, 250), [AIR, STONE], [1], 2) for i in range(3)}
        schem = sponge3()
        schem["Schematic"].update(Width=Short(1000), Length=Short(501))
        for extension, root in (("litematic", litematic(a=big)), ("litematic", litematic(**far)), ("schem", schem),
                                ("litematic", litematic(**many)), ("nbt", structure(size=[Int(1001), Int(1), Int(501)]))):
            path = self.by_hand(extension, root)
            self.assert_refused(lambda: files.read(path), path.name, "500000")

    def test_data_shorter_than_the_size(self):
        short = region((0, 0, 0), (50, 1, 1), [AIR, STONE], [1], 2)
        schem = sponge3()
        schem["Schematic"]["Blocks"]["Data"] = ByteArray([0, 1, 0, 1, 0])
        for extension, root in (("litematic", litematic(a=short)), ("schem", schem)):
            path = self.by_hand(extension, root)
            self.assert_refused(lambda: files.load(path), path.name, "size")

    def test_impossible_palette_number(self):
        blocks = structure()["blocks"]
        blocks[0]["state"] = Int(7)
        schem = sponge3()
        schem["Schematic"]["Blocks"]["Data"] = ByteArray([0, 1, 0, 1, 0, 9])
        for extension, root in (("nbt", structure(blocks=blocks)), ("schem", schem),
                                ("litematic", litematic(a=region((0, 0, 0), (1, 1, 1), [AIR, STONE], [3], 2)))):
            path = self.by_hand(extension, root)
            self.assert_refused(lambda: files.load(path), path.name, "palette")

    def test_palette_with_holes(self):
        schem = sponge3()
        schem["Schematic"]["Blocks"]["Palette"][HOPPER] = Int(2 ** 31 - 1)
        path = self.by_hand("schem", schem)
        self.assert_refused(lambda: files.load(path), path.name, "palette")

    def test_no_block(self):
        nothing = region((0, 0, 0), (1, 1, 1), [AIR], [0], 2)
        for extension, root in (("nbt", structure(blocks=[])), ("litematic", litematic()), ("litematic", litematic(a=nothing))):
            path = self.by_hand(extension, root)
            self.assert_refused(lambda: files.load(path), path.name, "no block")

    def test_unexpected_types(self):
        odd = region((0, 0, 0), (1, 1, 1), [AIR, STONE], [1], 2, BlockStates=["a"])
        for extension, root in (("litematic", litematic(a=odd)), ("nbt", structure(size="big")),
                                ("schem", {"Schematic": "empty"}), ("nbt", structure(blocks=Int(3)))):
            path = self.by_hand(extension, root)
            self.assert_refused(lambda: files.load(path), path.name)

    def test_two_blocks_in_the_same_cell(self):
        one = region((0, 0, 0), (1, 1, 1), [AIR, STONE], [1], 2)
        for other, refused in ((region((0, 0, 0), (1, 1, 1), [AIR, HOPPER], [1], 2), True), (one, False),
                               (region((0, 0, 0), (1, 1, 1), [AIR, HOPPER], [0], 2), False)):
            path = self.by_hand("litematic", litematic(a=one, b=other))
            if refused:
                self.assert_refused(lambda: files.load(path), path.name, "(0, 0, 0)")
            else:
                self.assertEqual(files.load(path)[0].blocks[0, 0, 0].state, STONE)

    def test_unknown_block_or_position_outside_the_file(self):
        path = self.by_hand("nbt", structure(palette=[{"id": "minecraft:levver"}, state_tag(HOPPER, "id", "properties")]))
        self.assert_refused(lambda: files.load(path), path.name, "minecraft:lever")
        path = self.by_hand("nbt", structure(size=[Int(1), Int(1), Int(1)]))
        self.assert_refused(lambda: files.load(path), path.name, "size")

    def test_unknown_format_version(self):
        schem = sponge3()
        schem["Schematic"]["Version"] = Int(1)
        for extension, root in (("litematic", litematic(version=1)), ("litematic", litematic(version=8)), ("schem", schem)):
            path = self.by_hand(extension, root)
            self.assert_refused(lambda: files.load(path), path.name, "version")


if __name__ == "__main__":
    unittest.main()
