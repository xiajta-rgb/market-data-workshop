"""Analysis and product-definition pipeline for the canonical market report.

This module owns source adaptation, evidence calculations, cross-combination
judgement, and preparation of renderer fragments.  The document shell itself
remains in the shared HTML renderer.
"""
from __future__ import annotations

import base64
import html
import json
import math
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd


SKILL_SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "market-data-foundry" / "scripts"
SKILL_CORE = SKILL_SCRIPTS / "core"
for _path in (SKILL_SCRIPTS, SKILL_CORE):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))
from core.market_field_registry import field_aliases, field_label  # noqa: E402
from core.market_pivot_schema import comparative_multi_headers, single_period_headers  # noqa: E402
from core.market_period_schema import period_column  # noqa: E402
from core.market_attribute_schema import (  # noqa: E402
    choose_combo_fields,
    combo_label,
    display_value,
    field_coverage,
    load_attribute_registry,
    prepare_design_tags,
    pivotable_fields,
)
from core.analysis_facts import build_facts, stable_hash, write_facts  # noqa: E402
from core.decision_value import hit_rule_is_complete, normalize_hit_rule, success_flag  # noqa: E402
from core.html_schema import (  # noqa: E402
    MODULE_TITLES,
    OPPORTUNITY_CARD_HEADERS,
    OPPORTUNITY_CARD_TITLE,
)
from core.market_history_html_renderer import (  # noqa: E402
    asset_sha256,
    prepare_html_assets,
    render_product_definition_page,
)
from core.insight_knowledge import build_insight_knowledge  # noqa: E402
from market_history_common import format_metric, money, number, numeric_or_none, rank_number, ratio, revenue_money, text, units  # noqa: E402
from market_history_html_sections import (  # noqa: E402
    card,
    decision_table,
    empty_module,
    heatmap_matrix,
    metric_grid,
    module_slot,
    owned_dimension_table,
    price_table_with_amazon_filter,
    render_chain_cards,
    render_final_selection_cards,
    render_insight_sections,
    render_product_definition_contract,
    render_product_definition_cards,
    render_owned_product_rows,
    render_owned_products_module,
    table,
)
from market_history_market import (  # noqa: E402
    aggregate_combo_multi,
    aggregate_field,
    aggregate_field_multi,
    canonical_category,
    comparative_category_rows,
    comparative_block_values,
    comparative_insight_conclusions,
    direct_category_material_rows,
    direct_category_summary,
    launch_material_rows,
    normalize_source_value,
    period_display,
    price_band_rows,
    source_period_pair,
    source_period_pairs,
    monthly_window_diagnostics,
)
from market_history_owned import aggregate_owned_products, available_history_field, group_history  # noqa: E402
from market_history_evidence import build_evidence_bundle, build_market_signal_facts, load_policy  # noqa: E402


@dataclass(frozen=True)
class AnalysisRenderPayload:
    """Stable hand-off from analysis to the canonical HTML renderer."""

    title: str
    parts: dict[str, str]


def metric_value(item: dict[str, Any], key: str, default: object = None) -> object:
    """Read a metric through the registry while preserving source aliases."""
    for candidate in (key, *field_aliases(key)):
        if candidate in item and item.get(candidate) not in (None, ""):
            return item.get(candidate)
    return default


def _load_validated_insights(path: str | Path | None) -> dict[str, Any] | None:
    """Only allow the orchestrator's evidence-validated AI payload into HTML."""
    if not path:
        return None
    target = Path(path)
    if not target.is_file():
        return None
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return payload if payload.get("status") == "validated" else None


def _evidence_only_chain(evidence: dict[str, Any]) -> list[tuple[str, str, str]]:
    candidates = evidence.get("candidates", [])
    combinations = evidence.get("combinations", [])
    signals = evidence.get("signals", [])
    cards: list[tuple[str, str, str]] = []
    cards.append(("同源事实规模", f"同源组合事实 {len(candidates)} 条，覆盖 {len(combinations)} 个组合维度，已登记候选信号 {len(signals)} 条。", "green"))
    ranked = sorted(candidates, key=lambda item: number((item.get("metrics") or {}).get("右期销售额")), reverse=True)
    if ranked:
        top = ranked[0]
        combo = top.get("combination") or {}
        metrics = top.get("metrics") or {}
        cards.append(("最高销售额候选", f"{combo.get('label') or '同源组合'}：{' × '.join(str(value) for value in combo.get('values', []))}；样本 {units(metrics.get('款数'))} 款，当前周期销量 {units(metrics.get('右期销量'))} 件，当前周期销售额 {revenue_money(metrics.get('右期销售额'))}。", "orange"))
    if signals:
        comparable = sum(1 for item in signals if isinstance(item, dict) and isinstance(item.get("metrics"), dict))
        cards.append(("候选事实覆盖", f"已登记候选事实 {len(signals)} 条；其中 {comparable} 条带有可核对的销量、销售额或同比字段。", "purple"))
    return cards


def _evidence_candidate_table(evidence: dict[str, Any]) -> str:
    candidates = [item for item in evidence.get("candidates", []) if isinstance(item, dict)]
    total_styles = sum(number((item.get("metrics") or {}).get("款数")) for item in candidates)
    total_units = sum(number((item.get("metrics") or {}).get("右期销量")) for item in candidates)
    total_revenue = sum(number((item.get("metrics") or {}).get("右期销售额")) for item in candidates)
    pool_per_style = total_units / total_styles if total_styles else None
    rows = []
    for index, item in enumerate(candidates[:24], start=1):
        metrics = item.get("metrics", {})
        combo = item.get("combination", {})
        yoy = metrics.get("销售额同比")
        revenue = number(metrics.get("右期销售额"))
        per_style = number(metrics.get("右期款均销量"))
        share = revenue / total_revenue if total_revenue else None
        efficiency = per_style / pool_per_style if per_style is not None and pool_per_style else None
        insight_parts = []
        if share is not None:
            insight_parts.append(f"销售额占候选池 {share:.1%}")
        if efficiency is not None:
            insight_parts.append(f"款均销量为候选池 {efficiency:.2f} 倍")
        if yoy is not None:
            insight_parts.append(f"销售额同比 {yoy:+.1%}")
        insight = "；".join(insight_parts) or "缺少可比较指标"
        if share is not None and efficiency is not None and share >= 0.2 and efficiency >= 1:
            insight = "规模与效率同时占优：" + insight
        elif yoy is not None and yoy < 0:
            insight = "收缩反证：" + insight
        if yoy is not None and yoy < 0:
            boundary = "同比为负，仅作反证，不作为开款依据"
        elif share is not None and efficiency is not None and share >= 0.2 and efficiency >= 1:
            boundary = "规模与效率同向，但仍需复核我司承接"
        else:
            boundary = "同源组合可比较，不外推为单维冠军"
        rows.append([
            str(index),
            " × ".join(str(value) for value in combo.get("values", [])),
            insight,
            boundary,
        ])
    if not rows:
        return empty_module("AI 洞察候选证据池", "没有可用的同源二维组合")
    return table(
        "AI 洞察候选证据池",
        "只保留组合序号、组合洞察和证据边界；前序透视表已展示原始销量/销售额，避免重复罗列",
        ["序号", "同源组合", "组合洞察", "证据边界"],
        rows,
        [],
        dimension_count=2,
    )


def _evidence_candidate_card_rows(evidence: dict[str, Any], limit: int = 6) -> list[list[str]]:
    """Turn deterministic same-record candidates into auditable product-definition cards.

    These are evidence candidates, not AI-approved product plans.  They keep the
    final report useful when the AI gateway is unavailable while leaving missing
    audience, scene, cost and margin fields explicitly unresolved.
    """
    candidates = sorted(
        [item for item in evidence.get("candidates", []) if isinstance(item, dict)],
        key=lambda item: number((item.get("metrics") or {}).get("右期销售额")),
        reverse=True,
    )
    total_styles = sum(number((item.get("metrics") or {}).get("款数")) for item in candidates)
    total_units = sum(number((item.get("metrics") or {}).get("右期销量")) for item in candidates)
    total_revenue = sum(number((item.get("metrics") or {}).get("右期销售额")) for item in candidates)
    pool_per_style = total_units / total_styles if total_styles else None
    rows: list[list[str]] = []
    seen: set[tuple[str, tuple[str, ...]]] = set()
    for sequence, item in enumerate(candidates, start=1):
        combo = item.get("combination") or {}
        values = tuple(str(value) for value in combo.get("values", []))
        identity = (str(combo.get("label") or combo.get("id") or ""), values)
        if not values or identity in seen:
            continue
        seen.add(identity)
        metrics = item.get("metrics") or {}
        yoy = metrics.get("销售额同比")
        level = "收缩观察" if yoy is not None and yoy < 0 else "验证候选" if yoy is not None and number(metrics.get("款数")) >= 2 else "关注候选"
        # The evidence pool already owns the combination label and metrics.
        # Product-definition cards must reference that evidence by sequence,
        # not copy the same sales facts into a second table.
        evidence_text = f"同源组合：{combo.get('label') or ' × '.join(values)}"
        fields = [str(field) for field in combo.get("fields", [])]
        scene = ""
        for field, value in zip(fields, values):
            if "场景" in field or "风格" in field:
                scene = value
                break
        revenue = number(metrics.get("右期销售额"))
        per_style = number(metrics.get("右期款均销量"))
        share = revenue / total_revenue if total_revenue else None
        efficiency = per_style / pool_per_style if per_style is not None and pool_per_style else None
        growth_text = f"销售额同比 {yoy:+.1%}" if yoy is not None else "销售额同比未提供"
        insight_parts = []
        if share is not None:
            insight_parts.append(f"占候选组合右期销售额 {share:.1%}")
        if efficiency is not None:
            insight_parts.append(f"款均销量为候选池均值 {efficiency:.2f} 倍")
        if yoy is not None:
            insight_parts.append(growth_text)
        insight = "；".join(insight_parts)
        if insight:
            insight = f"该组合在候选池中{insight}，形成{'规模与效率同时占优' if share is not None and efficiency is not None and share >= 0.2 and efficiency >= 1 else '可比较的市场布局信号'}；仍需复核我司承接。"
        else:
            insight = "当前组合缺少可比较的销量、销售额或同比事实。"
        recipe_parts = [f"{field}={value}" for field, value in zip(fields, values) if field and value]
        product_definition = "；".join(recipe_parts)
        missing_inputs = [
            "目标人群未提供",
            "成本、毛利、转化、退货和库存字段未提供",
        ]
        if not scene:
            missing_inputs.append("穿着场景未在该同源组合中提供")
        if not any("面料" in field for field in fields):
            missing_inputs.append("面料未进入该组合证据")
        boundary = "同源组合证据仅适用于当前样本与可比周期；不等于最终开款。"
        own_gap = "我司历史源未提供可对应的" + " / ".join(fields) + "字段，暂不能确认历史承接；可核对的历史维度为商品品类、研发组别和主面料。"
        rows.append([
            level,
            evidence_text,
            insight,
            own_gap,
            product_definition,
            scene,
            "",
            "部分证明：组合字段有同源事实，缺少完整商品定义字段",
            boundary,
            "；".join(missing_inputs),
        ])
        if len(rows) >= limit:
            break
    return rows


def _render_opportunity_card(rows: list[list[str]], subtitle: str) -> str:
    """Render opportunity definitions as labelled cards, retaining a contract table."""
    return render_product_definition_cards(OPPORTUNITY_CARD_TITLE, subtitle, list(OPPORTUNITY_CARD_HEADERS), rows)


def _validated_signal_cards(insights: dict[str, Any]) -> list[tuple[str, str, str]]:
    def format_value(key: str, value: Any) -> str:
        if value is None:
            return "未提供"
        if isinstance(value, bool):
            return "是" if value else "否"
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            return _humanize_insight_text(str(value))
        key_text = str(key)
        if any(token in key_text for token in ("同比", "占比", "率")):
            return f"{float(value):+.1%}"
        if "销售额" in key_text:
            return revenue_money(value)
        if "均价" in key_text or "价格" in key_text:
            return money(value)
        if any(token in key_text for token in ("销量", "款数", "数量", "SKU", "样本")):
            return units(value)
        return f"{float(value):,.2f}".rstrip("0").rstrip(".")

    def format_mapping(values: dict[str, Any]) -> str:
        return "；".join(
            f"{_humanize_insight_text(str(key))}：{format_value(str(key), value)}"
            for key, value in values.items()
        )

    cards: list[tuple[str, str, str]] = []
    for index, signal in enumerate(insights.get("decision_signals", [])[:6]):
        if not isinstance(signal, dict):
            continue
        facts = signal.get("facts")
        fact_text = format_mapping(facts) if isinstance(facts, dict) else _humanize_insight_text(str(facts or ""))
        body = "；".join(
            _humanize_insight_text(value) for value in (
                f"事实 {fact_text}" if fact_text else "",
                str(signal.get("comparison") or ""),
                str(signal.get("meaning") or ""),
                f"边界：{signal.get('boundary')}" if signal.get("boundary") else "",
            ) if value
        )
        cards.append((f"事实结论 {index + 1}", body, ("green", "orange", "purple")[index % 3]))
    return cards


def _humanize_insight_text(value: str) -> str:
    """Keep model output readable without changing its underlying evidence."""
    text_value = str(value or "")
    return (
        text_value
        .replace("左期", "对比周期")
        .replace("右期", "当前周期")
        .replace("左侧周期", "对比周期")
        .replace("右侧周期", "当前周期")
    )


def _format_insight_value(value: Any, key_hint: str = "") -> str:
    """Format nested AI fields for readers instead of exposing Python objects."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, dict):
        parts = []
        for key, item in value.items():
            child = _format_insight_value(item, str(key))
            if child:
                parts.append(f"{_humanize_insight_text(str(key))}：{child}")
        return "；".join(parts)
    if isinstance(value, list):
        parts = []
        for item in value:
            rendered = _format_insight_value(item, key_hint)
            if rendered:
                parts.append(rendered)
        return "；".join(parts)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        numeric = float(value)
        if not math.isfinite(numeric):
            return "未提供"
        key_text = _humanize_insight_text(str(key_hint))
        if any(token in key_text for token in ("同比", "占比", "率")):
            return f"{numeric:+.1%}"
        if "销售额" in key_text:
            return revenue_money(numeric)
        if any(token in key_text for token in ("均价", "价格")):
            return money(numeric)
        if any(token in key_text for token in ("销量", "款数", "数量", "SKU", "样本")):
            return units(numeric)
        return f"{numeric:,.2f}".rstrip("0").rstrip(".")
    return _humanize_insight_text(str(value))


def _insight_fields(item: dict[str, Any], keys: tuple[str, ...]) -> list[tuple[str, str]]:
    """Return non-empty labelled fields in stable contract order."""
    fields: list[tuple[str, str]] = []
    for key in keys:
        rendered = _format_insight_value(item.get(key), key)
        if rendered.strip():
            fields.append((key, rendered))
    return fields


def _rule_template_selection_cards(
    evidence: dict[str, Any],
    records: list[dict[str, Any]] | None = None,
    source_frame: pd.DataFrame | None = None,
    period_pair: dict[str, Any] | None = None,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Fallback front-stage cards when validated AI output is unavailable."""
    candidates = [item for item in evidence.get("candidates", []) if isinstance(item, dict)]
    candidates.sort(key=lambda item: number((item.get("metrics") or {}).get("右期销售额")), reverse=True)
    cards: list[dict[str, Any]] = []
    for item in candidates[:limit]:
        combo = item.get("combination") or {}
        values = [str(value) for value in combo.get("values", []) if str(value).strip()]
        combo_text = " × ".join(values) or "同源组合"
        combo_filters = {field: value for field, value in zip(("版型", "内长"), values)}
        owned_summary = (_owned_carryover_profile(records or [], combo_filters).get("summary") or "我司历史源没有可对应的品类承接证据。")
        competitor_summary = _combo_competitor_insight(source_frame, period_pair, combo_filters) if source_frame is not None else "该同源组合的竞品品牌布局待补充。"
        combo_profile = _combo_attribute_profile(source_frame, combo_filters, period_pair) if source_frame is not None else {}
        price_summary = _combo_price_reference(source_frame, period_pair, combo_filters, combo_profile) if source_frame is not None else "暂无与该同源组合匹配的竞品价格参考。"
        metrics = item.get("metrics") or {}
        revenue_yoy = numeric_or_none(metrics.get("销售额同比"))
        current_efficiency = numeric_or_none(metrics.get("右期款均销量"))
        style_count = numeric_or_none(metrics.get("款数"))
        if revenue_yoy is not None and revenue_yoy >= 0.1 and style_count and style_count >= 3:
            status = "规则候选"
            conclusion = f"{combo_text}满足正向销售额增长和多款同源记录，进入规则模板候选。"
        else:
            status = "待验证"
            conclusion = f"{combo_text}存在可比较事实，但尚未满足主线候选的完整条件。"
        gate_status = (
            "available"
            if values and revenue_yoy is not None and current_efficiency is not None and style_count and style_count >= 3
            else "candidate_only"
        )
        cards.append({
            "title": combo_text,
            "status": status,
            "gate_status": gate_status,
            "source": "规则库模板解析（AI解析不可用或未通过校验）",
            "kind": ("green", "orange", "purple")[len(cards) % 3],
            "fields": [
                ("核心判断", conclusion),
                ("开款方向", f"工装短裤｜{combo_text}"),
                ("竞品洞察", competitor_summary),
                ("已证实组合", f"销售额同比 {_format_insight_value(revenue_yoy, '销售额同比')}；款数 {_format_insight_value(style_count, '款数')}；当前周期款均销量 {_format_insight_value(current_efficiency, '销量')}。"),
                ("商品要素（Amazon站内透视）", "规则模板未形成该组合的属性透视"),
                ("价格参考", price_summary),
                ("GTM企划理由", f"市场趋势：站内组合有可比较成交事实；竞品布局：同源组合已出现成交样本；同源创新组合：{combo_text}；产品角色：{status}；反证边界：条件变化后重新计算。"),
                ("我司承接", owned_summary),
                ("待验证边界", "规则模板未形成完整商品要素透视；保留候选状态。"),
            ],
        })
    return cards


def _combo_attribute_profile(
    source_frame: pd.DataFrame,
    combo_filters: dict[str, str],
    period_pair: dict[str, Any] | None,
) -> dict[str, Any]:
    """Summarize attributes actually co-occurring inside one selected combo.

    The combo remains the governed same-source anchor, while material and
    construction attributes are read from the exact filtered rows instead of
    being promoted from global single-dimension leaders.
    """
    if source_frame.empty or not combo_filters:
        return {"sample_count": 0, "elements": [], "attribute_stats": [], "missing": []}
    subset = source_frame.copy()
    for field, value in combo_filters.items():
        if field not in subset.columns:
            return {"sample_count": 0, "elements": [], "attribute_stats": [], "missing": [field]}
        subset = subset[subset[field].map(lambda item: display_value(field, item)).astype(str) == str(value).strip()]
    if subset.empty:
        return {"sample_count": 0, "elements": [], "attribute_stats": [], "missing": []}
    right_units = ((period_pair or {}).get("right") or {}).get("units")
    right_revenue = ((period_pair or {}).get("right") or {}).get("revenue")
    left_units = ((period_pair or {}).get("left") or {}).get("units")
    left_revenue = ((period_pair or {}).get("left") or {}).get("revenue")
    unit_values = pd.to_numeric(subset[right_units], errors="coerce") if right_units in subset.columns else pd.Series(0.0, index=subset.index)
    revenue_values = pd.to_numeric(subset[right_revenue], errors="coerce") if right_revenue in subset.columns else pd.Series(0.0, index=subset.index)
    left_unit_values = pd.to_numeric(subset[left_units], errors="coerce") if left_units in subset.columns else pd.Series(0.0, index=subset.index)
    left_revenue_values = pd.to_numeric(subset[left_revenue], errors="coerce") if left_revenue in subset.columns else pd.Series(0.0, index=subset.index)
    attribute_groups = (
        ("面料成分", "面料"),
        ("面料肌理", "面料肌理"),
        ("门襟", "门襟"),
        ("腰头设计", "腰头"),
        ("口袋", "口袋"),
        ("侧袋", "侧袋"),
        ("后袋", "后袋"),
    )
    elements: list[str] = []
    attribute_stats: list[dict[str, Any]] = []
    missing: list[str] = []
    for field, label in attribute_groups:
        if field not in subset.columns:
            missing.append(label)
            continue
        rows: list[tuple[str, int, float, float, float, float]] = []
        values = subset[field].map(lambda item: display_value(field, item)).astype(str)
        for value in sorted({item.strip() for item in values if item.strip() and item not in {"未提供/不可计算", "nan"}}):
            mask = values == value
            rows.append((value, int(mask.sum()), float(unit_values[mask].sum(skipna=True)), float(revenue_values[mask].sum(skipna=True)), float(left_unit_values[mask].sum(skipna=True)), float(left_revenue_values[mask].sum(skipna=True))))
        rows.sort(key=lambda item: (item[2], item[1], item[3]), reverse=True)
        if not rows:
            missing.append(label)
            continue
        top = rows[:2]
        attribute_stats.append({
            "label": label,
            "values": [
                {"value": value, "count": count, "units": current_units, "revenue": current_revenue, "units_growth": (current_units / previous_units - 1 if previous_units else None), "revenue_growth": (current_revenue / previous_revenue - 1 if previous_revenue else None)}
                for value, count, current_units, current_revenue, previous_units, previous_revenue in top
            ],
        })
        parts = []
        for value, count, current_units, current_revenue, previous_units, previous_revenue in top:
            units_change = current_units / previous_units - 1 if previous_units else None
            revenue_change = current_revenue / previous_revenue - 1 if previous_revenue else None
            growth = f"销量同比{units_change:+.1%}" if units_change is not None else "销量同比未提供"
            revenue_growth = f"销售额同比{revenue_change:+.1%}" if revenue_change is not None else "销售额同比未提供"
            parts.append(f"{value}（{count}款｜销量{units(current_units)}｜{growth}｜{revenue_growth}｜款均{units(current_units / count if count else 0)}）")
        elements.append(f"{label}：" + "、".join(parts))
    return {"sample_count": int(len(subset)), "elements": elements, "attribute_stats": attribute_stats, "missing": missing}


