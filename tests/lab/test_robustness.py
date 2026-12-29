import subprocess
import time
import unittest

from helpers import out_dir, variant

from redkit import lab


def game_processes() -> int:
    """Number of lab game servers still open."""
    script = ("@(Get-CimInstance Win32_Process -Filter \"Name='java.exe'\" | "
              "Where-Object { $_.CommandLine -match 'redstone\\.job' }).Count")
    done = subprocess.run(["powershell", "-NoProfile", "-Command", script],
                          capture_output=True, text=True, check=True)
    return int(done.stdout.strip())


def log_of(out) -> str:
    return (out / "gradle.log").read_text(encoding="utf-8", errors="replace")


class RestAndTimeout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        unstable = variant("lever-lamp", "unstable")
        unstable["circuit"] = {
            "size": [1, 1, 1],
            "blocks": [{"pos": [0, 0, 0], "state": "minecraft:redstone_lamp[lit=true]"}],
            "ports": {"lamp": [0, 0, 0]},
        }
        unstable["scenario"]["steps"] = [
            {"at": 0, "expect": "state", "port": "lamp", "props": {"lit": "false"}}]
        too_long = variant("lever-lamp", "too-long")
        too_long["scenario"] = {"max_ticks": 10, "steps": [
            {"at": 30, "expect": "state", "port": "lamp", "props": {"lit": "false"}}]}
        result = lab.run_cases([unstable, too_long], out_dir(cls))
        cls.cases = {c["id"]: c for c in result["cases"]}

    def test_unstable_at_rest(self):
        f = self.cases["unstable"]["failure"]
        self.assertFalse(self.cases["unstable"]["ok"])
        self.assertEqual((f["kind"], f["pos"]), ("rest", [0, 0, 0]))
        self.assertIn("lit=true", f["expected"])
        self.assertIn("lit=false", f["actual"])

    def test_max_ticks(self):
        f = self.cases["too-long"]["failure"]
        self.assertFalse(self.cases["too-long"]["ok"])
        self.assertEqual((f["kind"], f["tick"]), ("timeout", 10))


class FrozenGame(unittest.TestCase):
    def test_frozen_game(self):
        frozen = variant("lever-lamp", "frozen")
        # A billion ticks: even a fast computer does not finish before the limit.
        frozen["scenario"] = {"max_ticks": 1_000_000_001, "steps": [
            {"at": 1_000_000_000, "expect": "state", "port": "lamp", "props": {"lit": "false"}}]}
        begin = time.monotonic()
        out = out_dir(type(self))
        with self.assertRaisesRegex(lab.LabError, "limit of 1 s exceeded during the tests"):
            lab.run_cases([frozen], out, timeout_s=1)
        self.assertIn("limit of 1 s exceeded during the tests", log_of(out))
        self.assertLess(time.monotonic() - begin, 120)
        self.assertEqual(game_processes(), 0)

    def test_frozen_start(self):
        out = out_dir(type(self))
        with self.assertRaises(lab.LabError):
            lab.run_cases([variant("lever-lamp", "x")], out, startup_s=1)
        self.assertIn("limit of 1 s exceeded during the start", log_of(out))
        self.assertEqual(game_processes(), 0)


if __name__ == "__main__":
    unittest.main()
