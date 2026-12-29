import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
# At the end: modules of the two folders share names.
sys.path.append(str(ROOT / "tests" / "lab"))

from test_broken import delayed_lamp
from test_contents import item_filter

from redkit import nbt, plan, view
from redkit.circuit import Circuit
from redkit.nbt import Byte, Int

DELAYED_LAMP = """\
Layer 1, y = 0
     0   1   2
 0   a   a   .

Layer 2, y = 1
     0   1   2
 0   V   R→2 L

North at the top, east on the right. The arrow shows the output; ⊙ up, ⊗ down.
L redstone_lamp · R repeater, with its delay · V lever · a stone · . empty
"""


def setUpModule():
    # The 3D view has its own tests, and opening the game jar takes a second per page.
    without = patch.object(view, "jar", return_value=None)
    without.start()
    unittest.addModuleCleanup(without.stop)


def held(slot: int, item: str, count: int, name: str = "") -> dict:
    more = {"components": {"minecraft:custom_name": name}} if name else {}
    return {"Slot": Byte(slot), "id": f"minecraft:{item}", "count": Int(count), **more}


def settled_filter() -> Circuit:
    """The filter with its contents written as the game reads them."""
    data = item_filter()["circuit"]
    for block in data["blocks"]:
        if block.pop("items", None):
            block["nbt"] = nbt.text({"TransferCooldown": Int(0), "Items": [
                held(0, "stone", 41), *(held(slot, "stick", 1, "filter") for slot in range(1, 5))]})
    return Circuit.from_json(data)


def one(state: str, **contents) -> Circuit:
    c = Circuit()
    c.set((0, 0, 0), state, **contents)
    return c


