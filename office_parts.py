"""Conservative, read-only Transitional OOXML helpers. No Office process or extraction."""
from __future__ import annotations

import io
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
import zlib
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from urllib.parse import unquote

BASE = "http://schemas.openxmlformats.org/"
REL = BASE + "officeDocument/2006/relationships"
R = "{" + REL + "}id"
P = "{" + BASE + "presentationml/2006/main}"
C = "{" + BASE + "drawingml/2006/chart}"
S = "{" + BASE + "spreadsheetml/2006/main}"
LINKS = "{" + BASE + "package/2006/relationships}"
MAX_FILE = 64 * 1024 * 1024
MAX_PART = 12 * 1024 * 1024
MAX_POINTS = 10_000
MAX_TEXT = 512
ZIP_ERRORS = (zipfile.BadZipFile, RuntimeError, ValueError, OSError, EOFError, zlib.error,
              OverflowError, NotImplementedError)


class Review(Exception):
    """An expected coverage limit, with a fixed, safe reason for the report."""

    def __init__(self, code, reason):
        self.code, self.reason = code, reason
        super().__init__(reason)


def require(ok, code, reason):
    if not ok:
        raise Review(code, reason)


def one(element, tag, code="SOURCE"):
    matches = element.findall(tag)
    require(len(matches) == 1, code, "Missing or repeated " + tag.rsplit("}", 1)[-1])
    return matches[0]


def decimal_number(value):
    """Compare decimal tokens, including exponents, without binary rounding."""
    if not isinstance(value, str) or len(value) > 128:
        return None
    token = value.strip()
    if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]{1,4})?", token):
        return None
    try:
        number = Decimal(token)
        return number if number.is_finite() and -400 <= number.adjusted() <= 308 else None
    except InvalidOperation:
        return None


def index(raw, code="SHAPE", limit=MAX_POINTS):
    require(re.fullmatch(r"[0-9]{1,10}", raw or ""), code, "Missing or invalid index")
    n = int(raw)
    require(n <= limit, code, "Index or range exceeds supported bounds")
    return n


@dataclass
class Budget:
    """Count repeated reads too, including reads across nested workbooks."""
    remaining: int = 128 * 1024 * 1024
    requests: int = 5000
    points: int = 25_000

    def charge(self, size):
        self.remaining -= size
        self.requests -= 1
        require(min(self.remaining, self.requests) >= 0, "COVERAGE", "Read budget exceeded")


def xml_root(data):
    try:
        text = data.decode("utf-8-sig")
        require("\0" not in text and not re.search(r"<!\s*(DOCTYPE|ENTITY)", text, re.I),
                "SOURCE", "Unsupported XML declaration or encoding")
        root = None
        depth = nodes = 0
        for event, node in ET.iterparse(io.StringIO(text), events=("start", "end")):
            if event == "start":
                nodes += 1
                depth += 1
                if depth > 100 or nodes > 180_000:
                    raise Review("COVERAGE", "XML size or depth limit")
                if root is None:
                    root = node
            else:
                depth -= 1
        require(root is not None, "SOURCE", "Empty XML")
        return root
    except (ET.ParseError, UnicodeError, ValueError, LookupError) as exc:
        raise Review("SOURCE", "Malformed XML or unsupported encoding") from exc


def target_path(owner, target):
    """Resolve a package URI relative to its owning part, never to the filesystem."""
    require(isinstance(target, str) and len(target) <= 1024, "SOURCE", "Bad target")
    try:
        value = unquote(target, errors="strict")
    except UnicodeError as exc:
        raise Review("SOURCE", "Invalid target encoding") from exc
    require(value and not value.startswith("//") and not re.search(r"[:\\#?%\x00-\x1f]", value),
            "SOURCE", "Only local part targets are supported")
    pieces = [] if value.startswith("/") else owner.split("/")[:-1]
    for piece in value.lstrip("/").split("/"):
        if piece == "..":
            require(pieces, "SOURCE", "Target outside package")
            pieces.pop()
        elif piece != ".":
            require(piece, "SOURCE", "Ambiguous path")
            pieces.append(piece)
    require(bool(pieces), "SOURCE", "Missing part name")
    return "/".join(pieces)


