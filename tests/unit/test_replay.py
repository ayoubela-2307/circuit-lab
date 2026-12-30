"""What the view replays: the states recorded in game, and the blocks that a piston moves."""
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from redkit import look, plan, replay
from redkit.blocks import full
from redkit.circuit import Circuit
from redkit.replay import Slide

EXTEND, RETRACT = 0, 1
# The game numbers the directions: down, up, north, south, west, east.
UP, EAST = 1, 5
STONE, AIR = "minecraft:stone", "minecraft:air"
MOVING = "minecraft:moving_piston[facing=east,type=normal]"
NOTHING = {"steps": []}


def piston(extended: bool, name: str = "sticky_piston") -> str:
    return full(f"{name}[facing=east,extended={str(extended).lower()}]")


def head(kind: str = "sticky") -> str:
    return full(f"piston_head[facing=east,type={kind}]")


def block(t: int, pos: tuple, old: str, new: str) -> dict:
    return {"t": t, "n": 0, "type": "block", "pos": list(pos), "old": old, "new": new}


def event(t: int, pos: tuple, a: int, b: int = EAST, name: str = "sticky_piston") -> dict:
    return {"t": t, "n": 0, "type": "block_event", "pos": list(pos), "block": f"minecraft:{name}", "a": a, "b": b}


def lever(on: bool) -> str:
    return full(f"lever[face=floor,facing=north,powered={str(on).lower()}]")


# A piston at x=0 that pushes the two identical stones at x=1 and 2, written in the order of the game: from the far end.
PUSH = [event(6, (0, 0, 0), EXTEND),
        block(6, (3, 0, 0), AIR, MOVING), block(6, (2, 0, 0), STONE, MOVING), block(6, (1, 0, 0), STONE, MOVING),
        block(6, (0, 0, 0), piston(False), piston(True))]
PUSHED = [block(8, (3, 0, 0), MOVING, STONE), block(8, (2, 0, 0), MOVING, STONE), block(8, (1, 0, 0), MOVING, head())]
# The same one takes back the closest stone.
PULL = [event(20, (0, 0, 0), RETRACT),
        block(20, (0, 0, 0), piston(True), MOVING), block(20, (1, 0, 0), head(), AIR),
        block(20, (1, 0, 0), AIR, MOVING), block(20, (2, 0, 0), STONE, AIR)]
PULLED = [block(22, (0, 0, 0), MOVING, piston(False)), block(22, (1, 0, 0), MOVING, STONE)]


class Changes(unittest.TestCase):
    def test_last_state_of_the_tick(self):
        found = replay.read([block(5, (0, 0, 0), lever(False), lever(True)), block(7, (0, 0, 0), lever(True), lever(False)),
                             block(7, (0, 0, 0), lever(False), lever(True)), block(9, (0, 0, 0), lever(True), lever(False))],
                            NOTHING)
        # At tick 7 it comes back to what it was: nothing to show.
        self.assertEqual(found.changes, [(5, (0, 0, 0), lever(True)), (9, (0, 0, 0), lever(False))])
        self.assertEqual((found.slides, found.end, found.cut), ([], 9, False))

    def test_full_states(self):
        found = replay.read([block(1, (0, 0, 0), "minecraft:lever", "minecraft:lever[powered=true]")], NOTHING)
        self.assertEqual(found.changes[0][2], full("lever[powered=true]"))

    def test_before_tick_0(self):
        found = replay.read([block(-8, (0, 0, 0), lever(False), lever(True)), block(4, (0, 0, 0), lever(True), lever(False))],
                            NOTHING)
        self.assertEqual([t for t, _, _ in found.changes], [-8, 4])

    def test_other_events_ignored(self):
        self.assertEqual(replay.read([{"t": 3, "n": 0, "type": "neighbor", "pos": [0, 0, 0], "block": "x", "source": "y"}],
                                     NOTHING), ([], [], [], 0, False))
        self.assertEqual(replay.read([], NOTHING), ([], [], [], 0, False))

    def test_cut_record(self):
        found = replay.read([block(5, (0, 0, 0), lever(False), lever(True)),
                             {"t": 6, "n": 1, "type": "truncated", "pos": None}],
                            {"steps": [{"at": 5, "do": "pull", "port": "lever"}, {"at": 90, "do": "pull", "port": "lever"}]})
        # Nothing is known of what follows: no action announced in the dark.
        self.assertEqual((found.end, found.cut, found.actions), (6, True, [(5, "pull lever")]))


