"""Delivers a circuit: three files loaded back and tested again in the game, with their plan, or nothing at all."""
import json
import re
import shutil
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from redkit import blocks, files, lab, plan, replay, robust, trace
from redkit.circuit import AIR, Circuit, changed_at_rest, differences

FORMATS = ("litematic", "schem", "nbt")
# The user's folder, and what is already there.
DELIVERIES = Path.home() / "Redstone"
RESERVED = {"library", "packs", "scripts"}


@dataclass
class Delivery:
    """``failures``: for each file, the failure as the lab describes it. ``report`` is None if nothing was tried.

    ``notes``: the remarks of the import, the repaired blocks, then what was not read or what settling changed in the
    described circuit. ``coverage``: for a circuit that computes, the values tried. ``game_copy``: what became of the
    copy for Litematica. ``recorded``: what the lab recorded of the trial of the .nbt, for the 3D view.
    """
    ok: bool
    game_version: str
    folder: Path | None = None
    files: list[Path] = field(default_factory=list)
    report: robust.Report | None = None
    failures: dict[str, dict] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    credits: str = ""
    coverage: str | None = None
    game_copy: str | None = None
    recorded: str = field(default="", repr=False)

    def summary(self) -> str:
        head = f"Circuit delivered in {self.folder}" if self.ok else "Circuit not delivered"
        return "\n".join([head, *self.details(), *filter(None, [self.game_copy, self.credits])])

    def details(self) -> list[str]:
        """The report without the folder, which has no place on a page people share."""
        lines = [f"Minecraft Java {self.game_version}"]
        if self.ok:
            lines += [f"{', '.join(path.name for path in self.files)}: read back identical and tested again in game; "
                      "the .nbt also loaded by the game itself"]
        lines += [robust.describe(name, failure) for name, failure in self.failures.items()]
        lines += [self.report.summary()] if self.report else []
        lines += [f"values tried: {self.coverage}"] if self.coverage and self.ok else []
        lines += self.notes
        if self.ok:
            name = self.folder.name
            lines += [".litematic and .schem: not opened in Litematica or WorldEdit",
                      f"without a mod, commands allowed: copy {name}.nbt into <world>/generated/minecraft/structure/, "
                      f"then type /place template {name} ~ ~ ~ none none 1 0 strict; "
                      "if this name was already tried, type /reload first"]
        return lines


def _difference(expected: Circuit, actual: Circuit) -> dict | None:
    """First difference in a block or in contents, in the form of a lab failure."""
    def seen(circuit: Circuit, pos) -> str:
        block = circuit.blocks.get(pos)
        return AIR if block is None else " ".join(filter(None, (block.state, block.nbt)))

    for pos in sorted(expected.blocks.keys() | actual.blocks.keys()):
        if seen(expected, pos) != seen(actual, pos):
            return {"kind": "readback", "tick": 0, "pos": pos, "expected": seen(expected, pos),
                    "actual": seen(actual, pos)}
    return None


def _tested(circuit: Circuit, scenario: dict, folder: Path, title: str, spam: dict | None, cycles: int,
            rest_wait: int, options: dict) -> Delivery:
    """Writes the files into ``folder``, reads them back, then tries everything in a single launch."""
    name, out_dir = folder.name, lab_folder()
    case = {"id": name, "circuit": circuit.to_json(), "scenario": scenario}
    paths = [folder / f"{name}.{extension}" for extension in FORMATS]
    reloaded, failures = {}, {}
    for path in paths:
        files.save(circuit, path, title)
        # Compare, do not filter: this circuit comes from here.
        loaded, _ = files.assemble(files.read(path))
        difference = _difference(circuit, loaded)
        if difference:
            failures[path.name] = difference
        # A file has no ports, and its empty edges do not count.
        reloaded[path.name] = {**case, "id": f"{name}-{path.suffix[1:]}",
                               "circuit": {**case["circuit"], "blocks": loaded.to_json(unchecked=True)["blocks"]}}
    if failures:
        return Delivery(False, blocks.data()["game_version"], failures=failures)

    reloaded[f"{name}.nbt loaded by the game"] = {**case, "id": f"{name}-game", "structure": str(paths[-1]), "record": True}
    tried = robust.variants(case, spam, cycles, rest_wait)
    verdict = lab.run_cases([*tried, *reloaded.values()], out_dir, **options)
    results = {result["id"]: result for result in verdict["cases"]}
    report = robust.report(case, spam, cycles, [results[variant["id"]] for variant in tried])
    failures = {label: results[tested["id"]]["failure"] for label, tested in reloaded.items()
                if not results[tested["id"]]["ok"]}
    return Delivery(report.ok and not failures, verdict["game_version"], files=paths, report=report, failures=failures,
                    recorded=results[f"{name}-game"].get("recorded", ""))


def _replay(recorded: str, scenario: dict) -> tuple[replay.Replay | None, list[str]]:
    """What the view can play, from the record of a trial. Otherwise, a note that says why not."""
    try:
        return replay.read(trace.parse(recorded.splitlines()), scenario), []
    except Exception as e:
        # The trials passed: a picture of them that is missing must not lose the delivery.
        return None, [f"no replay in the 3D view: {type(e).__name__}: {e}"]


