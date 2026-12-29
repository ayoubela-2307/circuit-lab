import unittest

from helpers import case, out_dir, variant

from redkit import lab


class LeverLamp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        unknown_block = variant("lever-lamp", "unknown-block")
        unknown_block["circuit"]["blocks"][1]["state"] = "minecraft:levver"
        unknown_state = variant("lever-lamp", "unknown-state")
        unknown_state["circuit"]["blocks"][0]["state"] = "minecraft:redstone_lamp[lit=yes]"
        cls.result = lab.run_cases(
            [case("lever-lamp"), case("isolated-lamp"), unknown_block, unknown_state],
            out_dir(cls))
        cls.cases = {c["id"]: c for c in cls.result["cases"]}

    def test_game_version(self):
        self.assertEqual(self.result["game_version"], "26.4.1")

    def test_healthy_circuit(self):
        c = self.cases["lever-lamp"]
        self.assertTrue(c["ok"], c)
        self.assertIsNone(c["failure"])
        self.assertEqual(c["ticks"], 19)

    def test_broken_circuit_detected(self):
        c = self.cases["isolated-lamp"]
        self.assertFalse(c["ok"])
        f = c["failure"]
        self.assertEqual((f["kind"], f["tick"], f["step"], f["pos"]), ("expect", 5, 1, [3, 0, 0]))
        self.assertIn("lit=true", f["expected"])
        self.assertIn("lit=false", f["actual"])

    def test_unknown_block_refused(self):
        c = self.cases["unknown-block"]
        self.assertFalse(c["ok"])
        self.assertEqual(c["failure"]["kind"], "invalid")
        self.assertIn("minecraft:levver", c["failure"]["actual"])
        self.assertEqual(c["failure"]["pos"], [0, 1, 0])

    def test_unknown_state_refused(self):
        c = self.cases["unknown-state"]
        self.assertFalse(c["ok"])
        self.assertEqual(c["failure"]["kind"], "invalid")
        self.assertEqual(c["failure"]["pos"], [0, 0, 0])


if __name__ == "__main__":
    unittest.main()