class Slides(unittest.TestCase):
    def test_row_of_identical_blocks_pushed(self):
        found = replay.read(PUSH + PUSHED, NOTHING)
        east = (1, 0, 0)
        self.assertEqual(sorted(found.slides), [Slide(6, 8, (1, 0, 0), east, head()), Slide(6, 8, (2, 0, 0), east, STONE),
                                                Slide(6, 8, (3, 0, 0), east, STONE)])
        at_6 = {pos: state for t, pos, state in found.changes if t == 6}
        # The last cell was already empty, and only fills on arrival.
        self.assertEqual(at_6, {(0, 0, 0): piston(True), (1, 0, 0): AIR, (2, 0, 0): AIR})
        at_8 = {pos: state for t, pos, state in found.changes if t == 8}
        self.assertEqual(at_8, {(1, 0, 0): head(), (2, 0, 0): STONE, (3, 0, 0): STONE})

    def test_block_pulled(self):
        found = replay.read(PUSH + PUSHED + PULL + PULLED, NOTHING)
        west = (-1, 0, 0)
        self.assertEqual(sorted(slide for slide in found.slides if slide.start == 20),
                         [Slide(20, 22, (0, 0, 0), west, head()), Slide(20, 22, (1, 0, 0), west, STONE)])
        # While its head comes back, the game draws the base where it is.
        at_20 = {pos: state for t, pos, state in found.changes if t == 20}
        self.assertEqual(at_20, {(1, 0, 0): AIR, (2, 0, 0): AIR})
        self.assertIn((22, (0, 0, 0), piston(False)), found.changes)

    def test_head_of_an_ordinary_piston(self):
        found = replay.read([event(6, (0, 0, 0), EXTEND, name="piston"), block(6, (1, 0, 0), AIR, MOVING),
                             block(6, (0, 0, 0), piston(False, "piston"), piston(True, "piston")),
                             block(8, (1, 0, 0), MOVING, head("normal"))], NOTHING)
        self.assertEqual(found.slides, [Slide(6, 8, (1, 0, 0), (1, 0, 0), head("normal"))])

    def test_two_pistons_in_the_same_tick(self):
        up = "minecraft:moving_piston[facing=up,type=normal]"
        found = replay.read([*PUSH, event(6, (3, -2, 5), EXTEND, UP), block(6, (3, 0, 5), AIR, up),
                             block(6, (3, -1, 5), "minecraft:glass", up),
                             block(6, (3, -2, 5), full("sticky_piston[facing=up]"), full("sticky_piston[extended=true,facing=up]")),
                             *PUSHED, block(8, (3, 0, 5), up, "minecraft:glass")], NOTHING)
        self.assertIn(Slide(6, 8, (3, 0, 5), (0, 1, 0), "minecraft:glass"), found.slides)
        self.assertEqual(len([slide for slide in found.slides if slide.step == (1, 0, 0)]), 3)

    def test_move_ended_in_its_own_tick(self):
        found = replay.read([*PUSH, *({**e, "t": 6} for e in PUSHED)], NOTHING)
        self.assertEqual(found.slides, [])
        self.assertEqual({pos: state for _, pos, state in found.changes},
                         {(0, 0, 0): piston(True), (1, 0, 0): head(), (3, 0, 0): STONE})

    def test_move_not_finished(self):
        found = replay.read(PUSH, NOTHING)
        # The record stops there: the blocks stay on their way, none is lost.
        self.assertEqual({slide.end for slide in found.slides}, {8})
        self.assertEqual(len(found.slides), 3)
        self.assertEqual(found.end, 6)


