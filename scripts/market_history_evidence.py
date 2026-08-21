"""Build a compact, source-bound evidence cube for AI insight generation.

The renderer should not ask an AI model to rediscover raw XLSX structure.  This
module lifts same-record attribute combinations into stable fact IDs with the
period metrics, source-row references, and deterministic signal candidates the
model is allowed to use.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pandas as pd

from core.market_attribute_schema import display_value, prepare_design_tags
from market_history_common import number


def stable_id(namespace: str, payload: object) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return f"{namespace}:{hashlib.sha256(raw).hexdigest()[:16]}"


def load_policy(path: str | Path | None = None) -> dict[str, Any]:
    root = Path(__file__).resolve().parents[1]
    target = Path(path) if path else root / "config" / "insight-policy.json"
    if not target.is_absolute():
        target = root / target
    if not target.is_file():
        return {"schema_version": "MDF-INSIGHT-POLICY-1", "ai_required_for_opportunities": True, "candidate": {}}
    return json.loads(target.read_text(encoding="utf-8"))


def _numeric(row: pd.Series, column: str | None) -> float | None:
    if not column:
        return None
    value = pd.to_numeric(row.get(column), errors="coerce")
    return float(value) if pd.notna(value) else None


def _sum_or_none(values: list[float | None]) -> float | None:
    usable = [value for value in values if value is not None]
    return sum(usable) if usable else None


def _ratio(current: float | None, previous: float | None) -> float | None:
    if current is None or previous in (None, 0):
        return None
    return current / previous - 1


def _period_metrics(row: pd.Series, pair: dict[str, Any], side: str) -> dict[str, float | None]:
    units = _numeric(row, pair.get(side, {}).get("units"))
    revenue = _numeric(row, pair.get(side, {}).get("revenue"))
    return {"销量": units, "销售额": revenue}


def _candidate_metrics(bucket: dict[str, Any]) -> dict[str, Any]:
    left_units, right_units = bucket["left_units"], bucket["right_units"]
    left_revenue, right_revenue = bucket["left_revenue"], bucket["right_revenue"]
    styles = len(bucket["product_keys"])
    return {
        "款数": styles or None,
        "左期销量": left_units,
        "右期销量": right_units,
        "左期销售额": left_revenue,
        "右期销售额": right_revenue,
        "销量同比": _ratio(right_units, left_units),
        "销售额同比": _ratio(right_revenue, left_revenue),
        "左期均价": left_revenue / left_units if left_revenue is not None and left_units not in (None, 0) else None,
        "右期均价": right_revenue / right_units if right_revenue is not None and right_units not in (None, 0) else None,
        "左期款均销量": left_units / styles if left_units is not None and styles else None,
        "右期款均销量": right_units / styles if right_units is not None and styles else None,
        "左期款均销售额": left_revenue / styles if left_revenue is not None and styles else None,
        "右期款均销售额": right_revenue / styles if right_revenue is not None and styles else None,
        "款均销售额同比": _ratio(
            right_revenue / styles if right_revenue is not None and styles else None,
            left_revenue / styles if left_revenue is not None and styles else None,
        ),
    }


def _signal_catalog(
    policy: dict[str, Any],
    *,
    combination_ready: bool,
    market_ready: bool = False,
    enterprise_ready: bool = False,
) -> dict[str, Any]:
    """Expose the complete decision-signal model without fabricating unavailable facts."""
    contract = policy.get("decision_signal_contract", {}) or {}
    families = []
    for family in contract.get("families", []):
        family_id = str(family.get("id") or "")
        if family_id == "market_force":
            status = "available"
            missing_inputs: list[str] = []
        elif family_id == "element_force":
            status = "partial" if combination_ready else "not_available"
            missing_inputs = ["要素爆款SKU数/要素爆款率字段或明确成功规则"] if combination_ready else ["可结构化的同源属性字段"]
        elif family_id == "combination_force":
            status = "partial" if combination_ready else "not_available"
            missing_inputs = ["组合爆款SKU数/组合爆款率字段或明确成功规则"] if combination_ready else ["可结构化的同源属性字段"]
        elif family_id == "enterprise_matrix":
            status = "partial"
            missing_inputs = ["历史爆款率、历史投产成功率、当前布局爆款率"]
        else:
            status = "not_available"
            missing_inputs = ["产品成本、目标售价、毛利、转化或退货字段"]
        families.append({
            "family_id": family_id,
            "label": family.get("label"),
            "status": status,
            "signal_types": list(family.get("signal_types", [])),
            "missing_inputs": missing_inputs,
        })
    framework = policy.get("decision_value_framework", {}) or {}
    dimension_specs = framework.get("dimension_specs", {}) or {}
    dimension_status = {
        "market_force": "available" if market_ready else "not_available",
        "innovation_force": "partial" if combination_ready else "not_available",
        "hit_product": "partial" if market_ready or combination_ready else "not_available",
        "enterprise_matrix": "partial" if enterprise_ready else "not_available",
    }
    dimension_missing = {
        "market_force": [] if market_ready else ["可比市场周期和市场汇总事实"],
        "innovation_force": [] if combination_ready else ["可结构化的同源属性字段"],
        "hit_product": ["产品成本、目标售价、毛利、转化、退货或库存字段"],
        "enterprise_matrix": [] if enterprise_ready else ["我司历史产品和当前布局事实"],
    }
    dimensions = []
    for dimension_id in framework.get("top_level_dimensions", []):
        spec = dimension_specs.get(dimension_id, {}) or {}
        dimensions.append({
            "dimension_id": dimension_id,
            "label": spec.get("label", dimension_id),
            "decision_question": spec.get("decision_question", ""),
            "metric_keys": list(spec.get("metric_keys", [])),
            "execution_families": list(spec.get("execution_families", [])),
            "decision_inputs": list(spec.get("decision_inputs", [])),
            "status": dimension_status.get(dimension_id, "not_available"),
            "missing_inputs": dimension_missing.get(dimension_id, ["未登记维度状态"]),
        })
    return {
        "schema_version": contract.get("schema_version", "MDF-DECISION-SIGNAL-V1"),
        "ai_boundary": contract.get("ai_boundary", "signals_only"),
        "final_decision_owner": contract.get("final_decision_owner", "企划"),
        "decision_value_schema_version": framework.get("schema_version", "MDF-DECISION-VALUE-V1"),
        "dimensions": dimensions,
        "families": families,
    }


def build_market_signal_facts(
    market_periods: list[dict[str, Any]],
    structure_summary: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Create market-level signal facts from already-published delivery summaries."""
    periods = [item for item in market_periods if isinstance(item, dict)]
    if not periods:
        return []
    annual = [
        item for item in periods
        if item.get("期间状态") == "同月12个月可比窗口"
        or "01-12" in str(item.get("分析周期", ""))
        or "总" in str(item.get("分析周期", ""))
    ]
    if not annual and len(periods) >= 2:
        # Dynamic rolling windows use explicit date-range labels rather than
        # the old 01-12 annual token, but are still the authoritative pair.
        annual = periods
    current = annual[-1] if annual else periods[-1]
    previous = annual[-2] if len(annual) >= 2 else None

    def metric(item: dict[str, Any], *keys: str) -> float | None:
        for key in keys:
            value = pd.to_numeric(item.get(key), errors="coerce")
            if pd.notna(value):
                return float(value)
        return None

    units_value = metric(current, "总销量", "销量")
    revenue_value = metric(current, "总销售额_USD", "销售额")
    styles_value = metric(current, "款数", "商品款数")
    facts: list[dict[str, Any]] = []

    def add(signal_type: str, metrics: dict[str, Any], comparison: str, meaning: str, boundary: str) -> None:
        fact_id = stable_id("market-signal", {"type": signal_type, "period": current.get("分析周期"), "metrics": metrics})
        facts.append({
            "fact_id": fact_id,
            "kind": "market_signal",
            "signal_family": "market_force",
            "signal_type": signal_type,
            "status": "available",
            "metrics": metrics,
            "comparison": comparison,
            "meaning": meaning,
            "boundary": boundary,
            "evidence_refs": [],
        })

    if units_value is not None or revenue_value is not None:
        per_style_units = units_value / styles_value if units_value is not None and styles_value else None
        per_style_revenue = revenue_value / styles_value if revenue_value is not None and styles_value else None
        add(
            "市场规模信号",
            {"分析周期": current.get("分析周期"), "销量": units_value, "销售额": revenue_value, "款数": styles_value, "款均销量": per_style_units, "款均销售额": per_style_revenue},
            f"当前周期覆盖 {styles_value:,.0f} 款" if styles_value is not None else "当前周期款数未提供",
            "用于判断已提供样本内的市场交易规模和单款承载。",
            "样本不是全市场普查，不直接代表全市场份额。",
        )
    if previous is not None:
        previous_units = metric(previous, "总销量", "销量")
        previous_revenue = metric(previous, "总销售额_USD", "销售额")
        previous_styles = metric(previous, "款数", "商品款数")
        units_yoy = _ratio(units_value, previous_units)
        revenue_yoy = _ratio(revenue_value, previous_revenue)
        styles_yoy = _ratio(styles_value, previous_styles)
        current_price = revenue_value / units_value if revenue_value is not None and units_value not in (None, 0) else None
        previous_price = previous_revenue / previous_units if previous_revenue is not None and previous_units not in (None, 0) else None
        price_yoy = _ratio(current_price, previous_price)
        comparison_bits = []
        if units_yoy is not None:
            comparison_bits.append(f"销量同比 {units_yoy:+.1%}")
        if revenue_yoy is not None:
            comparison_bits.append(f"销售额同比 {revenue_yoy:+.1%}")
        if price_yoy is not None:
            comparison_bits.append(f"均价同比 {price_yoy:+.1%}")
        if styles_yoy is not None:
            comparison_bits.append(f"款数同比 {styles_yoy:+.1%}")
        add(
            "增长信号",
            {"当前周期": current.get("分析周期"), "对比周期": previous.get("分析周期"), "销量同比": units_yoy, "销售额同比": revenue_yoy, "均价同比": price_yoy, "款数同比": styles_yoy},
            "、".join(comparison_bits) if comparison_bits else "同比字段不完整",
            "用于判断需求规模、供给款数和价格贡献是否同向变化；销售额增速高于销量时，需拆解均价贡献。",
            "若销量与销售额不同向，必须拆解均价贡献，不直接判定需求增长。",
        )
    summary = structure_summary or {}
    categories = [item for item in summary.get("top_categories", []) if isinstance(item, dict)]
    total_revenue = sum(number(item.get("销售额_USD")) for item in categories)
    if categories and total_revenue:
        top10_revenue = sum(number(item.get("销售额_USD")) for item in categories[:10])
        add(
            "头部竞争信号",
            {"top10销售额占比": top10_revenue / total_revenue, "类目数": len(categories)},
            f"前10类目销售额占已列类目 {top10_revenue / total_revenue:.1%}",
            "用于判断样本内类目集中程度。",
            "只对当前已列类目有效，不外推全站竞争集中度。",
        )
    return facts


