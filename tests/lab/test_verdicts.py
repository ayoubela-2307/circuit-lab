"""The lab must never say “good” without having really checked."""
import unittest

from helpers import out_dir, variant

from redkit import lab


def with_steps(new_id: str, steps: list[dict]) -> dict:
    result = variant("lever-lamp", new_id)
    result["scenario"]["steps"] = steps
    return result


PULL = {"at": 1, "do": "pull", "port": "lever"}
LIT = {"at": 1, "expect": "state", "port": "lamp", "props": {"lit": "true"}}


def unsupported_lever() -> dict:
    result = with_steps("without-support", [PULL, LIT])
    result["circuit"] = {
        "size": [2, 1, 1],
        "blocks": [
            {"pos": [0, 0, 0], "state": "minecraft:redstone_lamp[lit=false]"},
            # Attached to the block to the east, which does not exist.
            {"pos": [1, 0, 0], "state": "minecraft:lever[face=wall,facing=west,powered=false]"},
        ],
        "ports": {"lamp": [0, 0, 0], "lever": [1, 0, 0]},
    }
    return result


def ten_tick_clock() -> dict:
    """Loop of five repeaters: it comes back to its starting state every 10 ticks."""
    blocks = [{"pos": [x, 0, z], "state": "minecraft:stone"} for x in range(4) for z in range(3)
              if (x, z) not in ((1, 1), (2, 1))]
    for x, z, facing, powered in ((1, 0, "west", "true"), (2, 0, "west", "false"), (3, 1, "north", "false"),
                                  (2, 2, "east", "false"), (1, 2, "east", "false")):
        blocks.append({"pos": [x, 1, z], "state": f"minecraft:repeater[facing={facing},powered={powered}]"})
    for x, z, sides in ((3, 0, ("west", "south")), (3, 2, ("north", "west")), (0, 2, ("east", "north")),
                        (0, 1, ("north", "south")), (0, 0, ("south", "east"))):
        props = ",".join(f"{side}=side" for side in sides)
        blocks.append({"pos": [x, 1, z], "state": f"minecraft:redstone_wire[{props}]"})
    result = with_steps("clock", [
        {"at": 0, "expect": "state", "port": "repeater", "props": {"powered": "true"}}])
    result["circuit"] = {"size": [4, 2, 3], "blocks": blocks, "ports": {"repeater": [1, 1, 0]}}
    return result


class Verdicts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        malformed = with_steps("without-at", [PULL, LIT])
        malformed["scenario"]["steps"] = [{"expect": "state", "port": "lamp", "props": {"lit": "false"}}]
        cases = [
            with_steps("no-step", []),
            with_steps("no-check", [PULL]),
            with_steps("action-and-check", [dict(PULL, expect="state", props={"lit": "false"}), LIT]),
            with_steps("unknown-key", [PULL, dict(LIT, prosp={"lit": "false"})]),
            with_steps("props-on-action", [dict(PULL, props={"powered": "true"}), LIT]),
            with_steps("tick-decimal", [dict(PULL, at=0.5), LIT]),
            malformed,
            unsupported_lever(),
            ten_tick_clock(),
            with_steps("healthy", [PULL, LIT]),
        ]
        cls.out = out_dir(cls)
        result = lab.run_cases(cases, cls.out)
        cls.cases = {c["id"]: c for c in result["cases"]}

    def assert_failure(self, name, kind, step=None):
        c = self.cases[name]
        self.assertFalse(c["ok"], c)
        self.assertEqual((c["failure"]["kind"], c["failure"]["step"]), (kind, step), c)

    def test_scenario_that_checks_nothing(self):
        self.assert_failure("no-step", "invalid")
        self.assert_failure("no-check", "invalid")

    def test_ambiguous_step(self):
        self.assert_failure("action-and-check", "invalid", 0)
        self.assert_failure("props-on-action", "invalid", 0)

    def test_badly_written_step(self):
        self.assert_failure("unknown-key", "invalid", 1)
        self.assert_failure("tick-decimal", "invalid", 0)
        self.assert_failure("without-at", "invalid", 0)

    def test_component_without_support(self):
        self.assert_failure("without-support", "rest")
        self.assertEqual(self.cases["without-support"]["failure"]["pos"], [1, 0, 0])

    def test_clock_that_comes_back_to_its_state(self):
        self.assert_failure("clock", "rest")

    def test_an_unreadable_case_does_not_block_the_others(self):
        self.assertTrue(self.cases["healthy"]["ok"], self.cases["healthy"])

    def test_new_world_at_each_launch(self):
        # The game stops without saving: the world does not grow from one launch to the next.
        world = lab.LAB_DIR / "build" / "run" / "gameTest" / "world"
        size = sum(f.stat().st_size for f in world.rglob("*") if f.is_file())
        self.assertLess(size, 20 * 1024**2)


if __name__ == "__main__":
    unittest.main()
