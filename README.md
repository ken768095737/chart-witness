# Chart Witness

**The slide says 18. Its workbook says 81. Which file should you trust?**

Preserve the original before opening it in an editor that might refresh the chart. Chart Witness traces individual chart points to the embedded spreadsheet, then retrieves a decision card for each finding from a pinned Knolo V5 image. The private evidence stays with the reviewer. The shareable evidence identifies exactly which guidance was retrieved.

## Try the four-slide case

Run from the repository root with Python 3.11+ (standard library only). No PowerPoint installation needed.

```sh
python -m unittest -v test_chart
python chart_witness.py harbor.pptx --html my-review.html --json my-review.json
```

**Exit 1 is expected on this example.** The [fictional deck](harbor.pptx) has 25 agreements, two differences and one unresolved formula. Open the [standalone report](sample.html) locally. Existing output files are preserved.

| Slide | Component | Cell | Cache | Workbook | Decision |
|---|---|---|---|---|---|
| 1 | Value | B3 | 18 | 81.00 | NUMBER · confirm the approved snapshot |
| 2 | Category | A3 | Noon | Midday | LABEL · inspect the ordered pairs |
| 3 | Value | B3 | 21 | 21.00 | FORMULA · establish freshness independently |
| 4 | Value | B3 | 19 | 19.00 | AGREE · same saved decimal |

Slide 1 is physically `slide2.xml`. Its middle point has index 1 within `'Pier ''A'' 湾'!$B$2:$B$4`. The scanner follows package relationships and maps that index to B3 even when point elements are reordered. [Regenerate](demo.py) a control with `python demo.py control.pptx --case clean`. Other cases are `mixed`, `drift` and `review`.

## Replay the guidance offline

With Node 24 and pnpm 11, install pinned dependencies once. After installation, replay uses local files and stdio. The second command is independent of Python. The third uses the JSON above.

```sh
pnpm install --frozen-lockfile --ignore-scripts
node proof.mjs
node proof.mjs --report my-review.json
```

The default check mounts [the image](chart-witness.v5) under the [read policy](policy.json) in a fresh directory. For each of 11 codes it calls `knolo_search` then `knolo_get` via `@knolo/mcp`. It compares the exact card and line range with [the playbook](playbook.md), rejects a deliberately mismatched card, replays the [published NUMBER receipt](number.receipt.json) and exports, verifies and cites a fresh one. [Captured CLI output](verification.json) · [pin](pin.json).

```text
sha256     5bb0f4628e3179d70827bc5d610538bfc3c95f73c336084fe480bee68185c1dc
stateRoot  sha256-ccc2000c28f75a07cbc20213d2705bae5d9ad42547828380d8b5142314a913ef
```

Direct replay with `@knolo/cli@6.2.11`

```sh
node node_modules/@knolo/cli/bin/knolo.mjs receipt verify number.receipt.json --pack chart-witness.v5
node node_modules/@knolo/cli/bin/knolo.mjs receipt cite number.receipt.json --pack chart-witness.v5
```

**Use with a report.** The script groups zero-based record indices by a closed set of codes. Only fixed, public phrases such as “Formula freshness” become queries. Each distinct code gets one redacted receipt and a card in `guidance.json` under the printed `.witness-…` directory. The record indices join to `records` in the local JSON. A receipt checks retrieval integrity. It cannot decide whether a value is correct or a report is authentic.

**Rebuild.** `node proof.mjs --build` stages only `playbook.md`, uses `@knolo/box` to build and export the files scope, requires zero findings and zero overrides, and tests the export in a fresh mount. New files go to that run's `release` directory. Receipt IDs and timestamps change.

## Boundaries

* Exit 0 means checked constants agree. Exit 1 means at least one difference, possibly alongside review items. Exit 2 means review required or a command error. In automation, require a valid JSON result and inspect the review count.
* Scoped to Transitional OOXML chart frames and embedded XLSX files. Series names, categories, values, XY coordinates and bubble sizes use flat A1 rows or columns. Values are compared as saved, before display formatting. See [chart data](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.drawing.charts.externaldata?view=openxml-3.0.1) and [formula results](https://learn.microsoft.com/office/open-xml/spreadsheet/working-with-formulas).
* Missing points, external links, ambiguous references and formulas need review. No spreadsheet calculation, rendering, source-of-truth inference, image recognition or assurance that every figure is a chart. Check hidden slides and the figure inventory. Inputs are limited to 64 MiB, XML/package parts to 12 MiB and mapped points to 25,000 per deck.
* Use trusted local copies. Keep reports, decks and audit directories private. Work with a trusted distribution of the program and pins. Example data and guidance are original. No customer files were used.

[Apache-2.0](LICENSE) · [Knolo Open-Source Challenge, lane 3](https://github.com/HiveForensics-AI/knolo-core/issues/294). OpenAI Codex authored and tested this entry with the account holder's authorization.
