import glob
import gzip
import os
import struct
import sys
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from redkit import nbt
from redkit.nbt import Byte, ByteArray, Double, Float, Int, IntArray, Long, LongArray, NbtError, Short

EVERY_TYPE = {
    "byte": Byte(-128), "short": Short(-2), "whole": Int(2 ** 31 - 1), "long": Long(-2 ** 63),
    "float": Float(0.5), "double": Double(0.1), "text": "Swörd of \"Éloïse\" 😀\n\0", "empty": [],
    "bytes": ByteArray([1, -1]), "ints": IntArray([1, -1]), "longs": LongArray([1, -1]),
    "list": [Short(1), Short(2)], "lists": [[Int(1)], []], "nested": {"a": {"b": [{"c": Byte(1)}, {}]}},
}


def raw(root: dict, name: str = "") -> bytes:
    return gzip.decompress(nbt.dumps(root, name))


class Binary(unittest.TestCase):
    def test_exact_bytes(self):
        self.assertEqual(raw({"a": Byte(1)}).hex(" ").upper(), "0A 00 00 01 00 01 61 01 00")
        self.assertEqual(raw({}, "Schematic"), b"\x0a\x00\x09Schematic\x00")

    def test_text_the_java_way(self):
        self.assertIn(bytes.fromhex("0006 EDA0BDEDB880"), raw({"a": "😀"}))
        self.assertIn(bytes.fromhex("0002 C080"), raw({"a": "\0"}))

    def test_every_type_comes_back_identical(self):
        data = nbt.dumps(EVERY_TYPE)
        # Compare text and not trees: for Python, Byte(1) == Int(1).
        self.assertEqual(nbt.text(nbt.loads(data)), nbt.text(EVERY_TYPE))
        self.assertEqual(nbt.dumps(nbt.loads(data)), data)

    def test_without_compression(self):
        self.assertEqual(nbt.text(nbt.loads(raw(EVERY_TYPE))), nbt.text(EVERY_TYPE))

    def test_several_compressed_chunks(self):
        whole = raw(EVERY_TYPE)
        data = gzip.compress(whole[:50]) + gzip.compress(whole[50:])
        self.assertEqual(nbt.text(nbt.loads(data)), nbt.text(EVERY_TYPE))

    def test_mixed_list(self):
        mixed = {"l": [Int(1), "a", {"b": Byte(1)}, {"": Int(2)}]}
        # Each element becomes a compound with an empty key. A real compound stays as it is, unless it is misleading.
        self.assertEqual(raw(mixed), bytes.fromhex(
            "0A0000 0900016C 0A00000004"
            "03000000000001 00" "080000000161 00" "0100016201 00" "0A0000 03000000000002 00 00" "00"))
        self.assertEqual(nbt.text(nbt.loads(nbt.dumps(mixed))), nbt.text(mixed))

    def test_damaged_data(self):
        whole = raw(EVERY_TYPE)
        for name, data in (("empty", b""), ("truncated", whole[:-20]), ("not a compound", b"\x01\x00\x00\x05"),
                           ("unknown type", b"\x0a\x00\x00\x63\x00\x01a"), ("truncated gzip", nbt.dumps(EVERY_TYPE)[:-15]),
                           ("oversized list", b"\x0a\x00\x00\x09\x00\x01a\x03\x7f\xff\xff\xff\x00")):
            with self.subTest(name), self.assertRaises(NbtError):
                nbt.loads(data)

    def test_too_many_elements(self):
        """An empty compound takes one byte in the file, and eighty in memory."""
        for name, tag in (("compounds", [{}] * 9), ("array", ByteArray([1] * 9)), ("keys", {str(i): Byte(0) for i in range(9)}),
                          ("lists", [[Int(1), Int(2)]] * 4)):
            data = nbt.dumps({"a": tag})
            with self.subTest(name):
                with patch.object(nbt, "MAX_ELEMENTS", 13):
                    self.assertEqual(nbt.text(nbt.loads(data)), nbt.text({"a": tag}))
                with patch.object(nbt, "MAX_ELEMENTS", 9), self.assertRaisesRegex(NbtError, "more than 9 elements"):
                    nbt.loads(data)

    def test_nested_too_deep(self):
        """Refused as soon as it is read: further on, the same depth would stop the whole program."""
        def nested(levels: int, wrap) -> bytes:
            tag = Int(1)
            for _ in range(levels):
                tag = wrap(tag)
            return nbt.dumps({"a": tag})

        for name, wrap in (("compounds", lambda tag: {"a": tag}), ("lists", lambda tag: [tag])):
            with self.subTest(name):
                # What is accepted here must also go through the text, both ways.
                deepest = nbt.loads(nested(nbt.MAX_DEPTH - 1, wrap))
                self.assertEqual(nbt.text(nbt.parse(nbt.text(deepest))), nbt.text(deepest))
                with self.assertRaisesRegex(NbtError, "nested too deep"):
                    nbt.loads(nested(nbt.MAX_DEPTH, wrap))

    def test_half_an_emoji(self):
        """Java can cut an emoji in two; no job file could then write it."""
        for root in ({"a": "Station \ud83d"}, {"Station \ud83d": Int(1)}):
            with self.subTest(str(list(root)).encode("ascii", "replace")), self.assertRaisesRegex(NbtError, "unreadable text"):
                nbt.loads(nbt.dumps(root))

    def test_impossible_type_or_value(self):
        for value in (5, 1.5, True, None, Byte(200), Int(2 ** 31), "x" * 70000):
            with self.subTest(repr(value)[:20]), self.assertRaises(NbtError):
                nbt.dumps({"a": value})