def _signal_candidates(candidates: list[dict[str, Any]], policy: dict[str, Any]) -> list[dict[str, Any]]:
    rules = policy.get("candidate", {}).get("signal_rules", {}) or {}
    required_rules = ("min_styles", "scale_share_min", "growth_yoy_min", "contraction_yoy_max", "efficiency_multiplier")
    if any(key not in rules for key in required_rules):
        return []
    min_styles = int(rules["min_styles"])
    scale_share_min = float(rules["scale_share_min"])
    growth_min = float(rules["growth_yoy_min"])
    contraction_max = float(rules["contraction_yoy_max"])
    efficiency_multiplier = float(rules["efficiency_multiplier"])
    total_revenue = sum(number(item["metrics"].get("右期销售额")) for item in candidates)
    total_units = sum(number(item["metrics"].get("右期销量")) for item in candidates)
    total_styles = sum(number(item["metrics"].get("款数")) for item in candidates)
    overall_per_style = total_units / total_styles if total_styles else None
    overall_price = sum(number(item["metrics"].get("右期销售额")) for item in candidates) / total_units if total_units else None
    contract = policy.get("decision_signal_contract", {}) or {}
    family_label = {
        "combination_force": next((item.get("label") for item in contract.get("families", []) if item.get("id") == "combination_force"), "创新｜产品要素组合"),
    }.get("combination_force", "创新｜产品要素组合")
    signals: list[dict[str, Any]] = []
    for item in candidates:
        metrics = item["metrics"]
        styles = number(metrics.get("款数"))
        revenue = number(metrics.get("右期销售额"))
        revenue_yoy = metrics.get("销售额同比")
        per_style = metrics.get("右期款均销量")
        price = metrics.get("右期均价")
        labels: list[str] = []
        details: list[dict[str, Any]] = []
        def add_signal(signal_type: str, meaning: str, comparison: str, boundary: str) -> None:
            labels.append(signal_type)
            details.append({
                "signal_id": stable_id("signal", {"fact_id": item["fact_id"], "signal_type": signal_type}),
                "signal_family": "combination_force",
                "signal_family_label": family_label,
                "signal_type": signal_type,
                "status": "candidate_only",
                "fact_ids": [item["fact_id"]],
                "facts": metrics,
                "comparison": comparison,
                "meaning": meaning,
                "boundary": boundary,
            })
        if styles >= min_styles:
            add_signal("组合样本信号", "组合具备进入比较池的样本基础。", f"组合款数 {styles} ≥ 最低样本门槛 {min_styles}", "样本过少时不得把同比或单款表现升级为主推信号。")
        if styles >= min_styles and total_revenue and revenue / total_revenue >= scale_share_min:
            add_signal("组合需求信号", "组合已形成可识别的需求规模。", f"右期销售额占候选组合合计 {revenue / total_revenue:.1%} ≥ {scale_share_min:.1%}", "规模占比下降或样本扩充后失去相对优势时，降为关注信号。")
        if styles >= min_styles and revenue_yoy is not None and revenue_yoy >= growth_min:
            add_signal("组合增长信号", "组合需求或商业规模出现正向增长。", f"销售额同比 {revenue_yoy:+.1%} ≥ {growth_min:+.1%}", "若销量、销售额不同向，必须拆解价格贡献，不直接视为需求增长。")
        if styles >= min_styles and per_style is not None and overall_per_style and per_style >= overall_per_style * efficiency_multiplier:
            add_signal("组合强度信号", "组合的单款需求承载高于候选池基准。", f"右期款均销量 {per_style:,.0f} ≥ 候选池款均销量 {overall_per_style:,.0f} × {efficiency_multiplier:.2f}", "基准或样本边界变化后需重新计算，不能直接写成爆款结论。")
        if styles >= min_styles and price is not None and overall_price and abs(price / overall_price - 1) <= float(rules.get("price_alignment_tolerance", 0.2)):
            add_signal("组合价格信号", "组合成交价格处于候选池主流价格基准附近。", f"右期均价 {price:.2f}，候选池加权均价 {overall_price:.2f}，偏差在 {float(rules.get('price_alignment_tolerance', 0.2)):.0%} 内", "这只是价格适配信号，不代表毛利或最终定价成立。")
        if styles >= min_styles and revenue_yoy is not None and revenue_yoy <= contraction_max:
            add_signal("组合收缩反证", "组合出现商业规模收缩，应作为主线的反证边界。", f"销售额同比 {revenue_yoy:+.1%} ≤ {contraction_max:+.1%}", "除非后续周期重新证明增长和单款表现，否则不进入当前主线。")
        if labels:
            signals.append({"fact_id": item["fact_id"], "signals": labels, "signal_details": details, "evidence_refs": item["evidence_refs"]})
    return signals


