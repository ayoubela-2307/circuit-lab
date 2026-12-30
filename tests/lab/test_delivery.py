"""Final trial: what is delivered works in game, and what does not work is not delivered."""
import json
import re
import unittest

from helpers import out_dir
from test_broken import FILTER_SCENARIO
from test_contents import item_filter

from redkit import deliver as delivering, files, lab, nbt
from redkit.circuit import Circuit, settle_all
from redkit.deliver import deliver


def stone_filter(stones: int) -> Circuit:
    data = item_filter()["circuit"]
    data["blocks"][9]["items"][0]["count"] = stones
    return Circuit.from_json(data)


class Delivered(unittest.TestCase):
    def deliver(self, stones: int):
        dest = out_dir(type(self)).parent / "my gathered café circuits"
        # The sorted stone stays in the chest: this circuit does not come back to its starting state.
        return dest, deliver(stone_filter(stones), FILTER_SCENARIO, "filter-stone", dest, title="Stone filter",
                             cycles=0)

    def test_filter_delivered_with_its_contents(self):
        dest, delivery = self.deliver(41)
        self.assertTrue(delivery.ok, delivery.summary())
        # The game rewrites contents its own way: that is not a change to report.
        self.assertEqual(delivery.notes, [])
        self.assertEqual(sorted(path.name for path in (dest / "filter-stone").iterdir()),
                         ["filter-stone.litematic", "filter-stone.nbt", "filter-stone.schem", "plan-game.html", "plan.html"])
        for path in delivery.files:
            circuit, notes = files.load(path)
            items = nbt.parse(circuit.blocks[0, 3, 0].nbt)["Items"]
            with self.subTest(path.name):
                self.assertEqual(notes, [])
                self.assertEqual([(item["Slot"], item["count"], item["id"],
                                   item.get("components", {}).get("minecraft:custom_name")) for item in items],
                                 [(0, 41, "minecraft:stone", None)]
                                 + [(slot, 1, "minecraft:stick", "filter") for slot in range(1, 5)])
        page = (dest / "filter-stone" / "plan.html").read_text(encoding="utf-8")
        data = json.loads(re.search(r'<script type="application/json"[^>]*>(.*?)</script>', page, re.DOTALL)[1])
        self.assertTrue(data["replay"]["changes"])
        self.assertEqual([words for _, words in data["replay"]["actions"]],
                         [f"insert {step['count']} {step['item'].removeprefix('minecraft:')} in {step['port']}"
                          for step in FILTER_SCENARIO["steps"] if "do" in step])
        print(f"\n{delivery.summary()}")

    def test_incomplete_filter_not_delivered(self):
        dest, delivery = self.deliver(40)
        self.assertFalse(delivery.ok)
        self.assertFalse(dest.exists())
        self.assertIn("not delivered", delivery.summary())
        # Each file is really tried: none hides the defect of the others.
        self.assertEqual({failure["kind"] for failure in delivery.failures.values()}, {"expect"})
        self.assertEqual(len(delivery.failures), 4, delivery.summary())
        self.assertEqual(delivery.report.passed, [])


class Repaired(unittest.TestCase):
    def test_repaired_filter(self):
        folder = out_dir(type(self))
        broken = stone_filter(41)
        broken.remove((3, 1, 0))
        broken.set((3, 1, 0), "repeater[facing=west]")
        # Plain items: the draft writes them itself, and the game must read the same thing there as in its own.
        plain = stone_filter(41)
        plain.remove((0, 3, 0))
        plain.set((0, 3, 0), "hopper[facing=east]", items=[
            {"slot": 0, "item": "stone", "count": 41}, *({"slot": i, "item": "stick", "count": 1} for i in range(1, 5))])
        draft = delivering.draft(plain, "filter", "trying to write without the game", folder.parent / "drafts")
        written = [files.load(path)[0] for path in sorted(draft.glob("filter-not-validated.*"))]
        self.assertEqual(len(written), 3)
        received, expected, *found = settle_all([broken, plain, *written], folder)
        for circuit in found:
            self.assertEqual(circuit.to_json()["blocks"], expected.to_json()["blocks"])

        case = {"id": "fault", "circuit": received.to_json(), "scenario": FILTER_SCENARIO}
        self.assertEqual(lab.run_cases([case], folder)["cases"][0]["failure"]["kind"], "expect")

        repaired = received.moved(0, 0, 0)
        repaired.remove((3, 1, 0))
        repaired.set((3, 1, 0), "repeater[facing=east]")
        delivery = deliver(repaired, FILTER_SCENARIO, "filter-repaired", folder.parent / "repaired", cycles=0, original=received)
        self.assertTrue(delivery.ok, delivery.summary())
        self.assertEqual(delivery.notes, ["1 block changed:", "(3, 1, 0): repeater, facing west → east"])


if __name__ == "__main__":
    unittest.main()
