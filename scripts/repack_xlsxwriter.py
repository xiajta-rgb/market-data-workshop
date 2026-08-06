"""Repack an existing workbook as a shared-strings OOXML workbook.

Some cloud import endpoints reject otherwise valid inline-string OpenPyXL
workbooks.  This preserves worksheet values/formulas and creates a broadly
compatible XLSX package with XlsxWriter for delivery.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from openpyxl import load_workbook
import xlsxwriter


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    source = load_workbook(args.input, data_only=False)
    target_path = Path(args.output)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target = xlsxwriter.Workbook(target_path)
    target.set_properties({"title": "男士卫衣市场分析", "author": "Market Data Foundry"})
    title_fmt = target.add_format({"bold": True, "font_size": 20, "font_color": "#FFFFFF", "bg_color": "#0B1F33", "valign": "vcenter"})
    header_fmt = target.add_format({"bold": True, "font_color": "#FFFFFF", "bg_color": "#123A5A", "align": "center", "valign": "vcenter", "text_wrap": True, "border": 1, "border_color": "#D5DEE5"})
    text_fmt = target.add_format({"font_color": "#0B1F33", "valign": "vcenter", "border": 1, "border_color": "#D5DEE5"})
    number_fmt = target.add_format({"font_color": "#0B1F33", "num_format": "#,##0.00", "border": 1, "border_color": "#D5DEE5"})
    note_fmt = target.add_format({"font_color": "#5C6B76", "italic": True})

    for sheet in source.worksheets:
        if sheet.sheet_state != "visible":
            continue
        output = target.add_worksheet(sheet.title[:31])
        output.hide_gridlines(2)
        max_row, max_col = sheet.max_row, sheet.max_column
        if sheet.title == "总览":
            output.set_row(0, 30)
            output.merge_range(0, 0, 1, 5, "男士卫衣市场分析工作簿", title_fmt)
            output.write(2, 0, "数据范围：Men's Fashion Hoodies & Sweatshirts、Men's Fashion Hoodies", note_fmt)
        for r, row in enumerate(sheet.iter_rows()):
            for c, cell in enumerate(row):
                value = cell.value
                fmt = header_fmt if r == 0 and sheet.title != "总览" else (number_fmt if isinstance(value, (int, float)) and not isinstance(value, bool) else text_fmt)
                if isinstance(value, str) and value.startswith("="):
                    output.write_formula(r, c, value, fmt)
                else:
                    output.write(r, c, value, fmt)
        if sheet.title != "总览" and max_col:
            output.freeze_panes(1, 0)
            output.autofilter(0, 0, max(max_row - 1, 0), max_col - 1)
            output.set_row(0, 26)
        for c in range(max_col):
            values = [sheet.cell(r, c + 1).value for r in range(1, min(max_row, 100) + 1)]
            width = min(max(11, max((len(str(v or "")) for v in values), default=0) + 2), 38)
            output.set_column(c, c, width)
    target.close()


if __name__ == "__main__":
    main()
