"""Workbook delivery workflow, isolated from analysis and profile logic."""
from __future__ import annotations
import json
from pathlib import Path

def run(args, *, load_approval, validate_sources, read_table, selector, write_workbook, write_review):
    validate_sources(load_approval(args.analysis_approval)); _, merged_rows, merged_headers = read_table(args.merged)
    sheets = [("合并明细", merged_rows, merged_headers)]; used = {"合并明细"}
    for raw in args.pivots:
        _, rows, headers = read_table(raw); base = f"透视_{headers[0]}" if headers else Path(selector(raw)[0]).stem; name = base[:31]; suffix = 2
        while name in used: name = f"{base[:28]}_{suffix}"; suffix += 1
        used.add(name); sheets.append((name, rows, headers))
    output = Path(args.output)
    if output.suffix.lower() not in {".xlsx", ".xlsm"}: raise ValueError("最终工作簿必须输出为 .xlsx 或 .xlsm")
    audit = write_workbook(output, sheets, delivery=True); visual = write_review(output, audit, artifact_type="delivery_workbook", delivery=True)
    print(json.dumps({"ok": True, "output": str(output), "sheets": [name for name, _, _ in sheets], "visual_review": str(visual)}, ensure_ascii=False)); return 0
