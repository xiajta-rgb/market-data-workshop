#!/usr/bin/env python3
"""Render-level integration validation kept separate from structural contracts."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import market_profile as PROFILE


with tempfile.TemporaryDirectory() as temp_dir:
    artifact = Path(temp_dir) / "final-market-analysis.xlsx"
    audit = PROFILE.write_market_workbook(artifact, [("合并明细", [{"ASIN": "A1", "销量": 10, "销售额": 99.5}], ["ASIN", "销量", "销售额"]), ("透视_品牌", [{"品牌": "Brand A", "销量": 10, "销售额": 99.5}], ["品牌", "销量", "销售额"])], delivery=True)
    from openpyxl import load_workbook
    workbook = load_workbook(artifact)
    assert audit["automatic_status"] == "passed"
    assert workbook.sheetnames[0] == "总览"
    assert workbook["合并明细"].sheet_view.showGridLines is False
    assert workbook["合并明细"].freeze_panes == "A2"
    assert workbook["合并明细"]["B2"].number_format == "#,##0"
    assert workbook["透视_品牌"]["C2"].number_format.startswith("$#,##0.00")
    report_path = Path(temp_dir) / "market-insight.docx"
    report_audit = PROFILE.write_market_report_docx({"run_id": "market-pivot-test", "metrics": ["销量", "销售额($)"], "dimensions": ["品牌"], "results": [{"品牌": "Brand A", "销量": 10, "销售额($)": 99.5}], "concentration": [{"metric": "销量", "CR3": 100.0, "CR5": 100.0, "CR10": 100.0, "HHI": 10000.0}], "source": {"path": "fixture.csv", "sha256": "fixture-hash"}, "period": {"note": "fixture period"}, "limitations": ["fixture limitation"]}, report_path, outlier_counter=lambda _rows, _metric: 0, concentration_labeler=lambda _cr3, _hhi: "高度集中")
    from docx import Document
    report_doc = Document(report_path)
    assert report_audit["automatic_status"] == "passed"
    assert report_doc.paragraphs[0].text == "市场数据分析洞察"
    assert len(report_doc.tables) >= 3
print("delivery integration validation passed")
