"""Deterministic relationship rules and business-pattern matching.

This layer sits between published facts and AI reasoning.  It does not invent
facts or write final decisions; it emits auditable relationship observations
and pattern candidates for the model to explain.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from market_history_common import number


WORKSPACE_ROOT = Path(__file__).resolve().parents[4]


def _load_json(name: str) -> dict[str, Any]:
    path = WORKSPACE_ROOT / "config" / name
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def load_knowledge_registries() -> tuple[dict[str, Any], dict[str, Any]]:
    return _load_json("relationship-rule-registry.json"), _load_json("business-pattern-registry.json")


def _ratio(current: float | None, previous: float | None) -> float | None:
    if current is None or previous in (None, 0):
        return None
    return current / previous - 1


def _market_period_pair(periods: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]] | None:
    usable = [item for item in periods if isinstance(item, dict) and item.get("总销量") is not None]
    if len(usable) < 2:
        return None
    return usable[-2], usable[-1]


def _observation(
    *,
    rule_id: str,
    detector: str,
    status: str,
    subject: str,
    relation_type: str,
    input_fact_ids: list[str],
    metrics: dict[str, Any],
    comparison: str,
    observation: str,
    boundary: str,
    output: str,
    missing_inputs: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "relation_id": f"relation:{rule_id}:{subject}",
        "rule_id": rule_id,
        "detector": detector,
        "relation_type": relation_type,
        "status": status,
        "subject": subject,
        "input_fact_ids": input_fact_ids,
        "metrics": metrics,
        "comparison": comparison,
        "observation": observation,
        "output": output,
        "boundary": boundary,
        "missing_inputs": missing_inputs or [],
    }


def build_relationship_observations(
    evidence: dict[str, Any],
    *,
    market_periods: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Compute registered relationships from the evidence bundle."""
    observations: list[dict[str, Any]] = []
    periods = market_periods or []
    pair = _market_period_pair(periods)
    market_fact_ids = [
        str(item.get("fact_id"))
        for item in evidence.get("facts", [])
        if isinstance(item, dict) and item.get("kind") == "market_signal" and item.get("fact_id")
    ]
    if pair:
        previous, current = pair
        previous_units = number(previous.get("总销量", previous.get("销量")))
        current_units = number(current.get("总销量", current.get("销量")))
        previous_styles = number(previous.get("款数", previous.get("商品款数")))
        current_styles = number(current.get("款数", current.get("商品款数")))
        units_yoy = _ratio(current_units, previous_units)
        styles_yoy = _ratio(current_styles, previous_styles)
        previous_efficiency = previous_units / previous_styles if previous_units is not None and previous_styles else None
        current_efficiency = current_units / current_styles if current_units is not None and current_styles else None
        efficiency_yoy = _ratio(current_efficiency, previous_efficiency)
        current_price = number(current.get("总销售额_USD", current.get("销售额"))) / current_units if current_units else None
        previous_price = number(previous.get("总销售额_USD", previous.get("销售额"))) / previous_units if previous_units else None
        price_yoy = _ratio(current_price, previous_price)
        metrics = {
            "销量变化率": units_yoy,
            "款数变化率": styles_yoy,
            "款均销量变化率": efficiency_yoy,
            "均价变化率": price_yoy,
            "对比周期款均销量": previous_efficiency,
            "当前周期款均销量": current_efficiency,
        }
        if units_yoy is None or styles_yoy is None or efficiency_yoy is None:
            output = "not_available"
            observation = "可比周期缺少销量、款数或款均效率，无法拆解增长来源。"
            missing = ["可比周期销量", "可比周期款数", "可比周期款均销量"]
        elif styles_yoy > 0.01 and efficiency_yoy < -0.01:
            output = "supply_expansion"
            observation = "款数增长而款均销量下降，当前规模扩张更偏向供给增加而非单款效率改善。"
            missing = []
        elif styles_yoy > 0.01 and efficiency_yoy > 0.01:
            output = "demand_efficiency_expansion"
            observation = "款数和款均销量同步增长，样本内供给扩张同时得到单款效率支持。"
            missing = []
        elif styles_yoy <= 0.01 and efficiency_yoy > 0.01:
            output = "efficiency_expansion"
            observation = "款数基本稳定或减少，但款均销量提升，规模变化更偏向单款效率驱动。"
            missing = []
        else:
            output = "contraction_or_mixed"
            observation = "款数、销量和款均效率没有形成同向扩张，增长来源需要保留混合或收缩解释。"
            missing = []
        observations.append(_observation(
            rule_id="growth-source",
            detector="market_growth_source",
            status="available" if not missing else "not_available",
            subject="market",
            relation_type="time",
            input_fact_ids=market_fact_ids,
            metrics=metrics,
            comparison=f"对比周期 {previous.get('分析周期', '')} → 当前周期 {current.get('分析周期', '')}；销量变化率 {units_yoy:+.1%}，款数变化率 {styles_yoy:+.1%}，款均销量变化率 {efficiency_yoy:+.1%}。" if units_yoy is not None and styles_yoy is not None and efficiency_yoy is not None else "可比周期字段不足",
            observation=observation,
            boundary="均价变化率只作为贡献拆分，不把价格变化单独解释为需求因果。",
            output=output,
            missing_inputs=missing,
        ))

    candidates = [item for item in evidence.get("candidates", []) if isinstance(item, dict)]
    total_revenue = sum(number((item.get("metrics") or {}).get("右期销售额")) for item in candidates)
    total_units = sum(number((item.get("metrics") or {}).get("右期销量")) for item in candidates)
    total_styles = sum(number((item.get("metrics") or {}).get("款数")) for item in candidates)
    pool_efficiency = total_units / total_styles if total_styles else None
    pool_price = total_revenue / total_units if total_units else None
    for item in candidates[:24]:
        metrics = item.get("metrics") or {}
        fact_id = str(item.get("fact_id") or "")
        subject = fact_id.replace(":", "-")
        revenue = number(metrics.get("右期销售额"))
        per_style = number(metrics.get("右期款均销量"))
        yoy = metrics.get("销售额同比")
        share = revenue / total_revenue if revenue is not None and total_revenue else None
        efficiency_ratio = per_style / pool_efficiency if per_style is not None and pool_efficiency else None
        if share is None or efficiency_ratio is None:
            scale_output = "neither"
            scale_status = "not_available"
            scale_observation = "候选池缺少销售额或款均销量基准，无法判断规模与效率关系。"
        elif share >= 0.15 and efficiency_ratio >= 1.25:
            scale_output = "scale_and_efficiency_aligned"
            scale_status = "available"
            scale_observation = "同一源组合同时具备候选池内的规模占比和单款效率优势。"
        elif share >= 0.15 or efficiency_ratio >= 1.25:
            scale_output = "scale_or_efficiency_only"
            scale_status = "partial"
            scale_observation = "同一源组合只有规模或效率一侧占优，成功机制尚不完整。"
        else:
            scale_output = "neither"
            scale_status = "available"
            scale_observation = "同一源组合未形成规模与效率同步优势。"
        observations.append(_observation(
            rule_id="combination-scale-efficiency",
            detector="combination_scale_efficiency",
            status=scale_status,
            subject=subject,
            relation_type="combination",
            input_fact_ids=[fact_id] if fact_id else [],
            metrics={"销售额占候选池": share, "当前周期款均销量": per_style, "候选池款均销量": pool_efficiency, "效率倍数": efficiency_ratio},
            comparison=f"销售额占候选池 {share:.1%}；款均销量为候选池 {efficiency_ratio:.2f} 倍。" if share is not None and efficiency_ratio is not None else "候选池基准不足",
            observation=scale_observation,
            boundary="只比较同一候选池中的同源组合，不把不同维度冠军拼成配方。",
            output=scale_output,
        ))
        if yoy is None or per_style is None:
            growth_output = "insufficient"
            growth_status = "not_available"
            growth_observation = "组合同比或款均销量缺失，无法判断增长与效率是否同向。"
        elif yoy >= 0.1 and efficiency_ratio is not None and efficiency_ratio >= 1.0:
            growth_output = "growth_and_efficiency_aligned"
            growth_status = "available"
            growth_observation = "组合销售额增长与单款效率同时成立，可进入机制解释候选。"
        elif yoy >= 0.1:
            growth_output = "growth_without_efficiency"
            growth_status = "partial"
            growth_observation = "组合销售额增长，但单款效率没有达到候选池基准。"
        elif yoy < -0.1 and efficiency_ratio is not None and efficiency_ratio >= 1.0:
            growth_output = "efficiency_with_contraction"
            growth_status = "partial"
            growth_observation = "组合单款效率高但销售额收缩，只能作为主线反证边界。"
        else:
            growth_output = "insufficient"
            growth_status = "partial"
            growth_observation = "组合增长与效率没有形成明确同向关系。"
        observations.append(_observation(
            rule_id="combination-growth-efficiency",
            detector="combination_growth_efficiency",
            status=growth_status,
            subject=subject,
            relation_type="combination",
            input_fact_ids=[fact_id] if fact_id else [],
            metrics={"销售额变化率": yoy, "销量变化率": metrics.get("销量同比"), "当前周期款均销量": per_style, "效率倍数": efficiency_ratio},
            comparison=f"销售额变化率 {yoy:+.1%}；效率倍数 {efficiency_ratio:.2f}。" if yoy is not None and efficiency_ratio is not None else "组合字段不足",
            observation=growth_observation,
            boundary="销售额变化率为负时只作收缩反证；不把价格变化单独解释为需求增长。",
            output=growth_output,
        ))
        price = number(metrics.get("右期均价"))
        if price is None or pool_price is None or per_style is None:
            price_output = "insufficient"
            price_status = "not_available"
            price_observation = "价格或需求承载基准缺失。"
        elif abs(price / pool_price - 1) <= 0.2 and per_style >= pool_efficiency:
            price_output = "mainstream_price_with_demand"
            price_status = "available"
            price_observation = "组合价格处于候选池主流区间，同时单款需求承载不低于基准。"
        elif price > pool_price * 1.2 and per_style >= pool_efficiency:
            price_output = "price_premium_with_demand"
            price_status = "partial"
            price_observation = "组合价格高于候选池基准且需求承载不低于基准，存在溢价适配候选。"
        elif price >= pool_price * 0.8 and price <= pool_price * 1.2:
            price_output = "price_or_demand_only"
            price_status = "partial"
            price_observation = "价格适配成立，但需求承载未形成同步优势。"
        else:
            price_output = "price_or_demand_only"
            price_status = "partial"
            price_observation = "价格与需求承载没有形成可复制的同步关系。"
        observations.append(_observation(
            rule_id="price-demand-alignment",
            detector="price_demand_alignment",
            status=price_status,
            subject=subject,
            relation_type="combination",
            input_fact_ids=[fact_id] if fact_id else [],
            metrics={"当前周期均价": price, "候选池加权均价": pool_price, "当前周期款均销量": per_style},
            comparison=f"组合均价 {price:.2f}；候选池加权均价 {pool_price:.2f}。" if price is not None and pool_price is not None else "价格基准不足",
            observation=price_observation,
            boundary="成交价格与需求承载只作共现关系，不推导毛利、支付意愿或最终定价。",
            output=price_output,
        ))
    return observations


