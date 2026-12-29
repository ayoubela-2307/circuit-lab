"""Local index of the community archives: finds an entry, then downloads the chosen schematic.

Everything that comes from the network is data: no text is obeyed, no name is used unchecked.
"""
import hashlib
import http.client
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PureWindowsPath
from typing import NamedTuple

from redkit import disk
from redkit.circuit import Pos
from redkit.files import FORMATS

LIBRARY = Path.home() / "Redstone" / "library"
NETWORK = "https://raw.githubusercontent.com/Llama-Collective/llama-archives/HEAD/mod_data.json"
INDEX_FORMAT = 1
ENTRY = re.compile(r"Archive/[^/]+/[^/]+/data\.json")
PLAIN = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*")
AT_ONCE = 8
MAX_FILE = 5 << 20
MAX_ANSWER = 50 << 20
PAUSE_S = 1
ENDORSED = {"Tested & Functional", "Recommended"}


class ArchiveError(Exception):
    """The archive, the index or the requested file cannot be used. The message says what to do."""


class Attachment(NamedTuple):
    """A schematic attached to an entry. ``path`` starts from the entry's folder."""
    name: str
    path: str
    sha256: str
    bytes: int
    version: str | None
    size: Pos | None


class Entry(NamedTuple):
    """An entry. ``blob`` is the git hash of its text, ``others`` what redkit cannot import."""
    archive: str
    repo: str
    code: str
    name: str
    category: str
    folder: str
    commit: str
    blob: str
    authors: list[str]
    tags: list[str]
    text: dict[str, str]
    thread: str | None
    files: list[Attachment]
    others: list[str]

    @property
    def link(self) -> str:
        return f"https://github.com/{self.repo}/tree/{self.commit}/{urllib.parse.quote(self.folder)}"

    def cells(self) -> float:
        """The number of cells of the smallest schematic, infinite if none states its size."""
        return min((x * y * z for x, y, z in (file.size for file in self.files if file.size)), default=float("inf"))


# --- Network

def _get(url: str) -> bytes:
    """Three tries, unless the site clearly refuses. Any failure is an ``OSError``."""
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=25) as answer:
                data = answer.read(MAX_ANSWER + 1)
            break
        except urllib.error.HTTPError as e:
            if e.code < 500 or attempt == 2:
                raise
            e.close()
        except (OSError, http.client.HTTPException) as e:
            if attempt == 2:
                raise OSError(str(e) or type(e).__name__) from e
        time.sleep(PAUSE_S)
    if len(data) > MAX_ANSWER:
        raise OSError(f"answer too long, over {MAX_ANSWER >> 20} MB")
    return data


def _why(error: OSError) -> str:
    if isinstance(error, urllib.error.HTTPError) and error.code in (403, 429):
        return f"GitHub refuses (HTTP {error.code}), probably the call limit: try again in an hour"
    return f"unreachable ({error})"


def _many(count: int, words: str) -> str:
    return f"{count} {words if count == 1 else words.replace('entry', 'entries')}"


def _raw(repo: str, commit: str, path: str) -> str:
    return f"https://raw.githubusercontent.com/{repo}/{commit}/{urllib.parse.quote(path)}"


# --- Reading an entry

def _flat(value) -> str:
    """A text, or lists and tables of texts flattened, one line each."""
    if isinstance(value, dict):
        value = value.values()
    elif not isinstance(value, list):
        return value if isinstance(value, str) else ""
    return "\n".join(filter(None, map(_flat, value)))


def _text(value) -> str:
    """Refuses any other value: later on, it would make every search fail."""
    if not isinstance(value, str):
        raise TypeError(f"text expected, not {type(value).__name__}")
    return value


def _author(author: dict) -> str:
    name = _text(author.get("displayName") or author["username"])
    return f"{name} ({_text(author['reason'])})" if author.get("reason") else name


def _attachment(item: dict, folder: str, sizes: dict[str, int]) -> Attachment:
    info = item.get("litematic") or item.get("schematic") or {}
    size = re.fullmatch(r"(\d+)x(\d+)x(\d+)", str(info.get("size")))
    version = info.get("version")
    return Attachment(_text(item["name"]), item["path"], _text(item.get("hash") or ""),
                      sizes.get(f"{folder}/{item['path']}", 0),
                      _text(version) if version not in (None, "Unknown") else None,
                      tuple(map(int, size.groups())) if size else None)


