"""A circuit that runs away at the first update must never be declared good."""
import unittest

from helpers import out_dir, variant
from test_verdicts import ten_tick_clock

from redkit import lab

LAMP = "minecraft:redstone_lamp[lit=false]"
LEVER = "minecraft:lever[face=floor,facing=north,powered=false]"


def observer(facing: str) -> str:
    return f"minecraft:observer[facing={facing},powered=false]"


def circuit(new_id: str, size: list[int], blocks: list, ports: dict) -> dict:
    result = variant("lever-lamp", new_id)
    result["circuit"] = {"size": size, "ports": ports,
                         "blocks": [{"pos": pos, "state": state} for pos, state in blocks]}
    return result


def facing_observers() -> dict:
    return circuit("observers-face-to-face", [4, 2, 1], [
        ([0, 0, 0], observer("east")), ([1, 0, 0], observer("west")),
        ([3, 0, 0], LAMP), ([3, 1, 0], LEVER)], {"lamp": [3, 0, 0], "lever": [3, 1, 0]})


def healthy_observer() -> dict:
    result = circuit("observer-healthy", [3, 1, 1], [
        ([0, 0, 0], "minecraft:stone"), ([1, 0, 0], observer("west")), ([2, 0, 0], LAMP)],
        {"lamp": [2, 0, 0]})
    result["scenario"]["steps"] = [
        {"at": 0, "expect": "state", "port": "lamp", "props": {"lit": "false"}}]
    return result


def flip_flop() -> dict:
    """The observer's pulse pushes the redstone block, and leaves it there."""
    result = circuit("toggle-healthy", [5, 1, 1], [
        ([0, 0, 0], "minecraft:stone"), ([1, 0, 0], observer("west")),
        ([2, 0, 0], "minecraft:sticky_piston[facing=east,extended=false]"),
        ([3, 0, 0], "minecraft:redstone_block")], {"piston": [2, 0, 0]})
    result["scenario"]["steps"] = [
        {"at": 0, "expect": "state", "port": "piston", "props": {"extended": "false"}}]
    return result


def wire_stairs() -> dict:
    """The middle wire is placed before the top one: nothing must work out its shape again between the two."""
    def wire(power: int, **sides: str) -> str:
        shape = {side: sides.get(side, "none") for side in ("east", "north", "south", "west")}
        return f"minecraft:redstone_wire[power={power}," + ",".join(f"{k}={v}" for k, v in shape.items()) + "]"

    glass, stone = "minecraft:glass", "minecraft:stone"
    # The order matters: the source, then the wire it lights, arrive between the middle wire and the top one.
    result = circuit("wire-stairs", [2, 4, 3], [
        ([1, 0, 0], glass), ([1, 1, 0], wire(14, south="up", west="up")), ([0, 1, 0], glass), ([1, 1, 1], stone),
        ([0, 2, 0], wire(13, east="up", west="side")), ([1, 2, 0], glass),
        ([1, 2, 2], "minecraft:redstone_block"), ([1, 2, 1], wire(15, north="side", south="side")),
        ([1, 3, 1], stone), ([1, 3, 0], wire(12, east="side", west="side"))], {"middle": [0, 2, 0]})
    result["scenario"]["steps"] = [
        {"at": 0, "expect": "state", "port": "middle", "props": {"east": "up", "power": "13"}}]
    return result


def side_by_side_rails() -> dict:
    """A rail chooses its direction when a player places it. Here it is already placed, in the written direction."""
    rail = "minecraft:powered_rail[powered=false,shape=north_south]"
    result = circuit("rails-side-by-side", [2, 2, 1], [
        ([0, 0, 0], "minecraft:stone"), ([1, 0, 0], "minecraft:stone"), ([0, 1, 0], rail), ([1, 1, 0], rail)],
        {"rail": [1, 1, 0]})
    result["scenario"]["steps"] = [
        {"at": 0, "expect": "state", "port": "rail", "props": {"shape": "north_south"}}]
    return result


def stuck_detector_rail() -> dict:
    """Saved under a minecart that is not in the file: in the game, this rail turns off."""
    return circuit("detector-rail-on", [2, 2, 1], [
        ([0, 0, 0], "minecraft:stone"), ([0, 1, 0], "minecraft:detector_rail[powered=true,shape=north_south]"),
        ([1, 1, 0], "minecraft:redstone_lamp[lit=true]"), ([1, 0, 0], "minecraft:stone")],
        {"lamp": [1, 1, 0], "lever": [0, 1, 0]})


def daylight() -> dict:
    """If time went on, it would be night for at least one of the two checks, half a day apart."""
    result = circuit("daylight-sensor", [1, 1, 1], [
        ([0, 0, 0], "minecraft:daylight_detector[inverted=false,power=15]")], {"sensor": [0, 0, 0]})
    result["scenario"].update(max_ticks=12001, steps=[
        {"at": tick, "expect": "state", "port": "sensor", "props": {"power": "15"}} for tick in (0, 12000)])
    return result


def floating_sand() -> dict:
    return circuit("floating-sand", [2, 2, 1], [([0, 0, 0], LAMP), ([0, 1, 0], LEVER), ([1, 1, 0], "minecraft:sand")],
                   {"lamp": [0, 0, 0], "lever": [0, 1, 0]})


class Shake(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        declared = ten_tick_clock()
        declared["id"] = "declared-clock"
        declared["scenario"]["rest"] = False
        contradiction = ten_tick_clock()
        contradiction["id"] = "clock-and-rest"
        contradiction["scenario"]["rest"] = False
        contradiction["scenario"]["steps"].append({"at": 5, "expect": "rest"})
        result = lab.run_cases([facing_observers(), healthy_observer(), flip_flop(), declared,
                                contradiction, wire_stairs(), side_by_side_rails(), floating_sand(),
                                stuck_detector_rail(), daylight()],
                               out_dir(cls))
        cls.cases = {c["id"]: c for c in result["cases"]}

    def test_observers_face_to_face(self):
        c = self.cases["observers-face-to-face"]
        self.assertFalse(c["ok"], c)
        self.assertEqual(c["failure"]["kind"], "shake")
        self.assertIn(c["failure"]["pos"], ([0, 0, 0], [1, 0, 0]))

    def test_healthy_circuits(self):
        for name in ("observer-healthy", "toggle-healthy", "wire-stairs", "rails-side-by-side"):
            self.assertTrue(self.cases[name]["ok"], self.cases[name])

    def test_unsupported_sand(self):
        c = self.cases["floating-sand"]
        self.assertFalse(c["ok"], c)
        self.assertEqual((c["failure"]["kind"], c["failure"]["pos"]), ("rest", [1, 1, 0]))

    def test_detector_rail_left_on(self):
        c = self.cases["detector-rail-on"]
        self.assertFalse(c["ok"], c)
        self.assertEqual((c["failure"]["kind"], c["failure"]["pos"]), ("rest", [0, 1, 0]))
        self.assertIn("powered=false", c["failure"]["actual"])

    def test_always_noon(self):
        """Cases enter the world long after the others: the time must not depend on how many there are."""
        self.assertTrue(self.cases["daylight-sensor"]["ok"], self.cases["daylight-sensor"])

    def test_declared_clock(self):
        self.assertTrue(self.cases["declared-clock"]["ok"], self.cases["declared-clock"])

    def test_a_clock_cannot_come_back_to_rest(self):
        c = self.cases["clock-and-rest"]
        self.assertFalse(c["ok"])
        self.assertEqual((c["failure"]["kind"], c["failure"]["step"]), ("invalid", 1))


if __name__ == "__main__":
    unittest.main()
