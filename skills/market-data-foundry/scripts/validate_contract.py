#!/usr/bin/env python3
"""Structural validation for the shareable Skill and Feishu schema."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from core.market_field_registry import DECISION_METRIC_KEYS, FIELD_REGISTRY_VERSION
SPEC = importlib.util.spec_from_file_location("market_data", ROOT / "scripts" / "market_data.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)
PROFILE_SPEC = importlib.util.spec_from_file_location("market_profile", ROOT / "scripts" / "market_profile.py")
PROFILE = importlib.util.module_from_spec(PROFILE_SPEC)
assert PROFILE_SPEC and PROFILE_SPEC.loader
PROFILE_SPEC.loader.exec_module(PROFILE)
ATTRIBUTE_SPEC = importlib.util.spec_from_file_location("market_attribute_schema", ROOT / "scripts" / "core" / "market_attribute_schema.py")
ATTRIBUTE = importlib.util.module_from_spec(ATTRIBUTE_SPEC)
assert ATTRIBUTE_SPEC and ATTRIBUTE_SPEC.loader
ATTRIBUTE_SPEC.loader.exec_module(ATTRIBUTE)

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
assert "在线工作簿" in {field["name"] for field in tables["T2 类目分析批次表"]["fields"]}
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
for reference in ("contracts/pivot-contract.md", "contracts/market-workflow-contract.md", "contracts/market-metrics-glossary.md", "delivery/source-module-coverage.md", "contracts/feishu-two-table-model.md", "delivery/feishu-report-workflow.md", "governance/governance-roles.md", "governance/operating-invariants.md", "delivery/publication-gates.md", "routes/analysis-planning.md", "delivery/visual-design-system.md", "delivery/cloud-delivery-components.md", "decision/user-practice-learning.md"):
    assert (ROOT / "references" / reference).is_file(), reference
assert (ROOT / "references" / "contracts/decision-dimension-value-framework.md").is_file()
assert (ROOT / "scripts" / "core/decision_value.py").is_file()
assert FIELD_REGISTRY_VERSION == "MDF-FIELDS-3"
assert set(DECISION_METRIC_KEYS) >= {"hit_product_count", "hit_rate"}
delivery_contract = json.loads((ROOT / "assets" / "contracts/delivery-data-contract-v2.json").read_text(encoding="utf-8"))
assert "decision_value" in delivery_contract.get("required_top_level_fields", [])
assert (ROOT / "references" / "contracts/attribute-pivot-contract.md").is_file()
assert (ROOT / "assets" / "registries/attribute-pivot-registry.json").is_file()
registry = ATTRIBUTE.load_attribute_registry()
assert registry["schema_version"] == "MDF-ATTRIBUTE-PIVOT-1"
assert {group["id"] for group in registry["groups"]} >= {"material", "fit", "design"}
assert {combo["id"] for combo in registry["combination_pivots"]} >= {"material_fit", "material_design", "fit_design"}
assert (ROOT / "scripts" / "analysis" / "business_practices.py").is_file()
assert (ROOT / "scripts" / "core" / "approval_contract.py").is_file()
assert (ROOT / "scripts" / "analysis" / "artifact_review.py").is_file()
assert (ROOT / "scripts" / "core" / "delivery_data_view.py").is_file()
assert (ROOT / "scripts" / "governance" / "validate_delivery_data_v2.py").is_file()
assert (ROOT / "references" / "knowledge-index.json").is_file()
assert (ROOT / "assets" / "registries/case-pool-registry.json").is_file()
assert (ROOT / "scripts" / "governance" / "validate_case_pool.py").is_file()
print("contract validation passed")
