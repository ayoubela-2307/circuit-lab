"""Our own drawing of the blocks. The game is only used to check the shapes, if it is installed."""
import itertools
import re
import struct
import sys
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from redkit import blocks, look, plan, view
from redkit.circuit import OPPOSITE, SIDES, Circuit

LOOK, JAR = look.Look(), view.jar()


def marks(state: str) -> set[str]:
    return {face.texture.split(" ")[2] for face in LOOK.faces(state)} - {"-"}


def states(name: str) -> list[str]:
    props = blocks.data()["blocks"][f"minecraft:{name}"]["properties"]
    return [name + "[" + ",".join(f"{key}={value}" for key, value in zip(props, values)) + "]"
            for values in itertools.product(*props.values())]


def frame(faces: list[view.Face]) -> list[float]:
    points = [corner for face in faces for corner in face.corners]
    return [pick(point[axis] for point in points) for pick in (min, max) for axis in range(3)]


def pointed(face: view.Face, way: str) -> str:
    """The side of the world an arrow shows, for an arrow that points this way in its picture."""
    # In a picture, u grows to the right and v downward.
    (tail, tip) = {"up": ((.5, 1), (.5, 0)), "down": ((.5, 0), (.5, 1)), "left": ((1, .5), (0, .5)), "right": ((0, .5), (1, .5))}[way]
    (u0, v0), (_, v1), _, (u1, _) = face.uv
    origin, down, _, right = face.corners

    def place(u: float, v: float) -> list[float]:
        return [o + (r - o) * (u - u0) / (u1 - u0) + (d - o) * (v - v0) / (v1 - v0) for o, r, d in zip(origin, right, down)]

    step = [b - a for a, b in zip(place(*tail), place(*tip))]
    return max(SIDES, key=lambda side: sum(a * b for a, b in zip(SIDES[side], step)))


class Every(unittest.TestCase):
    def test_every_block_of_the_game(self):
        textures = set()
        for state in blocks.data()["blocks"]:
            with self.subTest(state):
                faces = LOOK.faces(state)
                self.assertEqual(bool(faces), state.removeprefix("minecraft:") not in view.INVISIBLE)
                for face in faces:
                    textures.add(face.texture)
                    self.assertTrue(all(0 <= value <= 1 for pair in face.uv for value in pair), face)
        self.assertGreater(len(textures), 500)

    def test_every_state_of_the_components(self):
        for name in ("redstone_wire", "repeater", "comparator", "observer", "piston", "sticky_piston", "piston_head", "hopper",
                     "dispenser", "crafter", "lever", "stone_button", "redstone_wall_torch", "powered_rail", "rail", "chest",
                     "oak_door", "oak_trapdoor", "oak_fence_gate", "stone_stairs", "target", "note_block", "composter", "oak_sign"):
            for state in states(name):
                self.assertTrue(LOOK.faces(state), state)

    def test_pictures_are_real_png(self):
        for name in {face.texture for state in ("repeater", "glass", "jukebox", "redstone_wire[power=13]") for face in LOOK.faces(state)}:
            data = LOOK.texture(name)
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(struct.unpack(">II", data[16:24]), (look.SIZE, look.SIZE))
            at = data.index(b"IDAT")
            length = struct.unpack(">I", data[at - 4:at])[0]
            self.assertEqual(len(zlib.decompress(data[at + 4:at + 4 + length])), look.SIZE * (4 * look.SIZE + 1))

    def test_rare_block_says_its_name(self):
        self.assertEqual(marks("brewing_stand"), {"name:brewing_stand"})
        self.assertEqual(marks("stone_bricks"), set())


