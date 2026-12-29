"""The index of the archives, without a network: a fake GitHub answers instead, with made-up entries."""
import hashlib
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from redkit import archives
from redkit.archives import ArchiveError, Attachment, Entry

FILE = b"a schematic"


def an_entry(code: str, name: str = "Module", **changes) -> dict:
    return {"code": code, "name": name, "authors": [{"username": "alice_", "displayName": "Alice"}],
            "tags": [{"id": "1", "name": "Functional"}], "records": {"description": "Does its job."},
            "post": {"threadURL": f"https://discord.example/{code}"},
            "attachments": [{"name": f"{code}.litematic", "path": f"attachments/{code}.litematic",
                             "hash": hashlib.sha256(FILE).hexdigest(),
                             "litematic": {"size": "2x3x4", "version": "1.21.4"}}], **changes}


class GitHub:
    """Two archives, whose entries we change. Notes each address requested."""

    def __init__(self):
        self.archives = {"one": {"Archive/ADD_adders/A1_x": an_entry("A1"), "Archive/ADD_adders/A2_x": an_entry("A2")},
                         "two": {"Archive/DOOR_doors/D1_x": an_entry("D1")}}
        self.commit = "c1"
        self.asked = []
        self.broken = {}

    def __call__(self, url: str) -> bytes:
        self.asked.append(url)
        for part, error in self.broken.items():
            if part in url:
                if isinstance(error, Exception):
                    raise error
                return error
        if url.endswith("mod_data.json"):
            return json.dumps({"server_list": [{"id": name, "name": name.title(), "owner": "o", "repo": name}
                                               for name in self.archives]}).encode()
        if url.startswith("https://api.github.com/repos/o/"):
            return json.dumps(self.tree(self.archives[url.split("/")[5]])).encode()
        _, _, _, _, name, commit, path = url.split("/", 6)
        assert commit == self.commit, url
        folder, _, file = path.partition("/attachments/")
        return FILE if file else self.data(self.archives[name][folder.removesuffix("/data.json")])

    @staticmethod
    def data(content) -> bytes:
        return content if isinstance(content, bytes) else json.dumps(content).encode()

    def tree(self, entries: dict) -> dict:
        listed = [{"path": "README.md", "type": "blob", "sha": "r", "size": 10}, {"path": "Archive", "type": "tree"}]
        for folder, content in entries.items():
            data = self.data(content)
            listed.append({"path": f"{folder}/data.json", "type": "blob", "size": len(data),
                           "sha": hashlib.sha1(data).hexdigest()})
            joined = content.get("attachments") if isinstance(content, dict) else None
            for item in joined if isinstance(joined, list) else []:
                if item.get("path"):
                    listed.append({"path": f"{folder}/{item['path']}", "type": "blob", "sha": "f", "size": len(FILE)})
        return {"sha": self.commit, "truncated": False, "tree": listed}

    def read(self) -> list[str]:
        """The entries requested since last time."""
        asked = [url.split("/")[-2] for url in self.asked if url.endswith("data.json") and "Archive/" in url]
        self.asked.clear()
        return sorted(asked)