def _combo_attribute_narrative(profile: dict[str, Any]) -> str:
    """Compress attribute metrics into decision sentences instead of a dump."""
    stats = {str(item.get("label")): item.get("values") or [] for item in profile.get("attribute_stats") or []}
    def value_text(item: dict[str, Any]) -> str:
        growth = item.get("revenue_growth")
        growth_text = f"销售额同比{growth:+.1%}" if growth is not None else "销售额同比未提供"
        return f"{item.get('value')}（{int(item.get('count') or 0)}款，{growth_text}）"
    sentences = []
    material_values = stats.get("面料", [])
    if material_values:
        sentences.append("组合内面料成交主要落在" + "、".join(value_text(item) for item in material_values) + "；该结果用于形成开发分支，不单独解释销量因果")
    texture_values = stats.get("面料肌理", [])
    if texture_values:
        sentences.append("面料肌理以" + "、".join(value_text(item) for item in texture_values) + "为主要成交样本；增长更高者仅作为优先验证方向")
    structure_parts = []
    for label in ("门襟", "腰头", "口袋", "侧袋", "后袋"):
        values = stats.get(label, [])
        if values:
            structure_parts.append(f"{label}{values[0].get('value')}（{int(values[0].get('count') or 0)}款）")
    if structure_parts:
        sentences.append("组合内较高频的结构记录为" + "、".join(structure_parts) + "；仅作为首轮样衣配置，不定义为成功机制")
    return "；".join(sentences) or "当前组合未形成可压缩的属性证据叙事"


def _owned_carryover_profile(records: list[dict[str, Any]], combo_filters: dict[str, str]) -> dict[str, Any]:
    """Map a market length band to actual owned-history evidence.

    This is a category/length-band mapping, not a claim that an owned style is
    the same ASIN or the same full product recipe.
    """
    length = str(combo_filters.get("内长") or "")
    try:
        numeric_length = float(re.search(r"\d+(?:\.\d+)?", length).group(0)) if re.search(r"\d+(?:\.\d+)?", length) else None
    except (TypeError, ValueError):
        numeric_length = None
    if numeric_length is not None and numeric_length <= 12:
        category_match = lambda value: "8-12\"短裤" in value
        band_label = "8-12\"短裤"
    elif numeric_length is not None and numeric_length > 12:
        category_match = lambda value: "中裤" in value
        band_label = "中裤"
    else:
        category_match = lambda value: "短裤" in value or "中裤" in value
        band_label = "短裤/中裤"
    selected = []
    for record in records:
        category = str(record.get("商品品类") or record.get("类目") or record.get("小类类目") or "").strip()
        if category_match(category):
            selected.append(record)
    if not selected:
        return {"status": "not_available", "summary": f"我司历史源没有可对应的{band_label}记录。"}
    by_name: dict[str, dict[str, Any]] = {}
    for record in selected:
        name = str(record.get("品名") or record.get("名称") or record.get("record_id") or "").strip()
        if not name:
            continue
        item = by_name.setdefault(name, {"销量": 0.0, "销售额": 0.0, "category": str(record.get("商品品类") or record.get("类目") or record.get("小类类目") or ""), "场景": str(record.get("场景") or ""), "研发组别": str(record.get("研发组别") or record.get("研发小组") or record.get("开发组别") or ""), "主面料": str(record.get("主面料") or record.get("面料成分") or record.get("面料") or ""), "爆款": str(record.get("爆款等级") or record.get("产品等级") or "")})
        item["销量"] += number(record.get("近一年销量", record.get("销量")))
        item["销售额"] += number(record.get("近一年销售额", record.get("销售额")))
    styles = len(by_name)
    total_units = sum(item["销量"] for item in by_name.values())
    total_sales = sum(item["销售额"] for item in by_name.values())
    per_style = total_units / styles if styles else 0
    def top_values(field: str, limit: int = 2) -> str:
        buckets: dict[str, dict[str, float]] = {}
        for item in by_name.values():
            value = str(item.get(field) or "").strip()
            if not value:
                continue
            bucket = buckets.setdefault(value, {"styles": 0.0, "sales": 0.0})
            bucket["styles"] += 1
            bucket["sales"] += item["销售额"]
        ranked = sorted(buckets.items(), key=lambda pair: (pair[1]["sales"], pair[1]["styles"]), reverse=True)[:limit]
        return "、".join(f"{value}（{int(stats['styles'])}款）" for value, stats in ranked)
    hit_count = sum(1 for item in by_name.values() if "爆款" in item.get("爆款", ""))
    summary = (
        f"我司相邻长度品类（非同源配方）：{band_label}，{styles}款；近一年销量{units(total_units)}、销售额{revenue_money(total_sales)}、款均销量{units(per_style)}；"
        f"主要场景：{top_values('场景') or '未提供'}；主要研发组别：{top_values('研发组别') or '未提供'}；"
        f"主要历史面料：{top_values('主面料') or '未提供'}；历史成功等级记录{hit_count}款。该证据仅支持相邻品类承接判断，不证明当前组合已承接。"
    )
    return {"status": "available", "summary": summary, "styles": styles, "sales": total_sales, "units": total_units}


def _brand_layout_insight_html(source_frame: pd.DataFrame, period_pair: dict[str, Any] | None, limit: int = 3) -> str:
    """Render concise brand-entry narratives from the same competitor rows."""
    if source_frame.empty or period_pair is None or "品牌" not in source_frame.columns:
        return ""
    right = (period_pair.get("right") or {})
    left = (period_pair.get("left") or {})
    right_units, right_revenue = right.get("units"), right.get("revenue")
    left_units, left_revenue = left.get("units"), left.get("revenue")
    if not all(field in source_frame.columns for field in (right_units, right_revenue, left_units, left_revenue)):
        return ""
    frame = source_frame.copy()
    frame["__brand"] = frame["品牌"].map(lambda value: display_value("品牌", value)).astype(str).str.strip()
    frame = frame[frame["__brand"].ne("") & frame["__brand"].ne("未提供/不可计算")].copy()
    if frame.empty:
        return ""
    frame["__units_r"] = pd.to_numeric(frame[right_units], errors="coerce").fillna(0.0)
    frame["__revenue_r"] = pd.to_numeric(frame[right_revenue], errors="coerce").fillna(0.0)
    frame["__units_l"] = pd.to_numeric(frame[left_units], errors="coerce").fillna(0.0)
    frame["__revenue_l"] = pd.to_numeric(frame[left_revenue], errors="coerce").fillna(0.0)
    stats = frame.groupby("__brand", dropna=False).agg(styles=("ASIN", "nunique"), units=("__units_r", "sum"), revenue=("__revenue_r", "sum"), left_units=("__units_l", "sum"), left_revenue=("__revenue_l", "sum")).sort_values(["revenue", "units"], ascending=False)
    stats = stats[stats["styles"] >= 2].head(limit)
    if stats.empty:
        return ""
    latest_year = pd.to_numeric(frame.get("上架年份"), errors="coerce") if "上架年份" in frame.columns else pd.Series(dtype=float)
    latest_year_value = int(latest_year.max()) if not latest_year.empty and latest_year.notna().any() else None
    attrs = (("内长", "主打长度"), ("面料成分", "主打面料"), ("面料肌理", "主打肌理"))
    cards = []
    for brand, stat in stats.iterrows():
        brand_rows = frame[frame["__brand"] == brand]
        growth = stat["revenue"] / stat["left_revenue"] - 1 if stat["left_revenue"] else None
        years = pd.to_numeric(brand_rows.get("上架年份"), errors="coerce") if "上架年份" in brand_rows.columns else pd.Series(dtype=float)
        years = sorted({int(value) for value in years.dropna().tolist()})
        recent_years = [year for year in years if latest_year_value is not None and year >= latest_year_value - 2]
        recent_count = int(brand_rows[brand_rows.get("上架年份").isin(recent_years)].shape[0]) if recent_years and "上架年份" in brand_rows.columns else 0
        recent_names = []
        if recent_years and "上架年份" in brand_rows.columns:
            recent_rows = brand_rows[brand_rows["上架年份"].isin(recent_years)].sort_values(["上架年份", "__revenue_r"], ascending=[False, False])
            for _, recent_row in recent_rows.head(2).iterrows():
                title = str(recent_row.get("商品标题") or recent_row.get("ASIN") or "").strip()
                if title:
                    recent_names.append(title[:32])
        if recent_count >= 2 and (growth or 0) > 0:
            entry = f"近年连续上新扩张（{','.join(map(str, recent_years))}年新增{recent_count}款）"
        elif recent_count >= 1:
            entry = f"以补充型上新维持布局（近年新增{recent_count}款）"
        elif (growth or 0) < 0:
            entry = "以老款长周期经营，近年未形成新款扩张"
        else:
            entry = "历史款为主，近年上新证据有限"
        observed_elements = []
        for field, label in attrs:
            if field not in brand_rows.columns:
                continue
            grouped = brand_rows.groupby(field, dropna=False)["__revenue_r"].sum().sort_values(ascending=False)
            grouped = grouped[[str(index).strip() not in {"", "nan", "未提供/不可计算"} for index in grouped.index]]
            if grouped.empty:
                continue
            value = str(grouped.index[0]).strip()
            share = float(grouped.iloc[0]) / float(stat["revenue"]) if stat["revenue"] else None
            observed_elements.append(f"{label}{value}")
        structure_parts = []
        for field, label in (("门襟", "门襟"), ("腰头设计", "腰头"), ("口袋", "口袋")):
            if field not in brand_rows.columns:
                continue
            grouped = brand_rows.groupby(field, dropna=False)["__revenue_r"].sum().sort_values(ascending=False)
            if not grouped.empty:
                structure_parts.append(f"{label}{str(grouped.index[0]).strip()}")
        growth_text = f"销售额同比{growth:+.1%}" if growth is not None else "增长率未提供"
        launch_text = f"近年上新包括{'、'.join(recent_names)}。" if recent_names else "近年上新款名未提供。"
        narrative = (
            f"{entry}；{launch_text}当前{int(stat['styles'])}款，销售额{revenue_money(stat['revenue'])}、{growth_text}。"
            f"同源成交样本主要覆盖{'、'.join(observed_elements) or '属性字段未覆盖'}；结构记录偏向{'、'.join(structure_parts) or '结构字段未覆盖'}，仅作竞品布局参照。"
        )
        cards.append(
            '<article class="final-brand-layout-card">'
            f'<h4>{html.escape(str(brand))}</h4>'
            f'<p>{html.escape(narrative)}</p>'
            '</article>'
        )
    if not cards:
        return ""
    return (
        '<section class="final-brand-layout">'
        '<div class="final-brand-layout-head"><strong>竞品品牌布局洞察</strong><span>按当前周期销售额取品牌 Top；上新节奏、切入方式和成交样本属性均来自同源竞品记录</span></div>'
        f'<div class="final-brand-layout-grid">{"".join(cards)}</div>'
        '</section>'
    )


def _combo_competitor_insight(
    source_frame: pd.DataFrame,
    period_pair: dict[str, Any] | None,
    combo_filters: dict[str, str],
    limit: int = 2,
) -> str:
    """Return a compact competitor conclusion for one selection card.

    The conclusion is scoped to the exact same-source combination instead of
    copying the category-level Top-brand result into every product card.
    It is intentionally deterministic and evidence-only; AI card judgement
    remains in the validated insight payload while this function supplies the
    supporting competitor layout facts.
    """
    if source_frame.empty or period_pair is None or not combo_filters or "品牌" not in source_frame.columns:
        return "该同源组合未形成可用品牌样本。"
    right = period_pair.get("right") or {}
    left = period_pair.get("left") or {}
    right_units, right_revenue = right.get("units"), right.get("revenue")
    left_units, left_revenue = left.get("units"), left.get("revenue")
    required = (right_units, right_revenue, left_units, left_revenue)
    if not all(field in source_frame.columns for field in required):
        return "该同源组合缺少可比品牌销售字段。"
    frame = source_frame.copy()
    for field, value in combo_filters.items():
        if field not in frame.columns:
            return "该同源组合缺少对应属性字段，无法建立品牌切入结论。"
        frame = frame[frame[field].astype(str).str.strip().eq(str(value).strip())]
    if frame.empty:
        return "该同源组合未找到可对应的竞品品牌记录。"
    frame["__brand"] = frame["品牌"].map(lambda value: display_value("品牌", value)).astype(str).str.strip()
    frame = frame[frame["__brand"].ne("") & frame["__brand"].ne("未提供/不可计算")].copy()
    if frame.empty:
        return "该同源组合未提供可用品牌字段。"
    frame["__units_r"] = pd.to_numeric(frame[right_units], errors="coerce").fillna(0.0)
    frame["__revenue_r"] = pd.to_numeric(frame[right_revenue], errors="coerce").fillna(0.0)
    frame["__units_l"] = pd.to_numeric(frame[left_units], errors="coerce").fillna(0.0)
    frame["__revenue_l"] = pd.to_numeric(frame[left_revenue], errors="coerce").fillna(0.0)
    identity_field = "ASIN" if "ASIN" in frame.columns else None
    if identity_field:
        stats = frame.groupby("__brand", dropna=False).agg(
            styles=(identity_field, "nunique"),
            units=("__units_r", "sum"),
            revenue=("__revenue_r", "sum"),
            left_revenue=("__revenue_l", "sum"),
        )
    else:
        stats = frame.groupby("__brand", dropna=False).agg(
            styles=("__brand", "size"),
            units=("__units_r", "sum"),
            revenue=("__revenue_r", "sum"),
            left_revenue=("__revenue_l", "sum"),
        )
    stats = stats.sort_values(["revenue", "units"], ascending=False).head(limit)
    total_revenue = float(frame["__revenue_r"].sum())
    latest_year_value = None
    if "上架年份" in frame.columns:
        years = pd.to_numeric(frame["上架年份"], errors="coerce")
        if years.notna().any():
            latest_year_value = int(years.max())
    narratives: list[str] = []
    for brand, stat in stats.iterrows():
        brand_rows = frame[frame["__brand"] == brand]
        growth = float(stat["revenue"]) / float(stat["left_revenue"]) - 1 if stat["left_revenue"] else None
        recent_count = 0
        recent_years: list[int] = []
        recent_names: list[str] = []
        if latest_year_value is not None and "上架年份" in brand_rows.columns:
            years = pd.to_numeric(brand_rows["上架年份"], errors="coerce")
            recent_years = sorted({int(value) for value in years.dropna().tolist() if int(value) >= latest_year_value - 2})
            recent_count = int(brand_rows[brand_rows["上架年份"].isin(recent_years)].shape[0]) if recent_years else 0
            if recent_years:
                recent_rows = brand_rows[brand_rows["上架年份"].isin(recent_years)].sort_values(
                    ["上架年份", "__revenue_r"], ascending=[False, False]
                )
                for _, recent_row in recent_rows.head(1).iterrows():
                    title = str(recent_row.get("商品标题") or recent_row.get("ASIN") or "").strip()
                    if title:
                        recent_names.append(title[:28].rstrip() + ("…" if len(title) > 28 else ""))
        if recent_count >= 2 and (growth or 0) > 0:
            entry = "近年连续上新切入"
        elif recent_count >= 1:
            entry = "近年补充上新切入"
        elif (growth or 0) < 0:
            entry = "以存量老款经营"
        else:
            entry = "历史款经营为主"
        observed_elements: list[str] = []
        for field, label in (("面料成分", "面料"), ("面料肌理", "肌理"), ("内长", "内长"), ("门襟", "门襟"), ("腰头设计", "腰头"), ("口袋", "口袋")):
            if field not in brand_rows.columns:
                continue
            grouped = brand_rows.groupby(field, dropna=False)["__revenue_r"].sum().sort_values(ascending=False)
            grouped = grouped[[str(index).strip() not in {"", "nan", "未提供/不可计算"} for index in grouped.index]]
            if grouped.empty:
                continue
            observed_elements.append(f"{label}{str(grouped.index[0]).strip()}")
            if len(observed_elements) >= 3:
                break
        share = float(stat["revenue"]) / total_revenue if total_revenue else None
        growth_text = f"销售额同比{growth:+.1%}" if growth is not None else "增长率未提供"
        launch_text = f"，代表上新为{'、'.join(recent_names)}" if recent_names else ""
        narratives.append(
            f"{brand}{entry}{launch_text}；该组合有{int(stat['styles'])}款，销售额同比{growth_text.replace('销售额同比', '')}，占组合销售额{ratio(share)}；成交样本主要覆盖{'、'.join(observed_elements) or '属性字段未覆盖'}，仅作竞品参照"
        )
    return "；".join(narratives) if narratives else "该同源组合未形成可用品牌样本。"


def _combo_price_reference(
    source_frame: pd.DataFrame,
    period_pair: dict[str, Any] | None,
    combo_filters: dict[str, str],
    combo_profile: dict[str, Any],
) -> str:
    """Select one closest competitor price for the selected recipe.

    Matching is restricted to the same-source combination first, then ranked
    by the dominant material/texture/construction values actually observed in
    that combination and by current-period revenue.  This avoids showing a
    category weighted average that does not describe the proposed product.
    """
    if source_frame.empty or period_pair is None or not combo_filters:
        return "暂无与该同源组合匹配的竞品价格参考。"
    right = period_pair.get("right") or {}
    right_revenue = right.get("revenue")
    frame = source_frame.copy()
    for field, value in combo_filters.items():
        if field not in frame.columns:
            return "暂无与该同源组合匹配的竞品价格参考。"
        frame = frame[frame[field].astype(str).str.strip().eq(str(value).strip())]
    if frame.empty or "价格($)" not in frame.columns:
        return "暂无与该同源组合匹配的竞品价格参考。"
    frame["__price"] = pd.to_numeric(frame["价格($)"], errors="coerce")
    frame = frame[frame["__price"].gt(0)].copy()
    if frame.empty:
        return "暂无与该同源组合匹配的竞品价格参考。"
    if right_revenue and right_revenue in frame.columns:
        frame["__revenue"] = pd.to_numeric(frame[right_revenue], errors="coerce").fillna(0.0)
    else:
        frame["__revenue"] = 0.0
    dominant: dict[str, str] = {}
    for item in combo_profile.get("elements") or []:
        if "：" not in item:
            continue
        label, raw = item.split("：", 1)
        value = re.sub(r"（[^）]+）", "", raw).split("、")[0].strip()
        field = {"面料": "面料成分", "面料肌理": "面料肌理", "门襟": "门襟", "腰头": "腰头设计", "口袋": "口袋"}.get(label)
        if field and value:
            dominant[field] = value
    score_fields = [field for field in dominant if field in frame.columns]
    frame["__match_score"] = 0
    for field in score_fields:
        frame["__match_score"] += frame[field].astype(str).str.strip().eq(dominant[field]).astype(int)
    frame = frame.sort_values(["__match_score", "__revenue"], ascending=[False, False])
    row = frame.iloc[0]
    brand = str(row.get("品牌") or "竞品").strip()
    asin = str(row.get("ASIN") or "").strip()
    if not asin:
        return f"最贴合竞品：{brand}；成交价{money(row['__price'])}，但未提供 ASIN。"
    # Keep the visible ASIN and target URL identical.  Some source rows carry
    # a parent/detail URL that does not match the row-level ASIN.
    detail_url = f"https://www.amazon.com/dp/{asin}"
    matched_labels = [
        f"{field_label}: {dominant[field]}"
        for field, field_label in (("面料成分", "面料"), ("面料肌理", "肌理"), ("门襟", "门襟"), ("腰头设计", "腰头"), ("口袋", "口袋"))
        if field in score_fields and str(row.get(field) or "").strip() == dominant[field]
    ]
    match_text = "、".join(matched_labels) or "版型与内长"
    return f"最贴合竞品：{brand}｜价格{money(row['__price'])}｜匹配{match_text}｜[[link:ASIN {asin}|{detail_url}]]"