def build_evidence_bundle(
    frame: pd.DataFrame,
    period_pairs: list[dict[str, Any]],
    combinations: list[dict[str, Any]],
    *,
    registry: dict[str, Any] | None = None,
    policy: dict[str, Any] | None = None,
    enterprise_ready: bool = False,
) -> dict[str, Any]:
    registry = registry or {}
    policy = policy or load_policy()
    prepared = prepare_design_tags(frame, registry) if not frame.empty else frame
    pair = next((item for item in period_pairs if item.get("comparison_status") == "comparable_window"), None)
    if pair is None:
        pair = next(
            (item for item in reversed(period_pairs) if ("01-12" in str(item.get("signature", "")) or "总" in str(item.get("signature", ""))) and item.get("comparison_status") != "non_comparable"),
            None,
        )
    if pair is None:
        pair = next((item for item in reversed(period_pairs) if item.get("comparison_status") not in {"non_comparable", "insufficient"}), None)
    if pair is None:
        return {"schema_version": "MDF-INSIGHT-EVIDENCE-1", "status": "insufficient_period_data", "facts": [], "candidates": [], "signals": [], "combinations": [], "period_warning": "月销字段不足以形成可比统计窗口，请补充数据或调整统计范围。", "signal_model": _signal_catalog(policy, combination_ready=False, market_ready=False, enterprise_ready=enterprise_ready)}

    product_key_field = next((field for field in ("ASIN", "asin", "父ASIN") if field in prepared.columns), None)
    candidates: list[dict[str, Any]] = []
    source_row_catalog: dict[str, dict[str, Any]] = {}
    combination_meta: list[dict[str, Any]] = []
    for combination in combinations:
        fields = list(combination.get("fields", []))
        if len(fields) < 2:
            continue
        buckets: dict[tuple[str, ...], dict[str, Any]] = {}
        for row_index, source_row in prepared.iterrows():
            values = [display_value(field, source_row.get(field), registry) for field in fields]
            if any(value is None for value in values):
                continue
            key = tuple(str(value) for value in values)
            bucket = buckets.setdefault(key, {"product_keys": set(), "source_rows": [], "left_units": 0.0, "right_units": 0.0, "left_revenue": 0.0, "right_revenue": 0.0, "left_units_n": 0, "right_units_n": 0, "left_revenue_n": 0, "right_revenue_n": 0})
            raw_product_key = source_row.get(product_key_field) if product_key_field else row_index
            product_key = str(raw_product_key).strip() if raw_product_key is not None and not pd.isna(raw_product_key) else f"row-{row_index}"
            bucket["product_keys"].add(product_key)
            bucket["source_rows"].append({"row_index": int(row_index), "product_key": product_key})
            for side in ("left", "right"):
                metrics = _period_metrics(source_row, pair, side)
                for metric_key, target in (("销量", f"{side}_units"), ("销售额", f"{side}_revenue")):
                    if metrics[metric_key] is not None:
                        bucket[target] += float(metrics[metric_key])
                        bucket[f"{target}_n"] += 1
        ordered = sorted(buckets.items(), key=lambda item: (item[1]["right_revenue"], item[1]["right_units"]), reverse=True)
        max_rows = int(combination.get("max_rows", policy.get("candidate", {}).get("max_rows", 0)))
        if max_rows <= 0:
            continue
        combination_meta.append({"id": combination.get("id"), "label": combination.get("label"), "fields": fields, "candidate_count": min(len(ordered), max_rows)})
        for values, bucket in ordered[:max_rows]:
            metrics = _candidate_metrics(bucket)
            if not metrics.get("款数"):
                continue
            fact_id = stable_id("combo", {"combination": combination.get("id") or combination.get("label"), "values": values, "period": pair.get("signature"), "left_year": pair.get("left_year"), "right_year": pair.get("right_year")})
            row_refs = [stable_id("source-row", ref) for ref in bucket["source_rows"]]
            for ref, source in zip(row_refs, bucket["source_rows"]):
                source_row_catalog[ref] = source
            candidate = {
                "fact_id": fact_id,
                "candidate_type": "same_record_combination",
                "combination": {"id": combination.get("id"), "label": combination.get("label"), "fields": fields, "values": list(values)},
                "period": {"signature": pair.get("signature"), "left": pair.get("left_year"), "right": pair.get("right_year")},
                "metrics": metrics,
                "evidence_refs": row_refs,
                "source_row_count": len(row_refs),
            }
            candidates.append(candidate)

    signals = _signal_candidates(candidates, policy)
    facts = [{"fact_id": ref, "kind": "source_row", "source_row": source} for ref, source in sorted(source_row_catalog.items())]
    # Keep source-row references compact and deterministic; candidate metrics are
    # the authoritative numeric facts exposed to the model.
    return {
        "schema_version": "MDF-INSIGHT-EVIDENCE-1",
        "status": "ready" if candidates else "no_same_record_combinations",
        "period": {"signature": pair.get("signature"), "left": pair.get("left_year"), "right": pair.get("right_year")},
        "combinations": combination_meta,
        "candidates": candidates,
        "signals": signals,
        "facts": facts,
        "policy_version": policy.get("schema_version"),
        "signal_model": _signal_catalog(policy, combination_ready=bool(candidates), market_ready=bool(period_pairs), enterprise_ready=enterprise_ready),
    }