class Package:
    """Open only referenced members. A duplicate path or relationship is ambiguous."""
    def __init__(self, data, budget):
        self.budget = budget
        require(0 < len(data) <= MAX_FILE, "COVERAGE", "Unsupported package size")
        try:
            self.z = zipfile.ZipFile(io.BytesIO(data))
        except ZIP_ERRORS as exc:
            raise Review("SOURCE", "Cannot read package") from exc
        names = self.z.namelist()
        require(len(names) <= 8000, "COVERAGE", "Too many ZIP entries")
        require(len(names) == len({k.casefold() for k in names}), "SOURCE", "Duplicate part names")
        require(all(len(k) <= 1024 for k in names), "SOURCE", "Part name too long")
        self.links = {}

    def read(self, path):
        try:
            info = self.z.getinfo(path)
            require(info.file_size <= MAX_PART, "COVERAGE", "Part exceeds size limit")
            require(info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                    and not (info.flag_bits & 1), "SOURCE", "Unsupported ZIP member")
            self.budget.charge(info.file_size)
            return self.z.read(info)
        except (KeyError, *ZIP_ERRORS) as exc:
            raise Review("SOURCE", "Unreadable or missing referenced part") from exc

    def xml(self, path, expected):
        root = xml_root(self.read(path))
        require(root.tag == expected, "SOURCE", "Unexpected part type or namespace")
        return root

    def relationships(self, owner):
        if owner not in self.links:
            name = posixpath.join(posixpath.dirname(owner), "_rels",
                                  posixpath.basename(owner) + ".rels")
            root = self.xml(name, LINKS + "Relationships")
            result = {}
            for entry in root.findall(LINKS + "Relationship"):
                rid = entry.get("Id")
                require(rid and rid not in result, "SOURCE", "Missing or duplicate relationship id")
                result[rid] = entry
            self.links[owner] = result
        return self.links[owner]

    def resolve(self, owner, kind, rid=None):
        links = self.relationships(owner)
        expected = REL + "/" + kind
        if rid is None:
            ids = [key for key, item in links.items() if item.get("Type") == expected]
            require(len(ids) == 1, "SOURCE", "Missing or ambiguous " + kind + " relationship")
            rid = ids[0]
        entry = links.get(rid)
        require(entry is not None and entry.get("Type") == expected,
                "SOURCE", "Relationship does not match " + kind)
        require(entry.get("TargetMode", "Internal") == "Internal", "SOURCE", "External data skipped")
        return target_path(owner, entry.get("Target"))


A1 = r"\$?[A-Za-z]{1,3}\$?[1-9][0-9]{0,6}"
AREA = re.compile(r"(?P<tab>'(?:[^']|'')+'|[\w.]+)!(?P<a>" + A1 + r")(?::(?P<b>" + A1 + r"))?")


def coordinates(raw):
    match = re.fullmatch(r"\$?([A-Za-z]{1,3})\$?([1-9][0-9]{0,6})", raw)
    require(match, "RANGE", "Invalid A1 address")
    col = 0
    for ch in match[1].upper():
        col = col * 26 + ord(ch) - 64
    row = int(match[2])
    require(col <= 16384 and row <= 1048576, "RANGE", "Out-of-grid address")
    return col, row


def address(col, row):
    letters = ""
    while col:
        col, digit = divmod(col - 1, 26)
        letters = chr(65 + digit) + letters
    return letters + str(row)