def _entry(archive: str, repo: str, commit: str, path: str, blob: str, sizes: dict[str, int], data: dict) -> Entry:
    folder = path.rsplit("/", 1)[0]
    group = folder.split("/")[1]
    if not PLAIN.fullmatch(data["code"]):
        raise ValueError(f"impossible code: {data['code']}")
    files, others = [], []
    for item in data["attachments"]:
        where = item.get("path")
        if where and PureWindowsPath(where).suffix.lower() in FORMATS:
            files.append(_attachment(item, folder, sizes))
        else:
            others.append(_text(where or item.get("url") or item["name"]))
    return Entry(archive, repo, data["code"], _text(data["name"]), group.partition("_")[2] or group, folder, commit, blob,
                 [_author(author) for author in data["authors"]], [_text(tag["name"]) for tag in data["tags"]],
                 {key: _flat(value) for key, value in data["records"].items() if _flat(value)},
                 _text(data.get("post", {}).get("threadURL") or "") or None, files, others)


# --- Updating

def update(folder: Path = LIBRARY, get=_get) -> list[str]:
    """Reads again what changed in each archive. Returns the report, one line per archive.

    A failing archive keeps its old entries. ``get`` returns the content of an address, or raises ``OSError``.
    """
    disk.require_free("C:\\", 2)
    folder = Path(folder)
    try:
        known = _read(folder)
    except ArchiveError:  # Missing, damaged or in an old format: reading everything again takes a minute.
        known = {}
    try:
        servers = list(json.loads(get(NETWORK))["server_list"])
    except OSError as e:
        return [f"list of archives: {_why(e)}; index unchanged"]
    except (ValueError, KeyError, TypeError, RecursionError):
        return ["list of archives: unreadable, its format may have changed; index unchanged"]

    report, archives, listed = [], dict(known), set()
    for server in servers:
        try:
            archive, name, owner, repo = (_text(server[key]) for key in ("id", "name", "owner", "repo"))
        except (KeyError, TypeError):
            report.append("an archive of the list is badly described, left out")
            continue
        listed.add(archive)
        old = known.get(archive, {}).get("entries", [])
        try:
            if not all(PLAIN.fullmatch(part) for part in (archive, owner, repo)):
                raise ArchiveError(f"impossible repository: {archive}, {owner}/{repo}")
            entries, line = _refresh(archive, f"{owner}/{repo}", old, get)
        except ArchiveError as e:
            report.append(f"{name}: {e}; {_many(len(old), 'old entry kept')}")
        else:
            archives[archive] = {"name": name, "entries": entries}
            report.append(f"{name}: {line}")
    for archive in known.keys() - listed:
        kept = _many(len(known[archive]["entries"]), "old entry kept")
        report.append(f"{known[archive]['name']}: gone from the network, {kept}")
    _write(folder, archives)
    return report


def _refresh(archive: str, repo: str, old: list[Entry], get) -> tuple[list[Entry], str]:
    """The current entries of an archive, and what changed."""
    try:
        tree = json.loads(get(f"https://api.github.com/repos/{repo}/git/trees/HEAD?recursive=1"))
        commit, cut = tree["sha"], tree["truncated"]
        blobs = {item["path"]: item for item in tree["tree"] if item["type"] == "blob"}
        found = {path: item["sha"] for path, item in blobs.items() if ENTRY.fullmatch(path)}
        sizes = {path: item["size"] for path, item in blobs.items()}
    except OSError as e:
        raise ArchiveError(_why(e)) from e
    except (ValueError, KeyError, TypeError, RecursionError) as e:
        raise ArchiveError("unreadable answer, its format may have changed") from e
    if cut:
        raise ArchiveError("list of files cut short by GitHub")
    if not found:
        raise ArchiveError("no entry found, its format may have changed")

    same = {(f"{entry.folder}/data.json", entry.blob): entry for entry in old}

    def read(path: str) -> Entry | None:
        try:
            data = get(_raw(repo, commit, path))
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            return None
        try:
            return _entry(archive, repo, commit, path, found[path], sizes, json.loads(data))
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            return None

    wanted = [path for path, blob in found.items() if (path, blob) not in same]
    pool = ThreadPoolExecutor(AT_ONCE)
    try:
        fresh = dict(zip(wanted, pool.map(read, wanted)))
    except OSError as e:
        raise ArchiveError(_why(e)) from e
    finally:
        pool.shutdown(cancel_futures=True)

    before = {entry.folder: entry for entry in old}
    entries = []
    for path, blob in found.items():
        # An entry that became unreadable keeps its old form, and will be asked for again next time.
        entry = fresh.get(path) or before.get(path.rsplit("/", 1)[0])
        if entry:
            entries.append(entry._replace(commit=commit, repo=repo))
    codes = {entry.code for entry in old}
    changed = [entry for entry in fresh.values() if entry]
    counts = ((sum(entry.code not in codes for entry in changed), "new"),
              (sum(entry.code in codes for entry in changed), "changed"),
              (len(codes - {entry.code for entry in entries}), "removed"),
              (len(wanted) - len(changed), "unreadable"))
    said = [_many(count, word) for count, word in counts if count] or ["no change"]
    return entries, ", ".join([_many(len(entries), "entry"), *said])


