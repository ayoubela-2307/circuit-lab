import contextlib
import inspect
import io
import json
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from redkit import convert, lab, source

CASE = {"id": "x", "circuit": {}, "scenario": {}}


class RunCases(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        # A separate lock: these tests do not launch the game and need not wait for a real launch.
        patcher = patch.object(lab, "LOCK_PATH", self.out / "lab.lock")
        patcher.start()
        self.addCleanup(patcher.stop)

    def written(self, cases, code=0, run_id=None):
        def launch(job_path, timeout_s, startup_s):
            job = json.loads(job_path.read_text(encoding="utf-8"))
            (self.out / "result.json").write_text(
                json.dumps({"format": 1, "run_id": run_id or job["run_id"],
                            "game_version": "26.4.1", "cases": cases}),
                encoding="utf-8")
            return code
        return launch

    def test_old_result_never_reused(self):
        (self.out / "result.json").write_text('{"format":1,"cases":[{"id":"x","ok":true}]}')
        with patch.object(lab, "launch", return_value=1):
            with self.assertRaises(lab.LabError):
                lab.run_cases([CASE], self.out)

    def test_case_missing_from_the_result(self):
        with patch.object(lab, "launch", side_effect=self.written([])):
            with self.assertRaises(lab.LabError):
                lab.run_cases([CASE], self.out)

    def test_result_of_another_launch(self):
        found = {"id": "x", "ok": True, "ticks": 3, "failure": None}
        with patch.object(lab, "launch", side_effect=self.written([found], run_id="old")):
            with self.assertRaises(lab.LabError):
                lab.run_cases([CASE], self.out)

    def test_exit_code_in_error(self):
        found = {"id": "x", "ok": True, "ticks": 3, "failure": None}
        with patch.object(lab, "launch", side_effect=self.written([found], code=1)):
            with self.assertRaises(lab.LabError):
                lab.run_cases([CASE], self.out)

    def test_a_shared_circuit_is_written_only_once(self):
        written = []
        def launch(job_path, timeout_s, startup_s):
            written.append(json.loads(job_path.read_text(encoding="utf-8")))
            return self.written([{"id": name, "ok": True} for name in "abc"])(job_path, timeout_s, startup_s)
        large, small = {"blocks": ["big"]}, {"blocks": ["small"]}
        cases = [{"id": "a", "circuit": large}, {"id": "b", "circuit": small}, {"id": "c", "circuit": large}]
        with patch.object(lab, "launch", side_effect=launch):
            lab.run_cases(cases, self.out)
        self.assertEqual(written[0]["circuits"], [large, small])
        self.assertEqual([case["circuit"] for case in written[0]["cases"]], [0, 1, 0])
        self.assertIs(cases[0]["circuit"], large)

    def test_the_record_comes_with_the_result(self):
        # Read while the lab is still booked: the next launch erases it.
        def launch(job_path, timeout_s, startup_s):
            for name in ("asked", "other"):
                (self.out / f"{name}.trace.jsonl").write_text(f"of {name}, café", encoding="utf-8")
            return self.written([{"id": name, "ok": True} for name in ("asked", "other", "invalid")])(job_path, timeout_s, startup_s)
        cases = [{**CASE, "id": "asked", "record": True}, {**CASE, "id": "other"}, {**CASE, "id": "invalid", "record": True}]
        with patch.object(lab, "launch", side_effect=launch):
            found = lab.run_cases(cases, self.out)["cases"]
        self.assertEqual([case.get("recorded") for case in found], ["of asked, café", None, None])

    def test_circuit_without_a_resting_state_is_not_a_lab_failure(self):
        failure = {"kind": "shake", "tick": 0, "step": None, "pos": [2, 1, 0], "expected": "lit=true",
                   "actual": "lit=false"}
        case = {"id": "rest-0", "ok": False, "ticks": 0, "failure": failure}
        with patch.object(lab, "launch", side_effect=self.written([case])):
            with self.assertRaisesRegex(lab.NoRest, r"shake at \[2, 1, 0\].*lit=true.*lit=false") as caught:
                lab.settle({"ports": {}}, self.out)
        self.assertEqual(caught.exception.failure, failure)
        self.assertNotIsInstance(caught.exception, lab.LabError)

    def test_several_resting_states(self):
        failure = {"kind": "rest", "tick": 0, "step": None, "pos": [0, 0, 0], "expected": "a", "actual": "b"}
        settled = {"size": [1, 1, 1], "blocks": []}
        def launch(job_path, timeout_s, startup_s):
            cases = json.loads(job_path.read_text(encoding="utf-8"))["cases"]
            for case in (cases[0], cases[2]):
                (self.out / f"{case['id']}.settled.json").write_text(json.dumps(settled), encoding="utf-8")
            return self.written([{"id": case["id"], "ok": i != 1, "ticks": 0, "failure": failure if i == 1 else None}
                               for i, case in enumerate(cases)])(job_path, timeout_s, startup_s)
        circuits = [{"ports": {name: [0, 0, 0]}} for name in "abc"]
        with patch.object(lab, "launch", side_effect=launch) as launched:
            first, second, third = lab.settle_all(circuits, self.out)
        launched.assert_called_once()
        self.assertEqual((first, third), ({**settled, **circuits[0]}, {**settled, **circuits[2]}))
        self.assertEqual((type(second), second.failure), (lab.NoRest, failure))

    def test_error_quotes_the_end_of_the_log(self):
        def launch(job_path, timeout_s, startup_s):
            (job_path.parent / "gradle.log").write_text(
                "noise\n" * 50 + "[redstonelab] forced stop: limit of 5 s exceeded\n", encoding="utf-8")
            return 1
        with patch.object(lab, "launch", side_effect=launch):
            with self.assertRaisesRegex(lab.LabError, "limit of 5 s exceeded"):
                lab.run_cases([CASE], self.out)

    def test_game_error_found_in_its_log(self):
        """The game dates and signs each line, and Gradle writes some more after it."""
        log = self.out / "gradle.log"
        log.write_text("[19:07:26] [Server thread/INFO] (Minecraft) [+_]\n"
                       "[19:07:27] [redstonelab-watchdog/INFO] (Minecraft) [STDERR]: [redstonelab] forced stop: limit\n"
                       "* Try:\n> Get more help at https://help.gradle.org.\n\nBUILD FAILED in 14m 27s\n", encoding="utf-8")
        self.assertEqual(lab.cause(log), "\n  [redstonelab] forced stop: limit")

    def test_no_case(self):
        with patch.object(lab, "launch") as launch:
            with self.assertRaises(ValueError):
                lab.run_cases([], self.out)
        launch.assert_not_called()

    def test_returns_the_result_of_the_game(self):
        found = {"id": "x", "ok": True, "ticks": 3, "failure": None}
        with patch.object(lab, "launch", side_effect=self.written([found])):
            result = lab.run_cases([CASE], self.out)
        self.assertEqual(result["cases"], [found])

    def test_duplicate_ids_refused(self):
        with patch.object(lab, "launch") as launch:
            with self.assertRaises(ValueError):
                lab.run_cases([CASE, CASE], self.out)
        launch.assert_not_called()

    def test_stuck_gradle(self):
        fake = self.out / "lab"
        fake.mkdir()
        (fake / "gradlew.bat").write_text("@echo start\r\n@ping -n 60 127.0.0.1 >nul\r\n")
        out = self.out / "out"
        begin = time.monotonic()
        with patch.object(lab, "LAB_DIR", fake), patch.object(lab, "GRADLE_MARGIN_S", 0), \
                patch.object(lab, "LOCK_PATH", self.out / "lock"), patch.object(lab, "kill_game") as kill:
            with self.assertRaisesRegex(lab.LabError, "stopped answering"):
                lab.run_cases([CASE], out, timeout_s=3, startup_s=3)
        self.assertLess(time.monotonic() - begin, 40)
        kill.assert_called_once_with(out.resolve() / "job.json")
        # Windows refuses to erase an open file, and frees it a moment after the process stops. A “ping” that survived
        # would hold it for a minute.
        for _ in range(50):
            try:
                return (out / "gradle.log").unlink()
            except PermissionError:
                time.sleep(0.2)
        self.fail("a process is still running")

    def test_gradle_task(self):
        """The log, the exit code and the environment arrive safely, awkward paths included."""
        fake = self.out / "lab"
        fake.mkdir()
        (fake / "gradlew.bat").write_text("@echo %1 %ORG_GRADLE_PROJECT_job%\r\n@exit /b 7\r\n")
        log = self.out / "trial.log"
        with patch.object(lab, "LAB_DIR", fake):
            code = lab.gradle("convert", {"ORG_GRADLE_PROJECT_job": "C:\\a folder"}, log, 30)
        self.assertEqual((code, log.read_text().strip()), (7, "convert C:\\a folder"))

    def test_a_cut_download_is_named(self):
        """The last lines of Gradle are only general advice."""
        log = self.out / "gradle.log"
        log.write_text("FAILURE: Build failed with an exception.\n\n* Where:\nBuild file 'build.gradle' line: 2\n\n"
                       "* What went wrong:\nPlugin [id: 'loom'] was not found\n- Plugin Repositories (could not resolve)\n\n"
                       "* Try:\n> Run with --info\n> Run with --scan\n> Get more help\n\nBUILD FAILED in 4s\n", encoding="utf-8")
        self.assertEqual(lab.cause(log), "\n  Plugin [id: 'loom'] was not found\n  - Plugin Repositories (could not resolve)")

    def test_downloads_the_first_time_only(self):
        """Offline from the start, the game could never arrive on a new PC. Online every time, a cut would stop the lab."""
        fake = self.out / "lab"
        fake.mkdir()
        properties = fake / "gradle.properties"
        properties.write_text("minecraft_version=1")

        def used(exit_code: int) -> tuple[str, str]:
            (fake / "gradlew.bat").write_text(f"@echo %*\r\n@exit /b {exit_code}\r\n")
            with contextlib.redirect_stderr(io.StringIO()) as shown:
                lab.gradle("convert", {}, self.out / "trial.log", 30)
            return (self.out / "trial.log").read_text().strip(), shown.getvalue()

        with patch.object(lab, "LAB_DIR", fake):
            for exit_code in (1, 0):
                command, shown = used(exit_code)
                self.assertEqual(command, "convert")
                self.assertRegex(shown, "first launch.*download")
            self.assertEqual(used(0), ("convert --offline", ""))
            properties.write_text("minecraft_version=2")
            self.assertEqual(used(0)[0], "convert")

    def test_kill_game_only_closes_this_launch(self):
        source = self.out / "Sleeps.java"
        source.write_text("class Sleeps { public static void main(String[] a) throws Exception "
                          "{ Thread.sleep(60000); } }")
        ours, other = self.out / "é a" / "job.json", self.out / "other" / "job.json"
        games = [subprocess.Popen(["java", f"-Dredstone.job={path}", str(source)]) for path in (ours, other)]
        try:
            lab.kill_game(ours)
            games[0].wait(timeout=10)
            self.assertIsNone(games[1].poll())
        finally:
            for game in games:
                game.kill()
                game.wait()

    def test_id_unfit_for_a_file_name(self):
        with patch.object(lab, "launch") as launch:
            with self.assertRaises(ValueError):
                lab.run_cases([dict(CASE, id="../x")], self.out)
        launch.assert_not_called()

    def test_absurd_limits(self):
        for bad in ({"timeout_s": 0}, {"timeout_s": -5}, {"startup_s": 0}):
            with patch.object(lab, "launch") as launch, self.assertRaises(ValueError):
                lab.run_cases([CASE], self.out, **bad)
            launch.assert_not_called()

    def test_ids_windows_confuses(self):
        with patch.object(lab, "launch") as launch, self.assertRaises(ValueError):
            lab.run_cases([dict(CASE, id="A"), dict(CASE, id="a")], self.out)
        launch.assert_not_called()


class Lock(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # A separate lock, so as not to disturb a real launch under way.
        patcher = patch.object(lab, "LOCK_PATH", Path(tmp.name) / "lab.lock")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_waits_then_gives_up(self):
        code = ("import sys, time; from pathlib import Path; sys.path.insert(0, sys.argv[1])\n"
                "from redkit import lab; lab.LOCK_PATH = Path(sys.argv[2])\n"
                "with lab.lock(1): print('taken', flush=True); time.sleep(60)")
        scripts = str(Path(__file__).resolve().parents[2] / "scripts")
        holder = subprocess.Popen([sys.executable, "-c", code, scripts, str(lab.LOCK_PATH)],
                                  stdout=subprocess.PIPE, text=True)
        self.addCleanup(holder.stdout.close)
        try:
            self.assertEqual(holder.stdout.readline().strip(), "taken")
            shown = io.StringIO()
            with self.assertRaisesRegex(lab.LabError, "still busy after 1 s"), contextlib.redirect_stderr(shown):
                with lab.lock(1):
                    pass
            # Without this sentence, a quarter of an hour of waiting would pass for a failure.
            self.assertEqual(shown.getvalue(), "lab busy with another launch: waiting, 1 s at most\n")
        finally:
            holder.kill()
            holder.wait()
        with lab.lock(5), contextlib.redirect_stderr(io.StringIO()) as shown:
            pass
        self.assertEqual(shown.getvalue(), "")

    def test_waits_longer_than_a_launch_can_last(self):
        """Otherwise a sound circuit would be handed over as not validated, because of the other session."""
        given = {name: one.default for name, one in inspect.signature(lab.run_cases).parameters.items()}
        self.assertGreater(given["wait_s"], given["timeout_s"] + given["startup_s"] + lab.GRADLE_MARGIN_S)
        for module in (convert, source):
            text = Path(module.__file__).read_text(encoding="utf-8")
            self.assertEqual(re.findall(r"lab\.lock\((.*?)\)", text), ["lab.WAIT_S"], module.__name__)


class Check(unittest.TestCase):
    """``python -m redkit.lab``: does the lab work on this computer?"""

    def run_check(self, **game) -> tuple[int, str]:
        shown = io.StringIO()
        with patch.object(lab, "run_cases", **game) as run, contextlib.redirect_stdout(shown):
            code = lab.main()
        self.assertEqual(len(run.call_args.args[0]), 1)
        return code, shown.getvalue()

    def test_says_that_the_lab_works(self):
        code, shown = self.run_check(return_value={"game_version": "26.4.1", "cases": [{"ok": True, "failure": None}]})
        self.assertEqual(code, 0)
        self.assertRegex(shown, r"^lab ready: Minecraft 26\.4\.1, \d+ s")

    def test_says_why_it_does_not_work(self):
        for trouble in (lab.LabError("Java not found"), lab.disk.DiskFull("1.2 GB free")):
            code, shown = self.run_check(side_effect=trouble)
            self.assertEqual((code, shown), (1, f"lab unavailable: {trouble}\n"))

    def test_a_wrong_verdict_is_not_a_ready_lab(self):
        """The lamp of a lever always lights: otherwise, the lab is wrong."""
        failure = {"kind": "expect", "tick": 5}
        code, shown = self.run_check(return_value={"game_version": "26.4.1", "cases": [{"ok": False, "failure": failure}]})
        self.assertEqual(code, 1)
        self.assertIn("lab unavailable", shown)


if __name__ == "__main__":
    unittest.main()