class Layers(unittest.TestCase):
    def test_exact_text(self):
        self.assertEqual(plan.layers(Circuit.from_json(delayed_lamp()["circuit"])), DELAYED_LAMP)

    def test_directions_and_settings(self):
        for state, cell in (
                # The output is opposite facing.
                ("repeater[facing=west,delay=3]", "R→3"), ("comparator[facing=north]", "C↓"),
                ("comparator[facing=north,mode=subtract]", "C↓-"), ("observer[facing=up]", "O⊗"),
                # The output is on the facing side.
                ("hopper[facing=east]", "H→"), ("hopper[facing=down]", "H⊗"), ("piston[facing=up]", "P⊙"),
                ("sticky_piston[facing=west]", "K←"), ("dispenser[facing=south]", "E↓"), ("dropper[facing=north]", "D↑"),
                ("crafter[orientation=west_up]", "F←"), ("crafter[orientation=up_west]", "F⊙"),
                # No output: away from the support, or nothing if it is below.
                ("lever[face=floor,facing=east]", "V"), ("lever[face=ceiling]", "V⊗"),
                ("lever[face=floor,powered=true]", "V+"), ("lever[face=wall,facing=east,powered=true]", "V→+"),
                ("lever[face=wall,facing=south]", "V↓"), ("redstone_torch", "T"),
                ("redstone_wall_torch[facing=west]", "T←"), ("chest[facing=south]", "a↓"), ("stone", "a"),
                ("redstone_wire", "•"), ("redstone_wire[east=side,west=up]", "─"),
                ("redstone_wire[north=side,south=side,east=side,west=side]", "┼")):
            with self.subTest(state):
                lines = plan.layers(one(state)).splitlines()
                self.assertEqual(lines[2].split(), ["0", cell])
                self.assertIn(state.split("[")[0], lines[-1])

    def test_what_an_arrow_without_an_output_means(self):
        self.assertIn("support", plan.layers(one("lever[face=wall]")).splitlines()[-1])
        self.assertIn("looks", plan.layers(one("chest")).splitlines()[-1])

    def test_reserved_cell_and_offset(self):
        c = Circuit()
        c.set((10, 4, -1), "stone")
        c.set((11, 4, -1), "air")
        c.set((12, 4, 0), "glass")
        self.assertEqual(plan.layers(c).splitlines()[:4],
                         ["Layer 1, y = 4", "     10  11  12", "-1   a   ×   .", " 0   .   .   b"])
        self.assertIn("× to be left empty", plan.layers(c))

    def legend(self, *states: str) -> str:
        c = Circuit()
        for x, state in enumerate(states):
            c.set((x, 0, 0), state)
        return plan.layers(c).splitlines()[-1]

    def test_settings_for_the_builder(self):
        """The layers are the reference: two blocks that are not placed alike do not have the same letter there."""
        for states, expected in (
                (("oak_slab", "oak_slab[type=top]", "oak_slab[type=double]"),
                 "a oak_slab[type=bottom] · b oak_slab[type=top] · c oak_slab[type=double] · . empty"),
                (("rail", "rail[shape=east_west]"), "a rail[shape=north_south] · b rail[shape=east_west] · . empty"),
                (("daylight_detector[power=7]", "daylight_detector[inverted=true]"),
                 "a daylight_detector · b daylight_detector[inverted=true] · . empty"),
                (("note_block[note=3]", "note_block[instrument=bass,note=3]"), "a note_block[note=3] · . empty"),
                (("copper_bulb", "copper_bulb[lit=true,powered=true]"), "a copper_bulb · b copper_bulb[lit=true] · . empty"),
                (("oak_leaves[distance=1,waterlogged=true]",), "a oak_leaves[waterlogged=true] · . empty")):
            with self.subTest(states):
                self.assertEqual(self.legend(*states), expected)
        for one_way, other in (("chest", "chest[type=left]"), ("oak_trapdoor", "oak_trapdoor[half=top]"),
                               ("oak_trapdoor", "oak_trapdoor[open=true]"), ("oak_stairs", "oak_stairs[half=top]"),
                               ("oak_door[hinge=left]", "oak_door[hinge=right]"), ("composter", "composter[level=8]"),
                               ("candle", "candle[candles=2]"), ("lantern", "lantern[hanging=true]"),
                               ("vine[north=true]", "vine[east=true]")):
            with self.subTest(other):
                self.assertIn(" · b", self.legend(one_way, other))

    def test_lever_to_use(self):
        """Placed by hand, it is off: if it must be on at rest, that has to be said."""
        self.assertEqual(self.legend("lever[face=floor]"), "V lever · . empty")
        self.assertEqual(self.legend("lever[face=floor,powered=true]"), "V lever, + to be used by the player · . empty")

    def test_what_the_game_sets_by_itself_adds_no_clutter(self):
        for states in (("oak_fence", "oak_fence[east=true]"), ("oak_stairs", "oak_stairs[shape=inner_left]"),
                       ("oak_fence_gate", "oak_fence_gate[in_wall=true,powered=true]"),
                       ("light_weighted_pressure_plate", "light_weighted_pressure_plate[power=4]")):
            with self.subTest(states):
                self.assertNotIn(" · b", self.legend(*states))

    def test_water_and_piston_head(self):
        """The builder places the source and the piston; the rest comes by itself."""
        self.assertEqual(self.legend("water", "water[level=1]", "water[level=2]"),
                         "a water, source · b water, flows on its own · . empty")
        self.assertIn("piston_head, comes with the piston", self.legend("piston_head[type=sticky]"))

    def test_columns_aligned_beyond_100(self):
        c = Circuit()
        c.set((0, 0, 99), "stone")
        c.set((1, 0, 100), "stone")
        self.assertEqual(plan.layers(c).splitlines()[1:4], ["      0   1", " 99   a   .", "100   .   a"])

    def test_more_than_26_different_blocks(self):
        c = Circuit()
        names = [f"{color}_{kind}" for color in ("white", "orange", "magenta", "light_blue", "yellow", "lime", "pink")
                 for kind in ("wool", "concrete", "terracotta", "stained_glass")]
        for x, name in enumerate(names):
            c.set((x, 0, 0), name)
        cells = plan.layers(c).splitlines()[2].split()[1:]
        self.assertEqual(len(set(cells)), 28)


