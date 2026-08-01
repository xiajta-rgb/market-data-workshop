#!/usr/bin/env python3
"""Structural validation for the shareable Skill and Feishu schema."""
from __future__ import annotations

import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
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
assert tables["T1 类目主表"]["fields"][0]["name"] == "类目ID"
assert tables["T2 类目分析批次表"]["fields"][0]["name"] == "分析批次ID"
assert "源文件" not in {field["name"] for field in tables["T2 类目分析批次表"]["fields"]}
assert "产出文件" in {field["name"] for field in tables["T2 类目分析批次表"]["fields"]}
assert "在线工作簿" in {field["name"] for field in tables["T2 类目分析批次表"]["fields"]}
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
for reference in ("merge-contract.md", "pivot-contract.md", "ask-contract.md", "market-workflow-contract.md", "market-metrics-glossary.md", "source-module-coverage.md", "feishu-two-table-model.md", "feishu-report-workflow.md"):
    assert (ROOT / "references" / reference).is_file(), reference
print("contract validation passed")
