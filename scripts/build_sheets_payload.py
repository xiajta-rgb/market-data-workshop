"""Build type-preserving Feishu Sheets create payloads from a local detail XLSX."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from openpyxl import load_workbook


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--detail", required=True)
    parser.add_argument("--sheets-output", required=True)
    parser.add_argument("--styles-output", required=True)
    args = parser.parse_args()
    book = load_workbook(args.detail, data_only=False, read_only=True)
    sheet = book.active
    rows = list(sheet.iter_rows(values_only=True))
    columns = [str(value or "") for value in rows[0]]
    data = [list(row) for row in rows[1:]]
    overview_rows = [
        ["项目", "口径"],
        ["类目范围", "Men's Fashion Hoodies & Sweatshirts；Men's Fashion Hoodies"],
        ["原始明细", "81 条；剔除 2 条 ASIN 为空记录后，79 条有效明细"],
        ["时间口径", "2023、2024 冬季（11-12-01）汇总字段；不延展为全年"],
        ["研发组", "男休闲"],
        ["状态", "待复核（已完成数据与结构校验）"],
    ]
    payload = {
        "sheets": [
            {"name": "总览", "columns": overview_rows[0], "data": overview_rows[1:]},
            {"name": "合并明细", "columns": columns, "data": data},
        ]
    }
    styles = {
        "styles": [
            {
                "name": "总览",
                "cell_styles": [
                    {"range": "A1:B1", "font_weight": "bold", "font_color": "#FFFFFF", "background_color": "#0B1F33", "horizontal_alignment": "center", "vertical_alignment": "middle"},
                    {"range": "A2:A6", "font_weight": "bold", "background_color": "#EAF1F5"},
                    {"range": "A1:B6", "border_styles": {"bottom": {"style": "solid", "weight": "thin", "color": "#D5DEE5"}}},
                ],
                "col_sizes": [{"range": "A:A", "type": "pixel", "size": 140}, {"range": "B:B", "type": "pixel", "size": 540}],
                "row_sizes": [{"range": "1:1", "type": "pixel", "size": 30}],
            },
            {
                "name": "合并明细",
                "cell_styles": [
                    {"range": "A1:AO1", "font_weight": "bold", "font_color": "#FFFFFF", "background_color": "#123A5A", "horizontal_alignment": "center", "vertical_alignment": "middle"},
                    {"range": "A1:AO80", "border_styles": {"bottom": {"style": "solid", "weight": "thin", "color": "#D5DEE5"}}},
                    {"range": "H2:L80", "number_format": "#,##0.00"},
                    {"range": "AI2:AN80", "number_format": "#,##0.00"},
                ],
                "col_sizes": [{"range": "A:A", "type": "pixel", "size": 260}, {"range": "B:B", "type": "pixel", "size": 130}, {"range": "C:AO", "type": "pixel", "size": 140}],
                "row_sizes": [{"range": "1:1", "type": "pixel", "size": 34}],
            },
        ]
    }
    Path(args.sheets_output).write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    Path(args.styles_output).write_text(json.dumps(styles, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