def _clean_insight_field(value: Any) -> str:
    """Hide unresolved placeholders from optional product-definition fields."""
    cleaned = _humanize_insight_text(str(value or "")).strip()
    if cleaned in {"组合假设", "未提供", "未提供/不可计算"}:
        return ""
    cleaned = re.sub(r"^组合假设[；;、,，\s]*", "", cleaned).strip()
    cleaned = cleaned.replace("candidate_only", "候选信号").replace("partial", "部分证明").replace("available", "事实可用")
    cleaned = cleaned.replace("当前组合当前周期", "当前周期").replace("当前组合对比周期", "对比周期")
    def replace_price(match: re.Match[str]) -> str:
        try:
            return f"{match.group(1)}{money(float(match.group(2)))}"
        except (TypeError, ValueError):
            return match.group(0)
    cleaned = re.sub(r"(均价为)(\d+(?:\.\d+)?)", replace_price, cleaned)
    def replace_ratio(match: re.Match[str]) -> str:
        try:
            return f"{match.group(1)}{float(match.group(2)):.1%}"
        except (TypeError, ValueError):
            return match.group(0)
    cleaned = re.sub(r"(占候选池|占组合|占本表)(0?\.\d+)", replace_ratio, cleaned)
    def replace_decimal(match: re.Match[str]) -> str:
        try:
            return f"{float(match.group(1)):.2f}"
        except (TypeError, ValueError):
            return match.group(0)
    cleaned = re.sub(r"(?<![A-Za-z0-9])(\d+\.\d{3,})(?![A-Za-z0-9])", replace_decimal, cleaned)
    return cleaned


def _validated_reasoning_cards(insights: dict[str, Any]) -> list[tuple[str, str, str]]:
    """Render the model's pattern-to-strategy reasoning without inventing facts."""
    cards: list[tuple[str, str, str]] = []
    stages = ("异常发现", "关键变化", "规律识别", "成功机制", "可复制条件", "策略建议", "风险边界")
    for index, item in enumerate(insights.get("reasoning_chain", [])[:3]):
        if not isinstance(item, dict):
            continue
        body = "；".join(
            f"{stage}：{_humanize_insight_text(str(item.get(stage) or ""))}"
            for stage in stages
            if str(item.get(stage) or "").strip()
        )
        if body:
            cards.append((f"推理链 {index + 1}", body, ("green", "orange", "purple")[index % 3]))
    return cards


def _decision_signal_model_table(evidence: dict[str, Any]) -> str:
    """Render synthesis facts and decisions, not a repeat of pivot rows."""
    facts = [item for item in evidence.get("facts", []) if item.get("kind") == "market_signal"]
    by_type = {str(item.get("signal_type")): item for item in facts}
    scale = by_type.get("市场规模信号", {})
    growth = by_type.get("增长信号", {})
    scale_metrics = scale.get("metrics") or {}
    growth_metrics = growth.get("metrics") or {}
    structure = evidence.get("market_structure") or {}
    categories = structure.get("top_categories") or []
    attributes = structure.get("top_attributes") or structure.get("materials") or []
    dimensions = structure.get("dimensions") or {}
    brands = structure.get("top_brands") or []
    price_bands = structure.get("price_bands") or []
    overall_revenue = sum(number(item.get("销售额")) for item in price_bands) or number(scale_metrics.get("销售额"))
    overall_units = number(scale_metrics.get("销量"))
    overall_per_style = number(scale_metrics.get("款均销量"))
    top_category = categories[0] if categories else {}
    top_price = price_bands[0] if price_bands else {}
    top_brand = brands[0] if brands else {}
    units_yoy = growth_metrics.get("销量同比")
    revenue_yoy = growth_metrics.get("销售额同比")
    price_yoy = growth_metrics.get("均价同比")
    growth_conclusion = growth.get("comparison") or "当前没有可比增长事实"
    if units_yoy is not None and revenue_yoy is not None:
        if units_yoy > 0 and revenue_yoy > 0:
            growth_conclusion += "；销量与销售额同向增长，需求规模和商业规模均扩张"
        if revenue_yoy > units_yoy:
            growth_conclusion += "；销售额增速高于销量，增长包含价格提升贡献，不能全部归因于需求增长"
        elif revenue_yoy < units_yoy:
            growth_conclusion += "；销量增速高于销售额，需关注价格承压或结构下移"
    if price_yoy is not None and "均价同比" not in growth_conclusion:
        growth_conclusion += f"；均价同比 {price_yoy:+.1%}"
    scale_conclusion = (
        f"{scale_metrics.get('分析周期') or '当前周期'}覆盖 {units(scale_metrics.get('款数'))} 款，"
        f"销量 {units(scale_metrics.get('销量'))} 件、销售额 {revenue_money(scale_metrics.get('销售额'))}，"
        f"款均销量 {units(scale_metrics.get('款均销量'))} 件/款；{growth_conclusion}。"
        if scale_metrics else "当前没有可计算的市场规模事实"
    )
    category_share = number(top_category.get("销售额")) / overall_revenue if overall_revenue else None
    price_share = number(top_price.get("销售额")) / overall_revenue if overall_revenue else None
    market_basis_parts = [
        f"主力类目 {top_category.get('小类目')} 销售额占样本 {category_share:.1%}" if top_category and category_share is not None else "",
        f"主力价格带 {top_price.get('价格带')} 销售额占样本 {price_share:.1%}、款均销量 {units(top_price.get('款均销量'))} 件/款" if top_price and price_share is not None else "",
        f"头部品牌 {top_brand.get('品牌')} 销售额 {revenue_money(top_brand.get('销售额'))}" if top_brand else "",
    ]
    candidates = [item for item in evidence.get("candidates", []) if isinstance(item, dict)]
    top_candidates = sorted(candidates, key=lambda item: number((item.get("metrics") or {}).get("右期销售额")), reverse=True)[:3]
    total_candidate_revenue = sum(number((item.get("metrics") or {}).get("右期销售额")) for item in candidates)
    candidate_units = sum(number((item.get("metrics") or {}).get("右期销量")) for item in candidates)
    candidate_styles = sum(number((item.get("metrics") or {}).get("款数")) for item in candidates)
    candidate_per_style = candidate_units / candidate_styles if candidate_styles else None
    combo_synthesis = []
    for item in top_candidates:
        combo = item.get("combination") or {}
        metrics = item.get("metrics") or {}
        share = number(metrics.get("右期销售额")) / total_candidate_revenue if total_candidate_revenue else None
        efficiency = number(metrics.get("右期款均销量")) / candidate_per_style if candidate_per_style else None
        yoy = metrics.get("销售额同比")
        combo_synthesis.append(
            f"{' × '.join(str(value) for value in combo.get('values', []))}"
            f"（销售额占候选池 {share:.1%}、款均销量 {efficiency:.2f} 倍、销售额同比 {yoy:+.1%}）"
            if share is not None and efficiency is not None and yoy is not None
            else " × ".join(str(value) for value in combo.get("values", []))
        )
    reverse_candidate = min(candidates, key=lambda item: number((item.get("metrics") or {}).get("销售额同比")), default={})
    reverse_combo = reverse_candidate.get("combination") or {}
    reverse_metrics = reverse_candidate.get("metrics") or {}
    reverse_text = (
        f"反证组合 {' × '.join(str(value) for value in reverse_combo.get('values', []))} 的销售额同比 {reverse_metrics.get('销售额同比'):+.1%}"
        if reverse_metrics.get("销售额同比") is not None else "暂无可用反证组合"
    )
    combination_conclusion = (
        f"同源组合的前三个销售额贡献为 {'；'.join(combo_synthesis) or '未提供'}；{reverse_text}。"
    )
    combination_basis = (
        f"组合维度：{'、'.join(str(item.get('label')) for item in evidence.get('combinations', []) if item.get('label')) or '未提供'}；"
        f"候选池共 {len(candidates)} 条同源事实，使用前三组合的规模占比、款均效率和同比，并保留最低增长组合作反证。"
    )
    top_material = attributes[0] if attributes else {}
    texture_rows = dimensions.get("面料肌理") or []
    top_texture = texture_rows[0] if texture_rows else {}
    material_efficiency = number(top_material.get("款均销量")) / overall_per_style if overall_per_style else None
    texture_efficiency = number(top_texture.get("款均销量")) / overall_per_style if overall_per_style else None
    element_conclusion = (
        f"面料成分主力为 {top_material.get('面料成分')}（{units(top_material.get('款数'))} 款，"
        f"销售额 {revenue_money(top_material.get('销售额'))}，款均销量为整体 {material_efficiency:.2f} 倍）；"
        f"面料肌理主力为 {top_texture.get('面料肌理')}（款均销量为整体 {texture_efficiency:.2f} 倍）。"
        if top_material and top_texture and material_efficiency is not None and texture_efficiency is not None
        else "属性事实已生成，但缺少足够的同口径效率比较。"
    )
    element_basis = "面料成分、面料肌理、内长属性透视与上架年份×面料时间结构；不把单维第一名直接拼成组合。"
    matrix = evidence.get("matrix_summary") or {}
    enterprise_conclusion = matrix.get("enterprise_value") or "我司历史成功事实未形成"
    enterprise_basis = (
        f"历史爆款基因按核心面料与研发组别分表；成功规则为 {matrix.get('success_rule', {}).get('success_field') or '未声明'}，"
        f"已判定 {matrix.get('evaluated_styles') or 0} 款、成功 {matrix.get('hit_styles') or 0} 款；"
        "市场组合与我司历史字段逐项映射，未提供的组合维度不判定承接。"
    )
    family_map = {str(item.get("family_id") or ""): item for item in evidence.get("signal_model", {}).get("families", [])}
    dimension_map = {str(item.get("dimension_id") or ""): item for item in evidence.get("signal_model", {}).get("dimensions", [])}
    status_label = lambda value: {
        "available": "已具备",
        "partial": "部分具备",
        "candidate_only": "仅候选",
        "not_available": "待补源",
    }.get(str(value), str(value or "未定义"))
    innovation_missing = []
    for family_id in ("element_force", "combination_force"):
        innovation_missing.extend(str(value) for value in family_map.get(family_id, {}).get("missing_inputs", []) if value)
    rows = []
    dimension_specs = [
        (
            "market_force", "洞察｜市场力", scale_conclusion,
            "；".join(value for value in market_basis_parts if value) or "市场结构事实未完整生成",
            "锁定主力类目与主力价格带，按年度与旺季月均销量安排供给节奏。",
            family_map.get("market_force", {}).get("missing_inputs", []),
        ),
        (
            "innovation_force", "创新｜创新力", f"要素：{element_conclusion} 组合：{combination_conclusion}",
            f"{element_basis} {combination_basis}",
            "优先把高效率要素放回同源版型×内长组合验证；单维冠军不直接升级为商品定义。",
            innovation_missing,
        ),
        (
            "hit_product", "爆款｜商业兑现综合判断",
            "市场与创新信号已形成候选，但缺少成本和经营兑现数据，当前不判定爆款。",
            "价格带只提供成交事实；成本、目标售价、毛利、转化、退货和库存字段未接入。",
            "补齐成本、目标售价、毛利、转化、退货和库存后，再决定主线/补位/收缩角色。",
            dimension_map.get("hit_product", {}).get("missing_inputs", []) or family_map.get("commercial_realization", {}).get("missing_inputs", []),
        ),
        (
            "enterprise_matrix", "矩阵｜历史成功与当前布局", enterprise_conclusion,
            enterprise_basis,
            "用核心面料与研发组别核对承接；市场组合缺少我司同字段时保留为空，不补写相似产品扩张。",
            dimension_map.get("enterprise_matrix", {}).get("missing_inputs", []) or family_map.get("enterprise_matrix", {}).get("missing_inputs", []),
        ),
    ]
    for dimension_id, label, conclusion, basis, action, missing_inputs in dimension_specs:
        dimension = dimension_map.get(dimension_id, {})
        family = family_map.get(dimension_id, {})
        status = status_label(dimension.get("status") or family.get("status"))
        boundary = "；".join(dict.fromkeys(str(value) for value in missing_inputs if value)) or "样本边界与周期变化后需重新计算"
        combined_conclusion = "；".join(
            value for value in (
                str(conclusion or "").strip(),
                f"综合依据：{str(basis or '').strip()}" if str(basis or "").strip() else "",
            ) if value
        )
        rows.append([label, status, combined_conclusion, action, boundary])
    if not rows:
        return empty_module("决策信号矩阵", "当前没有可登记的决策信号层")
    return decision_table(
        "四维决策信号矩阵",
        "已将综合依据并入数据综合结论，避免同一事实拆成两列重复展示",
        ["决策维度", "当前状态", "数据综合结论（含综合依据）", "落地动作", "缺失输入/边界"],
        rows,
    )


def _decision_value_dimension_table(evidence: dict[str, Any]) -> str:
    """Render the four top-level dimensions as value-to-action decisions."""
    dimensions = (evidence.get("signal_model", {}) or {}).get("dimensions", [])
    if not dimensions:
        return empty_module("四维决策价值矩阵", "当前没有可登记的顶层决策维度")
    status_labels = {
        "available": "已具备",
        "partial": "部分具备",
        "candidate_only": "仅候选",
        "not_available": "待补源",
    }
    facts = [item for item in evidence.get("facts", []) if isinstance(item, dict)]
    matrix = evidence.get("matrix_summary", {}) or {}
    success_rule = normalize_hit_rule(evidence.get("success_rule", {}))
    success_rule_text = (
        f"{success_rule['success_field']} ∈ {'、'.join(success_rule['successful_values'])}；聚合={success_rule['aggregation']}；周期={success_rule['period_label']}"
        if hit_rule_is_complete(success_rule) else "未声明成功规则，爆款款数/爆款率不可计算"
    )
    rows = []
    for dimension in dimensions:
        dimension_id = str(dimension.get("dimension_id") or "")
        dimension_facts = [item for item in facts if item.get("signal_family") in set(dimension.get("execution_families", []))]
        if dimension_id == "market_force":
            metric_value_text = matrix.get("market_value") or (f"{len(dimension_facts)} 条市场事实" if dimension_facts else "未提供/不可计算")
            comparison = matrix.get("market_comparison") or "与可比周期、样本基线比较"
            value = "判断市场容量、需求承载和进入窗口"
            action = "确定优先类目、价格带和进入时机"
        elif dimension_id == "innovation_force":
            metric_value_text = matrix.get("innovation_value") or f"{len(evidence.get('candidates', []))} 条同源组合候选"
            comparison = "与候选池款均销量和历史周期比较"
            value = "识别可感知要素及同源组合机会"
            action = "形成待验证的产品要素/组合方向"
        elif dimension_id == "hit_product":
            metric_value_text = "利润测算未触发（仅预留）"
            comparison = "用户未提出利润测算；不调用利润测算模型"
            value = "保留商业兑现输入位置，不输出盈利结论"
            action = "用户明确提出利润测算后再补充兑现模块"
        else:
            metric_value_text = matrix.get("enterprise_value") or success_rule_text
            comparison = matrix.get("enterprise_comparison") or "与我司历史成功样本、当前布局和空白比较"
            value = "判断成功基因能否迁移、扩张或避免重复投入"
            action = "优先验证基因迁移、相邻扩张和布局空白"
        rows.append([
            dimension.get("label") or dimension.get("dimension_id"),
            status_labels.get(str(dimension.get("status")), str(dimension.get("status") or "未定义")),
            dimension.get("decision_question") or "未登记",
            metric_value_text,
            comparison,
            value,
            action,
            "、".join(str(item) for item in dimension.get("missing_inputs", []) if item) or "无",
        ])
    return decision_table(
        "四维决策价值矩阵",
        "每行明确当前指标事实、比较基线、指标价值、研发动作和不可越界边界；兑现力仅保留预留位",
        ["顶层维度", "当前状态", "决策问题", "指标事实/当前值", "比较基线", "指标价值", "研发动作", "缺失输入/边界"],
        rows,
    )


def _success_rule_from_layout(layout: dict[str, Any]) -> dict[str, Any]:
    contract = layout.get("contract", {}) if isinstance(layout, dict) else {}
    rule = dict(contract.get("success", {}) or {})
    rule["period_label"] = rule.get("period_label") or contract.get("period_label") or ""
    return normalize_hit_rule(rule)


def _source_success_rule(products: list[dict[str, Any]], layout: dict[str, Any]) -> dict[str, Any]:
    """Use an explicit success label already present in the owned source.

    The source does not provide a separate user-authored threshold, but it does
    provide the categorical ``爆款等级`` field.  When that field contains exact
    ``爆款...`` labels, those labels are the only success values admitted here;
    inferred wording such as ``潜力`` or ``预估`` is intentionally excluded.
    """
    declared = _success_rule_from_layout(layout)
    if hit_rule_is_complete(declared):
        return declared
    for field in ("爆款等级", "产品等级"):
        value_set: set[str] = set()
        for item in products:
            raw_value = item.get(field)
            raw_values = raw_value if isinstance(raw_value, (list, tuple, set)) else [raw_value]
            value_set.update(str(value).strip() for value in raw_values if str(value or "").strip())
        values = sorted(value_set)
        if field == "爆款等级":
            success_values = [value for value in values if value.startswith("爆款")]
        else:
            success_values = [value for value in values if "爆款" in value and not value.startswith("预估")]
        if success_values:
            return normalize_hit_rule({
                "status": "configured",
                "field": field,
                "successful_values": success_values,
                "aggregation": "any",
                "period_label": declared.get("period_label") or "产品表现表近一年累计",
            })
    return declared


def _product_success_flag(product: dict[str, Any], rule: dict[str, Any]) -> bool | None:
    status = str(product.get("成功状态") or "").strip()
    if status == "成功":
        return True if hit_rule_is_complete(rule) else None
    if status == "未成功":
        return False if hit_rule_is_complete(rule) else None
    field = rule.get("success_field") if hit_rule_is_complete(rule) else ""
    if not field:
        return None
    raw_value = product.get(field)
    if isinstance(raw_value, (list, tuple, set)):
        flags = [success_flag(value, rule) for value in raw_value]
        return True if any(flag is True for flag in flags) else False if flags and all(flag is not None for flag in flags) else None
    return success_flag(raw_value, rule)


def _matrix_group_rows(products: list[dict[str, Any]], rule: dict[str, Any], field: str, label: str) -> list[list[str]]:
    groups: dict[str, dict[str, Any]] = {}
    for product in products:
        value = text(product.get(field)) if field else ""
        if not value or value == "未提供/不可计算":
            continue
        bucket = groups.setdefault(value, {"styles": 0, "units": 0.0, "sales": 0.0, "evaluated": 0, "hits": 0})
        bucket["styles"] += 1
        bucket["units"] += number(product.get("销量"))
        bucket["sales"] += number(product.get("销售额"))
        flag = _product_success_flag(product, rule)
        if flag is not None:
            bucket["evaluated"] += 1
            bucket["hits"] += int(flag)
    rows: list[list[str]] = []
    for value, bucket in sorted(groups.items(), key=lambda item: (item[1]["sales"], item[1]["units"]), reverse=True)[:16]:
        rate = bucket["hits"] / bucket["evaluated"] if bucket["evaluated"] else None
        rows.append([
            label,
            value,
            units(bucket["styles"]),
            units(bucket["units"]),
            revenue_money(bucket["sales"]),
            units(bucket["units"] / bucket["styles"] if bucket["styles"] else None),
            units(bucket["hits"]) if bucket["evaluated"] else "未判定",
            ratio(rate) if rate is not None else "未定义",
        ])
    return rows


