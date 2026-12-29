"""The 3D view. Nothing of the game is copied here: the shapes are read from its jar, if it is installed."""
import json
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from redkit import blocks, plan, view
from redkit.circuit import SIDES, Circuit

JAR = view.jar()
WHITE = (1, 1, 1)
# What the game itself does not show.
INVISIBLE = {"air", "cave_air", "void_air", "barrier", "light", "structure_void", "moving_piston"}


def points(faces: list[view.Face]) -> set[tuple]:
    return {tuple(round(value, 4) for value in corner) for face in faces for corner in face.corners}


def cube(side: int, state: str = "stone") -> Circuit:
    c = Circuit()
    for i in range(side ** 3):
        c.set((i % side, i // side % side, i // side ** 2), state)
    return c


def packed(folder: Path, name: str, files: dict[str, dict | str | bytes]) -> Path:
    """A resource pack written for the test. The paths start from assets/minecraft, except pack.mcmeta."""
    path = folder / f"{name}.zip"
    with zipfile.ZipFile(path, "w") as file:
        for inner, content in files.items():
            file.writestr(inner if inner == "pack.mcmeta" else view.ASSETS + inner,
                          json.dumps(content) if type(content) is dict else content)
    return path


def numbered(image: bytes = b"\x89PNG from the pack") -> dict:
    """Stone, with a picture of its own."""
    return {"blockstates/stone.json": {"variants": {"": {"model": "minecraft:block/number"}}},
            "models/block/number.json": {"parent": "minecraft:block/cube_all", "textures": {"all": "minecraft:block/number"}},
            "textures/block/number.png": image}


class NoPack(unittest.TestCase):
    """The user's packs must change nothing to the tests."""
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.packs = Path(holder.name)
        without = patch.object(view, "PACKS", self.packs)
        without.start()
        self.addCleanup(without.stop)


def embedded(fragment: str) -> dict:
    return json.loads(re.search(r'<script type="application/json"[^>]*>(.*?)</script>', fragment, re.DOTALL)[1])


@unittest.skipUnless(JAR, "game jar missing: it comes with the first launch of the lab")
class Shapes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.assets = view.Assets(JAR)

    def faces(self, state: str, texture: str = "") -> list[view.Face]:
        return [face for face in self.assets.faces(state) if texture in face.texture]

    def test_colour_of_the_wire(self):
        for power, wanted in ((15, (1, .2, 0)), (0, (.3, 0, 0))):
            colors = {face.color for face in self.faces(f"redstone_wire[east=side,west=side,power={power}]")} - {WHITE}
            self.assertEqual(len(colors), 1)
            for found, value in zip(colors.pop(), wanted):
                self.assertAlmostEqual(found, value, 5)

    def test_face_of_the_observer(self):
        for facing, step in SIDES.items():
            axis = next(i for i, value in enumerate(step) if value)
            front, = self.faces(f"observer[facing={facing}]", "observer_front")
            with self.subTest(facing):
                self.assertEqual((front.side, front.cull), (facing, facing))
                self.assertEqual({round(corner[axis], 4) for corner in front.corners}, {max(step[axis], 0)})

    def test_moving_torch_of_the_repeater(self):
        def torches(delay: int) -> set[tuple]:
            return points(self.faces(f"repeater[facing=south,delay={delay}]", "redstone_torch"))

        near, far = torches(1), torches(4)
        fixed = near & far
        self.assertTrue(fixed)
        self.assertEqual({(x, y, round(z + 6 / 16, 4)) for x, y, z in near - fixed}, far - fixed)

    def test_spout_of_the_hopper(self):
        low = [point for point in points(self.faces("hopper[facing=west]")) if point[1] < .5]
        self.assertEqual(min(x for x, _, _ in low), 0)
        self.assertLess(max(x for x, _, _ in low), 1)

    def test_latch_of_the_chest(self):
        for facing in ("north", "south", "west", "east"):
            step = SIDES[facing]
            axis = 0 if step[0] else 2
            values = [point[axis] for point in points(self.faces(f"chest[facing={facing}]"))]
            with self.subTest(facing):
                self.assertEqual((min(values) == 0, max(values) == 1), (step[axis] < 0, step[axis] > 0))

    def test_stairs_whose_texture_does_not_turn(self):
        """The top follows the world and not the block, otherwise two neighbouring stairs would show."""
        for facing in ("north", "south", "west", "east"):
            tops = [face for face in self.faces(f"oak_stairs[facing={facing}]") if face.side == "up"]
            self.assertTrue(tops)
            for face in tops:
                for (x, _, z), (u, v) in zip(face.corners, face.uv):
                    self.assertAlmostEqual(u, x, 5)
                    self.assertAlmostEqual(v, z, 5)

    def test_water(self):
        source, falling = (points(self.faces(f"water[level={level}]")) for level in (0, 8))
        self.assertLess(max(y for _, y, _ in source), 1)
        self.assertEqual(max(y for _, y, _ in falling), 1)
        self.assertTrue(self.faces("oak_slab[waterlogged=true]", "water_still"))
        self.assertFalse(self.faces("oak_slab[waterlogged=false]", "water_still"))
        # The water of a cauldron is blue; lava and snow keep their colour.
        self.assertNotEqual({face.color for face in self.faces("water_cauldron[level=3]", "water")}, {WHITE})
        self.assertEqual({face.color for face in self.faces("lava_cauldron")}, {WHITE})

    def test_every_block_of_the_game(self):
        textures = set()
        # Rare states, which the default states do not show.
        others = ["chest[type=left]", "trapped_chest[type=right]", "oxidized_copper_chest[type=left]",
                  "oak_hanging_sign[rotation=3]", "icicle[vertical_direction=up]", "red_shulker_box[facing=down]",
                  "redstone_wire[north=up,east=side,power=7]", "oak_trapdoor[half=top,open=true,facing=west]"]
        for state in [*blocks.data()["blocks"], *others]:
            name = state.removeprefix("minecraft:").split("[")[0]
            with self.subTest(state):
                faces = self.assets.faces(state)
                self.assertEqual(bool(faces), name not in INVISIBLE)
                for face in faces:
                    textures.add(face.texture)
                    self.assertEqual((len(face.corners), len(face.uv)), (4, 4))
                    self.assertTrue(all(0 <= value <= 1 for pair in face.uv for value in pair), face)
        for texture in textures:
            with self.subTest(texture):
                self.assertTrue(self.assets.texture(texture).startswith(b"\x89PNG"))


@unittest.skipUnless(JAR, "game jar missing: it comes with the first launch of the lab")
class Packs(NoPack):
    def test_the_pack_comes_before_the_game(self):
        game, assets = view.Assets(JAR), view.Assets(JAR, [packed(self.packs, "one", numbered())])
        self.assertEqual({face.texture for face in assets.faces("stone")}, {"block/number"})
        self.assertEqual(assets.texture("block/number"), b"\x89PNG from the pack")
        self.assertEqual(assets.faces("dirt"), game.faces("dirt"))
        self.assertEqual(assets.texture("block/dirt"), game.texture("block/dirt"))

    def test_the_first_pack_wins(self):
        both = [packed(self.packs, name, numbered(name.encode())) for name in ("one", "two")]
        self.assertEqual(view.Assets(JAR, both).texture("block/number"), b"one")

    def test_block_badly_described_by_the_pack(self):
        """A pack may be badly written, or made for another version: the block then keeps the look of the game."""
        one = {"variants": {"": {"model": "minecraft:block/number"}}}
        cases = {"unreadable json": {"blockstates/stone.json": "{"},
                 "unexpected shape": {"blockstates/stone.json": "[]"},
                 "missing model": {"blockstates/stone.json": one},
                 "missing image": {name: value for name, value in numbered().items() if not name.endswith("png")},
                 "unknown side": numbered() | {"models/block/number.json": {
                     "textures": {"all": "block/stone"},
                     "elements": [{"from": [0, 0, 0], "to": [16, 16, 16],
                                   "faces": {"up": {"texture": "#all", "cullface": "bottom"}}}]}}}
        game = view.Assets(JAR).faces("stone")
        for number, (why, files) in enumerate(cases.items()):
            with self.subTest(why):
                self.assertEqual(view.Assets(JAR, [packed(self.packs, str(number), files)]).faces("stone"), game)

    def test_page(self):
        about = {"pack": {"description": "§7v1 §cby\n<b>Someone's"}}
        packed(self.packs, "My pack", numbered() | {"pack.mcmeta": about})
        fragment = view.html(cube(1))
        self.assertEqual(len(embedded(fragment)["textures"]), 1)
        self.assertIn("Mojang textures read from your game, and from My pack (v1 by &lt;b&gt;Someone&#x27;s): keep this page to "
                      "yourself.", fragment)

    def test_pack_without_a_description(self):
        for name, about in (("a", {"pack": {}}), ("b", {"pack": {"description": {"text": "rich"}}}), ("c", "{")):
            packed(self.packs, name, numbered() | {"pack.mcmeta": about})
        self.assertIn("read from your game, and from a, b, c: keep", view.html(cube(1)))

    def test_file_that_is_not_a_pack(self):
        """The page is written after the trials: a damaged file must not lose them."""
        (self.packs / "other.zip").write_bytes(b"not a zip")
        whole = packed(self.packs, "cut", numbered())
        # The end is there, but the list of files is damaged.
        whole.write_bytes(whole.read_bytes().replace(b"PK\x01\x02", b"PK\x01\x00"))
        self.assertIn("Mojang textures read from your game: keep this page to yourself. Unreadable, ignored: cut.zip, "
                      "other.zip.", view.html(cube(1)))

    def test_locked_or_damaged_pack(self):
        """The list of files can be read, their contents cannot."""
        locked, damaged = (packed(self.packs, name, numbered() | {"pack.mcmeta": {"pack": {"description": "x" * 4000}}})
                           for name in ("with a password", "damaged contents"))
        data = bytearray(locked.read_bytes())
        for signature, flags in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
            at = data.find(signature)
            while at >= 0:
                data[at + flags] |= 1
                at = data.find(signature, at + 1)
        locked.write_bytes(data)
        with zipfile.ZipFile(damaged) as file:
            names = {name: file.read(name) for name in file.namelist()}
        with zipfile.ZipFile(damaged, "w", zipfile.ZIP_DEFLATED) as file:
            for name, content in names.items():
                file.writestr(name, content)
        data = bytearray(damaged.read_bytes())
        start = data.find(b"pack.mcmeta") + len(b"pack.mcmeta")
        data[start:start + 6] = b"\xff" * 6
        damaged.write_bytes(data)
        self.assertIn("Unreadable, ignored: damaged contents.zip, with a password.zip.", view.html(cube(1)))


@unittest.skipUnless(JAR, "game jar missing: it comes with the first launch of the lab")
class Fragment(NoPack):
    def test_only_what_is_used(self):
        c = cube(3)
        c.port("in </script><b>", (2, 1, 0), "west")
        fragment = view.html(c.moved(4, 0, -7))
        data = embedded(fragment)
        self.assertEqual((len(data["textures"]), len(data["shapes"]), len(data["cells"])), (1, 1, 27 * 4))
        self.assertTrue(data["textures"][0].startswith("data:image/png;base64,"))
        self.assertEqual(data["shapes"][0]["name"], "stone")
        self.assertEqual((data["low"], data["size"]), ([4, 0, -7], [3, 3, 3]))
        self.assertEqual(data["ports"], {"in </script><b>": [6, 1, -7]})
        self.assertNotIn("</script><b>", fragment)
        self.assertIn("Mojang textures read from your game: keep this page to yourself.", fragment)

    def test_complete_and_self_contained_page(self):
        for game in (False, True):
            page = plan.page(cube(2, "glass"), "</script><b>Title", game=game)
            with self.subTest(game=game):
                self.assertIsNone(re.search(r"https?:|(?<![.\w])src=|href=|url\(|@import|<script[^>]+src|import\(", page))
                self.assertEqual(page.count("<script"), 2)
                self.assertNotIn("</script><b>", page)
                self.assertIn("<canvas", page)

    def test_reserved_cell_invisible(self):
        c = cube(1)
        c.set((3, 0, 0), "air")
        data = embedded(view.html(c))
        self.assertEqual((data["cells"], data["size"]), ([0, 0, 0, 0], [4, 1, 1]))


class Unknown(NoPack):
    """The page is written after the trials: an impossible drawing must not lose them."""
    def drawn(self, files: dict) -> tuple[dict, str]:
        """A stone and a glass, in a game that only has these files."""
        c, folder = cube(1), self.packs / "game"
        c.set((1, 0, 0), "glass")
        folder.mkdir(exist_ok=True)
        with patch.object(view, "jar", return_value=packed(folder, str(len(files)), files)):
            fragment = view.html(c)
        return {shape["name"]: shape["faces"] for shape in embedded(fragment)["shapes"]}, fragment

    def test_unknown_shape(self):
        described = numbered() | {"models/block/cube_all.json": {"elements": [{"from": [0, 0, 0], "to": [16, 8, 16],
                                  "faces": {"up": {"texture": "#all"}}}]}}
        shapes, fragment = self.drawn(described)
        self.assertEqual((len(shapes["stone"]), len(shapes["glass"])), (1, 6))
        self.assertEqual(len({face[0] for face in shapes["glass"]}), 1)
        self.assertIn("Unknown shape, drawn as a cube: glass.", fragment)
        without_image = {name: value for name, value in described.items() if not name.endswith("png")}
        shapes, fragment = self.drawn(without_image)
        self.assertEqual(len(shapes["stone"]), 6)
        self.assertIn("Unknown shape, drawn as a cube: glass, stone.", fragment)

    def test_nothing_to_say_otherwise(self):
        self.assertNotIn("Unknown shape", view.html(cube(1)))


class WithoutGame(unittest.TestCase):
    def test_the_rest_of_the_page_works(self):
        c = cube(1, "hopper")
        with patch.object(view, "jar", return_value=None):
            page = plan.page(c, "Filter", game=True)
        self.assertNotIn("<script", page)
        self.assertNotIn("<canvas", page)
        for text in ("No 3D view", "<table", "1 hopper"):
            self.assertIn(text, page)

    def test_other_game_version(self):
        """The textures of another version might be missing: no view rather than a wrong view."""
        with patch.object(blocks, "data", return_value={"game_version": "1.0"}):
            self.assertIsNone(view.jar())


if __name__ == "__main__":
    unittest.main()
