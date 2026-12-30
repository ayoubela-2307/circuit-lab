import unittest

from helpers import case, out_dir, variant

from redkit import lab, trace


def piston() -> dict:
    result = variant("lever-lamp", "piston")
    result["circuit"] = {
        "size": [4, 2, 1],
        "blocks": [
            {"pos": [0, 0, 0], "state": "minecraft:stone"},
            {"pos": [0, 1, 0], "state": "minecraft:lever[face=floor,facing=north,powered=false]"},
            {"pos": [1, 0, 0], "state": "minecraft:sticky_piston[facing=east,extended=false]"},
            {"pos": [2, 0, 0], "state": "minecraft:stone"},
        ],
        "ports": {"lever": [0, 1, 0], "piston": [1, 0, 0]},
    }
    result["scenario"]["steps"] = [
        {"at": 5, "do": "pull", "port": "lever"},
        {"at": 10, "expect": "state", "port": "piston", "props": {"extended": "true"}}]
    return result


class TraceInGame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = [case("lever-lamp"), case("isolated-lamp"), piston()]
        cls.out = out_dir(cls)
        cls.result = lab.run_cases(cls.cases, cls.out, trace=True)
        # Read here: a launch without a record erases these files.
        cls.traces = {c["id"]: trace.load(cls.out / f"{c['id']}.trace.jsonl") for c in cls.cases}

    def test_lever_and_lamp(self):
        ev = self.traces["lever-lamp"]
        of_blocks = [(e["t"], e["pos"]) for e in trace.at(ev, type="block") if e["t"] >= 0]
        self.assertEqual(of_blocks, [(5, [0, 1, 0]), (5, [0, 0, 0]), (15, [0, 1, 0]), (19, [0, 0, 0])])

        planned = trace.at(ev, pos=[0, 0, 0], type="scheduled")
        self.assertEqual({(e["t"], e["delay"]) for e in planned}, {(15, 4)})
        self.assertEqual([e["t"] for e in trace.at(ev, pos=[0, 0, 0], type="ran")], [19])
        self.assertTrue(trace.at(ev, pos=[0, 0, 0], t=5, type="neighbor"))

    def test_order_within_the_tick(self):
        ev = trace.at(self.traces["lever-lamp"], t=5)
        self.assertEqual([e["n"] for e in ev], list(range(len(ev))))

    def test_piston_event(self):
        piston_case = next(c for c in self.result["cases"] if c["id"] == "piston")
        self.assertTrue(piston_case["ok"], piston_case)
        # Like a player, the lab acts after the block events of the tick: the piston starts at the next one.
        started = trace.at(self.traces["piston"], pos=[1, 0, 0], type="block_event")
        self.assertEqual([e["t"] for e in started], [6])

    def test_one_recorded_case(self):
        # For the replay of a delivery: only what changes, and only for the case that asks for it.
        lamp, isolated, moving = self.cases
        result = lab.run_cases([lamp, isolated, {**moving, "record": True}], self.out)
        recorded = result["cases"][2].pop("recorded")
        self.assertEqual(recorded, (self.out / "piston.trace.jsonl").read_text(encoding="utf-8"))
        self.assertEqual(result["cases"], self.result["cases"])
        self.assertEqual([path.name for path in self.out.glob("*.trace.jsonl")], ["piston.trace.jsonl"])

        def changes(events: list[dict]) -> list[dict]:
            return [{key: value for key, value in e.items() if key != "n"} for e in events
                    if e["type"] in ("block", "block_event")]

        found = trace.load(self.out / "piston.trace.jsonl")
        self.assertEqual(changes(found), changes(self.traces["piston"]))
        self.assertEqual(len(found), len(changes(found)))
        self.assertIn("minecraft:moving_piston", " ".join(e.get("new", "") for e in found))

    def test_the_record_changes_nothing(self):
        without = lab.run_cases(self.cases, self.out, trace=False)
        self.assertEqual(without["cases"], self.result["cases"])
        self.assertEqual(list(self.out.glob("*.trace.jsonl")), [])


if __name__ == "__main__":
    unittest.main()
