"""Executable controls for the scanner. All fixtures are generated locally."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from chart_witness import compare, inspect, main
from demo import SHEET, make_deck, zip_parts
from office_parts import Cell, Review, line_range, target_path
from report_html import render

HERE = Path(__file__).resolve().parent
FIG = "ppt/charts/figure2.xml"
BOOK = "ppt/embeddings/ledger2.xlsx"
SHEET_XML = "xl/worksheets/data.xml"
POINT = '<c:pt idx="1"><c:v>18</c:v></c:pt>'
BEFORE = '<c:pt idx="0"><c:v>32</c:v></c:pt>'
CLEAN = make_deck("clean")
MIXED = make_deck()


def change(raw, path, old, new):
    name, _, rest = path.partition("!")
    with ZipFile(BytesIO(raw)) as archive:
        parts = {n: archive.read(n) for n in archive.namelist()}
    if rest:
        parts[name] = change(parts[name], rest, old, new)
    else:
        data = parts[name].decode()
        if old not in data:
            raise AssertionError("fixture does not contain the token")
        parts[name] = data.replace(old, new, 1).encode()
    return zip_parts(parts)


def rows(path, old, new):
    report = inspect(change(CLEAN, path, old, new))
    return [r for r in report['records'] if r.get('slide') == 1]


def causes(records):
    return [r["code"] for r in records if r["code"] != "AGREE"]


class DeckTests(unittest.TestCase):
    def test_fixture_and_trace(self):
        self.assertEqual((HERE / "harbor.pptx").read_bytes(), MIXED)
        result = inspect(MIXED)
        self.assertEqual(result["deck_sha256"], hashlib.sha256(MIXED).hexdigest())
        bad = [r for r in result["records"] if r["status"] != "match"]
        self.assertEqual([(r["slide"], r["role"], r["cell"], r["index"], r["code"],
                           r["chart_value"], r["cell_value"]) for r in bad], [
            (1, "val", "B3", 1, "NUMBER", "18", "81.00"),
            (2, "cat", "A3", 1, "LABEL", "Noon", "Midday"),
            (3, "val", "B3", 1, "FORMULA", "21", "21.00")])
        self.assertEqual(bad[0]["slide_part"], "ppt/slides/slide2.xml")
        self.assertEqual(bad[0]["chart_part"], FIG)
        self.assertEqual(bad[0]["sheet"], SHEET)
        self.assertEqual(bad[0]["workbook"], BOOK)
        self.assertEqual(bad[0]["worksheet"], SHEET_XML)
        with ZipFile(BytesIO(MIXED)) as zf:
            self.assertEqual(bad[0]["workbook_sha256"], hashlib.sha256(zf.read(BOOK)).hexdigest())

    def test_status_and_coverage(self):
        for kind, status, counts in [
            ("mixed", "drift", (25, 2, 1)), ("clean", "match", (28, 0, 0)),
            ("drift", "drift", (27, 1, 0)), ("review", "review", (27, 0, 1))]:
            with self.subTest(kind=kind):
                result = inspect(make_deck(kind))
                self.assertEqual(result["status"], status)
                self.assertEqual(tuple(result["summary"].values()), (4, 4, 12, *counts))

    def test_index_not_xml_order(self):
        self.assertEqual(causes(rows(FIG, BEFORE+POINT, POINT+BEFORE)), [])

    def test_missing_point_never_shifts_neighbors(self):
        data = rows(FIG, POINT, "")
        self.assertEqual(causes(data), ["SPARSE"])
        self.assertEqual(data[-2]["cell"], "B3")
        self.assertEqual(data[-1]["chart_value"], "45")
        self.assertEqual(data[-1]["cell"], "B4")
        self.assertEqual(data[-1]["status"], "match")

    def test_shape(self):
        for replacement in [POINT + POINT, POINT.replace('"1"', '"3"'),
                            POINT.replace('"1"', '"99999999999"')]:
            self.assertEqual(causes(rows(FIG, POINT, replacement)), ["SHAPE"])
        self.assertEqual(causes(rows(FIG, 'val="3"', 'val="8"')), ["SHAPE"])

    def test_unknown_tab(self):
        self.assertEqual(causes(rows(FIG, "'Pier ''A'' 湾'!", "Other!")), ["RANGE"])

    def test_inline_title(self):
        with ZipFile(BytesIO(CLEAN)) as zf:
            content = zf.read(FIG).decode().split('<c:tx>')[1].split('</c:tx>')[0]
        self.assertEqual(causes(rows(FIG, content, '<c:v>Local only</c:v>')), ["LITERAL"])

    def test_shared_string_rich_runs(self):
        rich = '<r><t>No</t></r><r><t>on</t></r><rPh sb="0" eb="1"><t>sound</t></rPh>'
        self.assertEqual(causes(rows(BOOK+'!xl/sharedStrings.xml', '<t>Noon</t>', rich)), [])

    def test_inline_text_and_type_conflict(self):
        text = '<c r="A3" t="s"><v>2</v></c>'
        replacement = '<c r="A3" t="inlineStr"><is><t>Noon</t></is></c>'
        self.assertEqual(causes(rows(BOOK+'!'+SHEET_XML, text, replacement)), [])
        self.assertEqual(causes(rows(BOOK+'!'+SHEET_XML, text, text.replace('t="s"', 't="n"'))),
                         ["CELL"])

    def test_sheet_corner_cases(self):
        current = '<c r="B3" t="n"><v>18.00</v></c>'
        for new, reason in [('', 'SPARSE'), ('<c r="B3"/>', 'SPARSE'),
                            ('<c r="B3" t="e"><v>#REF!</v></c>', 'CELL'),
                            ('<c r="B3"><f>9+9</f><v>9</v></c>', 'FORMULA')]:
            self.assertEqual(causes(rows(BOOK+'!'+SHEET_XML, current, new)), [reason])
        for new, reason in [(current+current, 'CELL'),
                            ('<c r="B3"><f t="array" ref="B3:B4">A1</f></c>', 'FORMULA')]:
            self.assertEqual(set(causes(rows(BOOK+'!'+SHEET_XML, current, new))), {reason})

    def test_external_is_never_read(self):
        data = rows("ppt/charts/_rels/figure2.xml.rels", 'Target="../embeddings/ledger2.xlsx"',
                    'TargetMode="External" Target="https://example.invalid/report.xlsx"')
        self.assertIn("SOURCE", causes(data))
        self.assertFalse(any(r["status"] == "match" for r in data))

    def test_hidden_and_corrupt(self):
        data = rows("ppt/slides/slide2.xml", "<p:sld ", '<p:sld show="0" ')
        self.assertTrue(data and all(r["hidden"] for r in data))
        self.assertEqual(inspect(b"Nonsense")["status"], "review")
        self.assertEqual(inspect(b"")["status"], "review")
        self.assertEqual(causes(rows(FIG, "<c:chartSpace ", "<!DOCTYPE chart><c:chartSpace ")),
                         ["SOURCE"])
        self.assertEqual(causes(rows(FIG, "<c:plotArea>", "")), ["SOURCE"])

    def test_incomplete_scope(self):
        data = rows(FIG, "<c:chart>", "<c:pivotSource/><c:chart>")
        self.assertEqual(causes(data), ["COVERAGE"])
        raw = CLEAN
        for n in [1, 2, 3, 7]:
            raw = change(raw, f"ppt/slides/slide{n}.xml", "a:graphicData", "a:unknown")
            raw = change(raw, f"ppt/slides/slide{n}.xml", "a:graphicData", "a:unknown")
        self.assertIn("COVERAGE", causes(inspect(raw)["records"]))
        self.assertEqual(inspect(raw)["status"], "review")


class LimitsAndOutputTests(unittest.TestCase):
    def test_vectors(self):
        self.assertEqual(line_range("='We''re here'!$Z$7:$AB7"),
                         ("We're here", ["Z7", "AA7", "AB7"]))
        for expr in ("Sheet1!A2:B3", "Sheet1!A2:A1", "S!A1,A2", "'[Other]Q'!A1",
                     "'S1:S2'!A2", "S!XFE1", "S!A1048577", "S!B1:B10001", "NamedRange"):
            with self.subTest(expr=expr), self.assertRaises(Review):
                line_range(expr)

    def test_local_targets(self):
        self.assertEqual(target_path(FIG, '../embeddings/ledger2.xlsx'), BOOK)
        for target in ("../../../../escape", "//machine", "http://outside", "x#suffix",
                       "%2f%2fmachine", "C:%5Cfile", "missing%2F"):
            with self.subTest(target=target), self.assertRaises(Review):
                target_path(FIG, target)

    def test_decimals(self):
        for left, right, result in [('9.00', '9E0', 'AGREE'), ('-0', '0.0', 'AGREE'),
                                    ('2.0000000000000001', '2', 'NUMBER'),
                                    ('1E350', '1', 'CELL'), ('Infinity', '0', 'CELL'),
                                    ('NaN', '5', 'CELL'), ('1,500', '1500', 'CELL')]:
            self.assertEqual(compare('num', left, Cell('number', right))[0], result)
        self.assertEqual(compare('str', ' a', Cell('text', 'a'))[0], 'LABEL')
        self.assertEqual(compare('str', '_x0000_', Cell('text', '_x0000_'))[0], 'CELL')
        self.assertEqual(compare('num', '0', Cell('missing', None))[0], 'SPARSE')

    def test_safe_html(self):
        value = '&lt;script&gt;alert(0)&lt;/script&gt;&#x202e;'
        result = inspect(change(CLEAN, FIG, "<c:v>Noon", "<c:v>" + value))
        page = render(result)
        self.assertNotIn("<script", page.lower())
        self.assertIn("&lt;script&gt;", page)
        self.assertIn(r"\u202e", page)
        self.assertNotIn("\u202e", page)
        self.assertIn('id="LABEL"', page)
        self.assertIn('id="r27"', page)
        self.assertIn("default-src 'none'", page)
        self.assertEqual((HERE/'sample.html').read_text(encoding='utf-8'), render(inspect(MIXED)))

    def test_cli(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp)/'demo.pptx'
            out = Path(tmp)/'findings.json'
            page = Path(tmp)/'readout.html'
            for kind, exit_code in [('clean', 0), ('review', 2), ('mixed', 1)]:
                deck = make_deck(kind)
                source.write_bytes(deck)
                stream = StringIO()
                with redirect_stdout(stream):
                    self.assertEqual(main([str(source), '--stdout-json']), exit_code)
                self.assertEqual(json.loads(stream.getvalue()), inspect(deck))
                self.assertEqual(source.read_bytes(), deck)
            with redirect_stdout(StringIO()):
                self.assertEqual(main([str(source), '--json', str(out), '--html', str(page)]), 1)
            self.assertEqual(json.loads(out.read_text(encoding='utf-8')), inspect(MIXED))
            self.assertEqual(page.read_text(encoding='utf-8'), render(inspect(MIXED)))
            out.write_bytes(b'preserve')
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as exc:
                main([str(source), '--json', str(out)])
            self.assertEqual(exc.exception.code, 2)
            self.assertEqual(out.read_bytes(), b'preserve')
            self.assertEqual(source.read_bytes(), MIXED)


if __name__ == '__main__':
    unittest.main()