class Actions(unittest.TestCase):
    def test_in_words(self):
        steps = [{"at": 40, "do": "pull", "port": "lever"}, {"at": 5, "do": "press", "port": "button"},
                 {"at": 6, "expect": "state", "port": "lamp", "props": {"lit": "true"}},
                 {"at": 7, "do": "insert", "port": "chest", "item": "minecraft:stone", "count": 3},
                 {"at": 8, "do": "set", "port": "door", "state": "minecraft:stone"}, {"at": 9, "do": "remove", "port": "door"}]
        found = replay.read([], {"steps": steps})
        self.assertEqual(found.actions, [(5, "press button"), (7, "insert 3 stone in chest"), (8, "set door to stone"),
                                         (9, "remove door"), (40, "pull lever")])
        self.assertEqual(found.end, 40)


def described() -> Circuit:
    """The piston of ``PUSH`` before it moves, with a reserved cell that has nothing to do with the trial."""
    c = Circuit()
    c.set((0, 0, 0), "sticky_piston[facing=east]")
    c.set((1, 0, 0), "stone")
    c.set((2, 0, 0), "stone")
    c.set((0, 1, 0), "air")
    return c


def embedded(fragment: str) -> dict:
    return json.loads(re.search(r'<script type="application/json"[^>]*>(.*?)</script>', fragment, re.DOTALL)[1])


class Page(unittest.TestCase):
    PULLED = {"steps": [{"at": 5, "do": "pull", "port": "</script><b>"}]}

    def test_without_a_replay_nothing_changes(self):
        for nothing in (None, replay.read([], NOTHING), replay.read([], self.PULLED)):
            fragment = look.html(described(), nothing)
            self.assertNotIn("replay", embedded(fragment))
            self.assertNotIn("Play", re.sub(r"<script>.*?</script>", "", fragment, flags=re.DOTALL))

    def test_the_view_holds_the_trial(self):
        fragment = look.html(described(), replay.read(PUSH + PUSHED, self.PULLED))
        data = embedded(fragment)
        cells = [tuple(data["cells"][i:i + 4]) for i in range(0, len(data["cells"]), 4)]
        names = [shape["name"] for shape in data["shapes"]]
        # The stone pushed out of the described box is in the view, in a cell that starts empty.
        self.assertEqual((data["low"], data["size"]), ([0, 0, 0], [4, 2, 1]))
        self.assertEqual(sorted(cell[:3] for cell in cells), [(0, 0, 0), (1, 0, 0), (2, 0, 0), (3, 0, 0)])
        self.assertEqual({cell[:3]: cell[3] for cell in cells}[3, 0, 0], -1)
        self.assertEqual(len(names), len(set(names)))

        found = data["replay"]
        self.assertEqual([t for t, _ in found["changes"]], [6, 8])
        states = {cell[:3]: cell[3] for cell in cells}
        for _, changed in found["changes"]:
            for i in range(0, len(changed), 2):
                states[cells[changed[i]][:3]] = changed[i + 1]
        self.assertEqual({pos: names[shape] for pos, shape in states.items()},
                         {(0, 0, 0): piston(True).removeprefix("minecraft:"), (1, 0, 0): head().removeprefix("minecraft:"),
                          (2, 0, 0): "stone", (3, 0, 0): "stone"})
        self.assertIn([6, 8, 3, 0, 0, 1, 0, 0, names.index("stone")], found["slides"])
        self.assertEqual((found["end"], found["actions"]), (8, [[5, "pull </script><b>"]]))
        self.assertNotIn("</script><b>", fragment)
        self.assertIn("Play", fragment)
        self.assertNotIn("stopped", re.sub(r"<script>.*?</script>", "", fragment, flags=re.DOTALL))

    def test_a_cut_record_says_so(self):
        found = replay.read([*PUSH, *PUSHED, {"t": 9, "n": 0, "type": "truncated", "pos": None}], NOTHING)
        self.assertIn("The recording stopped at tick 9, before the end of the trial.", look.html(described(), found))

    def test_same_replay_in_both_pages(self):
        found = replay.read(PUSH + PUSHED, NOTHING)
        self.assertIn('"replay":', plan.page(described(), "Piston", replay=found))
        for name, page in plan.pages(described(), "Piston", replay=found).items():
            with self.subTest(name):
                self.assertIn('"replay":', page)


if __name__ == "__main__":
    unittest.main()