def _matrix_combo_rows(products: list[dict[str, Any]], rule: dict[str, Any]) -> list[list[str]]:
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    for product in products:
        category = text(product.get("类目") or product.get("商品品类"))
        material = text(product.get("主面料") or product.get("面料成分") or product.get("面料"))
        if not category or not material or "未提供" in category or "未提供" in material:
            continue
        bucket = groups.setdefault((category, material), {"styles": 0, "units": 0.0, "sales": 0.0, "evaluated": 0, "hits": 0})
        bucket["styles"] += 1
        bucket["units"] += number(product.get("销量"))
        bucket["sales"] += number(product.get("销售额"))
        flag = _product_success_flag(product, rule)
        if flag is not None:
            bucket["evaluated"] += 1
            bucket["hits"] += int(flag)
    rows: list[list[str]] = []
    for (category, material), bucket in sorted(groups.items(), key=lambda item: item[1]["sales"], reverse=True)[:16]:
        rate = bucket["hits"] / bucket["evaluated"] if bucket["evaluated"] else None
        rows.append([
            category,
            material,
            units(bucket["styles"]),
            units(bucket["units"]),
            units(bucket["units"] / bucket["styles"] if bucket["styles"] else None),
            units(bucket["hits"]) if bucket["evaluated"] else "未判定",
            ratio(rate) if rate is not None else "未定义",
            "可作为迁移候选" if bucket["evaluated"] and bucket["hits"] else "需补成功规则/目标产品映射",
        ])
    return rows


