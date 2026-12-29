"""Brings a schematic from another version to 26.4.1 with the game's own converter, or refuses it with the reason."""
import contextlib
import subprocess
import tempfile
from dataclasses import dataclass, field, replace
from pathlib import Path

from redkit import blocks, disk, files, lab, nbt
from redkit.circuit import Circuit, cited
from redkit.files import Raw
from redkit.nbt import Int

# First version whose palette is written id / properties. The converter only reads the writing of the stated version.
PALETTE_RENAMED = 5006
FLATTENING = 1451
BEFORE_1_13 = "file from before 1.13: the game loses the note of note blocks, the colour of beds and the type of heads"
TIMEOUT_S = 600


@dataclass
class Imported:
    """A file in the current version, just as it was saved: not at rest yet, and without ports."""
    path: Path
    circuit: Circuit | None = None
    refusal: str | None = None
    # The one of the original file.
    data_version: int | None = None
    notes: list[str] = field(default_factory=list)


def convert(paths: list[Path], out_dir: Path, operator_blocks: bool = False) -> list[Imported]:
    """In the order received. A bad file is refused without bothering the others.

    ``operator_blocks`` accepts command blocks and the like: only if the user asks for it.
    """
    known, found, raws = blocks.data(), [Imported(Path(path)) for path in paths], {}
    with tempfile.TemporaryDirectory(prefix="redkit-convert-", ignore_cleanup_errors=True) as work:
        before, after = Path(work) / "before", Path(work) / "after"
        before.mkdir()
        after.mkdir()
        # Numbers and not the names received: the name of a downloaded file has no say in where we write.
        for number, one in enumerate(found):
            with _refusing(one, one.path.name):
                raw = files.read(one.path)
                one.data_version, one.notes = raw.data_version, list(raw.notes)
                if raw.data_version > known["data_version"]:
                    raise ValueError(f"data version {raw.data_version}, newer than "
                                     f"{known['data_version']} (Minecraft {known['game_version']})")
                if raw.data_version < known["data_version"]:
                    (before / f"{number}.nbt").write_bytes(nbt.dumps(_structure(raw, one.notes)))
                raws[number] = raw
        if any(before.iterdir()):
            _run(Path(work), Path(out_dir))
        for number, raw in raws.items():
            one = found[number]
            with _refusing(one, f"{number}.nbt"):
                if (before / f"{number}.nbt").exists():
                    # The converter only knows blocks.
                    raw = replace(_converted(after, number, one.path.name), credits=raw.credits)
                # Every block is checked there: on loading, the game would put air without a word.
                one.circuit, lost = files.accept(raw, operator_blocks)
                one.notes += lost
    return found


@contextlib.contextmanager
def _refusing(one: Imported, name: str):
    """An error on this file becomes its refusal. ``name`` is the one the message quotes, and which teaches nothing."""
    try:
        yield
    except (ValueError, OSError) as e:
        one.refusal = str(e).removeprefix(f"{name}: ")


def _structure(raw: Raw, notes: list[str]) -> dict:
    """The file as it is, in the only form the converter reads. Adds to ``notes``."""
    name, properties = ("id", "properties") if raw.data_version >= PALETTE_RENAMED else ("Name", "Properties")
    palette = {state: Int(number) for number, state in enumerate(dict.fromkeys(raw.states.values()))}
    listed = []
    for pos, state in raw.states.items():
        block = {"pos": list(map(Int, pos)), "state": palette[state]}
        if pos in raw.contents:
            kind, data = raw.contents[pos]
            kind = kind or _entity(state)
            if kind is None:
                notes.append(f"at {pos}: contents without a type, left in their old writing")
            block["nbt"] = {**({"id": kind} if kind else {}), **data}
        listed.append(block)
    notes += cited([files.ignored_content(pos, kind, None) for pos, (kind, _) in raw.contents.items()
                    if pos not in raw.states])
    if raw.data_version < FLATTENING:
        notes.append(BEFORE_1_13)
    return {"DataVersion": Int(raw.data_version), "size": list(map(Int, raw.size)), "blocks": listed, "entities": [],
            "palette": [files.state_tag(state, name, properties) for state in palette]}


def _entity(state: str) -> str | None:
    try:
        return blocks.entity(state)
    except blocks.BlockError:  # A name from the old days.
        return None


def _run(work: Path, out_dir: Path) -> None:
    """Converts all of ``work/before`` into ``work/after``, in a single launch of Java."""
    disk.require_free("C:\\", lab.MIN_FREE_GB)
    out_dir.mkdir(parents=True, exist_ok=True)
    log = out_dir / "conversion.log"
    with lab.lock(lab.WAIT_S):
        try:
            code = lab.gradle("convert", {"ORG_GRADLE_PROJECT_job": str(work)}, log, TIMEOUT_S)
        except subprocess.TimeoutExpired:
            lab.kill_game(work)
            raise lab.LabError(f"the conversion stopped answering after {TIMEOUT_S} s, see {log}") from None
    if code:
        raise lab.LabError(f"the conversion did not finish (code {code}), see {log}{lab.cause(log)}")


def _converted(folder: Path, number: int, name: str) -> Raw:
    error, done = folder / f"{number}.error", folder / f"{number}.nbt"
    if error.exists():
        raise ValueError(f"the game could not convert it: {error.read_text(encoding='utf-8')}")
    if not done.exists():
        raise lab.LabError(f"{name}: missing from the result of the conversion")
    return files.read(done)
