"""No scripts, remote resources or links to document targets."""
from html import escape
import json
from pathlib import Path
import re


STYLE = """
:root{color-scheme:light;--ink:#142d3b;--line:#d1ddd8;--muted:#4a626d;--teal:#00665a}
*{box-sizing:border-box}
body{font:16px/1.52 system-ui,sans-serif;background:#f6f7f1;color:var(--ink);margin:0}
main{max-width:1080px;margin:auto;padding:2.4rem clamp(1rem,4vw,3.5rem)}
header,nav,.pair,.grid{display:flex;justify-content:space-between;gap:1rem;align-items:baseline;flex-wrap:wrap}
header{border-bottom:2px solid;padding-bottom:.9rem}
header b{font-size:1.1rem;letter-spacing:-.02em}
small,dt,nav{font-size:.83rem;color:var(--muted)}
h1{font:normal clamp(2.3rem,5vw,4.3rem)/1.04 Georgia,serif;margin:2rem 0 .65rem;letter-spacing:-.04em}
h2{font-size:1.2rem;margin:2.2rem 0 .6rem}
h3{font-size:1rem;margin:0}
p{margin:.55rem 0 1rem;max-width:77ch}
a,summary{color:var(--teal);text-underline-offset:.21em;cursor:pointer}
nav{justify-content:flex-start;padding-top:1rem}
.grid,.pair{display:grid;grid-template-columns:repeat(3,1fr)}
.grid{margin:1.9rem 0 .7rem;gap:.5rem}
.grid div{padding:.8rem;border-block:1px solid var(--line);font-size:.8rem}
.grid b{display:block;font-size:2.1rem;line-height:1.2;font-variant-numeric:tabular-nums}
.match{color:var(--teal)}.drift{color:#a12a1c}.review{color:#845200}
article{background:white;border:1px solid var(--line);padding:1.2rem;margin-bottom:.7rem;break-inside:avoid}
article:target,details:target{outline:2px solid var(--teal)}
code,.tag{font: .85rem/1.45 ui-monospace,Consolas,monospace;overflow-wrap:anywhere}
bdi{white-space:pre-wrap;overflow-wrap:anywhere}
.tag{font-size:.77rem;font-weight:bold;letter-spacing:.075em}
.pair{grid-template-columns:1fr 1fr;border-block:1px solid var(--line);padding-block:.65rem;margin-block:.75rem}
.pair div{min-width:0}
.pair code{display:block;font-size:1.15rem;line-height:1.35}
details{border-top:1px solid var(--line);padding:.7rem 0}
details p{max-width:84ch;font-size:.94rem}
summary{font-weight:600}
div.scroll{overflow:auto}
table{width:100%;border-collapse:collapse;text-align:left;font-size:.88rem}
td,th{vertical-align:top;border-bottom:1px solid var(--line);padding:.5rem}
td{min-width:5rem;max-width:15rem}
dl{margin:.45rem 0 0;display:grid;grid-template-columns:minmax(6rem,18%) minmax(0,1fr);gap:.22rem}
dd{margin:0}
footer{padding-top:1.6rem;font-size:.83rem;color:var(--muted)}
@media(max-width:540px){.grid div{padding:.5rem .2rem}.grid{gap:.25rem}.pair{grid-template-columns:1fr}article{padding:1rem}header{gap:.3rem}}
@media print{body{font-size:10pt;background:white}main{padding:0}nav{display:none}h1{font-size:26pt}h2{break-after:avoid}.scroll{overflow:visible}table{table-layout:fixed}td,th{min-width:0;overflow-wrap:anywhere;font-size:8pt;padding:3pt}td code{font-size:8pt}tr{break-inside:avoid}}
"""


def token(value):
    if value is None:
        return '<small>Unavailable</small>'
    # Expose invisible whitespace, directional controls and confusable empty strings.
    raw = json.dumps(value, ensure_ascii=False) if isinstance(value, str) else str(value)
    raw = re.sub(r"[\u00A0\u200B-\u200F\u2028-\u202E\u2066-\u2069\uFEFF]",
                 lambda m: rf"\u{ord(m[0]):04x}", raw)
    return "<code><bdi>" + escape(raw) + "</bdi></code>"


def location(r):
    fields = (('slide', 'Slide'), ('chart', 'chart'), ('series', 'series'),
              ('role', 'field'), ('index', 'point'))
    labels = [name + ' ' + escape(str(r[key])) for key, name in fields if key in r]
    if r.get('hidden'):
        labels.append('hidden slide')
    return ' · '.join(labels) or 'Presentation'