def lab_folder() -> Path:
    """Always the same: the lab's messages quote its log, which must outlive the delivery."""
    return Path(tempfile.gettempdir()) / "redkit-delivery"


def _publish(folder: Path, target: Path) -> None:
    """All-or-nothing copy: an interrupted one would block this name."""
    target.parent.mkdir(parents=True, exist_ok=True)
    # Outside the try: a folder that appeared during the trials is not ours.
    target.mkdir()
    try:
        shutil.copytree(folder, target, dirs_exist_ok=True)
    except BaseException:
        shutil.rmtree(target, ignore_errors=True)
        raise


def _target(dest: Path | None, name: str) -> Path:
    """The folder to create. Everything that can refuse it shows here, before several minutes of trials."""
    if not re.fullmatch(r"[a-z0-9_-]+", name):
        raise ValueError(f"name “{name}” refused: /place template only accepts a-z, 0-9, _ and -; title is free")
    if name in RESERVED:
        raise ValueError(f"name “{name}” reserved: {DELIVERIES} already holds a folder with this name")
    target = Path(dest or DELIVERIES).resolve() / name
    if target.exists():
        raise FileExistsError(f"{target} already exists: choose another name")
    closest = next((folder for folder in target.parents if folder.exists()), None)
    if closest is None or not closest.is_dir():
        raise NotADirectoryError(f"cannot create a folder in {target.parent}")
    return target


def _repairs(original: Circuit | None, circuit: Circuit) -> list[str]:
    if original is None:
        return []
    lines = differences(original, circuit)
    if not lines:
        return ["no block changed"]
    return [f"{len(lines)} blocks changed:" if len(lines) > 1 else "1 block changed:", *lines]


def _copy_to_game(file: Path) -> str | None:
    """Copies the file where Litematica reads it, if the user set it up. Never replaces anything.

    Only from the user's own folder: a trial delivered elsewhere has no business in their game.
    """
    settings = DELIVERIES / "settings.json"
    if file.parent.parent != DELIVERIES.resolve() or not settings.exists():
        return None
    try:
        folder = json.loads(settings.read_text(encoding="utf-8")).get("litematica")
        if folder is None:
            return None
        target = Path(folder) / file.name
        with open(target, "xb") as copy:
            copy.write(file.read_bytes())
    except FileExistsError:
        return f"not copied for Litematica: {target} already exists"
    except (OSError, ValueError, TypeError, AttributeError) as e:
        return f"not copied for Litematica, see {settings}: {e}"
    return f"copied for Litematica: {target}"


def draft(circuit: Circuit, name: str, why: str, dest: Path | None = None, title: str | None = None) -> Path:
    """Writes a circuit that nothing validated, without starting the game. The folder, files and page say so."""
    if not why.strip():
        raise ValueError("say why this circuit is not validated")
    target = _target(dest, f"{name}-not-validated")
    title = f"NOT VALIDATED: {why.strip().splitlines()[0]} · {title or name}"
    circuit = circuit.written()
    pages = plan.pages(circuit, title, f"{why.strip()}\nresting state: not read, these are the described states")
    with tempfile.TemporaryDirectory(prefix="redkit-") as work:
        folder = Path(work) / target.name
        folder.mkdir()
        for extension in FORMATS:
            files.save(circuit, folder / f"{target.name}.{extension}", title)
        for page, content in pages.items():
            (folder / page).write_text(content, encoding="utf-8")
        _publish(folder, target)
    return target


def deliver(circuit: Circuit, scenario: dict, name: str, dest: Path | None = None, title: str | None = None,
            spam: dict | None = None, cycles: int = 3, rest_wait: int = 100, coverage: str | None = None,
            original: Circuit | None = None, notes: Sequence[str] = (), **options) -> Delivery:
    """Writes ``dest/name`` if and only if everything passes. ``coverage`` comes from ``calc.table``.

    For a repair, ``original`` is the schematic received, in the same frame as ``circuit``, and ``notes`` the remarks
    of its import. ``options`` go to the lab.
    """
    target = _target(dest, name)
    title = title or name
    plan.page(circuit, title)
    said = [*notes, *_repairs(original, circuit)]
    rest = ["resting state: not read, this circuit has none; the files keep the described states"]
    if scenario.get("rest", True):
        try:
            settled = circuit.settled(lab_folder(), **options)
        except lab.NoRest as e:
            return Delivery(False, blocks.data()["game_version"], failures={"resting state": e.failure}, notes=said)
        circuit, rest = settled, changed_at_rest(circuit, settled)

    with tempfile.TemporaryDirectory(prefix="redkit-") as work:
        folder = Path(work) / name
        folder.mkdir()
        delivery = _tested(circuit, scenario, folder, title, spam, cycles, rest_wait, options)
        delivery.notes, delivery.credits, delivery.coverage = [*said, *rest], circuit.credit_line(), coverage
        if delivery.ok:
            delivery.folder, delivery.files = target, [target / path.name for path in delivery.files]
            played, missing = _replay(delivery.recorded, scenario)
            delivery.notes += missing
            for page, content in plan.pages(circuit, title, "\n".join(delivery.details()), played).items():
                (folder / page).write_text(content, encoding="utf-8")
            _publish(folder, target)
            delivery.game_copy = _copy_to_game(delivery.files[0])
        else:
            delivery.files = []
    return delivery