class Text(unittest.TestCase):
    def test_written_like_the_game(self):
        for tag, expected in (
                ({"b": Byte(1), "a": Long(5)}, "{a:5L,b:1b}"),
                ({"OutputSignal": Int(2)}, "{OutputSignal:2}"),
                ([Short(1), Float(1), Double(0.1), Float(0.1), Float(1e10), Double(1e-4)],
                 "[1s,1.0f,0.1d,0.1f,1.0E10f,1.0E-4d]"),
                ([ByteArray([1, -2]), IntArray([1]), LongArray([])], "[[B;1B,-2B],[I;1],[L;]]"),
                ('l"water', "'l\"water'"), ("l'water", '"l\'water"'), ('l\'"', '"l\'\\""'), ("a\\b\n\x01", r'"a\\b\n\x01"'), ("\x1b\x7f", '"\\x1B\x7f"'),
                ({"minecraft:custom_name": "é", "true": Byte(0), "a b": Byte(0), "1a": Byte(0)},
                 '{"1a":0b,"a b":0b,"minecraft:custom_name":"é","true":0b}')):
            with self.subTest(expected):
                self.assertEqual(nbt.text(tag), expected)
                self.assertEqual(nbt.text(nbt.parse(expected)), expected)

    def test_reads_what_an_author_would_write(self):
        for text, expected in (
                (" { a : 1b , 'b c' : [ 1, 2 ] } ", '{a:1b,"b c":[1,2]}'),
                ("{id:stone,ok:true,no:false}", '{id:"stone",no:0b,ok:1b}'),
                ("[1.5,2f,3d,-4S,+5l,.5,1e3]", "[1.5d,2.0f,3.0d,-4s,5L,0.5d,1000.0d]"),
                (r'"\u00e9\x41\"\'"', "'éA\"\\''"), ("[]", "[]"), ("{}", "{}")):
            with self.subTest(text):
                self.assertEqual(nbt.text(nbt.parse(text)), expected)

    def test_refuses_giving_the_position(self):
        for text, position in (("{a:", 3), ("{a:1b", 5), ("{a 1}", 3), ("[1,,2]", 3), ('"abc', 4), ("{a:1}x", 5),
                               ("{a:200b}", 3), ("{a:1,a:2}", 5), ("[B;1,2]", 3), ("bool(1)", 4), (r'"\q"', 1), ("", 0)):
            with self.subTest(text), self.assertRaises(NbtError) as caught:
                nbt.parse(text)
            self.assertIn(f"position {position}", str(caught.exception), text)


class GameStructures(unittest.TestCase):
    """The structures that come with the game: real files, written by another program than ours."""

    @classmethod
    def setUpClass(cls):
        jars = glob.glob(str(ROOT / "lab/.gradle/loom-cache/minecraftMaven/net/minecraft/*/26.4.1/*-26.4.1.jar"))
        if not jars:
            raise unittest.SkipTest("game jar missing: run the lab once")
        cls.jar = zipfile.ZipFile(jars[0])
        cls.addClassCleanup(cls.jar.close)
        names = [n for n in cls.jar.namelist() if n.startswith("data/minecraft/structure/") and n.endswith(".nbt")]
        # One in ten to keep the suite short; REDKIT_FULL=1 reads them all.
        cls.names = names if os.environ.get("REDKIT_FULL") else names[::10]

    def test_read_back_to_the_byte(self):
        self.assertGreater(len(self.names), 100)
        for name in self.names:
            original = gzip.decompress(self.jar.read(name))
            root = nbt.loads(original)
            self.assertEqual(raw(root), original, name)
            text = nbt.text(root)
            self.assertEqual(nbt.text(nbt.parse(text)), text, name)


if __name__ == "__main__":
    unittest.main()
