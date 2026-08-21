#!/usr/bin/env python3
"""Validate the four-dimension decision-value contract and factor registry."""
from __future__ import annotations

import json
import sys
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[2]
REPOSITORY_ROOT = SKILL_ROOT.parents[1]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

from core.market_field_registry import DECISION_METRIC_KEYS, FIELD_REGISTRY  # noqa: E402


CONTRACT = SKILL_ROOT / "references" / "contracts" / "decision-dimension-value-framework.md"
POLICY = REPOSITORY_ROOT / "config" / "insight-policy.json"

TOP_LEVEL = {
    "market_force",
    "innovation_force",
    "hit_product",
    "enterprise_matrix",
}
EXECUTION_FAMILIES = {
    "market_force",
    "element_force",
    "combination_force",
    "commercial_realization",
    "enterprise_matrix",
}
REQUIRED_EXPLANATION_FIELDS = {
    "decision_question",
    "metric_facts",
    "comparison",
    "metric_value",
    "action",
    "boundary",
}


def main() -> int:
    errors: list[str] = []
    if not CONTRACT.is_file():
        errors.append(f"决策价值契约不存在: {CONTRACT}")
    if not POLICY.is_file():
        errors.append(f"洞察策略不存在: {POLICY}")
    if errors:
        for error in errors:
            print(error)
        return 1

    contract_text = CONTRACT.read_text(encoding="utf-8")
    policy = json.loads(POLICY.read_text(encoding="utf-8"))
    framework = policy.get("decision_value_framework") or {}

    if framework.get("schema_version") != "MDF-DECISION-VALUE-V1":
        errors.append("decision_value_framework schema_version 不正确")
    if set(framework.get("top_level_dimensions", [])) != TOP_LEVEL:
        errors.append("顶层决策维度未保持四维模型")
    if set(framework.get("execution_signal_families", [])) != EXECUTION_FAMILIES:
        errors.append("执行信号族未保持五类分层")
    specs = framework.get("dimension_specs") or {}
    if set(specs) != TOP_LEVEL:
        errors.append("dimension_specs 未覆盖四个顶层维度")
    for dimension_id in TOP_LEVEL:
        spec = specs.get(dimension_id) or {}
        if not spec.get("label") or not spec.get("decision_question"):
            errors.append(f"维度缺少 label 或 decision_question: {dimension_id}")
        if not spec.get("metric_keys"):
            errors.append(f"维度缺少 metric_keys: {dimension_id}")
        if not set(spec.get("execution_families", [])) <= EXECUTION_FAMILIES:
            errors.append(f"维度包含未注册执行信号族: {dimension_id}")
    if set(framework.get("required_explanation_fields", [])) != REQUIRED_EXPLANATION_FIELDS:
        errors.append("指标价值解释字段不完整")
    commercial_policy = framework.get("commercial_realization_policy") or {}
    if commercial_policy.get("default_mode") != "reserved" or commercial_policy.get("activation") != "explicit_user_request":
        errors.append("兑现力默认策略必须是 reserved + explicit_user_request")
    if not str(framework.get("contract", "")).endswith("decision-dimension-value-framework.md"):
        errors.append("策略未绑定决策价值契约")
    if "四个顶层维度与五类执行信号族" not in contract_text:
        errors.append("决策价值契约缺少四维/五信号族说明")
    if "指标因子与决策价值" not in contract_text:
        errors.append("决策价值契约缺少指标价值表")
    if "指标 → 事实 → 比较 → 决策信号 → 研发动作" not in contract_text:
        errors.append("决策价值契约缺少统一决策链")

    required_metrics = {"hit_product_count", "hit_rate"}
    missing_registry = sorted(required_metrics - set(FIELD_REGISTRY))
    if missing_registry:
        errors.append(f"决策因子未注册: {missing_registry}")
    if not required_metrics.issubset(set(DECISION_METRIC_KEYS)):
        errors.append("DECISION_METRIC_KEYS 未覆盖新增因子")
    aliases = framework.get("metric_aliases", {})
    for alias, key in {"爆款SKU数": "hit_product_count", "爆款率": "hit_rate"}.items():
        if aliases.get(alias) != key:
            errors.append(f"策略别名映射错误: {alias} -> {key}")

    if errors:
        print("decision-value validation failed")
        for error in errors:
            print(f"- {error}")
        return 1
    print("decision-value validation passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
