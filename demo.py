"""Create an original, editable, fictional PowerPoint case. Standard library only."""
from __future__ import annotations

import argparse
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZIP_STORED, ZipFile, ZipInfo

D = "http://schemas.openxmlformats.org/"
R = D + "officeDocument/2006/relationships"
P = D + "presentationml/2006/main"
A = D + "drawingml/2006/main"
C = D + "drawingml/2006/chart"
X = D + "spreadsheetml/2006/main"
MIME = "application/vnd.openxmlformats-officedocument."
EMU = 9525
SHEET = "Pier 'A' 湾"
NAVY, TEAL, CORAL, PAPER = "16334B", "00766D", "B5351F", "F7FAFB"
SERIES = [
    (2, "Arrivals", [32, 18, 45], "cache"),
    (7, "Gate counts", [9, 26, 30], "label"),
    (3, "Transfers", [17, 21, 36], "formula"),
    (1, "Returns", [12, 19, 24], "agreement"),
]


def zip_parts(parts):
    """Fixed timestamps and no zlib version dependency."""
    out = BytesIO()
    with ZipFile(out, "w", compression=ZIP_STORED) as zf:
        for name, data in sorted(parts.items()):
            item = ZipInfo(name, (2020, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            if isinstance(data, str):
                data = ('<?xml version="1.0" encoding="UTF-8"?>' + data).encode()
            zf.writestr(item, data)
    return out.getvalue()


def types(mapping):
    items = "".join(f'<Override PartName="/{k}" ContentType="{MIME}{v}"/>'
                    for k, v in sorted(mapping.items()))
    return (f'<Types xmlns="{D}package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>' + items + '</Types>')


def rels(*links):
    items = "".join(f'<Relationship Id="{rid}" Type="{R}/{kind}" Target="{target}"/>'
                    for rid, kind, target in links)
    return f'<Relationships xmlns="{D}package/2006/relationships">{items}</Relationships>'


def cell(pos, value, kind="n", formula=""):
    expr = f"<f>{formula}</f>" if formula else ""
    return f'<c r="{pos}" t="{kind}">{expr}<v>{escape(str(value))}</v></c>'


def book(title, values, condition):
    strings = [title, "Morning", "Noon", "Evening"]
    numbers = list(values)
    if condition == "cache":
        numbers[1] = 81
    if condition == "label":
        strings[2] = "Midday"
    rows = ['<row r="1">' + cell("B1", 0, "s") + '</row>']
    for index, number in enumerate(numbers, 2):
        formula = "B2+4" if index == 3 and condition == "formula" else ""
        rows.append(f'<row r="{index}">' + cell("A"+str(index), index-1, "s")
                    + cell("B"+str(index), f"{number}.00", formula=formula) + '</row>')
    return zip_parts({
        "[Content_Types].xml": types({
            "xl/workbook.xml": "spreadsheetml.sheet.main+xml",
            "xl/worksheets/data.xml": "spreadsheetml.worksheet+xml",
            "xl/sharedStrings.xml": "spreadsheetml.sharedStrings+xml",
        }),
        "_rels/.rels": rels(("rMain", "officeDocument", "xl/workbook.xml")),
        "xl/workbook.xml": (f'<workbook xmlns="{X}" xmlns:r="{R}"><sheets>'
                            f'<sheet name="{SHEET}" sheetId="4" r:id="rLedger"/></sheets></workbook>'),
        "xl/_rels/workbook.xml.rels": rels(("rLedger", "worksheet", "worksheets/data.xml"),
                                           ("rNames", "sharedStrings", "sharedStrings.xml")),
        "xl/worksheets/data.xml": (f'<worksheet xmlns="{X}"><sheetData>' + "".join(rows)
                                   + '</sheetData></worksheet>'),
        "xl/sharedStrings.xml": (f'<sst xmlns="{X}" count="4" uniqueCount="4">'
                                 + "".join(f'<si><t>{escape(s)}</t></si>' for s in strings) + '</sst>'),
    })


def reference(kind, cells, points):
    label = SHEET.replace("'", "''")
    data = "".join(f'<c:pt idx="{i}"><c:v>{escape(str(v))}</c:v></c:pt>'
                   for i, v in enumerate(points))
    fmt = '<c:formatCode>0</c:formatCode>' if kind == "num" else ""
    return (f"<c:{kind}Ref><c:f>'{label}'!{cells}</c:f>"
            f'<c:{kind}Cache>{fmt}<c:ptCount val="{len(points)}"/>{data}'
            f'</c:{kind}Cache></c:{kind}Ref>')


def solid(color):
    return f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'


def chart(title, values, color):
    def axis(tag, i, other, pos):
        return (f'<c:{tag}><c:axId val="{i}"/><c:scaling><c:orientation val="minMax"/></c:scaling>'
                f'<c:delete val="0"/><c:axPos val="{pos}"/><c:tickLblPos val="nextTo"/>'
                f'<c:crossAx val="{other}"/><c:crosses val="autoZero"/></c:{tag}>')
    labels = ["Morning", "Noon", "Evening"]
    return (
        f'<c:chartSpace xmlns:c="{C}" xmlns:r="{R}" xmlns:a="{A}"><c:chart>'
        '<c:autoTitleDeleted val="1"/><c:plotArea><c:layout/><c:barChart><c:barDir val="col"/>'
        '<c:grouping val="clustered"/><c:ser><c:idx val="0"/><c:order val="0"/>'
        f'<c:tx>{reference("str", "$B$1", [title])}</c:tx>'
        f'<c:spPr>{solid(color)}<a:ln><a:noFill/></a:ln></c:spPr>'
        f'<c:cat>{reference("str", "$A$2:$A$4", labels)}</c:cat>'
        f'<c:val>{reference("num", "$B$2:$B$4", values)}</c:val></c:ser>'
        '<c:dLbls><c:showVal val="1"/></c:dLbls><c:gapWidth val="88"/>'
        '<c:axId val="10"/><c:axId val="20"/></c:barChart>'
        + axis("catAx", 10, 20, "b") + axis("valAx", 20, 10, "l")
        + '</c:plotArea><c:plotVisOnly val="1"/></c:chart>'
        '<c:externalData r:id="rBook"><c:autoUpdate val="0"/></c:externalData></c:chartSpace>'
    )


def space(tag, body):
    return f'<p:{tag} xmlns:p="{P}" xmlns:r="{R}" xmlns:a="{A}">{body}</p:{tag}>'


def tree(shapes=""):
    return ('<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name="Root"/>'
            '<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'
            + shapes + '</p:spTree></p:cSld>')


def rect(x, y, w, h):
    return f'<a:off x="{x*EMU}" y="{y*EMU}"/><a:ext cx="{w*EMU}" cy="{h*EMU}"/>'


def label(i, text, x, y, width, height, points, color=NAVY, bold=False):
    return (
        f'<p:sp><p:nvSpPr><p:cNvPr id="{i}" name="Caption {i}"/>'
        '<p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
        f'<p:spPr><a:xfrm>{rect(x,y,width,height)}</a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr>'
        '<p:txBody><a:bodyPr wrap="square" lIns="0" rIns="0" tIns="0" bIns="0"/>'
        f'<a:p><a:r><a:rPr lang="en-US" sz="{points*100}" b="{int(bold)}">'
        f'{solid(color)}<a:latin typeface="Arial"/></a:rPr>'
        f'<a:t>{escape(text)}</a:t></a:r></a:p></p:txBody></p:sp>'
    )


def slide(number, title):
    shapes = [
        label(2, "EAST QUAY    /    FOOTFALL STUDY", 64, 48, 920, 40, 15, TEAL, True),
        label(3, f"{number:02}  /  04", 1060, 48, 150, 40, 15, TEAL, True),
        label(4, title, 64, 96, 1080, 75, 38, NAVY, True),
        label(5, "People per time slot", 64, 180, 700, 45, 18),
        ('<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="6" name="Footfall"/>'
         '<p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr>'
         f'<p:xfrm>{rect(58,235,1156,372)}</p:xfrm>'
         f'<a:graphic><a:graphicData uri="{C}"><c:chart xmlns:c="{C}" r:id="rPlot"/>'
         '</a:graphicData></a:graphic></p:graphicFrame>'),
        label(7, "Fictional audit exercise. Inspect a copy before using Edit Data.",
              64, 652, 1150, 45, 15, "526A79"),
    ]
    return space("sld", tree("".join(shapes))+'<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>')


def theme():
    colors = dict(dk1=NAVY, lt1="FFFFFF", dk2="163C41", lt2=PAPER, accent1=TEAL,
                  accent2=CORAL, accent3="3873B2", accent4="C68143", accent5="68568E",
                  accent6="A56466", hlink="194E94", folHlink="554679")
    scheme = "".join(f'<a:{k}><a:srgbClr val="{v}"/></a:{k}>' for k, v in colors.items())
    fonts = "".join(f'<a:{typ}Font><a:latin typeface="Arial"/><a:ea typeface=""/>'
                    f'<a:cs typeface=""/></a:{typ}Font>' for typ in ("major", "minor"))
    line = '<a:ln w="9525">' + solid(TEAL) + '</a:ln>'
    shadow = '<a:effectStyle><a:effectLst/></a:effectStyle>'
    return (f'<a:theme xmlns:a="{A}" name="Quay"><a:themeElements>'
            f'<a:clrScheme name="Harbor">{scheme}</a:clrScheme>'
            f'<a:fontScheme name="Plain">{fonts}</a:fontScheme>'
            '<a:fmtScheme name="Ink">'
            f'<a:fillStyleLst>{solid(TEAL)*3}</a:fillStyleLst>'
            f'<a:lnStyleLst>{line*3}</a:lnStyleLst>'
            f'<a:effectStyleLst>{shadow*3}</a:effectStyleLst>'
            f'<a:bgFillStyleLst>{solid("FFFFFF")*3}</a:bgFillStyleLst>'
            '</a:fmtScheme></a:themeElements></a:theme>')


def make_deck(case="mixed"):
    """Slide order deliberately differs from filenames."""
    if case not in {"mixed", "clean", "review", "drift"}:
        raise ValueError("unknown example")
    ids = "".join(f'<p:sldId id="{256+n}" r:id="rPage{n}"/>' for n, *_ in SERIES)
    order = [(f"rPage{n}", "slide", f"slides/slide{n}.xml") for n, *_ in SERIES]
    parts = {
        "_rels/.rels": rels(("rStart", "officeDocument", "ppt/presentation.xml")),
        "ppt/presentation.xml": space(
            "presentation",
            '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rMaster"/></p:sldMasterIdLst>'
            f'<p:sldIdLst>{ids}</p:sldIdLst><p:sldSz cx="{1280*EMU}" cy="{720*EMU}"/>'
            '<p:notesSz cx="6858000" cy="9144000"/>'),
        "ppt/_rels/presentation.xml.rels": rels(("rMaster", "slideMaster", "slideMasters/master.xml"), *order),
        "ppt/theme/quay.xml": theme(),
        "ppt/slideMasters/master.xml": space(
            "sldMaster", tree()
            + '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
              'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" '
              'hlink="hlink" folHlink="folHlink"/>'
              '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rLayout"/></p:sldLayoutIdLst>'),
        "ppt/slideMasters/_rels/master.xml.rels": rels(
            ("rLayout", "slideLayout", "../slideLayouts/blank.xml"),
            ("rTheme", "theme", "../theme/quay.xml")),
        "ppt/slideLayouts/blank.xml": space(
            "sldLayout", tree()+'<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>'),
        "ppt/slideLayouts/_rels/blank.xml.rels": rels(
            ("rMaster", "slideMaster", "../slideMasters/master.xml")),
    }
    mime = {
        "ppt/presentation.xml": "presentationml.presentation.main+xml",
        "ppt/slideMasters/master.xml": "presentationml.slideMaster+xml",
        "ppt/slideLayouts/blank.xml": "presentationml.slideLayout+xml",
        "ppt/theme/quay.xml": "theme+xml",
    }
    for order, (n, title, values, condition) in enumerate(SERIES, 1):
        if (case == "clean" or (case == "review" and condition != "formula")
                or (case == "drift" and condition != "cache")):
            condition = "agreement"
        where = f"ppt/slides/slide{n}.xml"
        plot = f"ppt/charts/figure{n}.xml"
        data = f"ppt/embeddings/ledger{n}.xlsx"
        parts[where] = slide(order, title)
        parts[f"ppt/slides/_rels/slide{n}.xml.rels"] = rels(
            ("rLayout", "slideLayout", "../slideLayouts/blank.xml"),
            ("rPlot", "chart", f"../charts/figure{n}.xml"))
        parts[plot] = chart(title, values, TEAL if order % 2 else "427395")
        parts[f"ppt/charts/_rels/figure{n}.xml.rels"] = rels(
            ("rBook", "package", f"../embeddings/ledger{n}.xlsx"))
        parts[data] = book(title, values, condition)
        mime[where] = "presentationml.slide+xml"
        mime[plot] = "drawingml.chart+xml"
        mime[data] = "spreadsheetml.sheet"
    parts["[Content_Types].xml"] = types(mime)
    return zip_parts(parts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--case", choices=("mixed", "clean", "drift", "review"), default="mixed")
    args = parser.parse_args()
    with args.output.open("xb") as handle:
        handle.write(make_deck(args.case))
