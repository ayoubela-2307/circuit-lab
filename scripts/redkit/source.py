"""Shows a method of the decompiled game, without opening the whole class.

Usage: python -m redkit.source LeverBlock [pull]
The code stays in Loom's cache: it must never be copied, saved in git or published.
"""
import difflib
import json
import re
import subprocess
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path

from redkit import disk, lab

MINECRAFT = "26.4.1"
# Loom keeps the sources in the lab's cache: a folder ignored by git, never to be copied or published.
CACHE = Path(".gradle") / "loom-cache" / "minecraftMaven" / "net" / "minecraft"
MIN_FREE_BEFORE_GB = 3
# What looks like a declaration, but is not one.
NOT_A_TYPE = {"return", "new", "else", "throw", "case", "assert", "yield", "do"}


class NotFound(Exception):
    pass


@dataclass
class Method:
    name: str
    signature: str
    text: str


def _labs() -> list[Path]:
    """This lab, then that of the project this copy comes from: decompiling the game takes a quarter of an hour."""
    labs = [lab.LAB_DIR]
    try:
        installed = json.loads((lab.LAB_DIR.parent / "installed.json").read_text(encoding="utf-8"))
        labs.append(Path(installed["project"]) / "lab")
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return labs


def _find_jar() -> Path | None:
    jars = [jar for folder in _labs() for jar in sorted((folder / CACHE).glob(f"*/{MINECRAFT}/*-sources.jar"))]
    return jars[0] if jars else None


def ensure() -> Path:
    """Path of the sources, decompiled the first time they are needed."""
    jar = _find_jar()
    if jar is None:
        disk.require_free("C:\\", MIN_FREE_BEFORE_GB)
        with lab.lock(lab.WAIT_S):
            subprocess.run([str(lab.LAB_DIR / "gradlew.bat"), "genSources"], cwd=lab.LAB_DIR, check=True,
                           creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS, stdout=sys.stderr)
        disk.require_free("C:\\", lab.MIN_FREE_GB)
        jar = _find_jar()
        if jar is None:
            raise NotFound(f"genSources left nothing in {lab.LAB_DIR / CACHE}")
    return jar


def _mask(code: str) -> str:
    """Same length, with comments and texts replaced by spaces: their braces do not count."""
    pattern = r'/\*.*?\*/|//[^\n]*|"""(?:\\.|.)*?"""|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\''
    return re.sub(pattern, lambda m: re.sub(r"[^\n]", " ", m.group()), code, flags=re.S)


def _matching(masked: str, start: int) -> int:
    """Index of the parenthesis or brace that closes the one at ``start``."""
    opening, closing = masked[start], {"(": ")", "{": "}"}[masked[start]]
    depth = 0
    for i in range(start, len(masked)):
        depth += (masked[i] == opening) - (masked[i] == closing)
        if depth == 0:
            return i
    raise ValueError("incomplete source")


def _type_bodies(masked: str) -> list[tuple[int, int]]:
    return [(m.end() - 1, _matching(masked, m.end() - 1))
            for m in re.finditer(r"\b(?:class|interface|enum|record)\s+\w[^{};]*\{", masked)]


def _innermost(masked: str, position: int) -> int:
    """Opening brace around ``position``."""
    depth = 0
    for i in range(position - 1, -1, -1):
        depth += (masked[i] == "}") - (masked[i] == "{")
        if depth < 0:
            return i
    return -1


def methods(code: str) -> list[Method]:
    masked = _mask(code)
    bodies = {start for start, _ in _type_bodies(masked)}
    found = []
    for match in re.finditer(r"\b([A-Za-z_$][\w$]*)\s*\(", masked):
        begin = max(masked.rfind(c, 0, match.start()) for c in ";{}") + 1
        before = re.sub(r"@\w+(?:\([^)]*\))?", " ", masked[begin:match.start()])
        words = re.findall(r"[\w$]+", before)
        if "=" in before or "(" in before or before.rstrip().endswith(".") or not words or NOT_A_TYPE & set(words):
            continue
        if {"class", "record", "enum", "interface"} & set(words) or _innermost(masked, match.start()) not in bodies:
            continue
        close = _matching(masked, masked.index("(", match.start()))
        tail = re.match(r"[^;{]*[;{]", masked[close + 1:])
        end = close + tail.end()
        if masked[end] == "{":
            end = _matching(masked, end)
        head = " ".join((before + masked[match.start():close + 1] + tail.group()[:-1]).split())
        text = code[begin:end + 1].strip("\n")
        found.append(Method(match.group(1), head, text))
    return found


def _entry(jar: zipfile.ZipFile, name: str) -> str:
    classes = {entry[:-5].replace("/", "."): entry for entry in jar.namelist() if entry.endswith(".java")}
    if name in classes:
        return classes[name]
    same = sorted(c for c in classes if c.rsplit(".", 1)[-1] == name)
    if len(same) == 1:
        return classes[same[0]]
    if same:
        raise NotFound(f"several classes {name}: {', '.join(same)}")
    simple = {c.rsplit(".", 1)[-1]: c for c in classes}
    near = [simple[n] for n in difflib.get_close_matches(name, simple, 5)]
    raise NotFound(f"no class {name}. Close: {', '.join(near) or 'none'}")


def show(jar_path: Path, class_name: str, method: str | None = None) -> str:
    with zipfile.ZipFile(jar_path) as jar:
        found = methods(jar.read(_entry(jar, class_name)).decode("utf-8"))
    if method is None:
        return "\n".join(m.signature for m in found)
    texts = [m.text for m in found if m.name == method]
    if not texts:
        names = sorted({m.name for m in found})
        near = difflib.get_close_matches(method, names, 5) or names
        raise NotFound(f"no method {method} in {class_name}. Close: {', '.join(near)}")
    return "\n\n".join(texts)


def main(args: list[str]) -> int:
    if len(args) not in (1, 2):
        print(__doc__)
        return 2
    try:
        print(show(ensure(), *args))
    except NotFound as e:
        print(e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