def refused(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("https://x", code, "not", {}, None)


class Archives(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "library"
        self.net = GitHub()

    def update(self) -> str:
        return "\n".join(archives.update(self.folder, self.net))

    def codes(self) -> list[str]:
        return sorted(entry.code for entry in archives.load(self.folder))

    def one(self, code: str = "A1") -> Entry:
        found, = (entry for entry in archives.load(self.folder) if entry.code == code)
        return found


class Update(Archives):
    def test_what_an_entry_keeps(self):
        self.net.archives["one"]["Archive/ADD_adders/A1_x"] = an_entry(
            "A1", "Adder", tags=[{"name": "Broken"}],
            records={"description": "Good", "features": ["fast", "small"],
                     "notes": [{"title": "Speed", "items": ["8 gt"]}, "end"]},
            authors=[{"username": "bob"}, {"username": "carl_", "displayName": "Carl", "reason": "original idea"}],
            attachments=[*an_entry("A1")["attachments"], {"name": "Video", "url": "https://youtu.be/x", "youtube": {}},
                         {"name": "world.zip", "path": "attachments/world.zip", "hash": "0", "wdl": {}},
                         {"name": "old.schem", "path": "attachments/old.schem", "hash": "1",
                          "schematic": {"error": "unreadable"}}])
        self.update()
        entry = self.one()
        self.assertEqual((entry.archive, entry.name, entry.category, entry.folder, entry.commit, entry.tags),
                         ("one", "Adder", "adders", "Archive/ADD_adders/A1_x", "c1", ["Broken"]))
        self.assertEqual(entry.authors, ["bob", "Carl (original idea)"])
        self.assertEqual(entry.text, {"description": "Good", "features": "fast\nsmall", "notes": "Speed\n8 gt\nend"})
        self.assertEqual(entry.link, "https://github.com/o/one/tree/c1/Archive/ADD_adders/A1_x")
        self.assertEqual(entry.thread, "https://discord.example/A1")
        self.assertEqual(entry.files, [
            Attachment("A1.litematic", "attachments/A1.litematic", hashlib.sha256(FILE).hexdigest(), len(FILE), "1.21.4",
                       (2, 3, 4)),
            Attachment("old.schem", "attachments/old.schem", "1", len(FILE), None, None)])
        self.assertEqual(entry.others, ["https://youtu.be/x", "attachments/world.zip"])

    def test_only_changed_entries_are_read_again(self):
        self.assertRegex(self.update(), "(?s)One: 2 entries, 2 new.*Two: 1 entry")
        self.assertEqual(self.net.read(), ["A1_x", "A2_x", "D1_x"])
        self.net.commit = "c2"
        self.net.archives["one"]["Archive/ADD_adders/A2_x"] = an_entry("A2", "Other name")
        self.assertRegex(self.update(), "One: 2 entries, 1 changed")
        self.assertEqual(self.net.read(), ["A2_x"])
        self.assertEqual((self.one("A2").name, self.one("A1").name), ("Other name", "Module"))
        # The link of an unchanged entry also follows the current state of the archive.
        self.assertIn("/tree/c2/", self.one("A1").link)

    def test_entry_removed_or_renamed(self):
        self.update()
        entries = self.net.archives["one"]
        entries["Archive/ADD_adders/A2_new"] = entries.pop("Archive/ADD_adders/A2_x")
        del entries["Archive/ADD_adders/A1_x"]
        self.assertRegex(self.update(), "One: 1 entry, .*1 removed")
        self.assertEqual(self.one("A2").folder, "Archive/ADD_adders/A2_new")

    def test_failing_archive(self):
        """It keeps its old entries; the other archives are updated."""
        self.update()
        self.net.archives["two"]["Archive/DOOR_doors/D2_x"] = an_entry("D2")
        self.net.archives["one"]["Archive/ADD_adders/A1_x"] = an_entry("A1", "New name")
        cut = json.dumps({**self.net.tree(self.net.archives["one"]), "truncated": True}).encode()
        empty = json.dumps({"sha": "c1", "truncated": False, "tree": []}).encode()
        for part, answer, said in (("/repos/o/one/", refused(403), "limit"), ("/repos/o/one/", cut, "cut"),
                                   ("/repos/o/one/", b"<html>", "unreadable"), ("/repos/o/one/", empty, "no entry"),
                                   ("/repos/o/one/", OSError("no network"), "no network"),
                                   ("/o/one/c1/", OSError("cut on the way"), "cut on the way")):
            with self.subTest(said):
                self.net.broken = {part: answer}
                self.assertRegex(self.update(), f"One: .*{said}.*2 old entries kept")
                self.assertEqual(self.codes(), ["A1", "A2", "D1", "D2"])
                self.assertEqual(self.one("A1").name, "Module")

    def test_no_network(self):
        self.net.broken = {"mod_data": OSError("no network")}
        self.assertIn("no network", self.update())
        with self.assertRaisesRegex(ArchiveError, "update"):
            archives.load(self.folder)
        self.net.broken = {}
        self.update()
        for answer in (OSError("no network"), b"<html>", b'{"server_list": 3}', b'{"other": []}'):
            with self.subTest(str(answer)):
                self.net.broken = {"mod_data": answer}
                self.assertRegex(self.update(), "list of archives.*index unchanged")
                self.assertEqual(self.codes(), ["A1", "A2", "D1"])

    def test_unreadable_entry(self):
        entries = self.net.archives["one"]
        entries["Archive/ADD_adders/A3_x"] = {key: value for key, value in an_entry("A3").items() if key != "code"}
        entries["Archive/ADD_adders/A4_x"] = b"{cut"
        entries["Archive/ADD_adders/A5_x"] = an_entry("../A5")
        entries["Archive/ADD_adders/A6_x"] = an_entry("A6", attachments={"other": "shape"})
        self.net.broken = {"A2_x/data.json": refused(404)}
        self.assertRegex(self.update(), "One: 1 entry, .*5 unreadable")
        self.assertEqual(self.codes(), ["A1", "D1"])

    def test_entry_with_unexpected_types(self):
        """Counted as unreadable, it stops neither the search nor the other archives."""
        self.update()
        file, deep = an_entry("B")["attachments"][0], "bottom"
        for _ in range(900):
            deep = [deep]
        for name, content in {
                "empty tag": an_entry("B", tags=[{"name": None}]), "object tag": an_entry("B", tags=[{"name": {}}]),
                "name": an_entry("B", 5), "object author": an_entry("B", authors=[{"username": "a", "displayName": {"x": 1}}]),
                "number author": an_entry("B", authors=[{"username": 5}]), "thread": an_entry("B", post={"threadURL": 5}),
                "attachment": an_entry("B", attachments=[{"name": 5}]), "hash": an_entry("B", attachments=[{**file, "hash": 5}]),
                "version": an_entry("B", attachments=[{**file, "litematic": {"version": 5}}]),
                "bottomless texts": an_entry("B", records={"description": deep}),
                "bottomless json": b'{"code":' + b"[" * 100_000}.items():
            with self.subTest(name):
                self.net.archives["one"]["Archive/ADD_adders/B_x"] = content
                self.assertRegex(self.update(), "(?s)One: 2 entries, 1 unreadable.*Two: 1 entry")
                self.assertEqual(len(archives.search(archives.load(self.folder), "module")), 3)

    def test_badly_described_archive(self):
        """It alone is left out."""
        good = {"id": "two", "name": "Two", "owner": "o", "repo": "two"}
        for changes in ({"repo": None}, {"id": 5}, {"id": {}}, {"name": None}, {"owner": ["o"]}):
            with self.subTest(str(changes)):
                self.net.broken = {"mod_data": json.dumps({"server_list": [{**good, **changes}, "one", good]}).encode()}
                self.assertRegex(self.update(), "(?s)badly described.*badly described.*Two: 1 entry")
                self.assertEqual(self.codes(), ["D1"])

    def test_bottomless_answer(self):
        self.update()
        for part, said in (("mod_data", "list of archives: unreadable"), ("/repos/o/one/", "One: unreadable answer")):
            with self.subTest(part):
                self.net.broken = {part: b"[" * 100_000}
                self.assertIn(said, self.update())
                self.assertEqual(self.codes(), ["A1", "A2", "D1"])

    def test_half_an_emoji(self):
        """A text cut in the wrong place must not prevent writing the index."""
        self.net.archives["one"]["Archive/ADD_adders/A1_x"] = an_entry("A1", "Door \ud83d")
        self.assertIn("One: 2 entries, 2 new", self.update())
        self.assertEqual(self.one("A1").name, "Door ?")

    def test_changed_format(self):
        """No readable entry left: the old ones stay."""
        self.update()
        for folder, content in self.net.archives["one"].items():
            self.net.archives["one"][folder] = {"new": content}
        self.assertRegex(self.update(), "One: 2 entries, .*2 unreadable")
        self.assertEqual(self.codes(), ["A1", "A2", "D1"])

    def test_archive_gone_from_the_network(self):
        self.update()
        del self.net.archives["two"]
        self.assertRegex(self.update(), "Two: gone from the network, 1 old entry kept")
        self.assertEqual(self.codes(), ["A1", "A2", "D1"])

    def test_impossible_repository_name(self):
        for name in ("..", "a/../b", "a b", ""):
            self.net.broken = {"mod_data": json.dumps({"server_list": [
                {"id": "one", "name": "One", "owner": "o", "repo": name}]}).encode()}
            with self.subTest(name):
                self.assertIn("repository", self.update())
        self.assertEqual([url for url in self.net.asked if "api.github" in url], [])

    def test_stopped_while_writing(self):
        self.update()
        self.net.archives["one"]["Archive/ADD_adders/A3_x"] = an_entry("A3")
        for name in ("replace", "fsync"):
            with patch.object(os, name, side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                self.update()
            self.assertEqual(self.codes(), ["A1", "A2", "D1"])
        self.assertEqual([path.name for path in self.folder.iterdir()], ["index.json"])

    def test_damaged_index(self):
        self.update()
        (self.folder / "index.json").write_text("{cut", encoding="utf-8")
        with self.assertRaisesRegex(ArchiveError, "update"):
            archives.load(self.folder)
        self.update()
        self.assertEqual(self.codes(), ["A1", "A2", "D1"])


class Search(unittest.TestCase):
    @staticmethod
    def entry(code: str, name: str, category: str = "other", tags=(), text: str = "", size=(5, 5, 5)) -> Entry:
        return Entry("one", "o/one", code, name, category, "f", "c", "b", [], list(tags), {"description": text}, None,
                     [Attachment("x", "x.nbt", "", 1, None, size)] if size else [], [])

    def found(self, words: str, *entries: Entry, **options) -> list[str]:
        return [entry.code for entry in archives.search(list(entries), words, **options)]

    def test_order(self):
        self.assertEqual(self.found(
            "adder", self.entry("broken", "Tiny Adder", tags=["Broken", "Recommended"], size=(1, 1, 1)),
            self.entry("text", "Thing", text="a full ADDER inside", tags=["Recommended"], size=(1, 1, 1)),
            self.entry("big", "Fast Adder", size=(9, 9, 9)), self.entry("no-size", "Slow Adder", size=None),
            self.entry("small", "Adder"), self.entry("category", "CCA", "adders-subtractors", ["Tested & Functional"]),
            self.entry("advice", "Ripple adder", tags=["Recommended"], size=(20, 9, 9)),
            self.entry("nothing", "Ladder door")),
            ["advice", "small", "big", "no-size", "category", "text", "broken"])

    def test_every_word(self):
        entries = (self.entry("a", "16bit CCA", "adders"), self.entry("b", "16-Bit Register"), self.entry("c", "160 bit adder"),
                   self.entry("d", "Adder", text="16 bit"))
        self.assertEqual(self.found("16-bit adder", *entries), ["a", "d"])
        self.assertEqual(self.found("16bit", *entries), ["a", "b", "d"])
        self.assertEqual(self.found("", *entries), ["a", "b", "c", "d"])

    def test_code_archive_and_size(self):
        entries = self.entry("ADD009", "CCA"), self.entry("ADD010", "Other", size=(100, 1, 1))
        self.assertEqual(self.found("add009", *entries), ["ADD009"])
        self.assertEqual(self.found("add", *entries, max_cells=100), ["ADD010"])
        self.assertEqual(self.found("add", *entries, archive="two"), [])


class Fetch(Archives):
    def setUp(self):
        super().setUp()
        self.update()
        self.net.asked.clear()

    def fetch(self, entry: Entry, file: Attachment) -> Path:
        return archives.fetch(entry, file, self.folder, self.net)

    def test_downloads_only_once(self):
        entry = self.one()
        path = self.fetch(entry, entry.files[0])
        self.assertEqual(path, self.folder / "originals" / "one" / "A1" / "A1.litematic")
        self.assertEqual(path.read_bytes(), FILE)
        self.assertEqual(self.net.asked, [
            "https://raw.githubusercontent.com/o/one/c1/Archive/ADD_adders/A1_x/attachments/A1.litematic"])
        self.fetch(entry, entry.files[0])
        self.assertEqual(len(self.net.asked), 1)
        path.write_bytes(b"something else")
        self.assertEqual(self.fetch(entry, entry.files[0]).read_bytes(), FILE)

    def assert_nothing_written(self, entry: Entry, file: Attachment, said: str):
        with self.assertRaisesRegex(ArchiveError, said):
            self.fetch(entry, file)
        self.assertEqual([path for path in self.folder.rglob("*") if path.is_file()], [self.folder / "index.json"])

    def test_unexpected_hash(self):
        self.net.broken = {"A1.litematic": b"another file"}
        entry = self.one()
        self.assert_nothing_written(entry, entry.files[0], "hash")

    def test_no_network(self):
        self.net.broken = {"A1.litematic": OSError("no network")}
        entry = self.one()
        self.assert_nothing_written(entry, entry.files[0], "no network")

    def test_too_big(self):
        entry = self.one()
        self.assert_nothing_written(entry, entry.files[0]._replace(bytes=6 << 20), "5 MB")
        self.assertEqual(self.net.asked, [])

    def test_tricky_names(self):
        entry = self.one()
        file = entry.files[0]
        for path in ("..\\..\\x.litematic", "../x.litematic", "attachments/../../x.litematic", "C:/x.litematic",
                     "/x.litematic", "attachments/", "attachments/x.litematic:stream", "attachments/nul", "a/x.litematic."):
            with self.subTest(path):
                self.assert_nothing_written(entry, file._replace(path=path), "name")
        for changes in ({"archive": ".."}, {"code": "..\\x"}, {"repo": "a/../b"}, {"repo": "alone"}):
            with self.subTest(str(changes)):
                self.assert_nothing_written(entry._replace(**changes), file, "name")
        self.assertEqual(self.net.asked, [])


class Get(unittest.TestCase):
    """The real reading of an address, on a small local server."""

    @classmethod
    def setUpClass(cls):
        cls.asked = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                cls.asked.append(self.path)
                code = int(self.path.split("/")[1])
                # A passing failure: the second request succeeds.
                self.send_response(200 if self.path == "/503/passing" and cls.asked.count(self.path) > 1 else code)
                self.end_headers()
                self.wfile.write(b"hello")

            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(server.shutdown)
        cls.url = f"http://127.0.0.1:{server.server_port}"

    def test_answers(self):
        with patch.object(archives, "PAUSE_S", 0):
            self.assertEqual(archives._get(f"{self.url}/200/a"), b"hello")
            self.assertEqual(archives._get(f"{self.url}/503/passing"), b"hello")
            for path, tries in (("/404/b", 1), ("/403/c", 1), ("/500/d", 3)):
                with self.subTest(path), self.assertRaises(urllib.error.HTTPError) as caught:
                    archives._get(self.url + path)
                caught.exception.close()
                self.assertEqual(self.asked.count(path), tries)

    def test_oversized_answer(self):
        with patch.object(archives, "MAX_ANSWER", 3), self.assertRaisesRegex(OSError, "too long"):
            archives._get(f"{self.url}/200/e")


if __name__ == "__main__":
    unittest.main()
