"""Audit every local delivery artifact against the shared visual contract."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def audit_xlsx(path: Path) -> list[dict[str, object]]:
    from openpyxl import load_workbook

    book = load_workbook(path, read_only=False, data_only=False)
    checks: list[dict[str, object]] = []
    checks.append({"name": "workbook.overview", "passed": "总览" in book.sheetnames})
    checks.append({"name": "workbook.style_reference", "passed": "_视觉规范" in book.sheetnames})
    for sheet in book.worksheets:
        if sheet.title in {"总览", "_视觉规范"}:
            continue
        checks.extend([
            {"name": f"{sheet.title}.gridlines", "passed": sheet.sheet_view.showGridLines is False},
            {"name": f"{sheet.title}.freeze", "passed": sheet.freeze_panes == "A2"},
            {"name": f"{sheet.title}.filter", "passed": bool(sheet.auto_filter.ref)},
            {"name": f"{sheet.title}.table", "passed": bool(sheet.tables)},
            {"name": f"{sheet.title}.header", "passed": bool(sheet["A1"].font.bold and sheet["A1"].fill.fgColor.rgb not in {None, "00000000"})},
        ])
    return checks


def audit_docx(path: Path) -> list[dict[str, object]]:
    from docx import Document

    doc = Document(path)
    checks = [
        {"name": "docx.title", "passed": bool(doc.paragraphs and doc.paragraphs[0].text.strip())},
        {"name": "docx.heading_hierarchy", "passed": sum(1 for p in doc.paragraphs if p.style.name.startswith("Heading")) >= 3},
        {"name": "docx.tables", "passed": len(doc.tables) >= 3},
        {"name": "docx.shared_table_styles", "passed": "MDF Table Header" in {s.name for s in doc.styles}},
    ]
    return checks


def audit_xml(path: Path) -> list[dict[str, object]]:
    text = path.read_text(encoding="utf-8")
    tables = re.findall(r"<table\b.*?</table>", text, flags=re.S)
    headers = re.findall(r"<th\b([^>]*)>", text)
    styled_headers = [attrs for attrs in headers if "background-color=" in attrs and "text-color=" in attrs]
    return [
        {"name": "report_xml.tables", "passed": bool(tables)},
        {"name": "report_xml.styled_headers", "passed": len(headers) == len(styled_headers) and len(headers) > 0},
    ]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--xlsx", action="append", type=Path, default=[])
    parser.add_argument("--docx", action="append", type=Path, default=[])
    parser.add_argument("--report-xml", action="append", type=Path, default=[])
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    checks: list[dict[str, object]] = []
    for path in args.xlsx:
        checks.extend(audit_xlsx(path))
    for path in args.docx:
        checks.extend(audit_docx(path))
    for path in args.report_xml:
        checks.extend(audit_xml(path))
    failed = [item for item in checks if not item["passed"]]
    result = {"ok": not failed, "checked": len(checks), "failed": failed, "checks": checks}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if args.strict and failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
