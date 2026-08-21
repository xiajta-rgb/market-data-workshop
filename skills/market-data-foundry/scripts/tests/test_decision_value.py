#!/usr/bin/env python3
"""Regression tests for the decision-value factor helpers."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[2] / "scripts"))

from core.decision_value import derive_hit_metrics, derive_per_style_revenue, require_value_explanation  # noqa: E402
from core.market_attribute_schema import load_attribute_registry  # noqa: E402
from market_history_evidence import build_evidence_bundle, load_policy  # noqa: E402
from market_history_analysis import _decision_value_dimension_table, _matrix_modules  # noqa: E402


assert derive_per_style_revenue(1000, 4) == 250
assert derive_per_style_revenue(1000, 0) is None
missing = derive_hit_metrics(product_count=10, hit_product_count=2, hit_rule={})
assert missing["status"] == "not_available"
complete = derive_hit_metrics(
    product_count=10,
    hit_product_count=2,
    hit_rule={"success_field": "产品等级", "successful_values": ["爆款"], "aggregation": "any", "period_label": "近一年"},
)
assert complete["status"] == "available" and complete["hit_rate"] == 0.2
try:
    require_value_explanation({})
except ValueError:
    pass
else:
    raise AssertionError("缺少解释字段时必须阻断")

frame = pd.DataFrame([
    {"ASIN": "A1", "面料成分": "棉", "版型": "宽松", "u24": 10, "r24": 100, "u25": 20, "r25": 220},
    {"ASIN": "A2", "面料成分": "棉", "版型": "宽松", "u24": 8, "r24": 80, "u25": 12, "r25": 132},
])
bundle = build_evidence_bundle(
    frame,
    [{"signature": "2024-2025-01-12", "left_year": 2024, "right_year": 2025, "left": {"units": "u24", "revenue": "r24"}, "right": {"units": "u25", "revenue": "r25"}}],
    [{"id": "material_fit", "label": "面料 × 版型", "fields": ["面料成分", "版型"], "max_rows": 20}],
    registry=load_attribute_registry(),
    policy=load_policy(),
    enterprise_ready=True,
)
dimensions = {item["dimension_id"]: item for item in bundle["signal_model"]["dimensions"]}
assert set(dimensions) == {"market_force", "innovation_force", "hit_product", "enterprise_matrix"}
assert dimensions["market_force"]["status"] == "available"
assert dimensions["innovation_force"]["status"] == "partial"
assert dimensions["enterprise_matrix"]["status"] == "partial"
assert "四维决策价值矩阵" in _decision_value_dimension_table(bundle)
matrix_html, matrix_summary = _matrix_modules(
    [
        {"品名": "A", "类目": "上装", "主面料": "棉", "销量": 100, "销售额": 1000, "成功状态": "成功"},
        {"品名": "B", "类目": "上装", "主面料": "棉", "销量": 50, "销售额": 500, "成功状态": "未成功"},
        {"品名": "C", "类目": "下装", "主面料": "麻", "销量": 20, "销售额": 300, "成功状态": "成功"},
    ],
    {"contract": {"period_label": "近一年", "success": {"status": "configured", "field": "爆款等级", "successful_values": ["爆款一级"], "aggregation": "any"}}},
)
assert "历史爆款基因｜核心面料" in matrix_html
assert "历史爆款基因｜研发组别" in matrix_html
# Migration, adjacent expansion, and current-layout sections are omitted
# when their source fields are unavailable; do not render empty duplicate
# decision tables.
assert all(label not in matrix_html for label in ("基因迁移验证", "相邻产品扩张", "当前产品布局"))
assert matrix_summary["evaluated_styles"] == 3 and matrix_summary["hit_styles"] == 2
print("decision-value factor tests passed")
