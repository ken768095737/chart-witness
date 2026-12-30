"""Compare saved PowerPoint chart caches with their embedded worksheet cells."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

from office_parts import (
    Budget, C, MAX_FILE, MAX_TEXT, P, R, Package, Review, Workbook, decimal_number,
    index, line_range, one, require,
)

# Routes are identifiers from the public playbook. Never turn a cell into a query.
MATCH = "AGREE"
DIFFERENCES = {"NUMBER", "LABEL"}
ROLES = ("tx", "cat", "val", "xVal", "yVal", "bubbleSize")
ESCAPE = re.compile(r"_x[0-9a-fA-F]{4}_")
CX = "{http://schemas.microsoft.com/office/drawing/2014/chartex}chart"
FRAME = "{http://schemas.openxmlformats.org/drawingml/2006/main}graphicData"
CHARTS = {"barChart", "bar3DChart", "lineChart", "line3DChart", "pieChart", "pie3DChart",
          "areaChart", "area3DChart", "doughnutChart", "scatterChart", "bubbleChart",
          "radarChart", "stockChart", "surfaceChart", "surface3DChart", "ofPieChart"}


def state(code):
    if code == MATCH:
        return "match"
    return "drift" if code in DIFFERENCES else "review"


def cached_vector(ref, kind, count):
    cache = one(ref, C + kind + "Cache", "SHAPE")
    size = index(one(cache, C+"ptCount", "SHAPE").get("val"))
    require(size == count, "SHAPE", "Point count disagrees with reference length")
    points = {}
    for point in cache.findall(C+"pt"):
        i = index(point.get("idx"))
        require(i < count and i not in points, "SHAPE", "Duplicate or out-of-range point index")
        val = one(point, C+"v", "SHAPE").text
        require(val is None or len(val) <= MAX_TEXT, "CELL", "Long value omitted")
        points[i] = val
    return points


def compare(kind, cached, cell):
    if cell.kind == "formula":
        return "FORMULA", "Formula cell. Recalculate in a trusted copy before comparing"
    if cached is None or cell.kind in {"blank", "missing"}:
        return "SPARSE", "Missing cache point, empty value or blank worksheet position"
    if cell.value is None:
        return "CELL", "Unsupported, missing or oversized value"
    if kind == "num" and cell.kind == "number":
        a, b = decimal_number(cached), decimal_number(cell.value)
        if a is None or b is None:
            return "CELL", "Cannot compare as finite decimal tokens"
        if a != b:
            return "NUMBER", "Saved numbers disagree"
        return MATCH, "Same decimal value"
    if kind == "str" and cell.kind == "text":
        if ESCAPE.search(cached) or ESCAPE.search(cell.value):
            return "CELL", "Escaped control characters require inspection"
        if cached != cell.value:
            return "LABEL", "Saved strings disagree"
        return MATCH, "Same text"
    return "CELL", "Different or unsupported data types"


class Inspector:
    """Bound the work per deck and keep independent chart failures isolated."""
    def __init__(self):
        self.budget = Budget()
        self.rows = []
        self.slides = self.charts = self.vectors = 0

    def record(self, where, code, reason):
        if len(self.rows) >= 30_000:
            raise Review("COVERAGE", "Record limit reached")
        self.rows.append({**where, "status": state(code), "code": code, "reason": reason})

    def vector(self, node, book, where):
        refs = [item for item in node if item.tag in {C+"strRef", C+"numRef"}]
        literals = any(item.tag in {C+"v", C+"numLit", C+"strLit"} for item in node)
        if not refs and literals:
            raise Review("LITERAL", "Series uses inline data without an A1 source")
        require(len(refs) == 1 and not literals and node.find(C+"multiLvlStrRef") is None,
                "RANGE", "Expected one flat string or number reference")
        ref = refs[0]
        kind = "num" if ref.tag == C+"numRef" else "str"
        formula = one(ref, C+"f", "RANGE").text or ""
        if len(formula) <= MAX_TEXT:
            where["reference"] = formula
        tab, cells = line_range(formula)
        self.budget.points -= len(cells)
        require(self.budget.points >= 0, "COVERAGE", "Deck point limit reached")
        where["sheet"] = tab
        points = cached_vector(ref, kind, len(cells))
        if book is None:
            raise Review("SOURCE", "No local workbook")
        path, table = book.load(tab)
        where["worksheet"] = path
        for i, coord in enumerate(cells):
            point = {**where, "index": i, "cell": coord, "chart_value": points.get(i)}
            try:
                source = book.get(table, coord)
                point.update(cell_kind=source.kind, cell_value=source.value)
                code, why = compare(kind, points.get(i), source)
            except Review as problem:
                code, why = problem.code, problem.reason
            self.record(point, code, why)

    def series(self, node, kind, book, where):
        required = {"xVal", "yVal"} if kind in {"scatterChart", "bubbleChart"} else {"val"}
        if kind == "bubbleChart":
            required.add("bubbleSize")
        for role in ROLES:
            elements = node.findall(C+role)
            if not elements and role not in required:
                continue
            self.vectors += 1
            trace = {**where, "role": role}
            if len(elements) != 1:
                self.record(trace, "SHAPE", "Missing required or repeated series component")
                continue
            try:
                self.vector(elements[0], book, trace)
            except Review as problem:
                self.record(trace, problem.code, problem.reason)

    def chart(self, pkg, edge, where):
        part = pkg.resolve(where["slide_part"], "chart", edge.get(R, ""))
        where["chart_part"] = part
        root = pkg.xml(part, C+"chartSpace")
        plot = one(one(root, C+"chart"), C+"plotArea")
        if root.find(C+"pivotSource") is not None:
            raise Review("COVERAGE", "Pivot charts require separate source reconciliation")
        book = None
        try:
            target = one(root, C+"externalData").get(R, "")
            attachment = pkg.resolve(part, "package", target)
            require(attachment.lower().endswith(".xlsx"), "SOURCE", "Expected an embedded XLSX")
            where["workbook"] = attachment
            blob = pkg.read(attachment)
            where["workbook_sha256"] = hashlib.sha256(blob).hexdigest()
            book = Workbook(blob, self.budget)
        except Review as problem:
            self.record(where, problem.code, problem.reason)
        count = 0
        for group in plot:
            direct = group.findall(C+"ser")
            if not direct:
                continue
            kind = group.tag.removeprefix(C)
            if kind not in CHARTS:
                self.record(where, "COVERAGE", "Unsupported plot group")
                continue
            for series in direct:
                count += 1
                require(count <= 500, "COVERAGE", "Series limit reached")
                self.series(series, kind, book, {**where, "plot": kind, "series": count})
        if count == 0 or count != sum(1 for _ in plot.iter(C+"ser")):
            self.record(where, "COVERAGE", "No standard series or uncovered nested series")

    def slide(self, pkg, main, edge, where):
        part = pkg.resolve(main, "slide", edge.get(R, ""))
        where["slide_part"] = part
        slide = pkg.xml(part, P+"sld")
        where["hidden"] = slide.get("show", "1") in {"0", "false", "off"}
        chart_number = 0
        for frame in slide.iter(FRAME):
            if frame.get("uri", "").lower().endswith("chartex") or frame.find(CX) is not None:
                self.charts += 1
                chart_number += 1
                self.record({**where, "chart": chart_number}, "COVERAGE", "Extended chart type")
                continue
            refs = frame.findall(C+"chart")
            if not refs and not frame.get("uri", "").endswith("/chart"):
                continue
            self.charts += 1
            chart_number += 1
            place = {**where, "chart": chart_number}
            if len(refs) != 1:
                self.record(place, "COVERAGE", "Unexpected chart reference count")
                continue
            try:
                self.chart(pkg, refs[0], place)
            except Review as problem:
                self.record(place, problem.code, problem.reason)
        if sum(1 for _ in slide.iter(C+"chart")) > chart_number:
            self.record(where, "COVERAGE", "Chart outside a standard graphic frame")

    def presentation(self, data):
        pkg = Package(data, self.budget)
        main = pkg.resolve("", "officeDocument")
        presentation = pkg.xml(main, P+"presentation")
        ordered = one(presentation, P+"sldIdLst").findall(P+"sldId")
        require(len(ordered) <= 1500, "COVERAGE", "Slide limit reached")
        self.slides = len(ordered)
        for position, edge in enumerate(ordered, 1):
            where = {"slide": position}
            try:
                self.slide(pkg, main, edge, where)
            except Review as problem:
                self.record(where, problem.code, problem.reason)
        if not self.charts:
            self.record({}, "COVERAGE", "No supported native chart frames found")

    def report(self, data):
        try:
            self.presentation(data)
        except Review as problem:
            self.rows.append({"code": problem.code, "reason": problem.reason, "status": "review"})
        counts = Counter(r["status"] for r in self.rows)
        if not counts["drift"] and not counts["review"] and not counts["match"]:
            self.record({}, "COVERAGE", "No cells were checked")
            counts["review"] += 1
        status = "drift" if counts["drift"] else "review" if counts["review"] else "match"
        return {
            "schema": "chart-witness/1",
            "deck_sha256": hashlib.sha256(data).hexdigest(),
            "status": status,
            "summary": {"slides": self.slides, "charts": self.charts, "vectors": self.vectors,
                        **{k: counts[k] for k in ("match", "drift", "review")}},
            "records": self.rows,
        }


def inspect(data: bytes):
    """Inspect one immutable byte string. The result contains local document data."""
    return Inspector().report(data)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("deck", type=Path)
    parser.add_argument("--json", type=Path, help="write a new private evidence file")
    parser.add_argument("--html", type=Path, help="write a new standalone private report")
    parser.add_argument("--stdout-json", action="store_true", help="emit full JSON to stdout")
    args = parser.parse_args(argv)
    try:
        if not args.deck.is_file():
            parser.error("Expected a local .pptx file")
        with args.deck.open("rb") as stream:
            data = stream.read(MAX_FILE + 1)
        if len(data) > MAX_FILE:
            parser.error("Deck exceeds 64 MiB. No check performed")
        report = inspect(data)
        targets = [(args.json, ".json"), (args.html, ".html")]
        for name, ext in targets:
            if name and (name.suffix.lower() != ext or name.exists()):
                parser.error("Choose a new " + ext + " output file. Existing files are preserved")
        files = {}
        if args.json or args.stdout_json:
            content = json.dumps(report, ensure_ascii=True, indent=2) + "\n"
            if args.json:
                files[args.json] = content
        if args.html:
            from report_html import render
            files[args.html] = render(report)
        for name, text in files.items():
            with name.open("x", encoding="utf-8", newline="\n") as out:
                out.write(text)
        if args.stdout_json:
            sys.stdout.write(content)
        else:
            print("Chart Witness |", report["status"].upper(), "|",
                  "  ".join(f"{k}={v}" for k, v in report["summary"].items()))
            for row in [r for r in report["records"] if r["status"] != "match"][:24]:
                print("slide", row.get("slide", "-"), "chart", row.get("chart", "-"),
                      row.get("role", "-"), row.get("cell", "-"), row["code"], row["reason"])
            print("Saved series data only. Review any gaps before relying on a match.")
        return {"match": 0, "drift": 1, "review": 2}[report["status"]]
    except OSError as problem:
        print("Cannot read input or write output:", problem.strerror, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