def match_business_patterns(
    observations: list[dict[str, Any]],
    *,
    pattern_registry: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Match only patterns whose registered relationship triggers are present."""
    registry = pattern_registry or _load_json("business-pattern-registry.json")
    by_key = {
        f"{item.get('rule_id')}:{item.get('output')}": item
        for item in observations
        if item.get("status") in {"available", "partial"}
    }
    matches: list[dict[str, Any]] = []
    for pattern in registry.get("patterns", []):
        triggers = list(pattern.get("trigger_relations", []))
        matched = [by_key[key] for key in triggers if key in by_key]
        if not matched:
            continue
        status = "available" if all(item.get("status") == "available" for item in matched) else "candidate_only"
        matches.append({
            "pattern_id": pattern.get("id"),
            "label": pattern.get("label"),
            "status": status,
            "matched_relation_ids": [item.get("relation_id") for item in matched],
            "matched_rule_outputs": triggers,
            "interpretation": pattern.get("interpretation"),
            "strategy_questions": list(pattern.get("strategy_questions", [])),
            "strategy_direction": pattern.get("strategy_direction"),
            "boundary": pattern.get("boundary"),
        })
    return matches


def build_insight_knowledge(
    evidence: dict[str, Any],
    *,
    market_periods: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    rule_registry, pattern_registry = load_knowledge_registries()
    observations = build_relationship_observations(evidence, market_periods=market_periods)
    patterns = match_business_patterns(observations, pattern_registry=pattern_registry)
    return {
        "schema_version": "MDF-INSIGHT-KNOWLEDGE-1",
        "relationship_rule_registry": rule_registry.get("schema_version"),
        "business_pattern_registry": pattern_registry.get("schema_version"),
        "relationship_observations": observations,
        "pattern_matches": patterns,
        "available_relationship_count": sum(item.get("status") == "available" for item in observations),
        "available_pattern_count": sum(item.get("status") == "available" for item in patterns),
        "boundary": "关系由确定性规则计算；模式是证据支持的解释候选；策略仍需企划复核。",
    }
