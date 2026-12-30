"""Starts the Fabric lab on a list of cases and reads its verdict.

Usage: python -m redkit.lab    checks that the lab works on this PC
"""
import contextlib
import hashlib
import json
import msvcrt
import os
import re
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

from redkit import disk

LAB_DIR = Path(__file__).resolve().parents[2] / "lab"
MIN_FREE_GB = 2
# The game closes itself when its time is up; Gradle gets a little more to compile and conclude.
GRADLE_MARGIN_S = 60
# Longer than a launch can last: whoever waits must not give up on a sound one.
WAIT_S = 3600
# Shared by every copy of the project: the PC only has memory for one server at a time.
LOCK_PATH = Path(tempfile.gettempdir()) / "redstone-lab.lock"
# At the start of what the lab itself says in the log.
SIGNATURE = "[redstonelab] "
# Files written by the game next to the verdict: <id>.settled.json, <id>.registry.json.
EXTRAS = ("settled", "registry")
# The simplest thing that proves something: the lamp against the lever turns on and off with it.
SIMPLEST = {
    "id": "lever-lamp",
    "circuit": {"size": [1, 2, 1], "ports": {"lamp": [0, 0, 0], "lever": [0, 1, 0]},
                "blocks": [{"pos": [0, 0, 0], "state": "minecraft:redstone_lamp"},
                           {"pos": [0, 1, 0], "state": "minecraft:lever[face=floor]"}]},
    "scenario": {"max_ticks": 60, "steps": [
        {"at": 5, "do": "pull", "port": "lever"},
        {"at": 5, "expect": "state", "port": "lamp", "props": {"lit": "true"}},
        {"at": 20, "do": "pull", "port": "lever"},
        {"at": 20, "by": 40, "expect": "rest"}]}}


class LabError(Exception):
    """The lab could not conclude. This is not a verdict on the circuit."""


class NoRest(Exception):
    """The circuit does not hold at rest: this is a verdict, which ``failure`` describes like any other failure."""

    def __init__(self, failure: dict):
        super().__init__(f"no resting state ({failure['kind']} at {failure['pos']}): "
                         f"expected {failure['expected']}, got {failure['actual']}")
        self.failure = failure


@contextlib.contextmanager
def lock(wait_s: int):
    """Books the lab. Windows releases the lock on its own if the process dies."""
    deadline, told = time.monotonic() + wait_s, False
    with open(LOCK_PATH, "a+b") as handle:
        while True:
            try:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise LabError(f"lab still busy after {wait_s} s: run again later") from None
                if not told:
                    print(f"lab busy with another launch: waiting, {wait_s} s at most", file=sys.stderr, flush=True)
                told = True
                time.sleep(0.5)
        try:
            yield
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def gradle(task: str, env: dict[str, str], log: Path, timeout_s: int) -> int:
    """Runs a task of the lab and returns its exit code. The caller already holds the lock."""
    # Offline as soon as everything is there: a cut in the network must not stop the lab.
    ready, versions = LAB_DIR / ".gradle" / "redkit-ready", _versions()
    offline = ready.exists() and ready.read_text(encoding="utf-8") == versions
    if not offline:
        print("first launch of the lab, or new versions: Gradle, Minecraft and Fabric are downloaded if they are missing; "
              "if the network fails, run again",
              file=sys.stderr, flush=True)
    # Low priority: the PC stays usable during the tests. Gradle and the game inherit it.
    command = [str(LAB_DIR / "gradlew.bat"), task, *(["--offline"] if offline else [])]
    with open(log, "wb") as output:
        process = subprocess.Popen(command, cwd=LAB_DIR, env={**os.environ, **env}, stdin=subprocess.DEVNULL,
                                   stdout=output, stderr=subprocess.STDOUT,
                                   creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS)
        try:
            code = process.wait(timeout_s)
        except subprocess.TimeoutExpired:
            # With all its descendants: cmd alone would leave Gradle open.
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
            process.wait()
            raise
    if code == 0 and not offline:
        ready.parent.mkdir(exist_ok=True)
        ready.write_text(versions, encoding="utf-8")
    return code


def _versions() -> str:
    """What decides the downloads: another version of the game or of a tool needs the network again."""
    files = ("gradle.properties", "build.gradle", "settings.gradle", "gradle/wrapper/gradle-wrapper.properties")
    texts = [(LAB_DIR / name).read_bytes() for name in files if (LAB_DIR / name).exists()]
    return hashlib.sha256(b"\0".join(texts)).hexdigest()


def launch(job_path: Path, timeout_s: int, startup_s: int) -> int:
    # Through the environment and not as an argument: cmd would cut a path containing “&”.
    return gradle("runGameTest", {"ORG_GRADLE_PROJECT_job": str(job_path)}, job_path.parent / "gradle.log",
                  timeout_s + startup_s + GRADLE_MARGIN_S)


def cause(log: Path) -> str:
    """What the lab or the compiler said about the failure, taken from the log."""
    if not log.exists():
        return ""
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    # The game dates and signs its lines: ours is not always at the start.
    lines = [line[line.index(SIGNATURE):] if SIGNATURE in line else line for line in lines]
    telling = [line for line in lines if " error: " in line or line.startswith((SIGNATURE, "java.", "Caused by:"))]
    if not telling and "* What went wrong:" in lines:
        told = lines[lines.index("* What went wrong:") + 1:]
        told = told[:told.index("* Try:")] if "* Try:" in told else told
        return "".join(f"\n  {line}" for line in told[:8] if line.strip())
    return "".join(f"\n  {line}" for line in (telling or lines)[-5:])


