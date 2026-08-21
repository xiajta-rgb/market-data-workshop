#!/usr/bin/env python3
"""Extract a verified worksheet subset into a clean, formula-preserving XLSX input."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from openpyxl import Workbook, load_workbook


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("--sheet", required=True)
    parser.add_argument("--key", default="ASIN")
    parser.add_argument("--category-field", required=True)
    parser.add_argument("--include-category", action="append", required=True)
    parser.add_argument("--max-column", type=int, required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    source = Path(args.source)
    book = load_workbook(source, read_only=True, data_only=False, keep_vba=source.suffix.lower() == ".xlsm")
    if args.sheet not in book.sheetnames:
        raise ValueError(f"worksheet not found: {args.sheet}")
    sheet = book[args.sheet]
    header_row = next(sheet.iter_rows(min_row=1, max_row=1, max_col=args.max_column, values_only=True))
    headers = [str(value or "").strip() for value in header_row]
    if not all(headers) or len(headers) != len(set(headers)):
        raise ValueError("selected column range must have non-empty, unique headers")
    if args.key not in headers or args.category_field not in headers:
        raise ValueError(f"missing required field: {args.key} or {args.category_field}")
    key_index, category_index = headers.index(args.key), headers.index(args.category_field)
    included = set(args.include_category)
    selected: list[tuple[object, ...]] = []
    blank_run = 0
    for row in sheet.iter_rows(min_row=2, max_col=args.max_column, values_only=True):
        if not any(value is not None for value in row):
            blank_run += 1
            if blank_run >= 20:
                break
            continue
        blank_run = 0
        key, category = str(row[key_index] or "").strip(), str(row[category_index] or "").strip()
        if key and category in included:
            selected.append(tuple(row))
    if not selected:
        raise ValueError("no rows matched the declared source categories")
    keys = [str(row[key_index]).strip() for row in selected]
    duplicate_keys = sorted({value for value in keys if keys.count(value) > 1})
    if duplicate_keys:
        raise ValueError(f"duplicate {args.key} values in selected input: {duplicate_keys[:10]}")

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    target = Workbook()
    target_sheet = target.active
    target_sheet.title = "合并明细"
    target_sheet.append(headers)
    for row in selected:
        target_sheet.append(row)
    target.save(output)
    print(json.dumps({"ok": True, "output": str(output), "rows": len(selected), "categories": sorted(included), "key": args.key}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