class Materials(unittest.TestCase):
    def test_filter(self):
        self.assertEqual(list(plan.materials(settled_filter()).items()), [
            ("stone", 7), ("redstone", 3), ("hopper", 2), ("chest", 1), ("comparator", 1), ("redstone_torch", 1),
            ("repeater", 1)])

    def test_blocks_that_are_not_worth_one_item(self):
        for states, expected in (
                (["oak_door[half=lower]", "oak_door[half=upper]"], {"oak_door": 1}),
                (["red_bed[part=foot]", "red_bed[part=head]"], {"red_bed": 1}),
                (["sunflower[half=lower]", "sunflower[half=upper]"], {"sunflower": 1}),
                (["oak_slab[type=double]", "oak_slab[type=top]"], {"oak_slab": 3}),
                (["candle[candles=4]"], {"candle": 4}), (["snow[layers=3]"], {"snow": 3}),
                (["piston[extended=true]", "piston_head"], {"piston": 1}),
                (["oak_trapdoor[half=top]", "chest[type=left]"], {"chest": 1, "oak_trapdoor": 1}),
                (["water", "water[level=1]", "water[level=8]", "air"], {"water (no item)": 1}),
                (["oak_slab[waterlogged=true]"], {"oak_slab": 1, "water (no item)": 1})):
            c = Circuit()
            for x, state in enumerate(states):
                c.set((x, 0, 0), state)
            with self.subTest(states):
                self.assertEqual(plan.materials(c), expected)


class ContentsOf(unittest.TestCase):
    def test_filter(self):
        self.assertEqual(plan.contents(settled_filter()),
                         ["hopper (0, 3, 0): 41 stone (slot 0), 4 × 1 stick “filter” (slots 1 to 4)"])

    def test_item_without_a_number_or_slot(self):
        """Other tools leave them out; the game then reads 1 item, slot 0."""
        c = Circuit()
        c.set((0, 0, 0), "hopper", nbt='{Items:[{id:"minecraft:stone"}]}')
        self.assertEqual(plan.contents(c), ["hopper (0, 0, 0): 1 stone (slot 0)"])

    def test_other_data(self):
        for state, tag, expected in (
                ("chest", "{Items:[]}", []), ("comparator", "{OutputSignal:3}", []),
                ("chest", '{Items:[{Slot:3b,id:"minecraft:stone",count:64},{Slot:9b,id:"minecraft:stone",count:64}]}',
                 ["chest (0, 0, 0): 2 × 64 stone (slots 3, 9)"]),
                ("crafter", "{Items:[],crafting_ticks_remaining:0,disabled_slots:[I;2,5],triggered:0}",
                 ["crafter (0, 0, 0): {disabled_slots:[I;2,5]}"])):
            with self.subTest(tag):
                self.assertEqual(plan.contents(one(state, nbt=tag)), expected)


class EmptySlot(unittest.TestCase):
    def test_nameless_item_ignored(self):
        """An empty slot of an old schematic is not an item."""
        c = Circuit()
        c.set((0, 0, 0), "hopper", nbt="{Items:[{Slot:0b,count:1}]}")
        self.assertEqual(plan.contents(c), [])


class Page(unittest.TestCase):
    def test_everything_is_there(self):
        page = plan.page(settled_filter(), "Stone filter", note="Tested in 26.4.1")
        self.assertEqual(page.count("<table"), 4)
        self.assertIn('title="minecraft:repeater[delay=1,facing=east,locked=false,powered=false]"', page)
        for text in ("<title>Stone filter</title>", "Tested in 26.4.1", "41 stone (slot 0)", "redstone_torch",
                     "in (0, 3, 0)"):
            self.assertIn(text, page)

    def test_escaped_names(self):
        c = one("chest", nbt=nbt.text({"Items": [held(0, "stone", 1, "<script>alert(1)</script>")]}))
        page = plan.page(c, "<b>bold</b> & co", note="<i>")
        # Those of the 3D view, and no other.
        self.assertEqual(re.findall("<script[^>]*>", page), ['<script type="application/json" id="view-data">', "<script>"])
        self.assertNotIn("<script>alert", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertIn("&lt;b&gt;bold&lt;/b&gt; &amp; co", page)
        self.assertNotIn("<i>", page)

    def test_credits(self):
        c = one("stone")
        c.credits = ["<b>Delay</b>, by Alice, https://github.com/o/one?a=1&b=2", "Other, by Bob, javascript:alert(1)"]
        page = plan.page(c, "x")
        self.assertIn('Credits: &lt;b&gt;Delay&lt;/b&gt;, by Alice, <a href="https://github.com/o/one?a=1&amp;b=2">', page)
        self.assertEqual(page.count("href="), 1)
        self.assertNotIn("Credits", plan.page(one("stone"), "x"))


if __name__ == "__main__":
    unittest.main()
