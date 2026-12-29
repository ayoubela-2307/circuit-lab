import json
import unittest

from helpers import out_dir
from test_actions import button, state
from test_actions import case as build
from test_contents import STONE
from test_shake import LAMP, LEVER

from redkit import robust


def pusher() -> dict:
    """A piston pushes a stone to the east, then pulls it back: all four directions must follow."""
    return build("pusher", [4, 2, 2], [
        ([0, 0, 0], STONE), ([0, 1, 0], LEVER),
        ([1, 0, 0], "minecraft:sticky_piston[facing=east,extended=false]"), ([2, 0, 0], STONE)],
        {"lever": [0, 1, 0], "piston": [1, 0, 0], "arrival": [3, 0, 0]}, [
            {"at": 5, "do": "pull", "port": "lever"},
            {"at": 15, "expect": "block", "port": "arrival", "is": STONE},
            state(15, "piston", facing="east", extended="true"),
            {"at": 20, "do": "pull", "port": "lever"},
            {"at": 20, "by": 40, "expect": "rest"}])


def toggle() -> dict:
    """T flip-flop: each short pulse moves a redstone block, and leaves it there."""
    return build("toggle", [6, 2, 2], [
        ([0, 0, 0], STONE), ([1, 0, 0], "minecraft:observer[facing=west,powered=false]"),
        ([2, 0, 0], "minecraft:sticky_piston[facing=east,extended=false]"),
        ([3, 0, 0], "minecraft:redstone_block"), ([4, 1, 0], LAMP)],
        {"seen": [0, 0, 0], "lamp": [4, 1, 0]}, [
            {"at": 5, "do": "set", "port": "seen", "state": "minecraft:dirt"},
            {"at": 5, "by": 20, "expect": "state", "port": "lamp", "props": {"lit": "true"}}])


class Robust(unittest.TestCase):
    def assert_report(self, report, ok):
        self.assertEqual(report.ok, ok, report.summary())

    def test_piston_in_every_direction(self):
        out = out_dir(type(self))
        report = robust.check(pusher(), out, spam={"port": "lever", "do": "pull", "wait": 40})
        self.assert_report(report, True)
        self.assertEqual(len(report.passed), 18)
        # The “straddling” variants really are, according to the position the game returns.
        cases = {c["id"]: c for c in json.loads((out / "result.json").read_text(encoding="utf-8"))["cases"]}
        for rotation, width, depth in ((0, 4, 2), (90, 2, 4), (180, 4, 2), (270, 2, 4)):
            x, _, z = cases[f"pusher-r{rotation}-xz"]["origin"]
            self.assertNotEqual(x // 16, (x + width - 1) // 16)
            self.assertNotEqual(z // 16, (z + depth - 1) // 16)

    def test_button_pressed_too_fast(self):
        steps = [{"at": 5, "do": "press", "port": "button"}, state(5, "lamp", lit="true"),
                 state(29, "lamp", lit="false")]
        report = robust.check(button("button", "stone_button", steps), out_dir(type(self)),
                              spam={"port": "button", "do": "press", "wait": 40})
        self.assert_report(report, True)

    def test_toggle_does_not_come_back_to_rest(self):
        report = robust.check(toggle(), out_dir(type(self)))
        self.assertEqual(list(report.failures), ["toggle-cycles"], report.summary())
        self.assertEqual(report.failures["toggle-cycles"]["kind"], "expect")


if __name__ == "__main__":
    unittest.main()