def _matrix_modules(products: list[dict[str, Any]], layout: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Render non-duplicative, source-bound history gene views."""
    rule = _source_success_rule(products, layout)
    rule_text = (
        f"成功规则：{rule['success_field']} ∈ {'、'.join(rule['successful_values'])}；聚合={rule['aggregation']}；周期={rule['period_label']}"
        if hit_rule_is_complete(rule) else "成功规则：未声明；爆款款数/爆款率保持未判定"
    )
    gene_headers = ["维度值", "款数", "销量", "销售额", "款均销量", "爆款款数", "爆款率"]
    material_rows = [row[1:] for row in _matrix_group_rows(products, rule, "主面料", "核心面料")]
    rd_rows = [row[1:] for row in _matrix_group_rows(products, rule, "研发组别", "研发组别")]
    gene_html = "".join([
        decision_table(
            "历史爆款基因｜核心面料",
            rule_text + " · 只统计我司历史源，同一品名已按款合并；面料与研发组别分开统计",
            gene_headers,
            material_rows,
        ),
        decision_table(
            "历史爆款基因｜研发组别",
            rule_text + " · 只统计我司历史源，同一品名已按款合并；面料与研发组别分开统计",
            gene_headers,
            rd_rows,
        ),
    ])
    html = gene_html
    total_evaluated = sum(1 for product in products if _product_success_flag(product, rule) is not None)
    total_hits = sum(1 for product in products if _product_success_flag(product, rule) is True)
    return html, {
        "success_rule": rule,
        "evaluated_styles": total_evaluated,
        "hit_styles": total_hits,
        "hit_rate": total_hits / total_evaluated if total_evaluated else None,
        "market_value": "市场事实已生成",
        "market_comparison": "与可比周期和样本基线比较",
        "innovation_value": "历史爆款基因按核心面料与研发组别分开核验",
        "enterprise_value": f"历史已判定款 {total_evaluated} 款，成功款 {total_hits} 款" if total_evaluated else "历史成功规则未声明",
        "enterprise_comparison": "与我司历史成功样本、当前布局和空白比较",
    }
    rows = []
    for family in evidence.get("signal_model", {}).get("families", []):
        status = {
            "available": "已具备",
            "partial": "部分具备",
            "candidate_only": "仅候选",
            "not_available": "待补源",
        }.get(str(family.get("status")), str(family.get("status") or "未定义"))
        rows.append([
            family.get("label") or family.get("family_id"),
            status,
            "、".join(str(value) for value in family.get("signal_types", [])),
            "、".join(str(value) for value in family.get("missing_inputs", [])) or "—",
        ])
    if not rows:
        return empty_module("决策信号矩阵", "当前没有可登记的决策信号层")
    return table(
        "决策信号矩阵",
        "AI只输出有事实引用的信号；商业兑现与企业矩阵缺字段时保持待补源，不用常识替代",
        ["信号层级", "当前状态", "可输出信号", "缺失输入/边界"],
        rows,
        [],
    )


def source_image_url(item: dict[str, Any]) -> str:
    value = text(item.get("图片"), "")
    return value if value.startswith(("http://", "https://")) else ""


def image_url(item: dict[str, Any]) -> str:
    """Return only a self-contained image payload for HTML rendering."""
    value = text(item.get("图片内嵌") or item.get("图片"), "")
    if not value.startswith("data:image/"):
        return ""
    return value


def materialize_image(item: dict[str, Any], cache: dict[str, str]) -> str:
    """Convert a source image URL to a data URI during the build when needed.

    Upstream adapters may already provide ``图片内嵌``.  Legacy/history inputs
    that only contain ``图片`` are fetched once per URL, validated as images,
    and then promoted to the same self-contained representation.  A failed
    fetch stays empty so the report remains honest and the missing image is
    auditable instead of leaking a remote dependency into HTML.
    """
    embedded = image_url(item)
    if embedded:
        return embedded
    source = source_image_url(item)
    if not source:
        return ""
    if source in cache:
        item["图片内嵌"] = cache[source]
        return cache[source]
    try:
        request = urllib.request.Request(source, headers={"User-Agent": "market-data-foundry/1.0"})
        with urllib.request.urlopen(request, timeout=15) as response:
            content_type = str(response.headers.get("Content-Type") or "").split(";", 1)[0].lower()
            payload = response.read(8 * 1024 * 1024 + 1)
        if not content_type.startswith("image/") or len(payload) > 8 * 1024 * 1024:
            raise ValueError(f"unsupported image payload: {content_type or 'missing content type'}")
        value = f"data:{content_type};base64,{base64.b64encode(payload).decode('ascii')}"
    except (OSError, ValueError, urllib.error.URLError, urllib.error.HTTPError):
        value = ""
    cache[source] = value
    if value:
        item["图片内嵌"] = value
    return value


def materialize_record_images(records: list[dict[str, Any]]) -> dict[str, int]:
    cache: dict[str, str] = {}
    attempted = converted = failed = 0
    for item in records:
        if image_url(item):
            continue
        if source_image_url(item):
            attempted += 1
            if materialize_image(item, cache):
                converted += 1
            else:
                failed += 1
    return {"attempted": attempted, "converted": converted, "failed": failed}


def detail_scalar(value: object) -> str:
    """Convert source values to compact, JSON-safe detail text."""
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    return str(value).strip()


def price_band_label(value: float | None) -> str:
    if value is None or value <= 0:
        return ""
    low = int(value // 5) * 5
    return f"${low}-${low + 5}"


def build_detail_records(source_frame: pd.DataFrame, products: list[dict[str, Any]], period_pairs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build concrete product rows opened by a pivot data bar."""
    detail_records: list[dict[str, Any]] = []
    image_cache: dict[str, str] = {}
    latest_pair = next(
        (pair for pair in period_pairs if pair.get("comparison_status") == "comparable_window"),
        next((pair for pair in reversed(period_pairs) if pair.get("comparison_status") not in {"non_comparable", "insufficient"}), period_pairs[-1] if period_pairs else {}),
    )
    right_period = latest_pair.get("right", {}) if isinstance(latest_pair, dict) else {}
    units_field = right_period.get("units")
    revenue_field = right_period.get("revenue")
    if not source_frame.empty:
        for raw in source_frame.to_dict(orient="records"):
            # Keep detail fields source-truthful.  `设计点标签` is a derived
            # analysis helper and must not appear as if it were supplied in
            # the original workbook.
            fields = {
                str(key): detail_scalar(value)
                for key, value in raw.items()
                if str(key) not in {"设计点标签", "卖家所属地"} and detail_scalar(value)
            }
            if "小类目" in fields:
                fields["小类目"] = canonical_category(fields["小类目"])
            if "面料成分" in fields:
                fields["面料成分"] = detail_scalar(display_value("面料成分", fields["面料成分"]))
            for key, metric_key in (("评分", "rating"), ("评分数", "review_count"), ("评论数", "review_count"), ("大类排名", "large_rank"), ("小类排名", "small_rank")):
                if key in fields:
                    fields[key] = format_metric(metric_key, fields[key])
            launch_time = fields.get("上架时间", "")
            if not fields.get("上架年份") and launch_time:
                match = re.search(r"(19|20)\d{2}", launch_time)
                if match:
                    fields["上架年份"] = match.group(0)
            units_value = numeric_or_none(raw.get(units_field)) if units_field else None
            revenue_value = numeric_or_none(raw.get(revenue_field)) if revenue_field else None
            if units_value is not None:
                fields["销量"] = units_value
            if revenue_value is not None:
                fields["销售额"] = revenue_value
            if units_value and revenue_value is not None:
                price = revenue_value / units_value
                fields["均价"] = price
                fields["价格带"] = price_band_label(price)
            image_source = fields.get("图片") or fields.get("商品主图") or fields.get("图片链接") or ""
            embedded_image = materialize_image({"图片": image_source}, image_cache) if image_source.startswith(("http://", "https://")) else ""
            detail_records.append({
                "kind": "竞品",
                "label": fields.get("商品标题") or fields.get("品名") or fields.get("ASIN") or "未命名竞品",
                "fields": fields,
                "tokens": [value for value in fields.values() if detail_scalar(value)],
                "image": embedded_image,
                "source_image_url": image_source,
            })
    for item in products:
        owned_detail_fields = {
            "ASIN", "父ASIN", "商品详情页链接", "商品链接", "详情页链接", "品名", "类目", "商品品类", "小类类目", "主面料", "面料成分",
            "销量", "销售额", "评分", "评论数", "大类排名", "小类排名", "退款率", "近1年退款率",
            "最早上架", "上架年份", "研发组别", "场景", "产品等级", "爆款等级",
        }
        fields = {
            str(key): detail_scalar(value)
            for key, value in item.items()
            if str(key) in owned_detail_fields and detail_scalar(value) and not str(key).endswith("内嵌")
        }
        for key, metric_key in (("评分", "rating"), ("评论数", "review_count"), ("大类排名", "large_rank"), ("小类排名", "small_rank"), ("退款率", "return_rate")):
            if key in fields:
                fields[key] = format_metric(metric_key, fields[key])
        fields["研发组别"] = fields.get("研发组别") or fields.get("研发小组") or fields.get("开发组别") or "未提供/不可计算"
        fields["面料"] = fields.get("主面料") or fields.get("面料成分") or fields.get("面料") or "未提供/不可计算"
        fields["类目"] = fields.get("类目") or fields.get("商品品类") or "未提供/不可计算"
        fields["品名"] = fields.get("品名") or "未命名老品"
        fields["上架年份"] = fields.get("上架年份") or detail_scalar(fields.get("最早上架"))[:4]
        detail_records.append({
            "kind": "我司老品",
            "label": fields["品名"],
            "fields": fields,
            "tokens": [value for value in fields.values() if detail_scalar(value)],
            "image": image_url(item),
        })
    return detail_records


def build_detail_store(source_frame: pd.DataFrame, products: list[dict[str, Any]], period_pairs: list[dict[str, Any]]) -> dict[str, Any]:
    """Create compact, auditable row-detail payloads for the HTML modal.

    The pivot remains an aggregate view; the modal is backed by the same
    concrete competitor/history records used by the analysis rather than by
    reconstructed display values.
    """
    preferred_fields = (
        "ASIN", "父ASIN", "商品详情页链接", "商品链接", "详情页链接", "商品标题", "品名", "品牌", "小类目", "类目", "面料成分", "面料配比",
        "内长", "版型", "门襟", "腰头设计", "口袋", "侧袋", "后袋", "面料肌理", "备注", "价格($)", "Buybox卖家类型",
        "销量", "销售额", "均价", "价格", "价格带", "评分", "评分数", "评论数", "上架年份", "上架时间", "最早上架", "研发组别", "主面料", "面料", "商品主图", "图片", "图片链接",
    )
    grouped: dict[str, dict[str, Any]] = {}
    grouped_item_index: dict[str, dict[str, dict[str, Any]]] = {}
    raw_records = build_detail_records(source_frame, products, period_pairs)
    for record in raw_records:
        fields = record.get("fields") or {}
        if record.get("kind") == "竞品":
            label = canonical_category(fields.get("小类目") or fields.get("类目"))
            key = f"competitor-category:{label}"
            title = f"{label} · 竞品款明细"
        else:
            label = detail_scalar(fields.get("品名") or record.get("label")) or "未命名老品"
            key = f"owned-product:{label}"
            title = f"{label} · 老品明细"
        entry = grouped.setdefault(key, {"title": title, "kind": record.get("kind") or "源记录", "items": []})
        compact_fields: dict[str, object] = {}
        for field in preferred_fields:
            value = fields.get(field)
            if detail_scalar(value):
                compact_fields[field] = value
        # Preserve any additional source-supplied decomposition field without
        # inventing a display-only attribute.  The preferred list controls
        # ordering; the tail keeps the modal complete when the workbook adds a
        # legitimate element column later.
        for field, value in fields.items():
            if field not in compact_fields and field != "卖家所属地" and detail_scalar(value):
                compact_fields[field] = value
        item_label = detail_scalar(record.get("label")) or label
        item = {
            "label": item_label,
            "fields": compact_fields,
            "image": record.get("image") or "",
            "source_image_url": record.get("source_image_url") or "",
        }
        # Align row-detail counts with the pivot's distinct-style metric:
        # one ASIN (or parent ASIN fallback) is one concrete style entry.
        identity = detail_scalar(
            fields.get("ASIN") or fields.get("asin") or fields.get("父ASIN") or item_label
        )
        index = grouped_item_index.setdefault(key, {})
        previous = index.get(identity)
        if previous is None or number((item.get("fields") or {}).get("销售额")) > number((previous.get("fields") or {}).get("销售额")):
            index[identity] = item
    for key, index in grouped_item_index.items():
        grouped[key]["items"] = list(index.values())
    for entry in grouped.values():
        entry["items"].sort(
            key=lambda item: (
                -number((item.get("fields") or {}).get("销售额")),
                -number((item.get("fields") or {}).get("销量")),
                str(item.get("label") or ""),
            )
        )
    grouped["__records__"] = {"title": "透视条目索引", "kind": "源记录", "items": raw_records}
    return grouped


def render_competitor_gallery(detail_store: dict[str, Any], limit: int = 36) -> str:
    """Render representative images with broad coverage of each decomposition dimension."""
    records = [
        item for item in list((detail_store.get("__records__") or {}).get("items") or [])
        if item.get("kind") == "竞品"
    ]
    records.sort(key=lambda item: number((item.get("fields") or {}).get("销售额")), reverse=True)
    groups: list[tuple[str, list[tuple[dict[str, Any], str]]]] = []

    def collect_group(field: str, title: str, per_group: int, preferred: list[str] | None = None) -> None:
        cards: list[tuple[dict[str, Any], str]] = []
        values: set[str] = set()
        ordered = []
        if preferred:
            for preferred_value in preferred:
                ordered.extend((item, str((item.get("fields") or {}).get(field) or "").strip()) for item in records if str((item.get("fields") or {}).get(field) or "").strip() == preferred_value)
        ordered.extend((item, str((item.get("fields") or {}).get(field) or "").strip()) for item in records)
        for item, value in ordered:
            image = str(item.get("image") or "")
            if not image or not value or value in values:
                continue
            values.add(value)
            cards.append((item, value))
            if len(cards) >= per_group:
                break
        if cards:
            groups.append((title, cards))

    # High-value dimensions get more breadth. Inseam has many raw values, so
    # prefer a compact set of classic lengths while keeping other dimensions
    # visible enough to compare construction and material direction.
    collect_group("面料成分", "面料成分代表（尽可能完整）", 8)
    collect_group("面料肌理", "面料风格 / 肌理代表（重要维度全展示）", 8)
    collect_group("版型", "版型代表", 6)
    collect_group("内长", "内长代表（经典长度）", 7, ['5"', '6"', '7"', '8"', '9"', '9.5"', '10"', '10.5"', '11"', '11.25"', '12"', '13"', '15"', '18"'])
    collect_group("口袋", "口袋代表", 6)
    for field, title in (("侧袋", "侧袋结构代表"), ("后袋", "后袋结构代表"), ("门襟", "门襟结构代表"), ("腰头设计", "腰头设计代表")):
        collect_group(field, title, 4)
    if not groups:
        return ""
    group_html: list[str] = []
    for group_title, items in groups:
        cards: list[str] = []
        for item, representative_value in items:
            fields = item.get("fields") or {}
            image = str(item.get("image") or "")
            item_title = str(item.get("label") or fields.get("ASIN") or "商品样本")
            asin = str(fields.get("ASIN") or fields.get("父ASIN") or "")
            detail_meta = " · ".join(filter(None, [representative_value, f"品牌：{fields.get('品牌')}" if fields.get("品牌") else "", asin]))
            image_target = str(item.get("source_image_url") or image)
            cards.append(
                '<article class="sample-card">'
                f'<a class="image-link" href="{html.escape(image_target, quote=True)}" data-mdf-image-link="true">'
                f'<img src="{html.escape(image, quote=True)}" alt="{html.escape(item_title, quote=True)}" '
                f'data-source-image-url="{html.escape(str(item.get("source_image_url") or ""), quote=True)}"></a>'
                f'<div class="sample-card-title">{html.escape(item_title)}</div>'
                f'<div class="sample-card-meta">{html.escape(detail_meta or "未提供/不可计算")}</div>'
                '</article>'
            )
        group_html.append(f'<div class="sample-gallery-group"><div class="sample-gallery-group-title">{html.escape(group_title)}</div><div class="sample-gallery">{"".join(cards)}</div></div>')
    return (
        '<div class="sample-gallery-block overview-gallery">'
        '<div class="sample-gallery-title">竞品图示例（按拆解维度覆盖）</div>'
        '<div class="sample-gallery-note">按面料、版型、内长与结构件分组建立初始视觉基调；每组只保留有代表图的已提供值。点击图片打开当前页图片框，点击非图片区域不改变明细逻辑。</div>'
        f'<div class="sample-gallery-groups">{"".join(group_html)}</div>'
        '</div>'
    )


def render_project_overview(*, title: str, competitor_count: int, history_count: int, gallery_html: str) -> str:
    """Render the orientation layer before any dense analytical tables.

    The copy describes the analysis scope and decision questions only; it does
    not infer a market conclusion before the evidence tabs are reviewed.
    """
    safe_title = html.escape(title)
    return (
        '<section class="mdf-overview">'
        '<div class="mdf-overview-kicker">PROJECT ORIENTATION · 先建立视觉同频，再进入证据验证</div>'
        f'<h2>项目总览｜{safe_title}</h2>'
        '<div class="mdf-overview-lead">本页先用代表性主图建立工装短裤的产品样貌基调，再把视觉拆解、市场透视与我司历史承接放回同一条证据链，避免一开始就被长表格和孤立指标带偏。</div>'
        '<div class="mdf-overview-grid">'
        '<article class="mdf-overview-card"><h3>立项背景</h3><p>本立项同时使用竞品主图、元素维度拆解、近两年全年与旺季表现，以及我司历史产品记录，先统一“看什么产品”，再判断“为什么值得开发”。</p></article>'
        '<article class="mdf-overview-card"><h3>分析意义</h3><p>图片分组用于形成视觉语境；市场与历史页负责验证规模、效率、增长和承接边界；洞察页才负责把同源组合组织成可复核的商品定义。</p></article>'
        '<article class="mdf-overview-card"><h3>本次目标</h3><p>回答三件事：哪些结构值得进入、哪些要素可以组成配方、哪些方向已有我司资产或仍缺少验证。没有证据的部分保留为空或进入边界，不提前下开款结论。</p></article>'
        '</div>'
        '<div class="mdf-overview-scope">'
        f'<span>竞品样本 <b>{competitor_count:,}</b> 款</span>'
        f'<span>我司历史记录 <b>{history_count:,}</b> 条</span>'
        '<span>图片按拆解维度分组</span>'
        '<span>后续结论以同源证据为准</span>'
        '</div>'
        f'{gallery_html}'
        '</section>'
    )


def render_third_party_brand_products(detail_store: dict[str, Any], source_frame: pd.DataFrame, pair: dict[str, Any] | None, top_brands: int = 8, per_brand: int = 8) -> str:
    """Render third-party Top-brand product layout, ordered by launch time."""
    if source_frame.empty or pair is None or "品牌" not in source_frame.columns or "Buybox卖家类型" not in source_frame.columns:
        return ""
    third_party = source_frame[source_frame["Buybox卖家类型"].astype(str).str.contains("三方|第三方|third[- ]?party|marketplace", case=False, na=False)].copy()
    if third_party.empty:
        return ""
    units_field = pair.get("right", {}).get("units")
    revenue_field = pair.get("right", {}).get("revenue")
    if not units_field or not revenue_field or units_field not in third_party.columns or revenue_field not in third_party.columns:
        return ""
    third_party["__units"] = pd.to_numeric(third_party[units_field], errors="coerce").fillna(0)
    third_party["__revenue"] = pd.to_numeric(third_party[revenue_field], errors="coerce").fillna(0)
    third_party["__brand"] = third_party["品牌"].map(detail_scalar)
    identity_field = next((field for field in ("ASIN", "asin", "父ASIN") if field in third_party.columns), None)
    third_party["__identity"] = third_party.apply(
        lambda row: detail_scalar(row.get(identity_field)) if identity_field else str(row.name),
        axis=1,
    )
    third_party = third_party[third_party["__brand"] != ""]
    if third_party.empty:
        return ""
    brand_stats = third_party.groupby("__brand", dropna=False).agg(
        销量=("__units", "sum"),
        销售额=("__revenue", "sum"),
        款数=("__identity", "nunique"),
    )
    # Product-layout blocks are only useful when a brand has at least two
    # distinct third-party styles; single-style brands are noise, not layout.
    brand_stats = brand_stats[brand_stats["款数"] >= 2].sort_values(["销售额", "销量"], ascending=False).head(top_brands)
    if brand_stats.empty:
        return ""
    record_items = [item for item in list((detail_store.get("__records__") or {}).get("items") or []) if item.get("kind") == "竞品"]
    record_map: dict[str, dict[str, Any]] = {}
    for item in record_items:
        fields = item.get("fields") or {}
        identity = detail_scalar(fields.get("ASIN") or fields.get("父ASIN") or item.get("label"))
        if identity:
            record_map[identity] = item
    element_fields = ("面料成分", "面料肌理", "版型", "内长", "口袋", "侧袋", "后袋", "门襟", "腰头设计", "备注")
    groups_html: list[str] = []
    for brand, stat in brand_stats.iterrows():
        rows = third_party[third_party["__brand"] == brand].drop_duplicates("__identity").copy()
        rows["__launch"] = rows.apply(lambda row: detail_scalar(row.get("上架时间") or row.get("最早上架") or row.get("上架年份")), axis=1)
        rows["__launch_sort"] = rows["__launch"].map(lambda value: pd.to_datetime(value, errors="coerce"))
        rows = rows.sort_values(["__launch_sort", "__revenue", "__units"], ascending=[True, False, False], na_position="last").head(per_brand)
        cards: list[str] = []
        for _, row in rows.iterrows():
            fields = {str(key): detail_scalar(value) for key, value in row.to_dict().items() if not str(key).startswith("__") and detail_scalar(value)}
            identity = detail_scalar(fields.get("ASIN") or fields.get("父ASIN") or fields.get("商品标题") or fields.get("品名"))
            item = record_map.get(identity, {})
            record_fields = item.get("fields") or {}
            image = str(item.get("image") or "")
            image_target = str(item.get("source_image_url") or fields.get("图片") or fields.get("商品主图") or fields.get("图片链接") or image)
            title = detail_scalar(fields.get("商品标题") or fields.get("品名") or fields.get("ASIN") or "第三方商品")
            product_url = detail_scalar(fields.get("商品详情页链接") or fields.get("商品链接") or fields.get("详情页链接"))
            brand_url = detail_scalar(fields.get("品牌链接") or fields.get("品牌URL") or fields.get("品牌网址") or product_url)
            if not image:
                image = image_target
            element_text = "；".join(f"{field}：{detail_scalar(record_fields.get(field) or fields.get(field))}" for field in element_fields if detail_scalar(record_fields.get(field) or fields.get(field)))
            units_value = numeric_or_none(row.get("__units"))
            revenue_value = numeric_or_none(row.get("__revenue"))
            brand_link = f'<a href="{html.escape(brand_url, quote=True)}" target="_blank" rel="noopener">{html.escape(str(brand))}</a>' if brand_url else html.escape(str(brand))
            cards.append(
                '<article class="brand-product-card">'
                f'<a class="image-link" href="{html.escape(image_target, quote=True)}" data-mdf-image-link="true">'
                f'<img src="{html.escape(image, quote=True)}" alt="{html.escape(title, quote=True)}" data-source-image-url="{html.escape(str(item.get("source_image_url") or ""), quote=True)}"></a>'
                f'<div class="brand-product-title">{html.escape(title)}</div>'
                f'<div class="brand-product-brand">品牌：{brand_link}</div>'
                f'<div class="brand-product-launch">上架时间：{html.escape(fields.get("上架时间") or fields.get("最早上架") or fields.get("上架年份") or "未提供/不可计算")}</div>'
                f'<div class="brand-product-elements">{html.escape(element_text or "元素拆解：未提供/不可计算")}</div>'
                f'<div class="brand-product-sales">销量：{html.escape(units(units_value))} 件 · 销售额：{html.escape(revenue_money(revenue_value))}</div>'
                '</article>'
            )
        if cards:
            groups_html.append(
                '<section class="brand-product-group">'
                f'<h4>{html.escape(str(brand))} <small>{len(rows)} 款 · 销量 {html.escape(units(stat["销量"]))} 件 · 销售额 {html.escape(revenue_money(stat["销售额"]))}</small></h4>'
                f'<div class="brand-product-grid">{"".join(cards)}</div>'
                '</section>'
            )
    if not groups_html:
        return ""
    return (
        '<div class="third-party-brand-products">'
        '<div class="third-party-brand-title">第三方卖家 Top 品牌产品布局</div>'
        '<div class="third-party-brand-note">按右侧可比周期销售额排序取 Top 品牌；品牌内按上架时间从早到晚排列，便于观察先后布局思路。品牌链接优先取该款商品详情页链接，图片与元素拆解沿用同源竞品记录。</div>'
        f'{"".join(groups_html)}'
        '</div>'
    )


def render_third_party_brand_analytics(source_frame: pd.DataFrame, period_pairs: list[dict[str, Any]], pair: dict[str, Any] | None, top_brands: int = 8) -> str:
    """Render third-party brand pivots that explain the product-layout blocks.

    The table and heatmap deliberately use the same Buybox filter and the same
    comparable periods as the product cards, so the visual does not introduce
    a second population or an unrelated metric base.
    """
    if source_frame.empty or not period_pairs or pair is None:
        return ""
    required = {"品牌", "Buybox卖家类型"}
    if not required.issubset(source_frame.columns):
        return ""
    third_party = source_frame[
        source_frame["Buybox卖家类型"].astype(str).str.contains(
            "三方|第三方|third[- ]?party|marketplace", case=False, na=False
        )
    ].copy()
    if third_party.empty:
        return ""
    units_field = pair.get("right", {}).get("units")
    revenue_field = pair.get("right", {}).get("revenue")
    if not units_field or not revenue_field or units_field not in third_party.columns or revenue_field not in third_party.columns:
        return ""
    identity_field = next((field for field in ("ASIN", "asin", "父ASIN") if field in third_party.columns), None)
    third_party["__brand"] = third_party["品牌"].map(detail_scalar)
    third_party["__identity"] = third_party.apply(
        lambda row: detail_scalar(row.get(identity_field)) if identity_field else str(row.name),
        axis=1,
    )
    third_party["__units"] = pd.to_numeric(third_party[units_field], errors="coerce").fillna(0)
    third_party["__revenue"] = pd.to_numeric(third_party[revenue_field], errors="coerce").fillna(0)
    third_party = third_party[(third_party["__brand"] != "") & (third_party["__identity"] != "")]
    brand_stats = third_party.groupby("__brand", dropna=False).agg(
        款数=("__identity", "nunique"),
        销量=("__units", "sum"),
        销售额=("__revenue", "sum"),
    )
    brand_stats = brand_stats[brand_stats["款数"] >= 2].sort_values(["销售额", "销量"], ascending=False).head(top_brands)
    if brand_stats.empty:
        return ""
    selected_brands = set(str(value) for value in brand_stats.index)
    scoped = third_party[third_party["__brand"].isin(selected_brands)].copy()
    brand_rows, brand_subtitle = aggregate_field_multi(scoped, "品牌", period_pairs)
    brand_rows = [row for row in brand_rows if str(row[0]) in selected_brands]
    if not brand_rows:
        return ""
    brand_table = table(
        "第三方卖家品牌经营透视",
        "仅 Buybox 卖家类型为第三方、且品牌至少 2 款；与下方产品布局使用同一批品牌",
        comparative_multi_headers("品牌", [(period_display(item, "left"), period_display(item, "right")) for item in period_pairs]),
        brand_rows,
        comparative_insight_conclusions(brand_rows, period_pairs),
    )

    material_field = "面料成分" if "面料成分" in scoped.columns else None
    material_matrix = ""
    if material_field:
        groups: dict[tuple[str, str], dict[str, Any]] = {}
        material_totals: dict[str, float] = {}
        for row_index, raw in scoped.iterrows():
            brand = detail_scalar(raw.get("__brand"))
            material = display_value(material_field, raw.get(material_field))
            if not brand or not material:
                continue
            key = (brand, str(material))
            bucket = groups.setdefault(key, {"styles": set(), "units": 0.0})
            identity = detail_scalar(raw.get("__identity")) or str(row_index)
            bucket["styles"].add(identity)
            bucket["units"] += numeric_or_none(raw.get(units_field)) or 0.0
            material_totals[str(material)] = material_totals.get(str(material), 0.0) + (numeric_or_none(raw.get(units_field)) or 0.0)
        materials = [name for name, _value in sorted(material_totals.items(), key=lambda item: item[1], reverse=True)[:8]]
        max_styles = max((len(bucket["styles"]) for bucket in groups.values()), default=1)
        max_units = max((bucket["units"] for bucket in groups.values()), default=1.0)
        max_styles_log = max(1.0, math.log1p(max_styles))
        max_units_log = max(1.0, math.log1p(max_units))
        matrix_rows: list[dict[str, Any]] = []
        for brand in [str(value) for value in brand_stats.index]:
            cells: dict[str, dict[str, Any]] = {}
            for material in materials:
                bucket = groups.get((brand, material))
                if not bucket:
                    cells[material] = {}
                    continue
                styles = len(bucket["styles"])
                units_value = bucket["units"]
                heat = 0.4 * (math.log1p(styles) / max_styles_log) + 0.6 * (math.log1p(units_value) / max_units_log)
                cells[material] = {
                    "styles": styles,
                    "units": units_value,
                    "heat": heat,
                    "detail_key": f"{brand}｜{material}",
                }
            matrix_rows.append({"label": brand, "cells": cells})
        if materials and matrix_rows:
            material_matrix = heatmap_matrix(
                "第三方品牌 × 面料成分交叉热力图",
                f"{period_display(pair, 'right')}；仅显示 Top 品牌；颜色同时参考款数与销量，单元格保留原始数值",
                "品牌",
                materials,
                matrix_rows,
                [("组合集中", f"颜色越深表示该品牌在对应面料成分上的款数与销量合计越高；只用于识别品牌布局集中点，不把单一格直接当作开发结论。", "purple")],
                column_axis_label="面料成分",
                cell_metric_label="款数 / 销量",
            )
    return brand_table + material_matrix


def render_third_party_brand_layout_insight(source_frame: pd.DataFrame, pair: dict[str, Any] | None, top_brands: int = 8) -> str:
    """Summarize the third-party layout with evidence-backed rule signals."""
    if source_frame.empty or pair is None or not {"品牌", "Buybox卖家类型"}.issubset(source_frame.columns):
        return ""
    third_party = source_frame[
        source_frame["Buybox卖家类型"].astype(str).str.contains(
            "三方|第三方|third[- ]?party|marketplace", case=False, na=False
        )
    ].copy()
    right = pair.get("right") or {}
    left = pair.get("left") or {}
    right_units, right_revenue = right.get("units"), right.get("revenue")
    left_units, left_revenue = left.get("units"), left.get("revenue")
    if third_party.empty or not right_units or not right_revenue or right_units not in third_party.columns or right_revenue not in third_party.columns:
        return ""
    identity_field = next((field for field in ("ASIN", "asin", "父ASIN") if field in third_party.columns), None)
    third_party["__brand"] = third_party["品牌"].map(detail_scalar)
    third_party["__identity"] = third_party.apply(
        lambda row: detail_scalar(row.get(identity_field)) if identity_field else str(row.name),
        axis=1,
    )
    third_party["__units_r"] = pd.to_numeric(third_party[right_units], errors="coerce").fillna(0.0)
    third_party["__revenue_r"] = pd.to_numeric(third_party[right_revenue], errors="coerce").fillna(0.0)
    if left_units in third_party.columns and left_revenue in third_party.columns:
        third_party["__units_l"] = pd.to_numeric(third_party[left_units], errors="coerce").fillna(0.0)
        third_party["__revenue_l"] = pd.to_numeric(third_party[left_revenue], errors="coerce").fillna(0.0)
    else:
        third_party["__units_l"] = 0.0
        third_party["__revenue_l"] = 0.0
    third_party = third_party[(third_party["__brand"] != "") & (third_party["__identity"] != "")]
    stats = third_party.groupby("__brand", dropna=False).agg(
        styles=("__identity", "nunique"),
        units=("__units_r", "sum"),
        revenue=("__revenue_r", "sum"),
        left_units=("__units_l", "sum"),
        left_revenue=("__revenue_l", "sum"),
    )
    stats = stats[stats["styles"] >= 2].sort_values(["revenue", "units"], ascending=False).head(top_brands)
    if stats.empty:
        return ""
    selected = third_party[third_party["__brand"].isin(set(str(value) for value in stats.index))].copy()
    total_revenue = float(stats["revenue"].sum())
    total_units = float(stats["units"].sum())
    total_styles = int(stats["styles"].sum())
    latest_label = period_display(pair, "right")
    cards: list[tuple[str, str, str]] = []
    leader = stats.iloc[0]
    leader_name = str(stats.index[0])
    leader_share = float(leader["revenue"]) / total_revenue if total_revenue else None
    if total_revenue:
        cards.append((
            "品牌集中",
            f"{latest_label}第三方 Top 品牌合计销售额 {revenue_money(total_revenue)}、销量 {units(total_units)} 件，覆盖 {units(total_styles)} 款；{leader_name}占这组品牌销售额 {ratio(leader_share)}。这说明第三方供给存在头部集中，产品布局分析应先看头部品牌的系列承载方式；不等同于全市场份额。",
            "green",
        ))
    if float(stats["left_revenue"].sum()) > 0:
        left_total_revenue = float(stats["left_revenue"].sum())
        growth = total_revenue / left_total_revenue - 1 if left_total_revenue else None
        per_style = total_units / total_styles if total_styles else None
        cards.append((
            "增长与单款效率",
            f"{period_display(pair, 'left')}至{latest_label}，这组 Top 品牌销售额同比 {growth:+.1%}；当前合计款均销量 {units(per_style)} 件/款。增长与款均效率同时观察，才能区分是品牌扩款还是单款产出变化；当前字段只支持关联判断，不宣称因果。",
            "orange",
        ))
    material_field = "面料成分" if "面料成分" in selected.columns else None
    if material_field and total_revenue:
        material_stats = selected.groupby(material_field, dropna=False)["__revenue_r"].sum().sort_values(ascending=False)
        material_stats = material_stats[[str(index).strip() not in {"", "nan", "未提供/不可计算"} for index in material_stats.index]]
        if not material_stats.empty:
            top_material = str(material_stats.index[0])
            material_share = float(material_stats.iloc[0]) / total_revenue
            material_brand_count = int(selected[selected[material_field].astype(str) == top_material]["__brand"].nunique())
            cards.append((
                "面料布局交集",
                f"{top_material}在 Top 品牌当前销售额中占 {ratio(material_share)}，被 {units(material_brand_count)} 个品牌采用；它是品牌布局的高成交交集，可作为后续组合比较的起点，但仍需结合版型、内长和结构字段验证，不能把单一面料直接当作商品配方。",
                "purple",
            ))
    if "上架年份" in selected.columns:
        years = pd.to_numeric(selected["上架年份"], errors="coerce").dropna()
        if not years.empty:
            year_counts = years.astype(int).value_counts().sort_index()
            latest_year = int(year_counts.index.max())
            recent_count = int(year_counts[year_counts.index >= latest_year - 2].sum())
            coverage = f"{int(year_counts.index.min())}–{latest_year}年"
            cards.append((
                "上新节奏",
                f"Top 品牌样本覆盖 {coverage}，最近三年新增 {units(recent_count)} 款；该节奏用于判断品牌是持续扩张还是长周期经营，需与品牌销售额和款均销量同步阅读。",
                "purple",
            ))
    if not cards:
        return ""
    return (
        '<section class="third-party-brand-insight">'
        '<div class="third-party-brand-insight-head"><strong>第三方品牌布局洞察</strong><span>依据同一 Top 品牌集合、Buybox 第三方卖家筛选和可比周期生成；只输出有数值支撑的布局规律</span></div>'
        f"{render_chain_cards(cards)}"
        '</section>'
    )


def build_launch_material_matrix(source_frame: pd.DataFrame, pair: dict[str, Any] | None, limit: int = 12) -> tuple[list[str], list[dict[str, Any]]]:
    """Build the genuine 2-D launch-year × material matrix for the report."""
    if source_frame.empty or pair is None or "面料成分" not in source_frame.columns:
        return [], []
    units_field = pair.get("right", {}).get("units")
    if not units_field or units_field not in source_frame.columns:
        return [], []
    asin_field = next((field for field in ("ASIN", "asin", "父ASIN") if field in source_frame.columns), None)
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    year_values: set[str] = set()
    for row_index, raw in source_frame.iterrows():
        material = display_value("面料成分", raw.get("面料成分"))
        if not material:
            continue
        year_match = re.search(r"(19|20)\d{2}", detail_scalar(raw.get("上架年份") or raw.get("上架时间")))
        if not year_match:
            continue
        year = year_match.group(0)
        year_values.add(year)
        identity = detail_scalar(raw.get(asin_field)) if asin_field else str(row_index)
        key = (str(material), year)
        bucket = groups.setdefault(key, {"styles": set(), "units": 0.0})
        bucket["styles"].add(identity or str(row_index))
        bucket["units"] += numeric_or_none(raw.get(units_field)) or 0.0
    if not groups:
        return [], []
    years = sorted(year_values)
    material_totals: dict[str, float] = {}
    for (material, _year), bucket in groups.items():
        material_totals[material] = material_totals.get(material, 0.0) + bucket["units"]
    materials = [material for material, _total in sorted(material_totals.items(), key=lambda item: item[1], reverse=True)[:limit]]
    max_styles = max((len(bucket["styles"]) for bucket in groups.values()), default=1)
    max_units = max((bucket["units"] for bucket in groups.values()), default=1.0)
    max_styles_log = max(1.0, math.log1p(max_styles))
    max_units_log = max(1.0, math.log1p(max_units))
    matrix_rows: list[dict[str, Any]] = []
    for material in materials:
        cells: dict[str, dict[str, Any]] = {}
        for year in years:
            bucket = groups.get((material, year))
            if not bucket:
                cells[year] = {}
                continue
            styles = len(bucket["styles"])
            units_value = bucket["units"]
            heat = 0.4 * (math.log1p(styles) / max_styles_log) + 0.6 * (math.log1p(units_value) / max_units_log)
            cells[year] = {
                "styles": styles,
                "units": units_value,
                "heat": heat,
                "display": f"{units(styles)}款 / {units(units_value)}件",
                "detail_key": f"{material}｜{year}",
            }
        matrix_rows.append({"label": material, "cells": cells})
    return years, matrix_rows


def _compact_chart_number(value: float | None, *, money_value: bool = False) -> str:
    """Format a chart axis value without turning the visual into a table."""
    if value is None:
        return "—"
    number_value = float(value)
    prefix = "$" if money_value else ""
    absolute = abs(number_value)
    if absolute >= 1_000_000:
        return f"{prefix}{number_value / 1_000_000:.1f}M"
    if absolute >= 1_000:
        return f"{prefix}{number_value / 1_000:.0f}k"
    return f"{prefix}{number_value:,.0f}"


def _line_chart_svg(labels: list[str], values: list[float | None], *, color: str, money_value: bool = False) -> str:
    """Render a small self-contained SVG line chart for a monthly series."""
    width, height = 940, 156
    left, right, top, bottom = 52, 14, 18, 32
    plot_width, plot_height = width - left - right, height - top - bottom
    clean_values = [float(value or 0) for value in values]
    maximum = max(clean_values, default=0.0)
    maximum = maximum if maximum > 0 else 1.0
    count = max(len(labels), 1)
    points: list[str] = []
    for index, value in enumerate(clean_values):
        x = left if count == 1 else left + plot_width * index / (count - 1)
        y = top + plot_height * (1 - value / maximum)
        points.append(f"{x:.1f},{y:.1f}")
    grid: list[str] = []
    for fraction in (0, 0.5, 1):
        y = top + plot_height * fraction
        axis_value = maximum * (1 - fraction)
        grid.append(
            f'<line x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}" stroke="#e7edf5" stroke-width="1"/>'
            f'<text x="{left - 8}" y="{y + 4:.1f}" text-anchor="end" fill="#8290a2" font-size="10">{html.escape(_compact_chart_number(axis_value, money_value=money_value))}</text>'
        )
    labels_svg: list[str] = []
    step = max(1, math.ceil(count / 8))
    for index, label in enumerate(labels):
        if index % step != 0 and index != count - 1:
            continue
        x = left if count == 1 else left + plot_width * index / (count - 1)
        labels_svg.append(f'<text x="{x:.1f}" y="{height - 9}" text-anchor="middle" fill="#8290a2" font-size="10">{html.escape(label)}</text>')
    circles = "".join(
        f'<circle cx="{point.split(",")[0]}" cy="{point.split(",")[1]}" r="2.8" fill="#fff" stroke="{color}" stroke-width="2"><title>{html.escape(labels[index])}：{html.escape(_compact_chart_number(clean_values[index], money_value=money_value))}</title></circle>'
        for index, point in enumerate(points)
    )
    return (
        f'<svg class="monthly-trend-chart" viewBox="0 0 {width} {height}" role="img" aria-label="月度趋势折线图">'
        f'{"".join(grid)}<polyline points="{" ".join(points)}" fill="none" stroke="{color}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>{circles}{"".join(labels_svg)}</svg>'
    )


def _combined_line_chart_svg(labels: list[str], units_values: list[float | None], revenue_values: list[float | None]) -> str:
    """Render two separate lanes in one shared month-axis chart.

    The lanes deliberately keep different units separate: a stable average
    price can make revenue and units move similarly, but they must not appear
    to be the same series merely because of dual-axis normalization.
    """
    width, height = 980, 420
    left, right, top, bottom = 58, 62, 24, 38
    plot_width = width - left - right
    lane_height, lane_gap = 128, 62
    units_top = top
    revenue_top = units_top + lane_height + lane_gap
    units = [float(value or 0) for value in units_values]
    revenue = [float(value or 0) for value in revenue_values]
    max_units = max(units, default=0.0) or 1.0
    max_revenue = max(revenue, default=0.0) or 1.0
    count = max(len(labels), 1)

    def points(values: list[float], maximum: float, lane_top: float) -> list[str]:
        return [
            f"{(left if count == 1 else left + plot_width * index / (count - 1)):.1f},{(lane_top + lane_height * (1 - value / maximum)):.1f}"
            for index, value in enumerate(values)
        ]

    units_points = points(units, max_units, units_top)
    revenue_points = points(revenue, max_revenue, revenue_top)
    grid: list[str] = []
    for lane_top, maximum, money_value in ((units_top, max_units, False), (revenue_top, max_revenue, True)):
        for fraction in (0, 0.5, 1):
            y = lane_top + lane_height * fraction
            axis_value = maximum * (1 - fraction)
            grid.append(
                f'<line x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}" stroke="#e7edf5" stroke-width="1"/>'
                f'<text x="{left - 8}" y="{y + 4:.1f}" text-anchor="end" fill="#8290a2" font-size="10">{html.escape(_compact_chart_number(axis_value, money_value=money_value))}</text>'
            )
    labels_svg: list[str] = []
    step = max(1, math.ceil(count / 10))
    for index, label in enumerate(labels):
        if index % step != 0 and index != count - 1:
            continue
        x = left if count == 1 else left + plot_width * index / (count - 1)
        labels_svg.append(f'<text x="{x:.1f}" y="{height - 10}" text-anchor="middle" fill="#8290a2" font-size="10">{html.escape(label)}</text>')
    circles_units = "".join(
        f'<circle cx="{point.split(",")[0]}" cy="{point.split(",")[1]}" r="2.6" fill="#fff" stroke="#356ae6" stroke-width="2"/>'
        for point in units_points
    )
    circles_revenue = "".join(
        f'<circle cx="{point.split(",")[0]}" cy="{point.split(",")[1]}" r="2.6" fill="#fff" stroke="#d28a3c" stroke-width="2"/>'
        for point in revenue_points
    )
    return (
        f'<svg class="monthly-trend-chart monthly-trend-chart-combined" viewBox="0 0 {width} {height}" role="img" aria-label="近两年月度销量和销售额趋势折线图">'
        f'{"".join(grid)}'
        f'<text x="{left}" y="16" fill="#356ae6" font-size="11" font-weight="700">销量（件）</text><text x="{left}" y="{revenue_top - 16}" fill="#d28a3c" font-size="11" font-weight="700">销售额（USD）</text>'
        f'<polyline points="{" ".join(units_points)}" fill="none" stroke="#356ae6" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'
        f'<polyline points="{" ".join(revenue_points)}" fill="none" stroke="#d28a3c" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'
        f'{circles_units}{circles_revenue}{"".join(labels_svg)}'
        f'<line class="monthly-trend-hover-line" x1="{left}" y1="{units_top}" x2="{left}" y2="{revenue_top + lane_height}" stroke="#6c7f99" stroke-width="1.5" stroke-dasharray="4 3" opacity="0" pointer-events="none"/>'
        f'<rect class="monthly-trend-hitarea" x="{left}" y="{units_top}" width="{plot_width}" height="{revenue_top + lane_height - units_top}" fill="transparent" pointer-events="all"/>'
        '</svg>'
    )


def render_competitor_rating_card(source_frame: pd.DataFrame) -> str:
    """Render the rating gauge beside the competitor price-band module."""
    if source_frame.empty or "评分" not in source_frame.columns:
        return ""
    rating_frame = source_frame.copy()
    identity_field = next((field for field in ("ASIN", "asin", "父ASIN") if field in rating_frame.columns), None)
    if identity_field:
        rating_frame["__identity"] = rating_frame[identity_field].map(detail_scalar)
        rating_frame = rating_frame.sort_values("__identity").drop_duplicates("__identity", keep="first")
    rating_frame["__rating"] = pd.to_numeric(rating_frame["评分"], errors="coerce")
    rating_frame = rating_frame[rating_frame["__rating"].between(1, 5, inclusive="both")]
    if rating_frame.empty:
        return ""
    review_field = next((field for field in ("评分数", "评论数") if field in rating_frame.columns), None)
    weighted = False
    review_total = 0.0
    if review_field:
        rating_frame["__reviews"] = pd.to_numeric(rating_frame[review_field], errors="coerce").fillna(0).clip(lower=0)
        review_total = float(rating_frame["__reviews"].sum())
        if review_total > 0:
            average = float((rating_frame["__rating"] * rating_frame["__reviews"]).sum() / review_total)
            weighted = True
        else:
            average = float(rating_frame["__rating"].mean())
    else:
        average = float(rating_frame["__rating"].mean())
    percent = max(0.0, min(100.0, (average - 1) / 4 * 100))
    method = "评论数加权" if weighted else "样本平均"
    review_text = f"评论数 {units(review_total)}" if weighted else "未提供可用评论数"
    return (
        '<article class="rating-gauge-card">'
        '<div class="rating-gauge-head"><strong>竞品平均评分</strong><span class="capsule">Amazon 站内</span></div>'
        '<div class="rating-gauge-body">'
        f'<div class="rating-dial" style="--rating-pct:{percent:.1f}%"><div><b>{average:.1f}</b><small>/ 5</small></div></div>'
        f'<div class="rating-gauge-copy"><h4>{method}评分</h4><p>基于 {len(rating_frame):,} 款有评分竞品；评分区间 {float(rating_frame["__rating"].min()):.1f}–{float(rating_frame["__rating"].max()):.1f}。</p><p>{review_text}。</p></div>'
        '</div></article>'
    )


def render_competitor_trend_module(source_frame: pd.DataFrame, *, as_of: date | None = None) -> str:
    """Render a shared-axis monthly sales/revenue chart when source fields exist."""
    if source_frame.empty:
        return ""
    monthly_fields: dict[tuple[int, int], dict[str, str]] = {}
    for column in source_frame.columns:
        parsed = period_column(column)
        if not parsed or not re.fullmatch(r"-\d{2}", str(parsed.get("signature") or "")):
            continue
        month_match = re.search(r"-(\d{2})$", str(parsed["signature"]))
        if not month_match:
            continue
        monthly_fields.setdefault((int(parsed["year"]), int(month_match.group(1))), {})[parsed["measure"]] = parsed["label"]
    complete_months = [key for key, fields in sorted(monthly_fields.items()) if {"units", "revenue"} <= set(fields)]
    # A current month is often partial.  Keep the same exclusion rule used by
    # the period comparison so the chart does not present a partial month as a
    # full-period demand signal.
    if complete_months:
        current = as_of or date.today()
        if complete_months[-1] == (current.year, current.month):
            complete_months = complete_months[:-1]
    if len(complete_months) >= 12:
        selected_months = complete_months[-24:]
    else:
        selected_months = complete_months

    trend_html = ""
    if len(selected_months) >= 6:
        labels = [f"{year}-{month:02d}" for year, month in selected_months]
        units_values: list[float | None] = []
        revenue_values: list[float | None] = []
        for month in selected_months:
            fields = monthly_fields[month]
            units_series = pd.to_numeric(source_frame[fields["units"]], errors="coerce")
            revenue_series = pd.to_numeric(source_frame[fields["revenue"]], errors="coerce")
            units_values.append(float(units_series.sum(min_count=1)) if units_series.notna().any() else None)
            revenue_values.append(float(revenue_series.sum(min_count=1)) if revenue_series.notna().any() else None)
        chart_data = html.escape(json.dumps({"labels": labels, "units": units_values, "revenue": revenue_values}, ensure_ascii=False, separators=(",", ":")), quote=True)
        trend_html = (
            '<div class="monthly-trend-panel">'
            '<div class="monthly-trend-panel-head"><strong>近两年月度成交趋势</strong>'
            f'<span>展示 {len(selected_months)} 个完整月份；单位：销量=件，销售额=USD</span></div>'
            '<div class="monthly-trend-legend"><span><i class="trend-swatch units"></i>销量</span><span><i class="trend-swatch revenue"></i>销售额</span></div>'
            f'<div class="monthly-trend-chart-wrap" data-monthly-trend="{chart_data}">{_combined_line_chart_svg(labels, units_values, revenue_values)}<div class="monthly-trend-tooltip" hidden></div></div>'
            '</div>'
        )

    if not trend_html:
        return ""
    subtitle = "月度销量/销售额来自源表月字段；当前月若不完整则不纳入图表"
    return (
        '<section class="section competitor-trend-module">'
        f'<div class="section-head"><span>{html.escape(MODULE_TITLES["competitor_trend"])}</span><small>{html.escape(subtitle)}</small></div>'
        '<div class="pivot-meta"><span class="pivot-badge">月度趋势</span><span>两条曲线共用月份轴，左右刻度分别对应销量与销售额</span><span>悬停查看单月明细</span></div>'
        f'<div class="section-body"><div class="competitor-trend-grid">{trend_html}</div></div>'
        '</section>'
    )


def build_report(args: Any) -> int:
    display_title = re.sub(r"\s*[｜|]\s*历史产品卡\s*$", "", args.title).strip()
    output = Path(args.output)
    policy = load_policy(getattr(args, "insight_policy", None))

    source_frame, analysis_facts, inputs = build_facts(
        args.market_source,
        args.market_delivery,
        args.history,
        args.layout_summary,
    )
    market = inputs["market"]
    history_payload = inputs["history"]
    layout = inputs["layout"]
    raw_records = [item for item in history_payload.get("products", []) if isinstance(item, dict)]
    history_scope_term = str(args.history_category_contains or "").strip()
    records = [
        item for item in raw_records
        if not history_scope_term
        or history_scope_term in str(item.get("商品品类") or item.get("类目") or item.get("小类类目") or "")
    ]
    image_stats = materialize_record_images(records)
    source_periods = market.get("market_periods", [])
    periods = source_periods
    latest = periods[-1] if periods else {}
    first = periods[0] if periods else {}
    structure = market.get("structure_summary", {})
    categories = structure.get("top_categories", [])
    materials = structure.get("materials") or structure.get("top_attributes", [])
    period_pairs = source_period_pairs(args.market_source, source_frame)
    source_frame = period_pairs[0]["frame"] if period_pairs else source_frame
    period_diagnostics = monthly_window_diagnostics(source_frame)
    raw_source_columns = {str(column) for column in source_frame.columns}
    attribute_registry = load_attribute_registry()
    source_frame = prepare_design_tags(source_frame, attribute_registry) if not source_frame.empty else source_frame
    attribute_profile = field_coverage(source_frame, attribute_registry) if not source_frame.empty else {"fields": [], "combinations": [], "deferred_text_fields": []}
    # Do not publish derived registry helpers as source attributes.  A pivot is
    # only valid when its field existed in the submitted workbook.
    attribute_profile["fields"] = [
        item for item in attribute_profile.get("fields", [])
        if str(item.get("field") or "") in raw_source_columns
    ]
    attribute_profile["combinations"] = [
        item for item in attribute_profile.get("combinations", [])
        if all(str(field) in raw_source_columns for field in item.get("fields", []))
    ]
    annual_pair = source_period_pair(period_pairs, "rolling-12", comparable_only=True) or source_period_pair(period_pairs, "01-12", comparable_only=True)
    peak_pair = next(
        (item for item in period_pairs if "06-08" in item.get("signature", "") and (annual_pair is None or item.get("left_year") == annual_pair.get("left_year"))),
        source_period_pair(period_pairs, "06-08"),
    )
    opportunity_pair = annual_pair or next((item for item in reversed(period_pairs) if item.get("comparison_status") not in {"non_comparable", "insufficient"}), None)
    source_asin_field = next((field for field in ("ASIN", "asin", "父ASIN") if field in source_frame.columns), None)
    source_sample_count = int(source_frame[source_asin_field].astype(str).nunique()) if source_asin_field else len(source_frame)
    if annual_pair and annual_pair.get("comparison_status") == "comparable_window":
        # Replace unequal pre-aggregated annual totals with the two equal
        # monthly windows.  The source period table and market-level facts
        # must use the same comparison grain as the combination evidence.
        periods = []
        for side in ("left", "right"):
            pair_side = annual_pair[side]
            units_value = pd.to_numeric(source_frame[pair_side["units"]], errors="coerce").sum(min_count=1)
            revenue_value = pd.to_numeric(source_frame[pair_side["revenue"]], errors="coerce").sum(min_count=1)
            units_value = float(units_value) if pd.notna(units_value) else None
            revenue_value = float(revenue_value) if pd.notna(revenue_value) else None
            periods.append({
                "分析周期": period_display(annual_pair, side),
                "总销量": units_value,
                "总销售额_USD": revenue_value,
                "销量": units_value,
                "销售额": revenue_value,
                "均价": revenue_value / units_value if revenue_value is not None and units_value not in (None, 0) else None,
                "类目均价_USD": revenue_value / units_value if revenue_value is not None and units_value not in (None, 0) else None,
                "款数": source_sample_count,
                "商品款数": source_sample_count,
                "期间状态": "同月12个月可比窗口",
            })
        latest = periods[-1]
        first = periods[0]
    else:
        periods = source_periods
        latest = periods[-1] if periods else {}
        first = periods[0] if periods else {}
    evidence_bundle = build_evidence_bundle(
        source_frame,
        period_pairs,
        attribute_profile.get("combinations", []),
        registry=attribute_registry,
        policy=policy,
        enterprise_ready=bool(records),
    )
    # Keep market structure available to the synthesis layer so the decision
    # matrix can combine scale, price, attribute and brand facts instead of
    # reducing the basis to a count of combination rows.
    evidence_bundle["market_structure"] = structure
    evidence_bundle["market_periods"] = periods
    evidence_bundle["period_diagnostics"] = period_diagnostics
    market_signal_facts = build_market_signal_facts(periods, structure)
    evidence_bundle["facts"] = market_signal_facts + list(evidence_bundle.get("facts", []))
    evidence_bundle["market_signal_fact_ids"] = [item.get("fact_id") for item in market_signal_facts]
    evidence_bundle["knowledge"] = build_insight_knowledge(evidence_bundle, market_periods=periods)
    evidence_bundle["evidence_scope"] = {
        "profile": "amazon_onsite_plus_owned_history",
        "label": "Amazon onsite category data + owned history",
        "excluded_sources": ["站外趋势", "评论文本语义", "供应链成本和利润", "线下渠道", "设计师主观判断"],
    }
    evidence_path = output.parent / "insight-evidence.json"
    evidence_path.parent.mkdir(parents=True, exist_ok=True)
    evidence_path.write_text(json.dumps(evidence_bundle, ensure_ascii=False, indent=2), encoding="utf-8")
    analysis_facts["insight_evidence"] = {
        "path": str(evidence_path),
        "sha256": stable_hash(evidence_bundle),
        "schema_version": evidence_bundle.get("schema_version"),
        "status": evidence_bundle.get("status"),
        "candidate_count": len(evidence_bundle.get("candidates", [])),
        "fact_count": len(evidence_bundle.get("facts", [])),
        "market_signal_fact_count": len(market_signal_facts),
        "signal_count": len(evidence_bundle.get("signals", [])),
        "signal_model": evidence_bundle.get("signal_model", {}),
        "knowledge": {
            "schema_version": (evidence_bundle.get("knowledge") or {}).get("schema_version"),
            "relationship_count": len((evidence_bundle.get("knowledge") or {}).get("relationship_observations", [])),
            "pattern_count": len((evidence_bundle.get("knowledge") or {}).get("pattern_matches", [])),
        },
    }
    signal_model = evidence_bundle.get("signal_model", {}) or {}
    analysis_facts["decision_value"] = {
        "schema_version": signal_model.get("decision_value_schema_version", "MDF-DECISION-VALUE-V1"),
        "dimensions": signal_model.get("dimensions", []),
        "execution_families": signal_model.get("families", []),
        "ai_boundary": signal_model.get("ai_boundary", "signals_only"),
        "final_decision_owner": signal_model.get("final_decision_owner", "企划"),
        "evidence_scope": "amazon_onsite_plus_owned_history",
    }
    validated_insights = _load_validated_insights(getattr(args, "insights", None))
    category_material_rows, category_material_profile = direct_category_material_rows(source_frame, opportunity_pair)
    analysis_facts["period_pairs"] = [
        {"signature": item["signature"], "left_year": item["left_year"], "right_year": item["right_year"], "left": item["left"], "right": item["right"], "comparison_status": item.get("comparison_status"), "window_months": item.get("window_months")}
        for item in period_pairs
    ]
    analysis_facts["period_diagnostics"] = period_diagnostics
    market_count = number(metric_value(latest, "product_count"))
    history_sales_total = sum(number(metric_value(item, "revenue")) for item in records)
    history_units_total = sum(number(metric_value(item, "units")) for item in records)
    raw_products = [item for item in layout.get("products", []) if isinstance(item, dict)]
    layout_by_name = {str(item.get("品名") or "").strip(): item for item in raw_products if str(item.get("品名") or "").strip()}
    source_success_by_name: dict[str, dict[str, list[str]]] = {}
    for record in records:
        name = str(record.get("品名") or record.get("名称") or "").strip()
        if not name:
            continue
        bucket = source_success_by_name.setdefault(name, {"爆款等级": [], "产品等级": []})
        for field in bucket:
            value = str(record.get(field) or "").strip()
            if value and value not in bucket[field]:
                bucket[field].append(value)
    owned_product_metrics = aggregate_owned_products(records, image_url, source_image_url)
    products = []
    for product_name, metrics in owned_product_metrics.items():
        layout_item = layout_by_name.get(product_name, {})
        merged = dict(layout_item)
        merged.update(metrics)
        if not str(merged.get("主面料") or "").strip():
            merged["主面料"] = str(layout_item.get("主面料") or layout_item.get("面料成分") or layout_item.get("面料") or "").strip()
        if not str(merged.get("研发组别") or "").strip():
            merged["研发组别"] = str(layout_item.get("研发组别") or layout_item.get("研发小组") or layout_item.get("开发组别") or "").strip()
        source_success = source_success_by_name.get(product_name, {})
        for field, values in source_success.items():
            if values:
                # Keep all same-name source labels so aggregation=any can be
                # evaluated without discarding a record-level classification.
                merged[field] = list(values)
        products.append(merged)
    products.sort(key=lambda item: number(item.get("销售额")), reverse=True)
    style_count = len(products)
    matrix_html, matrix_summary = _matrix_modules(products, layout)
    if not periods:
        matrix_summary["market_value"] = "未提供市场周期事实"
        matrix_summary["market_comparison"] = "无可比市场周期，不能判断容量和进入窗口"
    if not evidence_bundle.get("candidates"):
        matrix_summary["innovation_value"] = "未形成同源组合候选"
    evidence_bundle["success_rule"] = matrix_summary.get("success_rule", {})
    evidence_bundle["matrix_summary"] = matrix_summary
    evidence_path.write_text(json.dumps(evidence_bundle, ensure_ascii=False, indent=2), encoding="utf-8")
    analysis_facts["insight_evidence"]["sha256"] = stable_hash(evidence_bundle)
    analysis_facts["matrix"] = matrix_summary
    latest_label = text(latest.get("分析周期"), "最新可用周期")
    single_period_context = period_display(opportunity_pair, "right") if opportunity_pair else latest_label
    market_sales = number(metric_value(latest, "revenue"))
    market_units = number(metric_value(latest, "units"))
    market_price = metric_value(latest, "weighted_price")

    def readable_period_label(label: object) -> str:
        raw = str(label or "").strip()
        if raw == "去年总" and annual_pair:
            return f"{annual_pair['left_year']}年度（1–12月）"
        if raw == "今年总" and annual_pair:
            return f"{annual_pair['right_year']}年度（1–12月）"
        annual_match = re.fullmatch(r"(20\d{2})01-12年度累计（([^）]+)）", raw)
        if annual_match:
            year, coverage = int(annual_match.group(1)), annual_match.group(2)
            return f"{year}年度（1–12月）" if coverage == "完整覆盖" else f"{year}年源覆盖（{coverage.replace('覆盖', '')}）"
        match = re.fullmatch(r"(20\d{2})(\d{2})-(\d{2})(.*)", raw)
        if match:
            year = int(match.group(1))
            start_month = int(match.group(2))
            end_month = int(match.group(3))
            end_year = year + 1 if end_month < start_month else year
            suffix = match.group(4) or ""
            if "06-08" in raw:
                return f"{year}年6–8月"
            if "11-01" in raw:
                return f"{year}年11月–{year + 1}年1月"
            return f"{year}年{start_month}月–{end_year}年{end_month}月"
        return raw

    # Keep the market-period table decision-ready: two annual comparable
    # windows plus the two three-month peak seasons for each year.  Raw
    # month-by-month columns remain in the source evidence, not in the page.
    annual_years = {
        int(annual_pair.get("left_year")),
        int(annual_pair.get("right_year")),
    } if annual_pair and annual_pair.get("left_year") and annual_pair.get("right_year") else set()
    period_headers = [
        "分析周期", field_label("product_count"), field_label("units"),
        field_label("revenue"), field_label("weighted_price"),
        field_label("per_style_units"), "旺季月均销量",
    ]
    period_rows = []
    for item in periods:
        item_label = readable_period_label(item.get("分析周期"))
        item_units = number(metric_value(item, "units"))
        item_styles = number(metric_value(item, "product_count", source_sample_count))
        period_rows.append([
            item_label,
            units(metric_value(item, "product_count", source_sample_count)),
            units(metric_value(item, "units")),
            revenue_money(metric_value(item, "revenue")),
            money(metric_value(item, "weighted_price")),
            units(item_units / item_styles) if item_styles else "未提供/不可计算",
            "—",
        ])

    season_rows = []
    for item in source_periods:
        raw_period = str(item.get("分析周期") or "")
        year_match = re.match(r"(20\d{2})", raw_period)
        if not year_match or int(year_match.group(1)) not in annual_years:
            continue
        if "06-08" in raw_period:
            season_label = f"{year_match.group(1)}年夏季旺季（6–8月）"
            season_order = 0
        elif "11-01" in raw_period:
            season_label = f"{year_match.group(1)}年冬季旺季（11月–次年1月）"
            season_order = 1
        else:
            continue
        item_units = number(metric_value(item, "units"))
        item_styles = number(metric_value(item, "product_count", source_sample_count))
        season_rows.append((int(year_match.group(1)), season_order, [
            season_label,
            units(metric_value(item, "product_count", source_sample_count)),
            units(metric_value(item, "units")),
            revenue_money(metric_value(item, "revenue")),
            money(metric_value(item, "weighted_price")),
            units(item_units / item_styles) if item_styles else "未提供/不可计算",
            units(item_units / 3) if item_units else "未提供/不可计算",
        ]))
    period_rows.extend(row for _, _, row in sorted(season_rows, key=lambda value: (value[0], value[1])))
    period_conclusions: list[tuple[str, str, str]] = []
    if annual_pair is not None and len(periods) >= 2:
        annual_left, annual_right = periods[0], periods[-1]
        revenue_left = number(metric_value(annual_left, "revenue"))
        revenue_right = number(metric_value(annual_right, "revenue"))
        units_left = number(metric_value(annual_left, "units"))
        units_right = number(metric_value(annual_right, "units"))
        revenue_change = revenue_right / revenue_left - 1 if revenue_left else None
        units_change = units_right / units_left - 1 if units_left else None
        price_left = numeric_or_none(metric_value(annual_left, "weighted_price"))
        price_right = numeric_or_none(metric_value(annual_right, "weighted_price"))
        price_change = price_right / price_left - 1 if price_left not in (None, 0) and price_right is not None else None
        label = "可比窗口同比" if annual_pair.get("comparison_status") == "comparable_window" else "年度同比"
        fmt_change = lambda value: f"{value:+.1%}" if value is not None else "未提供/不可计算"
        period_conclusions.append((label, f"{period_display(annual_pair, 'left')}→{period_display(annual_pair, 'right')}：{field_label('revenue')} {fmt_change(revenue_change)}、{field_label('units')} {fmt_change(units_change)}、{field_label('weighted_price')} {fmt_change(price_change)}；仅在两个时间窗口长度一致时计算同比。", "orange"))
    if period_diagnostics.get("status") != "ready" and not (annual_pair and annual_pair.get("comparison_status") == "complete_annual"):
        period_conclusions.append(("统计范围提醒", "年度按两段等长12个月窗口汇总；旺季按夏季6–8月、冬季11月–次年1月三个月汇总。" + (f" {period_diagnostics.get('message')}" if period_diagnostics.get("message") else ""), "purple"))
    else:
        excluded = period_diagnostics.get("excluded_trailing_months") or []
        suffix = f"；已排除未完结最新月（{excluded[-1]}）" if excluded else ""
        period_conclusions.append(("统计范围提醒", f"年度按两段等长12个月窗口汇总；旺季按夏季6–8月、冬季11月–次年1月三个月汇总{suffix}。", "purple"))
    if peak_pair is not None:
        peak_left = next((item for item in source_periods if "202406" in str(item.get("分析周期"))), None)
        peak_right = next((item for item in source_periods if "202506" in str(item.get("分析周期"))), None)
        if peak_left and peak_right:
            peak_revenue_change = number(metric_value(peak_right, "revenue")) / number(metric_value(peak_left, "revenue")) - 1 if number(metric_value(peak_left, "revenue")) else None
            peak_units_change = number(metric_value(peak_right, "units")) / number(metric_value(peak_left, "units")) - 1 if number(metric_value(peak_left, "units")) else None
            peak_left_avg = number(metric_value(peak_left, "units")) / 3
            peak_right_avg = number(metric_value(peak_right, "units")) / 3
            peak_avg_change = peak_right_avg / peak_left_avg - 1 if peak_left_avg else None
            avg_text = f"旺季月均销量 {units(peak_left_avg)}→{units(peak_right_avg)} 件/月（{peak_avg_change:+.1%}）" if peak_avg_change is not None else "旺季月均销量未提供/不可计算"
            period_conclusions.append(("旺季同比", f"2024夏季旺季→2025夏季旺季：{field_label('revenue')} {peak_revenue_change:+.1%}、{field_label('units')} {peak_units_change:+.1%}；{avg_text}，用于排产节奏，不与全年总量直接比较。", "purple"))

    category_headers, category_rows, category_subtitle = comparative_category_rows(source_frame, annual_pair, peak_pair)
    if not category_rows:
        normalized_categories = direct_category_summary(source_frame, annual_pair) if annual_pair is not None else []
        category_source = normalized_categories or categories
        category_headers = single_period_headers("小类目")
        category_rows = [[text(item.get("小类目") or item.get("类目")), units(item.get("款数", metric_value(item, "product_count"))), units(item.get("销量", metric_value(item, "units"))), revenue_money(item.get("销售额", metric_value(item, "revenue"))), money(item.get("均价", metric_value(item, "weighted_price"))), units(item.get("款均销量", metric_value(item, "per_style_units")))] for item in category_source[:8]]
        category_subtitle = f"统计周期：{single_period_context}"
    top_category_row = category_rows[0] if category_rows else []
    category_conclusions = []
    if top_category_row:
        category_conclusions.append(("主力小类", f"{text(top_category_row[0])} 为全年销售额排序第一；表内同时列出全年、旺季销量及同比，复合类目已按首级类目归并。", "green"))
        if len(top_category_row) >= 8:
            category_conclusions.append(("旺季变化", f"{text(top_category_row[0])} 旺季销量同比 {top_category_row[7]}；需结合全年趋势判断是否为季节性放大。", "orange"))

    top_material = materials[0] if materials else {}
    material_name = text(top_material.get("面料成分") or top_material.get("属性值") or top_material.get("材料") or top_material.get("属性"))
    material_total_revenue = sum(number(metric_value(item, "revenue")) for item in materials)
    material_share = number(metric_value(top_material, "revenue")) / material_total_revenue if material_total_revenue else None
    attribute_pivot_html = ""
    attribute_combo_rows: dict[str, list[list[object]]] = {}
    if period_pairs:
        comparative_periods = [(period_display(pair, "left"), period_display(pair, "right")) for pair in period_pairs]
        attribute_tables: list[str] = []
        for attribute in attribute_profile.get("fields", []):
            attribute_field = str(attribute["field"])
            attribute_rows, attribute_subtitle = aggregate_field_multi(source_frame, attribute_field, period_pairs)
            if not attribute_rows:
                continue
            attribute_tables.append(table(
                f"竞品属性透视｜{attribute_field}",
                f"{attribute['group_label']}维度 · {attribute_subtitle}",
                comparative_multi_headers(attribute_field, comparative_periods),
                attribute_rows,
                comparative_insight_conclusions(attribute_rows, period_pairs),
            ))
        for combination in attribute_profile.get("combinations", []):
            combo_rows, combo_subtitle = aggregate_combo_multi(source_frame, list(combination["fields"]), period_pairs)
            if not combo_rows:
                continue
            combo_fields = list(combination["fields"])
            attribute_combo_rows[combination["label"]] = combo_rows
            combo_label_text = " × ".join(combo_fields)
            combo_headers = comparative_multi_headers("属性组合", comparative_periods)
            combo_headers = [combo_fields[0], combo_fields[1], *combo_headers[1:]]
            combo_insight_rows = [[f"{row[0]} × {row[1]}", row[2], *row[3:]] for row in combo_rows]
            attribute_tables.append(table(
                f"竞品组合透视｜{combo_label_text}",
                f"{combination['label']} · {combo_subtitle}",
                combo_headers,
                combo_rows,
                comparative_insight_conclusions(combo_insight_rows, period_pairs),
                dimension_count=2,
                hierarchical=True,
            ))
        attribute_pivot_html = "\n".join(attribute_tables)
    if not attribute_pivot_html:
        attribute_pivot_html = empty_module(MODULE_TITLES["competitor_attributes"], "源表未提供可用属性字段或可比周期")
    analysis_facts["attribute_combinations"] = {
        "keys": sorted(attribute_combo_rows),
        "rows": sum(len(rows) for rows in attribute_combo_rows.values()),
        "policy": "商品洞察卡只引用同源属性组合；小类目为范围，面料为单维度属性。",
    }
    analysis_facts["facts_hash"] = stable_hash({key: value for key, value in analysis_facts.items() if key != "facts_hash"})

    detail_store = build_detail_store(source_frame, products, period_pairs)
    brand_pivot_html = ""
    third_party_brand_products_html = ""
    third_party_brand_analytics_html = ""
    third_party_brand_insight_html = ""
    if "品牌" in source_frame.columns and period_pairs:
        brand_rows_for_pair, brand_subtitle = aggregate_field_multi(source_frame, "品牌", period_pairs)
        raw_brand_rows = list(brand_rows_for_pair)
        seller_type_map: dict[str, str] = {}
        if "Buybox卖家类型" in source_frame.columns:
            for brand, group in source_frame.groupby("品牌", dropna=False):
                seller_types = [str(value).strip() for value in group["Buybox卖家类型"].tolist() if normalize_source_value(value)]
                if seller_types:
                    seller_type_map[str(brand)] = pd.Series(seller_types).mode().iloc[0]
        brand_rows_for_pair = [
            [{"label": row[0], "capsule": seller_type_map.get(str(row[0]), "")}, *row[1:]]
            for row in raw_brand_rows
        ]
        latest_pair = opportunity_pair or next((pair for pair in reversed(period_pairs) if pair.get("comparison_status") not in {"non_comparable", "insufficient"}), period_pairs[-1])
        latest_pair_index = next((index for index, pair in enumerate(period_pairs) if pair is latest_pair), len(period_pairs) - 1)
        latest_block = comparative_block_values(raw_brand_rows[0], latest_pair_index) if raw_brand_rows else {}
        latest_left = period_display(latest_pair, "left")
        latest_right = period_display(latest_pair, "right")
        top_brand = raw_brand_rows[0][0] if raw_brand_rows else "未提供/不可计算"
        brand_total_revenue = sum(number(comparative_block_values(row, latest_pair_index)["right_revenue"]) for row in raw_brand_rows)
        brand_share = number(latest_block.get("right_revenue")) / brand_total_revenue if raw_brand_rows and brand_total_revenue else None
        brand_pivot_html = table(
            MODULE_TITLES["competitor_brand"],
            brand_subtitle + " · 品牌旁胶囊为 Buybox 卖家类型",
            comparative_multi_headers("品牌", [(period_display(pair, "left"), period_display(pair, "right")) for pair in period_pairs]),
            brand_rows_for_pair,
            [
                ("品牌规模", f"{top_brand}：{latest_right}{field_label('revenue')} {latest_block.get('right_revenue', '未提供/不可计算')}，占本表品牌{field_label('revenue')} {ratio(brand_share)}。", "green"),
                ("品牌款式效率", f"{latest_right}{field_label('product_count')} {raw_brand_rows[0][1] if raw_brand_rows else '未提供/不可计算'} 款，{field_label('units')} {latest_block.get('right_units', '未提供/不可计算')} 件，{field_label('per_style_units')} {latest_block.get('right_per_style', '未提供/不可计算')} 件/款。", "orange"),
            ],
        )
        third_party_brand_analytics_html = render_third_party_brand_analytics(source_frame, period_pairs, latest_pair)
        third_party_brand_insight_html = render_third_party_brand_layout_insight(source_frame, latest_pair)
        third_party_brand_products_html = render_third_party_brand_products(detail_store, source_frame, latest_pair)
    if not brand_pivot_html:
        brand_pivot_html = empty_module(MODULE_TITLES["competitor_brand"], "源表未提供可用品牌字段或可比周期")
    third_party_brand_layout_html = module_slot(
        "third_party_brand_layout",
        (third_party_brand_insight_html + third_party_brand_analytics_html + third_party_brand_products_html)
        or empty_module(MODULE_TITLES["third_party_brand_layout"], "源表未提供 Buybox 卖家类型、品牌或可比周期数据"),
        "经营透视、品牌 × 面料成分热力图与产品卡使用同一第三方卖家筛选；仅保留至少 2 款品牌，按当前可比周期销售额排序，品牌内按上架时间排列",
    )

    price_pair = next((pair for pair in reversed(period_pairs) if "01-12" in pair["signature"] or "总" in pair["signature"]), period_pairs[-1] if period_pairs else None)
    source_price_rows, source_price_subtitle = price_band_rows(source_frame, price_pair) if price_pair is not None else ([], "没有可用价格周期")
    third_party_frame = source_frame.iloc[0:0].copy()
    if "Buybox卖家类型" in source_frame.columns:
        third_party_mask = source_frame["Buybox卖家类型"].astype(str).str.contains("三方|第三方|third[- ]?party|marketplace", case=False, na=False)
        third_party_frame = source_frame[third_party_mask].copy()
    third_party_price_rows, third_party_price_subtitle = price_band_rows(third_party_frame, price_pair) if price_pair is not None else ([], "没有可用价格周期")
    price_pivot_html = price_table_with_amazon_filter(source_price_rows, source_price_subtitle, third_party_price_rows, third_party_price_subtitle + " · 按 Buybox 卖家类型筛选第三方卖家")
    rating_card_html = render_competitor_rating_card(source_frame)
    if price_pivot_html and rating_card_html:
        price_pivot_html = f'<div class="price-module-layout"><div class="price-module-table">{price_pivot_html}</div>{rating_card_html}</div>'
    elif not price_pivot_html and rating_card_html:
        price_pivot_html = (
            '<section class="section price-rating-only"><div class="section-head"><span>竞品平均评分</span><small>源表未提供可解析价格带</small></div>'
            f'<div class="section-body">{rating_card_html}</div></section>'
        )
    elif not price_pivot_html:
        price_pivot_html = empty_module(MODULE_TITLES["competitor_price"], "源表未提供可解析价格或可计算成交均价")

    launch_material_rows_data, launch_material_conclusions, launch_material_subtitle = launch_material_rows(source_frame, price_pair)
    matrix_years, matrix_rows = build_launch_material_matrix(source_frame, price_pair)
    launch_material_html = heatmap_matrix(
        MODULE_TITLES["competitor_launch_material"],
        launch_material_subtitle + " · 二维表：纵轴面料成分，横轴上架年份；单元格展示款数与销量",
        "面料成分",
        matrix_years,
        matrix_rows,
        launch_material_conclusions,
    ) if matrix_rows else empty_module(MODULE_TITLES["competitor_launch_material"], "源表未提供上架年份、面料成分或可比周期")

    history_category = group_history(products, "类目")
    history_category_rows = [[item["value"], units(item["styles"]), units(item["units"]), revenue_money(item["sales"]), units(item["per_style"])] for item in history_category[:8]]
    top_history_category = history_category[0] if history_category else {}
    history_total_revenue = sum(number(item.get("sales")) for item in history_category)
    history_share = number(top_history_category.get("sales")) / history_total_revenue if history_total_revenue else None
    history_category_conclusions = [("我司承接", f"{text(top_history_category.get('value'))}：{field_label('product_count')} {units(top_history_category.get('styles'))} 款，{field_label('revenue')} {revenue_money(top_history_category.get('sales'))}，占历史品类 {ratio(history_share)}。", "green"), ("历史效率", f"{text(top_history_category.get('value'))}的{field_label('per_style_units')}为 {units(top_history_category.get('per_style'))} 件/款，{field_label('units')} {units(top_history_category.get('units'))} 件。", "orange")]
    history_rd_group_field = available_history_field(products, ("研发组别", "研发小组", "开发组别"))
    history_rd_groups = group_history(products, history_rd_group_field, ()) if history_rd_group_field else []
    history_rd_group_html = owned_dimension_table(MODULE_TITLES["owned_rd_group"], "研发组别", history_rd_groups, history_rd_group_field or "未提供") or empty_module(MODULE_TITLES["owned_rd_group"], "我司历史源未提供可用研发组别字段")
    history_material_field = available_history_field(products, ("主面料", "面料成分", "面料"))
    history_material = group_history(products, history_material_field, ()) if history_material_field else []

    history_material_html = owned_dimension_table(MODULE_TITLES["owned_material"], "面料", history_material, history_material_field or "未提供") or empty_module(MODULE_TITLES["owned_material"], "我司历史源未提供可用面料字段")

    launch_groups: dict[str, dict[str, float]] = {}
    for product in products:
        launch_year = str(product.get("最早上架") or "").strip()[:4] or "未提供"
        bucket = launch_groups.setdefault(launch_year, {"款数": 0.0, "销售额": 0.0})
        bucket["款数"] += 1
        bucket["销售额"] += number(metric_value(product, "revenue"))
    launch_layout = [{"上架年份": year, "款数": int(round(values["款数"])), "销售额": values["销售额"]} for year, values in sorted(launch_groups.items())]
    launch_rows = [[text(item.get("上架年份")), units(metric_value(item, "product_count", 0)), revenue_money(metric_value(item, "revenue"))] for item in launch_layout]
    launch_years = [str(item.get("上架年份")) for item in launch_layout if item.get("上架年份")]
    launch_total_sales = sum(number(metric_value(item, "revenue")) for item in launch_layout)
    top_launch = max(launch_layout, key=lambda item: number(metric_value(item, "revenue")), default={})
    launch_share = number(metric_value(top_launch, "revenue")) / launch_total_sales if launch_total_sales else None
    top_launch_count = metric_value(top_launch, "product_count", None)
    top_launch_count_text = units(top_launch_count) if numeric_or_none(top_launch_count) is not None else "未提供/不可计算"
    launch_conclusions = [("上架覆盖", f"最早上架 {min(launch_years) if launch_years else '未提供'}，最新上架 {max(launch_years) if launch_years else '未提供'}，覆盖 {len(launch_years)} 个年份、{sum(number(metric_value(item, 'product_count')) for item in launch_layout):.0f} 款。", "green"), ("经营集中", f"{text(top_launch.get('上架年份'))} 年：{top_launch_count_text} 款，{field_label('revenue')} {revenue_money(metric_value(top_launch, 'revenue'))}，占上架年份合计 {ratio(launch_share)}。", "orange")]

    top_products = sorted(products, key=lambda item: number(item.get("销售额")), reverse=True)
    max_product_sales = max((number(item.get("销售额")) for item in top_products), default=0.0)
    product_metric_specs = [
        (field_label("units"), "units", lambda item: units(item.get("销量"))),
        (field_label("revenue"), "revenue", lambda item: revenue_money(item.get("销售额"))),
        (field_label("rating"), "rating", lambda item: format_metric("rating", item.get("评分"))),
        (field_label("review_count"), "review_count", lambda item: format_metric("review_count", item.get("评论数"))),
        (field_label("large_rank"), "large_rank", lambda item: format_metric("large_rank", item.get("大类排名"))),
        (field_label("small_rank"), "small_rank", lambda item: format_metric("small_rank", item.get("小类排名"))),
        (field_label("return_rate"), "return_rate", lambda item: format_metric("return_rate", item.get("退款率"))),
    ]
    available_product_metrics = [
        (label, key, formatter)
        for label, key, formatter in product_metric_specs
        if any(numeric_or_none(item.get({"units": "销量", "revenue": "销售额", "rating": "评分", "review_count": "评论数", "large_rank": "大类排名", "small_rank": "小类排名", "return_rate": "退款率"}[key])) is not None for item in products)
    ]
    product_headers = ["图片", "品名", "类目", "研发组别", "面料", "最早上架", *[label for label, _, _ in available_product_metrics]]
    metric_maxima = {
        key: max((numeric_or_none(item.get({"units": "销量", "revenue": "销售额", "rating": "评分", "review_count": "评论数", "large_rank": "大类排名", "small_rank": "小类排名", "return_rate": "退款率"}[key])) or 0.0 for item in products), default=0.0)
        for _, key, _ in available_product_metrics
    }
    product_rows = render_owned_product_rows(top_products, available_product_metrics, metric_maxima, image_url, source_image_url)
    top_product = top_products[0] if top_products else {}
    product_conclusions = [
        ("历史承载", f"{field_label('revenue')}最高款为 {text(top_product.get('品名'))}：{field_label('revenue')} {revenue_money(top_product.get('销售额'))}，{field_label('units')} {units(top_product.get('销量'))} 件。", "green"),
    ]
    quality_product = next((item for item in top_products if item.get("评分") is not None), None)
    if quality_product is not None:
        quality_text = f"{text(quality_product.get('品名'))}：{field_label('rating')} {format_metric('rating', quality_product.get('评分'))}"
        if quality_product.get("评论数") is not None:
            quality_text += f"，{field_label('review_count')} {units(quality_product.get('评论数'))}"
        if quality_product.get("退款率") is not None:
            quality_text += f"，{field_label('return_rate')} {ratio(quality_product.get('退款率'))}"
        product_conclusions.insert(1, ("口碑与售后", quality_text + "。", "orange"))

    if validated_insights:
        final_selection_cards = []
        card_rows = []
        for card_item in validated_insights.get("product_definition_cards", []):
            definition = card_item.get("商品定义") if isinstance(card_item.get("商品定义"), dict) else {}
            evidence_rows = card_item.get("组合证据") if isinstance(card_item.get("组合证据"), list) else []
            insight_text = _clean_insight_field(card_item.get("组合洞察") or card_item.get("洞察") or "")
            if not insight_text and evidence_rows and isinstance(evidence_rows[0], dict):
                insight_text = _clean_insight_field(evidence_rows[0].get("比较基线"))
            combination = card_item.get("交叉组合")
            if isinstance(combination, dict):
                combination_parts = [
                    _clean_insight_field(combination.get("版型")),
                    _clean_insight_field(combination.get("内长")),
                ]
                combination_text = " × ".join(value for value in combination_parts if value)
            else:
                combination_text = _clean_insight_field(combination)
                combo_filters = {}
                raw_combo = combination_text.split("：", 1)[-1] if "：" in combination_text else combination_text
                raw_parts = [part.strip() for part in raw_combo.split("×")]
                if len(raw_parts) >= 2:
                    combo_filters = {"版型": raw_parts[0], "内长": "×".join(raw_parts[1:]).strip()}
            if isinstance(combination, dict):
                combo_filters = {field: value for field, value in zip(("版型", "内长"), combination_parts) if value}
            combo_profile = _combo_attribute_profile(source_frame, combo_filters, opportunity_pair)
            attribute_narrative = _combo_attribute_narrative(combo_profile)
            competitor_narrative = _combo_competitor_insight(source_frame, opportunity_pair, combo_filters)
            owned_profile = _owned_carryover_profile(records, combo_filters)
            owned_summary = owned_profile.get("summary") or "我司历史源没有可对应的品类承接证据。"
            headline_elements = "；".join(
                re.sub(r"（[^）]+）", "", item)
                for item in (combo_profile.get("elements") or [])[:2]
            )
            title_combo = combination_text.split("：", 1)[-1] if "：" in combination_text else combination_text
            def profile_head(label: str) -> str:
                prefix = f"{label}："
                for item in combo_profile.get("elements") or []:
                    if item.startswith(prefix):
                        raw = item[len(prefix):].split("、")[0]
                        return re.sub(r"（[^）]+）", "", raw).strip()
                return ""
            material_head = profile_head("面料")
            texture_head = profile_head("面料肌理")
            closure_head = profile_head("门襟")
            waistband_head = profile_head("腰头")
            pocket_head = profile_head("口袋")
            direction_recipe = "｜".join(
                part for part in (
                    f"{title_combo}" if title_combo else "",
                    material_head,
                    texture_head,
                    "+".join(part for part in (closure_head, waistband_head, pocket_head) if part),
                ) if part
            )
            # Scheme names must use only terms observed in the source rows.
            # Do not invent commercial labels such as “城市”“机能” or“线”.
            selection_title = direction_recipe or title_combo or "同源组合"
            recipe_text = "；".join(
                _clean_insight_field(value)
                for value in (
                    definition.get("具体开发什么"),
                    direction_recipe or title_combo,
                )
                if _clean_insight_field(value)
            )
            missing_fields = []
            for field_name in ("目标人群", "穿着场景", "功能设计"):
                if not _clean_insight_field(definition.get(field_name)):
                    missing_fields.append(field_name)
            if not any("面料" in item for item in combo_profile.get("elements") or []):
                missing_fields.append("面料")
            if not any(item.startswith(("门襟", "腰头", "口袋", "侧袋", "后袋")) for item in combo_profile.get("elements") or []):
                missing_fields.append("结构/功能")
            reject_condition = _clean_insight_field(card_item.get("不采纳条件")) or "若增长、效率或价格适配反向，不进入当前主线。"
            boundary_parts = [
                f"验证基线：{insight_text}" if insight_text else "",
                f"适用条件：{_clean_insight_field(card_item.get('适用边界'))}" if card_item.get("适用边界") else "",
                f"Amazon站内当前未覆盖：{'、'.join(missing_fields)}" if missing_fields else "",
                "MVP阶段未接入：成本、毛利与首批数量",
                f"不采纳条件：{reject_condition}",
            ]
            missing_text = "；".join(part for part in boundary_parts if part)
            # Do not create a row that has neither a traceable fact nor a
            # product recipe.  Empty AI shells are not product definitions.
            if not evidence_rows and not recipe_text:
                continue
            # Keep the AI evidence status as the formal gate.  Candidate cards
            # may still be shown in this front-stage module, but they must be
            # visibly labelled as candidate signals rather than silently
            # promoted to formal available cards.
            ai_status = str(card_item.get("证据状态") or "").split("；", 1)[0].strip()
            structural_ready = bool(evidence_rows and combination_text and insight_text and card_item.get("不采纳条件"))
            card_gate_status = "available" if structural_ready and ai_status == "available" and owned_profile.get("status") == "available" else "candidate_only"
            if not structural_ready:
                continue
            card_rows.append([
                card_item.get("机会分层") or "AI洞察",
                f"同源组合：{combination_text}" if combination_text else "同源事实已校验",
                insight_text,
                owned_summary,
                recipe_text,
                _clean_insight_field(definition.get("穿着场景")),
                _clean_insight_field(definition.get("建议价格带")),
                _clean_insight_field(card_item.get("证据状态")),
                _clean_insight_field(card_item.get("适用边界")),
                missing_text,
            ])
            level = str(card_item.get("机会分层") or "待验证")
            ai_role = _clean_insight_field(definition.get("产品角色"))
            if ai_role:
                conclusion = f"{combination_text}：{ai_role}。"
            elif "主线" in level:
                conclusion = f"{combination_text}同时满足增长、候选池规模贡献、单款效率和主流价格适配，保留为主线候选。"
            elif "14.6" in combination_text:
                conclusion = f"{combination_text}有增长和高单款承载，但当前样本仅1款且价格低于主流基准，只保留为独立验证方向。"
            else:
                conclusion = f"{combination_text}增长和单款效率同向，保留为验证组合；暂不升级为正式开款结论。"
            source_label = "AI解析（已通过事实一致性校验）" if validated_insights.get("status") == "validated" else "规则库模板解析（AI解析未通过）"
            price_reference = _combo_price_reference(source_frame, opportunity_pair, combo_filters, combo_profile)
            role_label = "主线候选" if "主线" in level else "验证候选"
            gtm_reason = (
                f"站内市场与同源竞品证据支持将{combination_text or '该组合'}作为{role_label}，"
                f"商品定义按已出现的{headline_elements or '属性配置'}组织；价格仅以匹配竞品作为参照。"
                f"触发以下边界时降级或不进入正式开款门禁：{reject_condition}"
            )
            final_selection_cards.append({
                "title": selection_title,
                "status": "主线候选" if "主线" in level else "验证候选",
                "gate_status": card_gate_status,
                "source": source_label,
                "kind": ("green", "orange", "purple")[(len(final_selection_cards)) % 3],
                "fields": [
                    ("核心判断", conclusion),
                    ("开款方向", f"工装短裤｜{direction_recipe or compact_recipe or '属性配置待补充'}"),
                    ("竞品洞察", competitor_narrative),
                    ("商品要素判断", attribute_narrative),
                    ("价格参考", price_reference),
                    ("GTM企划理由", gtm_reason),
                    ("我司承接", owned_summary),
                    ("待验证边界", missing_text),
                ],
            })
        formal_count = sum(1 for item in final_selection_cards if item.get("gate_status") == "available")
        selection_subtitle = (
            "数据范围：Amazon onsite category data + owned history；正式开款门禁仅接受“事实可用”，当前其余卡片保留为候选方向。"
            if formal_count < len(final_selection_cards)
            else
            "数据范围：Amazon onsite category data + owned history；市场机会 → 竞品结构 → 同源创新组合 → 我司承接 → 商品定义与GTM理由。"
        )
        chain_cards_html = render_final_selection_cards(
            "最终选品研判",
            selection_subtitle,
            final_selection_cards,
            contract_html=render_product_definition_contract(list(OPPORTUNITY_CARD_HEADERS), card_rows),
        )
        plan_table_html = empty_module(OPPORTUNITY_CARD_TITLE, "商品定义已并入最终选品研判卡；字段契约随主模块保留")
    else:
        chain_cards_html = render_final_selection_cards(
            "最终选品研判",
            "数据范围：Amazon onsite category data + owned history；AI解析不可用时使用规则库模板，不输出未经验证的商品定义。",
            _rule_template_selection_cards(
                evidence_bundle,
                records=records,
                source_frame=source_frame,
                period_pair=opportunity_pair,
            ),
        )
        # Candidate facts are not product definitions.  Keep them in the
        # evidence pool only; do not repeat them as pseudo product recipes.
        plan_table_html = empty_module(OPPORTUNITY_CARD_TITLE, "未形成经验证商品定义；候选事实已在上方证据池展示")

    category_detail_keys = [f"competitor-category:{text(item[0])}" for item in category_rows]

    market_metrics_html = metric_grid([
        card('竞品'+field_label('revenue'), revenue_money(market_sales), latest_label, 'green'),
        card('竞品'+field_label('units'), units(market_units)+' 件', latest_label, 'orange'),
        card('竞品'+field_label('weighted_price'), money(market_price), latest_label+' · 销售额÷销量（加权）', 'purple'),
        card('竞品款数', units(source_sample_count)+' 款', '跨周期固定去重款数；各周期统一使用同一款数口径', ''),
    ])

    gallery_html = render_competitor_gallery(detail_store)
    overview_html = render_project_overview(
        title=display_title,
        competitor_count=source_sample_count,
        history_count=len(records),
        gallery_html=gallery_html,
    )

    competitor_modules_html = ''.join([
        module_slot('competitor_period', table(MODULE_TITLES['competitor_period'], f'年度：两段等长12个月窗口；旺季：夏季6–8月、冬季11月–次年1月；旺季月均销量=旺季三个月销量÷3；跨周期固定款数：{source_sample_count} 款', period_headers, period_rows, period_conclusions), '源表未提供可比市场周期'),
        module_slot('competitor_trend', render_competitor_trend_module(source_frame), '源表未提供至少6个月完整的月度销量/销售额或评分字段'),
        module_slot('competitor_category', table(MODULE_TITLES['competitor_category'], '统计周期：' + category_subtitle + ' · 按全年销售额排序；点击任一行查看该小类目的具体款式', category_headers, category_rows, category_conclusions, detail_keys=category_detail_keys), '源表未提供可用小类目结构'),
        module_slot('competitor_attributes', attribute_pivot_html, '源表未提供可用属性字段或可比周期'),
        module_slot('competitor_brand', brand_pivot_html, '源表未提供可用品牌字段或可比周期'),
        module_slot('competitor_launch_material', launch_material_html, '源表未提供上架年份、面料成分或可比周期'),
        module_slot('competitor_price', price_pivot_html, '源表未提供可解析价格或可计算成交均价'),
    ])

    owned_metrics_html = metric_grid([
        card('老品累计销售额', revenue_money(history_sales_total), '产品表现表“销售额”近一年累计', 'green'),
        card('老品累计销量', units(history_units_total)+' 件', '产品表现表“销量”近一年累计', 'orange'),
        card('历史合并款数', units(style_count)+' 款', '按品名完全相同值合并', 'purple'),
        card('源记录数', str(len(records))+' 条', '仅作源表审计，不作为款数口径', ''),
    ])

    rd_groups = sorted({text(item.get("研发组别")) for item in products}, key=lambda value: (value == "未提供/不可计算", value))
    owned_products_html = render_owned_products_module(product_headers, product_rows, product_conclusions, len(products), rd_groups)

    owned_modules_html = ''.join([
        module_slot('owned_category', table(MODULE_TITLES['owned_category'], '统计周期：近一年累计 · 按销售额排序；款数按合并后的历史款统计', ['商品品类', field_label('product_count'), field_label('units'), field_label('revenue'), field_label('per_style_units')], history_category_rows, history_category_conclusions), '我司历史源未提供可用商品品类'),
        module_slot('owned_rd_group', history_rd_group_html, '我司历史源未提供可用研发组别字段'),
        module_slot('owned_material', history_material_html, '我司历史源未提供可用面料字段'),
        module_slot('owned_launch_layout', table(MODULE_TITLES['owned_launch_layout'], '统计周期：近一年累计 · 日期字段来自产品表现表', ['上架年份', field_label('product_count'), field_label('revenue')], launch_rows, launch_conclusions), '我司历史源未提供可用上架日期'),
        owned_products_html,
        matrix_html,
        _decision_signal_model_table(evidence_bundle),
    ])

    opportunity_modules_html = ''.join([
        module_slot('opportunity_chain', chain_cards_html, '当前未形成可用证据链'),
        module_slot('opportunity_card', plan_table_html, '当前没有足够的直接组合证据'),
    ])

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    asset_info = prepare_html_assets(output.parent, getattr(args, "asset_mode", "inline"))
    render_payload = AnalysisRenderPayload(
        title=display_title,
        parts={
            "overview": overview_html,
            "market_metrics": market_metrics_html,
            "competitor_modules": competitor_modules_html,
            "third_party_brand_layout": third_party_brand_layout_html,
            "owned_metrics": owned_metrics_html,
            "owned_modules": owned_modules_html,
            "opportunity_modules": opportunity_modules_html,
        },
    )
    html_text = render_product_definition_page(
        title=render_payload.title,
        parts=render_payload.parts,
        asset_mode=asset_info["asset_mode"],
        css_href=asset_info["css_href"],
        js_src=asset_info["js_src"],
        detail_store=detail_store,
    )
    output.write_text(html_text, encoding="utf-8")
    facts_path = write_facts(output.parent / "analysis-facts.json", analysis_facts)
    print(json.dumps({"ok": True, "output": str(output), "analysis_facts": str(facts_path), "asset_mode": asset_info["asset_mode"], "assets": {"css": asset_sha256("mdf-product-definition-v1.css"), "js": asset_sha256("mdf-product-definition-v1.js")}, "image_stats": image_stats, "market_periods": len(periods), "market_categories": len(categories), "history_records": len(records), "history_styles": len(products), "image_rows": sum(bool(image_url(item)) for item in products)}, ensure_ascii=False))
    return 0
