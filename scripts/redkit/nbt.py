"""Reads and writes the NBT format, binary and text (SNBT), keeping the exact type of each value.

The types: ``Byte``, ``Short``, ``Int``, ``Long``, ``Float``, ``Double``, ``ByteArray``, ``IntArray``, ``LongArray``,
``str``, ``list`` and ``dict``. To compare two pieces of data, compare their ``text``: Python says ``Byte(1) == Int(1)``.
"""
import gzip
import io
import re
import struct
import zlib
from decimal import Decimal


# A circuit fits in a few MB. Beyond, the file is damaged, or made to fill up the memory: an element of one
# byte takes ninety once read. With these limits, the worst file takes 1 GB; the largest one redkit
# can write is 17 MB and 3 million elements.
MAX_BYTES, MAX_ELEMENTS = 32 << 20, 4_000_000
# The game accepts 512, but Python could no longer walk through the data. Ten boxes inside one another make 60.
MAX_DEPTH = 128


class NbtError(ValueError):
    """Unreadable NBT data, or a value this format cannot carry."""


class Byte(int):
    pass


class Short(int):
    pass


class Int(int):
    pass


class Long(int):
    pass


class Float(float):
    pass


class Double(float):
    pass


class ByteArray(list):
    pass


class IntArray(list):
    pass


class LongArray(list):
    pass


NUMBERS = {1: (Byte, struct.Struct(">b")), 2: (Short, struct.Struct(">h")), 3: (Int, struct.Struct(">i")),
           4: (Long, struct.Struct(">q")), 5: (Float, struct.Struct(">f")), 6: (Double, struct.Struct(">d"))}
ARRAYS = {7: (ByteArray, "b", 1), 11: (IntArray, "i", 4), 12: (LongArray, "q", 8)}
STRING, LIST, COMPOUND = 8, 9, 10
IDS = {str: STRING, list: LIST, dict: COMPOUND, **{kind: tag_id for tag_id, (kind, *_) in (NUMBERS | ARRAYS).items()}}


def _id(tag) -> int:
    if type(tag) not in IDS:
        raise NbtError(f"value without an NBT type: {tag!r} ({type(tag).__name__}); specify Byte, Int, Double…")
    return IDS[type(tag)]


# --- Binary

def _units(text: str) -> tuple[int, ...]:
    """The characters as Java counts them: an emoji is worth two."""
    data = text.encode("utf-16-be", "surrogatepass")
    return struct.unpack(f">{len(data) // 2}H", data)


def _encode(text: str) -> bytes:
    if text.isascii():
        data = text.encode("ascii")
    else:
        data = "".join(map(chr, _units(text))).encode("utf-8", "surrogatepass")
    data = data.replace(b"\0", b"\xc0\x80")
    if len(data) > 0xFFFF:
        raise NbtError(f"text too long: {len(data)} bytes, 65535 at most")
    return struct.pack(">H", len(data)) + data


def _decode(data: bytes) -> str:
    try:
        if data.isascii():
            return data.decode("ascii")
        text = data.replace(b"\xc0\x80", b"\0").decode("utf-8", "surrogatepass")
        # Java can cut an emoji in two. Nobody else could read that text back.
        return text.encode("utf-16-be", "surrogatepass").decode("utf-16-be")
    except UnicodeDecodeError as e:
        raise NbtError(f"unreadable text: {e}") from None


def _write(tag, tag_id: int, out: bytearray) -> None:
    try:
        if tag_id in NUMBERS:
            out += NUMBERS[tag_id][1].pack(tag)
        elif tag_id == STRING:
            out += _encode(tag)
        elif tag_id == COMPOUND:
            for key, value in tag.items():
                value_id = _id(value)
                out.append(value_id)
                out += _encode(key)
                _write(value, value_id, out)
            out.append(0)
        elif tag_id == LIST:
            ids = {_id(element) for element in tag}
            element_id = ids.pop() if len(ids) == 1 else COMPOUND if ids else 0
            out += struct.pack(">bi", element_id, len(tag))
            for element in tag:
                # A mixed list is stored as a list of compounds with an empty key: that is the game's rule.
                if element_id == COMPOUND and (type(element) is not dict or list(element) == [""]):
                    element = {"": element}
                _write(element, element_id, out)
        else:
            out += struct.pack(f">i{len(tag)}{ARRAYS[tag_id][1]}", len(tag), *tag)
    except (struct.error, OverflowError):
        raise NbtError(f"{str(tag)[:60]} does not fit in a {type(tag).__name__}") from None


def dumps(root: dict, name: str = "") -> bytes:
    """The compressed file. Without a date, so that the same data gives the same bytes."""
    out = bytearray([_id(root)])
    out += _encode(name)
    _write(root, COMPOUND, out)
    return gzip.compress(bytes(out), mtime=0)