class States(unittest.TestCase):
    def test_strength_of_the_wire(self):
        for power in range(16):
            self.assertEqual(marks(f"redstone_wire[power={power}]"), {f"small:{power}"})
        colors = {LOOK.faces(f"redstone_wire[power={power}]")[0].texture.split(" ")[0] for power in range(16)}
        self.assertEqual(len(colors), 16)

    def test_repeater_and_comparator(self):
        for delay in range(1, 5):
            self.assertIn(f"big:{delay}", marks(f"repeater[delay={delay}]"))
        self.assertIn("big:-", marks("comparator[mode=subtract]"))
        self.assertIn("big:≥", marks("comparator[mode=compare]"))
        self.assertNotEqual(LOOK.faces("repeater[locked=true]"), LOOK.faces("repeater[locked=false]"))

    def test_on_and_off(self):
        for name, key in (("redstone_lamp", "lit"), ("redstone_torch", "lit"), ("redstone_wall_torch", "lit"), ("lever", "powered"),
                          ("stone_button", "powered"), ("repeater", "powered"), ("comparator", "powered"), ("observer", "powered"),
                          ("powered_rail", "powered"), ("hopper", "enabled"), ("dropper", "triggered"), ("piston", "extended")):
            with self.subTest(name):
                self.assertNotEqual(*({face.texture for face in LOOK.faces(f"{name}[{key}={value}]")} for value in ("true", "false")))

    def test_figures_stay_upright(self):
        for facing in ("north", "south", "west", "east"):
            figure, = [face for face in LOOK.faces(f"repeater[facing={facing}]") if " big:" in face.texture]
            self.assertEqual((pointed(figure, "up"), pointed(figure, "right")), ("north", "east"))

    def test_arrows_show_the_output(self):
        """The rule of the layers: ahead for a hopper, behind for a repeater."""
        for name in ("repeater", "comparator", "observer", "piston", "sticky_piston", "hopper", "dispenser", "dropper"):
            for facing in blocks.data()["blocks"][f"minecraft:{name}"]["properties"]["facing"]:
                wanted = OPPOSITE[facing] if name in plan.OUTPUT_BEHIND else facing
                shown = set()
                for face in LOOK.faces(f"{name}[facing={facing}]"):
                    kind, _, way = face.texture.split(" ")[2].partition(":")
                    if kind in ("arrow", "after", "aside", "tip"):
                        shown.add(pointed(face, way or "up"))
                with self.subTest(name, facing=facing):
                    self.assertEqual(shown, {wanted} if (name, facing) != ("hopper", "down") else set())


@unittest.skipUnless(JAR, "game jar missing: it comes with the first launch of the lab")
class LikeTheGame(unittest.TestCase):
    """A handle, a spout or a step on the wrong side would mislead: the room each state takes must be that of the game."""
    def test_room_of_each_state(self):
        game = view.Assets(JAR)
        for name in ("repeater", "comparator", "observer", "hopper", "dropper", "crafter", "redstone_torch", "redstone_wall_torch",
                     "lever", "stone_button", "powered_rail", "rail", "chest", "barrel", "stone_brick_stairs", "stone_slab",
                     "oak_trapdoor", "oak_door", "oak_wall_sign", "oak_sign", "ladder", "lightning_rod", "glass_pane"):
            for state in states(name):
                for ours, theirs in zip(frame(LOOK.faces(state)), frame(game.faces(state))):
                    self.assertAlmostEqual(ours, theirs, delta=3 / 16, msg=state)


class Shared(unittest.TestCase):
    """The page to send to others."""
    def circuit(self) -> Circuit:
        c = Circuit()
        c.set((0, 0, 0), "stone_bricks")
        c.set((0, 1, 0), "redstone_wire")
        c.set((1, 0, 0), "chest")
        return c

    def test_nothing_of_the_game(self):
        with patch.object(view, "Assets", side_effect=AssertionError("the game was read")), \
                patch.object(view, "jar", side_effect=AssertionError("the game was looked for")):
            page = plan.page(self.circuit(), "Door")
        self.assertIn("without any file of the game: this page can be shared.", page)
        self.assertNotIn("keep this page to yourself", page)
        self.assertIn("<canvas", page)

    def test_only_walls_become_transparent(self):
        for name, wanted in (("stone_bricks", True), ("glass", True), ("oak_stairs", True), ("white_wool", True), ("redstone_wire", False),
                             ("repeater", False), ("chest", False), ("lever", False), ("slime_block", False), ("redstone_lamp", False),
                             ("sticky_piston", False), ("piston_head", False), ("water", False), ("target", False), ("iron_door", False)):
            with self.subTest(name):
                self.assertEqual(blocks.decor(name), wanted)
        self.assertEqual(len(re.findall('"decor":true', look.html(self.circuit()))), 1)

    def test_controls(self):
        page = look.html(self.circuit())
        self.assertIn("See through the walls", page)
        self.assertIn("Save a picture", page)

    def test_both_pages(self):
        with patch.object(view, "jar", return_value=None):
            self.assertEqual(list(plan.pages(self.circuit(), "Door")), ["plan.html"])

    @unittest.skipUnless(JAR, "game jar missing: it comes with the first launch of the lab")
    def test_both_pages_with_the_game(self):
        pages = plan.pages(self.circuit(), "Door")
        self.assertEqual(list(pages), ["plan.html", "plan-game.html"])
        self.assertIn("keep this page to yourself", pages["plan-game.html"])
        self.assertIn("this page can be shared", pages["plan.html"])


if __name__ == "__main__":
    unittest.main()
