# NUMBER | Numeric disagreement
A chart stores 18. The embedded sheet stores 81.00. Both are finite numeric constants for the same point. A trailing zero is harmless, swapping the digits is not.
Trace the slide in presentation order, then the chart part, series, role and zero-based point index. Resolve the series formula to a worksheet address. For B2:B4, index 1 means B3.
Before refreshing anything, preserve a copy and ask the data owner which snapshot was approved. Compare that snapshot with both raw values. Check units, percent scaling and dates separately. Refresh or rebuild the affected series in a working copy, save and run the comparison again.
Close this finding only when both saved values agree with the approved source. Numeric disagreement alone cannot identify the correct side.

# LABEL | Category mismatch
The same reference position has two different saved strings. Noon and Midday could denote the same interval or two distinct buckets.
Inspect the category and the value at the same index together. Look one position on either side. A sort applied to one column can leave a convincing chart with the right totals and the wrong labels.
Check trailing spaces, case, nonbreaking spaces and composed accents explicitly before normalizing anything. Inspect the series title separately from category labels. Confirm the ordered label and value pairs with the owner, repair a copy, then save and recheck.
A category mismatch does not establish a numeric error.

# FORMULA | Formula freshness
An expression has a last saved result. Agreement between that result and the chart cannot establish that either reflects the current inputs.
Find the workbook part and the referenced cell. Record the saved result without evaluating the expression. For array or data-table formulas, inspect the whole output area, including dependent cells that have no expression of their own.
Ask for a trusted recalculation with known inputs and an agreed calculation mode. Keep links disabled until their origin is understood. Save a separate copy and compare to an independent result or approved snapshot.
A second scan can still flag formula freshness after recalculation. Document manual clearance separately. Do not flatten a live expression just to clear the flag.

# SPARSE | Missing observation
A position is blank, absent or missing a cached point. Treat it as unknown. Never fill it with zero or shift later positions to close a gap.
List the actual indices beside the expected source cells. If the points are 0 and 2 for D7:D9, they map to D7 and D9. D8 needs a separate decision.
Check how the author intended to show empty cells, gaps and hidden rows. Distinguish a deliberate gap from a missing observation. Confirm that the next populated pair still aligns and record the intended display behavior.

# SHAPE | Cardinality conflict
A required series component is missing or repeated, the declared count disagrees with the vector, or an index is ambiguous.
Write down the reference length, declared point count and list of indices before looking at values. A three-cell range and three points with indices 0, 1, 1 still have a cardinality conflict.
Restore the original binding in a copy. If necessary, recreate only the affected series from its authoritative range. Check category, value and optional size vectors together, including the first and last positions. Avoid inferring order from XML element order.

# RANGE | Unsupported address
The source cannot be mapped to one unambiguous forward row or column in a local sheet. This includes defined names, unions, blocks, external workbook prefixes, unknown tabs and multi-level categories.
Read the complete formula. A quoted tab can contain a literal apostrophe written twice. Keep sheet names and cell addresses separate. Check the Excel grid boundaries and the requested number of positions.
Have the owner resolve the unsupported address in the authoring application. Record the exact ordered coordinates or stage a simple reference in a separate diagnostic copy. Never follow a link to obtain missing data.

# LITERAL | Inline series
A literal title or inline series stores values in the chart without a worksheet reference for that component. This can be intentional even when another component uses an embedded book.
Identify the role first. A hand-written series title needs a wording check. A literal value sequence needs an independent ordered source.
Compare the literal component manually with the approved material. Keep evidence for the other linked components. Do not guess a sheet column by proximity or interpret a missing link as a match.

# SOURCE | Workbook provenance
The chain from presentation to slide to chart to embedded workbook cannot be established, or a required part is unreadable. External targets are left untouched.
Start at the owning part and match the exact relationship ID and type. A similarly named workbook elsewhere in the package is insufficient. Record the part name and digest if available.
Ask for a complete, trusted copy with an embedded XLSX, or compare directly with the owner's authorized export. Keep external sources offline. Document any missing evidence. Confirm workbook provenance before comparing numbers.

# CELL | Type ambiguity
One of the saved values is unsupported, a worksheet address is ambiguous or the saved types do not align. A string of digits can be an identifier with significant leading zeros.
Inspect the worksheet type, shared string entry and any rich text runs. Keep phonetic annotations separate. Look for error cells, booleans, escaped controls, unusual lengths and actual blanks.
Determine whether the field represents a label, quantity, date or identifier. Resolve type ambiguity with the owner, preserve the raw spelling and verify any conversion against an independent source. A display format alone cannot resolve it.

# COVERAGE | Inspection boundary
The scan could not cover a native chart, hit a resource limit or found no supported chart frames. Pivot charts, extended charts, screenshots and manually drawn graphics require separate review.
Use a slide inventory to count expected figures, including hidden slides. Match the inventory to the listed chart parts. For missing items, inspect a known copy in its authoring application and request a source export.
Report the inspection boundary explicitly. A partial run with no detected differences cannot clear the whole deck.

# AGREE | Saved agreement
Two comparable saved constants match for one mapped position. Decimal spelling may differ. Text comparison preserves whitespace and case.
Confirm the slide order, expected chart count, series and endpoint addresses. Review every unresolved finding and independently check the source date, business definition, units and chart rendering.
Treat saved agreement as a narrow consistency check. Both copies can be stale, a plotted axis can be misleading and an unrelated figure may be outside the inspection scope. A retrieval receipt identifies the guidance consulted, never the truth of the business data.