class _Reader:
    def __init__(self, data: bytes):
        self.data = data
        self.at = 0
        self.elements = 0

    def take(self, size: int) -> bytes:
        end = self.at + size
        if size < 0 or end > len(self.data):
            raise NbtError(f"data cut short at byte {self.at}")
        part = self.data[self.at:end]
        self.at = end
        return part

    def count(self) -> int:
        return struct.unpack(">i", self.take(4))[0]

    def add(self, count: int) -> None:
        """To be called before creating these elements."""
        self.elements += count
        if self.elements > MAX_ELEMENTS:
            raise NbtError(f"more than {MAX_ELEMENTS} elements")

    def string(self) -> str:
        return _decode(self.take(struct.unpack(">H", self.take(2))[0]))

    def value(self, tag_id: int, depth: int = 0):
        """``depth`` counts the lists and compounds around this value."""
        if tag_id in (LIST, COMPOUND) and depth == MAX_DEPTH:
            raise NbtError("data nested too deep")
        if tag_id in NUMBERS:
            kind, layout = NUMBERS[tag_id]
            return kind(layout.unpack(self.take(layout.size))[0])
        if tag_id == STRING:
            return self.string()
        if tag_id == COMPOUND:
            result = {}
            while value_id := self.take(1)[0]:
                self.add(1)
                key = self.string()
                result[key] = self.value(value_id, depth + 1)
            return result
        if tag_id == LIST:
            element_id, count = self.take(1)[0], self.count()
            if count > (len(self.data) - self.at if element_id else 0):
                raise NbtError(f"data cut short at byte {self.at}: list of {count} elements")
            self.add(count)
            elements = [self.value(element_id, depth + 1) for _ in range(count)]
            if element_id == COMPOUND:
                return [element[""] if list(element) == [""] else element for element in elements]
            return elements
        if tag_id in ARRAYS:
            kind, code, size = ARRAYS[tag_id]
            count = self.count()
            packed = self.take(count * size)
            self.add(count)
            return kind(struct.unpack(f">{count}{code}", packed))
        raise NbtError(f"unknown data type at byte {self.at}: {tag_id}")


def _unzipped(data: bytes) -> bytes:
    """The decompressed contents, without ever going past the limit."""
    parts, size = [], 0
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
        while part := stream.read(1 << 20):
            size += len(part)
            if size > MAX_BYTES:
                raise NbtError(f"over {MAX_BYTES >> 20} MB once decompressed")
            parts.append(part)
    return b"".join(parts)


def loads(data: bytes) -> dict:
    """Reads an NBT file, compressed or not."""
    try:
        if data[:2] == b"\x1f\x8b":
            data = _unzipped(data)
        elif len(data) > MAX_BYTES:
            raise NbtError(f"over {MAX_BYTES >> 20} MB")
        reader = _Reader(data)
        if reader.take(1)[0] != COMPOUND:
            raise NbtError("this is not an NBT file")
        reader.string()
        return reader.value(COMPOUND)
    except (EOFError, OSError, zlib.error) as e:
        raise NbtError(f"damaged compression: {e}") from None


# --- Text

BARE_KEY = re.compile(r"[A-Za-z._]+[A-Za-z0-9._+-]*")
ESCAPES = {"\\": "\\\\", "\b": "\\b", "\t": "\\t", "\n": "\\n", "\f": "\\f", "\r": "\\r"}
SUFFIXES = {Byte: "b", Short: "s", Int: "", Long: "L", Float: "f", Double: "d"}
ARRAY_FORMS = {ByteArray: ("B", "B"), IntArray: ("I", ""), LongArray: ("L", "L")}


def _quote(text: str) -> str:
    first = re.search("[\"']", text)
    mark = "'" if first and first[0] == '"' else '"'
    body = "".join(ESCAPES.get(c) or (f"\\x{ord(c):02X}" if c < " " else "\\" + c if c == mark else c)
                   for c in text)
    return mark + body + mark


def _decimal(value: float, single: bool) -> str:
    """The number written like Java: the shortest that gives the same value back, with an exponent outside 0.001 to 10 million."""
    shortest = repr(float(value))
    if single:
        exact = struct.pack(">f", value)
        shortest = next(text for text in (f"{value:.{digits}e}" for digits in range(9))
                        if struct.pack(">f", float(text)) == exact)
    number = Decimal(shortest)
    if number and not -3 <= number.adjusted() < 7:
        digits = "".join(map(str, number.normalize().as_tuple().digits))
        return f"{'-' if value < 0 else ''}{digits[0]}.{digits[1:] or '0'}E{number.adjusted()}"
    plain = f"{number.normalize():f}"
    return plain if "." in plain else plain + ".0"


def text(tag) -> str:
    """The SNBT text, identical to the game's: sorted keys, strings always in quotes."""
    kind = type(tag)
    if _id(tag) in NUMBERS:
        return (_decimal(tag, kind is Float) if isinstance(tag, float) else str(int(tag))) + SUFFIXES[kind]
    if kind is str:
        return _quote(tag)
    if kind is list:
        return f"[{','.join(map(text, tag))}]"
    if kind is dict:
        return "{" + ",".join(f"{_key(key)}:{text(tag[key])}" for key in sorted(tag, key=_units)) + "}"
    letter, suffix = ARRAY_FORMS[kind]
    return f"[{letter};{','.join(f'{value}{suffix}' for value in tag)}]"


def _key(key: str) -> str:
    return key if BARE_KEY.fullmatch(key) and key.lower() not in ("true", "false") else _quote(key)