def kill_game(job_path: Path) -> None:
    """Closes the game of this launch, and only that one. Stopping Gradle is not enough to close it."""
    script = ("Get-CimInstance Win32_Process -Filter \"Name='java.exe'\" | "
              "Where-Object { $_.CommandLine -and $_.CommandLine.Contains('-Dredstone.job=' + $env:REDSTONE_JOB) } | "
              "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")
    subprocess.run(["powershell", "-NoProfile", "-Command", script], timeout=60,
                   env={**os.environ, "REDSTONE_JOB": str(job_path)}, stdout=subprocess.DEVNULL)


def run_cases(cases: list[dict], out_dir: Path, trace: bool = False, timeout_s: int = 1800,
              startup_s: int = 600, wait_s: int = WAIT_S) -> dict:
    if timeout_s <= 0 or startup_s <= 0:
        raise ValueError("the time limits must be positive")
    if not cases:
        raise ValueError("no case to check")
    ids = [case["id"] for case in cases]
    # Ignoring case: Windows would confuse the files “A” and “a”.
    if len({i.casefold() for i in ids}) != len(ids):
        raise ValueError(f"duplicate case ids: {ids}")

    # The id also names the file of the reading.
    bad = [i for i in ids if not re.fullmatch(r"[\w-]+", i)]
    if bad:
        raise ValueError(f"invalid case ids: {bad}")

    # Everything happens under the lock: another session may use the same output folder.
    with lock(wait_s):
        return _run_locked(cases, Path(out_dir).resolve(), trace, timeout_s, startup_s)


def _run_locked(cases: list[dict], out_dir: Path, trace: bool, timeout_s: int, startup_s: int) -> dict:
    disk.require_free("C:\\", MIN_FREE_GB)
    out_dir.mkdir(parents=True, exist_ok=True)
    result_path = out_dir / "result.json"
    result_path.unlink(missing_ok=True)
    for pattern in ("*.trace.jsonl", *(f"*.{extra}.json" for extra in EXTRAS)):
        for old in out_dir.glob(pattern):
            old.unlink()

    job_path = out_dir / "job.json"
    run_id = uuid.uuid4().hex
    # The variants of a case share their circuit: eighteen copies of a big circuit would overwhelm the game.
    circuits = {id(case["circuit"]): case["circuit"] for case in cases if "circuit" in case}
    numbers = {key: number for number, key in enumerate(circuits)}
    job = {"format": 3, "run_id": run_id, "trace": trace, "timeout_s": timeout_s, "startup_s": startup_s,
           "out_dir": out_dir.as_posix(), "circuits": [*circuits.values()],
           "cases": [{**case, "circuit": numbers[id(case["circuit"])]} if "circuit" in case else case for case in cases]}
    job_path.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")

    log = out_dir / "gradle.log"
    try:
        code = launch(job_path, timeout_s, startup_s)
    except subprocess.TimeoutExpired as e:
        kill_game(job_path)
        raise LabError(f"Gradle stopped answering after {e.timeout} s, see {log}") from e
    if code != 0 or not result_path.exists():
        raise LabError(f"the game did not finish (code {code}), see {log}{cause(log)}")
    result = json.loads(result_path.read_text(encoding="utf-8"))
    if result.get("run_id") != run_id:
        raise LabError(f"the result comes from another launch, see {log}")
    missing = {case["id"] for case in cases} - {case["id"] for case in result["cases"]}
    if missing:
        raise LabError(f"cases missing from the result: {sorted(missing)}, see {log}")
    recorded = {case["id"] for case in cases if case.get("record")}
    for case in result["cases"]:
        # Here and not later: the next launch, perhaps that of another session, erases it.
        path = out_dir / f"{case['id']}.trace.jsonl"
        if case["id"] in recorded and path.exists():
            case["recorded"] = path.read_text(encoding="utf-8")
        for extra in EXTRAS:
            path = out_dir / f"{case['id']}.{extra}.json"
            if path.exists():
                case[extra] = json.loads(path.read_text(encoding="utf-8"))
    return result


def settle_all(circuits: list[dict], out_dir: Path, **options) -> list[dict | NoRest]:
    """Each circuit in its real resting state, in a single launch, or what keeps it from holding there."""
    cases = [{"id": f"rest-{number}", "circuit": circuit, "settle": True} for number, circuit in enumerate(circuits)]
    results = run_cases(cases, out_dir, **options)["cases"]
    return [{**result["settled"], "ports": circuit["ports"]} if result["ok"] else NoRest(result["failure"])
            for circuit, result in zip(circuits, results)]


def settle(circuit: dict, out_dir: Path, **options) -> dict:
    """Returns the circuit in its real resting state: wires joined, strengths and contents read in game."""
    found, = settle_all([circuit], out_dir, **options)
    if isinstance(found, NoRest):
        raise found
    return found


def registry(out_dir: Path, **options) -> dict:
    """The game's blocks described by the game itself: properties, contents, items, movable walls, and states changed
    by a rotation."""
    return run_cases([{"id": "blocks", "registry": True}], out_dir, **options)["cases"][0]["registry"]


def main() -> int:
    """Says whether the lab works on this PC, and in how long."""
    start = time.monotonic()
    try:
        # A lasting folder: a failure message quotes its log there.
        result = run_cases([SIMPLEST], Path(tempfile.gettempdir()) / "redkit-lab")
        failure = result["cases"][0]["failure"]
        if failure:
            raise LabError(f"it refuses a plain lever on a lamp: {failure}")
    except (LabError, disk.DiskFull) as e:
        print(f"lab unavailable: {e}")
        return 1
    print(f"lab ready: Minecraft {result['game_version']}, {time.monotonic() - start:.0f} s")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