def render(report):
    guide = Path(__file__).with_name("playbook.md").read_text(encoding="utf-8").strip()
    sections = {}
    for match in re.finditer(r"^# ([A-Z]+) \| ([^\n]+)\n([^#]+)", guide, re.M):
        codename, title, text = match.groups()
        sections[codename] = (title, text.strip())
    s = report['summary']
    verdict = {'drift': 'Saved values disagree.', 'review': 'Manual checks remain.',
               'match': 'Checked constants agree.'}[report['status']]
    rows = report['records']
    issues = [(i, row) for i, row in enumerate(rows) if row['status'] != 'match']
    chunks = ['''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Chart Witness · Saved data review</title><style>''', STYLE,
              '</style></head><body><main id="top">',
              '<header><b>Chart Witness</b><small>Private report · Saved data</small></header>',
              '<nav><a href="#findings">Findings</a><a href="#guide">Review steps</a>',
              '<a href="#trace">Record index</a></nav>',
              f'<h1>{verdict}</h1><p>{s["slides"]} slides · {s["charts"]} chart frames · '
              f'{s["vectors"]} series components</p><div class="grid">']
    for key, title in [('drift', 'Differences'), ('review', 'To review'), ('match', 'Agreements')]:
        chunks.append(f'<div class="{key}"><b>{s[key]}</b>{title}</div>')
    chunks.append('</div><small>Counts refer to records. A review can cover several points. '
                  'Point indices and record IDs start at zero. Slide numbers start at one.</small>')
    chunks.append('<h2 id="findings">Findings</h2>')
    if not issues:
        chunks.append('<p>No differences or unresolved records in the supported components.</p>')
    for i, r in issues[:120]:
        code = r['code']
        chunks.append(f'<article id="f{i}"><span class="tag {r["status"]}">'
                      f'{code} · <a href="#r{i}">#{i}</a></span>'
                      f'<h3>{location(r)}</h3><p>{escape(r["reason"])}</p>')
        chunks.append('<div class="pair"><div><small>Chart cache</small>' +
                      token(r.get('chart_value')) + '</div><div><small>Workbook · ' +
                      escape(r.get('cell', 'unresolved')) + '</small>' +
                      token(r.get('cell_value')) + '</div></div>')
        chunks.append('<dl>')
        for key, label in [('reference', 'Reference'), ('chart_part', 'Chart part'),
                           ('workbook', 'Workbook'), ('worksheet', 'Worksheet'),
                           ('cell_kind', 'Cell type')]:
            if key in r:
                chunks.append(f'<dt>{label}</dt><dd>{token(r[key])}</dd>')
        chunks.append(f'</dl><a href="#{code}">Review steps for {code}</a></article>')
    if len(issues) > 120:
        chunks.append('<p>Showing the first 120 findings. See all rows in the index below.</p>')
    chunks.append('<h2 id="guide">Review steps</h2><p>Included playbook text. '
                  'Receipt replay is a separate check.</p>')
    for code in dict.fromkeys(r['code'] for r in rows):
        title, body = sections[code]
        chunks.append(f'<details id="{code}" open><summary>{code} · {escape(title)}</summary>')
        chunks.extend(f'<p>{escape(line)}</p>' for line in body.splitlines())
        chunks.append('</details>')
    chunks.append('<h2 id="trace">Record index</h2><div class="scroll"><table>'
                  '<thead><tr><th>ID</th><th>Position</th><th>Sheet and cell</th>'
                  '<th>Cache</th><th>Sheet value</th><th>Result</th></tr></thead><tbody>')
    for i, r in enumerate(rows):
        code = r['code']
        ref = token(r['sheet']) + ' ' + token(r.get('cell')) if 'sheet' in r else '—'
        chunks.append(f'<tr id="r{i}"><td>{i}</td><td>{location(r)}</td><td>{ref}</td>'
                      f'<td>{token(r.get("chart_value"))}</td><td>{token(r.get("cell_value"))}</td>'
                      f'<td><a class="{r["status"]}" href="#{code}">{code}</a></td></tr>')
    chunks.append('</tbody></table></div><footer>Deck SHA-256 ' + token(report['deck_sha256']) +
                  '<p>The report contains document data. Keep it private. Confirm units, date, '
                  'source and rendering independently. No formulas were evaluated.</p>'
                  '<a href="#top">Back to top</a></footer></main></body></html>\n')
    return ''.join(chunks)
