# Merge contract

## Inputs

Accept CSV, JSON, XLSX, or XLSM. Read the first worksheet unless a future adapter explicitly chooses another. Preserve identifiers as strings; never coerce ASIN/SKU/category IDs to numbers.

## Key policy

Use an explicit `--key`. Case, leading/trailing whitespace, and configured aliases are normalized; values are not fuzzy matched. The primary table must have unique non-empty keys. Secondary duplicates fail by default because a silent last-row-wins merge loses evidence.

## Join outcomes

- `matched_rows / primary_rows` is recorded as coverage.
- A join with zero matched rows fails.
- Unmatched primary and secondary key samples are included in `merge_report.json`.
- Colliding non-key headers are retained with a deterministic `sourceN__` prefix.
- Append mode unions columns and records input provenance; it does not pretend different schemas are joins.

## Required output

Write the merged table, `merge_report.json`, and `run_manifest.json`. The report must show sources, hashes, key, row counts, match coverage, duplicate counts, and output row count.