def line_range(formula):
    require(formula and len(formula) <= MAX_TEXT, "RANGE", "Invalid reference length")
    parsed = AREA.fullmatch(formula.strip().removeprefix("="))
    require(parsed, "RANGE", "Expected a single sheet and contiguous A1 vector")
    tab = parsed["tab"]
    if tab.startswith("'"):
        tab = tab[1:-1].replace("''", "'")
    require(tab and not re.search(r"[\[\]:*?/\\]", tab), "RANGE", "External or multi-sheet reference")
    x, y = coordinates(parsed["a"])
    u, v = coordinates(parsed["b"] or parsed["a"])
    require(x <= u and y <= v and (x == u or y == v), "RANGE", "Area must be one forward row or column")
    count = (u - x) + (v - y) + 1
    require(count <= MAX_POINTS, "RANGE", "Vector exceeds point limit")
    return tab, [address(x + i * (x != u), y + i * (y != v)) for i in range(count)]


@dataclass(frozen=True)
class Cell:
    kind: str
    value: str | None


def rich_text(node):
    # Reading all descendants would accidentally include phonetic annotations.
    plain, runs = node.findall(S+"t"), node.findall(S+"r")
    if len(plain) > 1 or (plain and runs):
        return None
    pieces = plain if plain else [one(run, S+"t", "CELL") for run in runs]
    value = "".join(t.text or "" for t in pieces)
    return value if len(value) <= MAX_TEXT else None


class Workbook:
    def __init__(self, data, budget):
        self.pkg = Package(data, budget)
        self.main = self.pkg.resolve("", "officeDocument")
        book = self.pkg.xml(self.main, S+"workbook")
        self.tabs = {}
        self.loaded = {}
        self.strings = None
        for sheet in one(book, S+"sheets").findall(S+"sheet"):
            name = sheet.get("name", "").casefold()
            require(name and name not in self.tabs, "SOURCE", "Missing or ambiguous sheet name")
            self.tabs[name] = sheet.get(R, "")

    def load(self, tab):
        key = tab.casefold()
        if key not in self.loaded:
            require(key in self.tabs, "RANGE", "Unknown worksheet")
            path = self.pkg.resolve(self.main, "worksheet", self.tabs[key])
            self.loaded[key] = self._cells(path)
        return self.loaded[key]

    def _cells(self, path):
        root = self.pkg.xml(path, S+"worksheet")
        table = {}
        for row in one(root, S+"sheetData").findall(S+"row"):
            for node in row.findall(S+"c"):
                ref = node.get("r", "").upper()
                col, r = coordinates(ref)
                require(address(col, r) == ref and ref not in table and
                        row.get("r", str(r)) == str(r), "CELL", "Ambiguous worksheet position")
                formula = node.find(S+"f")
                if formula is not None and formula.get("t") in {"array", "dataTable"}:
                    raise Review("FORMULA", "Sheet contains a multi-cell formula or data table")
                table[ref] = node
        return path, table

    def _shared(self, raw):
        if self.strings is None:
            path = self.pkg.resolve(self.main, "sharedStrings")
            root = self.pkg.xml(path, S+"sst")
            self.strings = [rich_text(node) for node in root.findall(S+"si")]
        n = index(raw, "CELL", len(self.strings)-1)
        return self.strings[n]

    def get(self, table, coord):
        cell = table.get(coord)
        if cell is None:
            return Cell("missing", None)
        kind = cell.get("t", "n")
        values = cell.findall(S+"v")
        require(len(values) <= 1, "CELL", "Repeated cell value")
        value = values[0].text if values else None
        if value is not None and len(value) > MAX_TEXT:
            return Cell("unsupported", None)
        if cell.find(S+"f") is not None:
            # A formula's last saved result is evidence, never a recalculation.
            return Cell("formula", value)
        if kind == "n" and value is None:
            return Cell("blank", None)
        if kind == "n":
            return Cell("number", value)
        if kind == "s":
            return Cell("text", self._shared(value))
        if kind == "inlineStr":
            return Cell("text", rich_text(one(cell, S+"is", "CELL")))
        if kind == "str":
            return Cell("text", value)
        return Cell("unsupported", value)
