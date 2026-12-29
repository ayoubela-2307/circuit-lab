"""Installs the redstone skill for Claude Code, or updates it, then checks that its lab starts.

Usage: python install.py [folder]
"""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKILL_DIR = Path.home() / ".claude" / "skills" / "redstone"
# In the copy: where it comes from, and the hash of each installed file.
RECORD = "installed.json"
# The guides point to these examples.
EXAMPLES = {"tests/catalogue.py", "tests/chain.py", "tests/witnesses.py"}
LEFT_OUT = ("docs/superpowers/", "docs/images/", "docs/feasibility.md", "docs/evaluation.md", "tests/", "install.py", "README.md", ".git")


class Refused(Exception):
    """Nothing was copied. The message says why."""


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, encoding="utf-8").stdout


def wanted(root: Path = ROOT) -> list[str]:
    """The files tracked by git that the skill needs. Neither the game nor its decompiled code is among them."""
    listed = _git(root, "ls-files", "-z").split("\0")
    return sorted(path for path in listed if path and (path in EXAMPLES or not path.startswith(LEFT_OUT)))


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _uncommitted(root: Path) -> str:
    return _git(root, "status", "--porcelain").rstrip()


def _installed(dest: Path) -> dict[str, str]:
    """The hashes of the last installation."""
    record = dest / RECORD
    if record.exists():
        return json.loads(record.read_text(encoding="utf-8"))["files"]
    if dest.exists() and any(dest.iterdir()):
        raise Refused(f"{dest} already exists and does not come from this project: move it away first")
    return {}


def install(dest: Path = SKILL_DIR, root: Path = ROOT) -> list[str]:
    """Copies the skill into ``dest`` and returns the list of files. The lab cache already there stays."""
    dirty = _uncommitted(root)
    if dirty:
        raise Refused(f"some files are not committed:\n{dirty}")
    before = _installed(dest)
    after = {path: _digest(root / path) for path in wanted(root)}
    # An interrupted copy leaves files that are already up to date: those belong to nobody else.
    foreign = [path for path in sorted(before.keys() | after.keys()) if (dest / path).exists()
               and _digest(dest / path) not in (before.get(path), after.get(path))]
    if foreign:
        raise Refused(f"changed since the installation, in {dest}: {', '.join(foreign)}")

    for path in after:
        (dest / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / path, dest / path)
    for path in before.keys() - after.keys():
        (dest / path).unlink(missing_ok=True)
    record = {"project": str(root), "commit": _git(root, "rev-parse", "HEAD").strip(), "files": after}
    (dest / RECORD).write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    return list(after)


def main(args: list[str]) -> int:
    dest = Path(args[0]).resolve() if args else SKILL_DIR
    try:
        listed = install(dest)
    except Refused as e:
        print(f"Nothing was installed. {e}")
        return 1
    print(f"{len(listed)} files installed in {dest}\n"
          "Trying the lab. The first time, preparing the game takes from two minutes to a quarter of an hour.", flush=True)
    return subprocess.run([sys.executable, "-X", "utf8", "-m", "redkit.lab"], cwd=dest / "scripts").returncode


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