SPACE = re.compile(r"\s*")
TOKEN = re.compile(r"[A-Za-z0-9._+-]+")
INTEGER = re.compile(r"([+-]?(?:0|[1-9]\d*))([bBsSlL]?)")
REAL = re.compile(r"([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)([fFdD]?)")
ARRAY_START = re.compile(r"\[\s*([BIL])\s*;")
ESCAPED = re.compile(r"\\(?:([\\\"'btnfrs])|x([0-9A-Fa-f]{2})|u([0-9A-Fa-f]{4})|U([0-9A-Fa-f]{8}))")
PLAIN_ESCAPES = {"b": "\b", "t": "\t", "n": "\n", "f": "\f", "r": "\r", "s": " "}
KINDS = {"b": Byte, "s": Short, "": Int, "l": Long}
BOUNDS = {Byte: 7, Short: 15, Int: 31, Long: 63}


class _Parser:
    def __init__(self, source: str):
        self.source = source
        self.at = 0

    def fail(self, message: str, at: int | None = None):
        return NbtError(f"{message} at position {self.at if at is None else at} of “{self.source[:200]}”")

    def skip(self) -> str:
        """Skips the spaces and returns the next character, empty at the end."""
        self.at = SPACE.match(self.source, self.at).end()
        return self.source[self.at:self.at + 1]

    def expect(self, wanted: str) -> str:
        found = self.skip()
        if not found or found not in wanted:
            raise self.fail(f"{' or '.join(f'“{c}”' for c in wanted)} expected")
        self.at += 1
        return found

    def quoted(self) -> str:
        mark = self.source[self.at]
        self.at += 1
        result = []
        while (c := self.source[self.at:self.at + 1]) != mark:
            if not c:
                raise self.fail("closing quote expected")
            if c == "\\":
                match = ESCAPED.match(self.source, self.at)
                if not match:
                    raise self.fail("unknown escape")
                plain, *codes = match.groups()
                code = next(filter(None, codes), None)
                if code and int(code, 16) > 0x10FFFF:
                    raise self.fail("impossible character")
                result.append(chr(int(code, 16)) if code else PLAIN_ESCAPES.get(plain, plain))
                self.at = match.end()
            else:
                result.append(c)
                self.at += 1
        self.at += 1
        # Two halves of an emoji written separately become a single character again.
        return "".join(result).encode("utf-16-be", "surrogatepass").decode("utf-16-be", "surrogatepass")

    def token(self) -> str:
        match = TOKEN.match(self.source, self.at)
        if not match:
            raise self.fail("value expected")
        self.at = match.end()
        return match[0]

    def integer(self, token: str, at: int):
        match = INTEGER.fullmatch(token)
        if not match:
            return None
        kind, value = KINDS[match[2].lower()], int(match[1])
        if not -(1 << BOUNDS[kind]) <= value < 1 << BOUNDS[kind]:
            raise self.fail(f"{token} is too big for a {kind.__name__}", at)
        return kind(value)

    def array(self, letter: str):
        kind, wanted = {"B": (ByteArray, Byte), "I": (IntArray, Int), "L": (LongArray, Long)}[letter]
        result = kind()
        if self.skip() == "]":
            self.at += 1
            return result
        while True:
            self.skip()
            at = self.at
            value = self.integer(self.token(), at)
            if type(value) is not wanted:
                raise self.fail(f"{wanted.__name__} expected in this array", at)
            result.append(int(value))
            if self.expect(",]") == "]":
                return result

    def compound(self) -> dict:
        self.at += 1
        result = {}
        if self.skip() == "}":
            self.at += 1
            return result
        while True:
            quote = self.skip()
            at = self.at
            key = self.quoted() if quote and quote in "\"'" else self.token()
            if key in result:
                raise self.fail(f"repeated key “{key}”", at)
            self.expect(":")
            result[key] = self.value()
            if self.expect(",}") == "}":
                return result

    def list(self) -> list:
        self.at += 1
        result = []
        if self.skip() == "]":
            self.at += 1
            return result
        while True:
            result.append(self.value())
            if self.expect(",]") == "]":
                return result

    def value(self):
        start = self.skip()
        if start == "{":
            return self.compound()
        if start == "[":
            array = ARRAY_START.match(self.source, self.at)
            if not array:
                return self.list()
            self.at = array.end()
            return self.array(array[1])
        if start and start in "\"'":
            return self.quoted()
        at = self.at
        token = self.token()
        if token in ("true", "false"):
            return Byte(token == "true")
        number = self.integer(token, at)
        if number is not None:
            return number
        real = REAL.fullmatch(token)
        if real:
            return (Float if real[2] in ("f", "F") else Double)(real[1])
        if token[0] in "0123456789+-.":
            raise self.fail(f"unreadable number “{token}”", at)
        return token


def parse(source: str):
    """Reads an SNBT text. What is not understood is refused, never guessed."""
    parser = _Parser(source)
    try:
        value = parser.value()
    except RecursionError:
        raise NbtError("data nested too deep") from None
    if parser.skip():
        raise parser.fail("extra text")
    return value
