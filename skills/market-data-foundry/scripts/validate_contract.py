#!/usr/bin/env python3
"""Structural validation for the shareable Skill and Feishu schema."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SPEC = importlib.util.spec_from_file_location("market_data", ROOT / "scripts" / "market_data.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)
PROFILE_SPEC = importlib.util.spec_from_file_location("market_profile", ROOT / "scripts" / "market_profile.py")
PROFILE = importlib.util.module_from_spec(PROFILE_SPEC)
assert PROFILE_SPEC and PROFILE_SPEC.loader
PROFILE_SPEC.loader.exec_module(PROFILE)

required = {"T1 类目主表", "T2 类目分析批次表"}
tables = {table["name"]: table for table in MODULE.FEISHU_SCHEMA["tables"]}
missing = required - tables.keys()
assert not missing, f"Missing Base tables: {missing}"
assert tables["T1 类目主表"]["fields"][0]["name"] == "编号"
assert tables["T1 类目主表"]["fields"][0]["type"] == "auto_number"
assert "外部类目ID" in {field["name"] for field in tables["T1 类目主表"]["fields"]}
assert tables["T2 类目分析批次表"]["fields"][0]["name"] == "编号"
assert tables["T2 类目分析批次表"]["fields"][0]["type"] == "auto_number"
batch_fields = {field["name"]: field for field in tables["T2 类目分析批次表"]["fields"]}
assert batch_fields["归属年度"]["type"] == "formula"
assert "[完成时间]" in batch_fields["归属年度"]["expression"]
assert batch_fields["分析批次ID"]["type"] == "formula"
assert "[关联类目]" not in batch_fields["分析批次ID"]["expression"]
assert batch_fields["关联类目"]["type"] == "link"
assert batch_fields["关联类目"]["bidirectional"] is True
assert set(("男休闲", "女优先", "男运动", "女运动", "登山组")).issubset(MODULE.RD_GROUPS)
assert "未分组" not in MODULE.ACTIVE_RD_GROUPS
assert batch_fields["分析周期类型"]["type"] == "select"
assert set(MODULE.PUBLICATION_STATUSES) == {"草稿", "处理中", "待复核"}
assert "源文件" not in {field["name"] for field in tables["T2 类目分析批次表"]["fields"]}
assert "产出文件" in {field["name"] for field in tables["T2 类目分析批次表"]["fields"]}
assert "在线工作簿" not in {field["name"] for field in tables["T2 类目分析批次表"]["fields"]}
assert "报告文档" in {field["name"] for field in tables["T2 类目分析批次表"]["fields"]}
assert PROFILE.CORE_FIELDS == [
    "ASIN", "详细参数", "品牌", "商品标题", "商品详情页链接", "商品主图", "风格场景", "父ASIN",
    "大类目", "大类BSR", "小类目", "小类BSR", "月销量", "月销售额($)", "价格($)",
    "评分数", "评分", "上架时间", "卖家所属地",
]
assert PROFILE.seasonal_periods(2025, [11, 12, 1]) == [(2025, 11), (2025, 12), (2026, 1)]
assert PROFILE.manual_attribute("Material")
assert not PROFILE.manual_attribute("2025-11")
assert not PROFILE.manual_attribute("月销量")
assert PROFILE.launch_year("2024/5/1") == "2024"
assert PROFILE.concentration_label(72, 300) == "高度集中"
for reference in ("merge-contract.md", "pivot-contract.md", "ask-contract.md", "market-workflow-contract.md", "market-metrics-glossary.md", "source-module-coverage.md", "feishu-two-table-model.md", "feishu-report-workflow.md", "governance-roles.md", "operating-invariants.md", "publication-gates.md", "analysis-planning.md", "visual-design-system.md", "cloud-delivery-components.md", "user-practice-learning.md"):
    assert (ROOT / "references" / reference).is_file(), reference
assert (ROOT / "scripts" / "business_practices.py").is_file()
assert (ROOT / "scripts" / "approval_contract.py").is_file()
assert (ROOT / "scripts" / "artifact_review.py").is_file()
assert (ROOT / "references" / "knowledge-index.json").is_file()
print("contract validation passed")
