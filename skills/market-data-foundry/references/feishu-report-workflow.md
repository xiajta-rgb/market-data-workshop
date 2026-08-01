# Feishu pivot report workflow

## Purpose

Deliver two connected artifacts for every valid batch:

1. A refreshable Lark Sheet containing the merged source table and real native pivot objects.
2. A readable Docx report containing a styled pivot-display snapshot with retained values and a dynamic data bar, plus a link to the refreshable source workbook.

## Required sequence

1. Build the merged source table with explicit key, coverage report, period, and field lineage.
2. Write the typed numeric source range to a new Lark Sheet. Keep revenue, units, and share numeric; never write `$1,234` or `40%` as text.
3. Create native `sheets +pivot-create` objects for brand, subcategory, and/or declared price bands. Place each on a new target sheet unless the source range is safely separated.
4. Read `+pivot-list` and `+csv-get`. A pivot must report `error_state=None` and the readback must show expected totals before it can be published.
5. Create a compact display snapshot from the verified pivot output, style the header, numeric formats, widths, and data rows, then add a `dataBar` conditional-format rule to its primary value column.
6. Read the snapshot and `+cond-format-list` back. Embed that snapshot sheet in Docx with `<sheet sheet-id="..." token="..."></sheet>` and link the native pivot workbook for refresh/filter operations.
7. Read the embedded Docx sheet again. It must contain values and the `dataBar` rule. If an embedded native pivot loses its source and becomes `#REF!`, do not publish it as a working pivot; embed the verified display snapshot and state its role clearly.

## Interpretation boundary

The display snapshot is a reporting view, not a second analytical source. Use the native pivot workbook for changing filters and recomputation. Every report names the sample, period, coverage limit, and whether values represent a full market or supplied sample.