# --- The index on disk

def _write(folder: Path, archives: dict) -> None:
    plain = {archive: {**kept, "entries": [{**entry._asdict(), "files": [file._asdict() for file in entry.files]}
                                           for entry in kept["entries"]]} for archive, kept in archives.items()}
    data = json.dumps({"format": INDEX_FORMAT, "archives": plain}, ensure_ascii=False)
    # JSON can hold half an emoji, UTF-8 cannot.
    disk.replace(folder / "index.json", data.encode(errors="replace"))


def _read(folder: Path) -> dict[str, dict]:
    """For each archive: its name and its entries."""
    try:
        data = json.loads((folder / "index.json").read_text(encoding="utf-8"))
        if data["format"] != INDEX_FORMAT:
            raise ValueError("other format")
        return {archive: {"name": kept["name"], "entries": [
            Entry(**{**entry, "files": [Attachment(**{**file, "size": file["size"] and tuple(file["size"])})
                                        for file in entry["files"]]}) for entry in kept["entries"]]}
                for archive, kept in data["archives"].items()}
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise ArchiveError(f"index missing or unreadable in {folder}: run update") from e


def load(folder: Path = LIBRARY) -> list[Entry]:
    return [entry for kept in _read(Path(folder)).values() for entry in kept["entries"]]


# --- Searching and downloading

def _pattern(word: str) -> re.Pattern:
    """“adder” finds “adders” but not “ladder”, and “16” does not find “160”."""
    return re.compile(rf"(?<!\d){word}(?!\d)" if word.isdigit() else rf"(?<![^\W\d_]){word}")


def score(words: str, *places: str) -> int | None:
    """Points for each word, more in the first texts. None if one is missing."""
    total = 0
    # “16-bit”, “16bit” and “16 bit” give the same words.
    for pattern in map(_pattern, re.findall(r"\d+|[^\W\d_]+", words.lower())):
        points = next((len(places) - rank for rank, text in enumerate(places) if pattern.search(text.lower())), None)
        if points is None:
            return None
        total += points
    return total


def search(entries: list[Entry], words: str, archive: str | None = None, max_cells: int | None = None) -> list[Entry]:
    """The entries that contain every word, the most useful first. The entries are in English."""
    ranked = []
    for entry in entries:
        points = score(words, f"{entry.code} {entry.name}", " ".join([entry.category, *entry.tags]),
                       " ".join(entry.text.values()))
        if (points is not None and archive in (None, entry.archive)
                and (max_cells is None or entry.cells() <= max_cells)):
            ranked.append((("Broken" in entry.tags, -points, not ENDORSED & set(entry.tags), entry.cells()), entry))
    return [entry for _, entry in sorted(ranked, key=lambda pair: pair[0])]


def _safe(name: str) -> bool:
    """A file or folder name that can neither leave its folder nor upset Windows."""
    return bool(re.fullmatch(r"\w[\w.,+() -]*", name)) and name[-1] not in ". " and not PureWindowsPath(name).is_reserved()


def fetch(entry: Entry, file: Attachment, folder: Path = LIBRARY, get=_get) -> Path:
    """Downloads a schematic into ``originals``, checks its hash, and returns its path."""
    parts, repo = file.path.split("/"), entry.repo.split("/")
    if not (all(map(_safe, [entry.archive, entry.code, *parts])) and len(repo) == 2 and all(map(PLAIN.fullmatch, repo))):
        raise ArchiveError(f"name refused: {file.path}, entry {entry.archive}/{entry.code} of {entry.repo}")
    target = Path(folder) / "originals" / entry.archive / entry.code / parts[-1]
    if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == file.sha256:
        return target
    if file.bytes > MAX_FILE:
        raise ArchiveError(f"{parts[-1]}: {file.bytes / (1 << 20):.1f} MB, over {MAX_FILE >> 20} MB")
    disk.require_free("C:\\", 2)
    try:
        data = get(_raw(entry.repo, entry.commit, f"{entry.folder}/{file.path}"))
    except OSError as e:
        raise ArchiveError(f"{parts[-1]}: {_why(e)}") from e
    if hashlib.sha256(data).hexdigest() != file.sha256:
        raise ArchiveError(f"{parts[-1]}: unexpected hash, file not kept; run update again")
    disk.replace(target, data)
    return target
