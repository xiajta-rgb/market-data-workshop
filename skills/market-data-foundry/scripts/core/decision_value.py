"""Deterministic helpers for the governed decision-value factor layer.

This module intentionally does not decide business thresholds.  It only
derives factors whose denominator and source rule are explicit, and returns a
status when the evidence is incomplete.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any


DECISION_VALUE_STATUSES = ("available", "partial", "candidate_only", "not_available")
REQUIRED_HIT_RULE_FIELDS = ("success_field", "successful_values", "aggregation", "period_label")


def normalize_hit_rule(raw_rule: Mapping[str, Any] | None) -> dict[str, Any]:
    """Return a usable, explicit success rule or a fail-closed rule shell.

    The product-layout workflow already persists the rule under
    ``contract.success``.  Keeping this normalization here prevents HTML and
    evidence code from treating a source field as a success definition merely
    because it happens to contain words such as ``爆款``.
    """
    rule = dict(raw_rule or {})
    values = rule.get("successful_values")
    if isinstance(values, str):
        values = [item.strip() for item in values.split(",") if item.strip()]
    elif isinstance(values, (tuple, set)):
        values = list(values)
    elif not isinstance(values, list):
        values = []
    normalized = {
        "status": str(rule.get("status") or "").strip(),
        "success_field": str(rule.get("field") or rule.get("success_field") or "").strip(),
        "successful_values": [str(item).strip() for item in values if str(item).strip()],
        "aggregation": str(rule.get("aggregation") or "").strip(),
        "period_label": str(rule.get("period_label") or "").strip(),
    }
    if normalized["status"] != "configured":
        normalized["status"] = "requires_confirmed_rule"
    return normalized


def hit_rule_is_complete(raw_rule: Mapping[str, Any] | None) -> bool:
    """Whether a source-declared success rule is complete and enabled."""
    rule = normalize_hit_rule(raw_rule)
    return rule["status"] == "configured" and not [field for field in REQUIRED_HIT_RULE_FIELDS if not rule.get(field)]


def success_flag(value: Any, raw_rule: Mapping[str, Any] | None) -> bool | None:
    """Evaluate one source value under an explicit rule; otherwise return None."""
    if not hit_rule_is_complete(raw_rule):
        return None
    rule = normalize_hit_rule(raw_rule)
    return str(value or "").strip() in set(rule["successful_values"])


def _number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number else None


def derive_per_style_revenue(revenue: Any, product_count: Any) -> float | None:
    """Return revenue per distinct style, or ``None`` for an invalid denominator."""
    total = _number(revenue)
    styles = _number(product_count)
    if total is None or styles is None or styles <= 0:
        return None
    return total / styles


def derive_hit_metrics(
    *,
    product_count: Any,
    hit_product_count: Any,
    hit_rule: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Derive hit count/rate only when a complete success rule is declared."""
    rule = dict(hit_rule or {})
    missing = [field for field in REQUIRED_HIT_RULE_FIELDS if not rule.get(field)]
    styles = _number(product_count)
    hits = _number(hit_product_count)
    if missing:
        return {
            "status": "not_available",
            "missing_inputs": missing,
            "hit_product_count": None,
            "hit_rate": None,
        }
    if styles is None or styles <= 0 or hits is None or hits < 0 or hits > styles:
        return {
            "status": "partial",
            "missing_inputs": ["valid_product_count_or_hit_product_count"],
            "hit_product_count": None,
            "hit_rate": None,
        }
    return {
        "status": "available",
        "missing_inputs": [],
        "hit_product_count": int(hits),
        "hit_rate": hits / styles,
        "rule": rule,
    }


def require_value_explanation(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Validate the explanation fields required for a decision-value signal."""
    required = ("decision_question", "metric_facts", "comparison", "metric_value", "action", "boundary")
    missing = [field for field in required if payload.get(field) in (None, "", [], {})]
    if missing:
        raise ValueError(f"决策价值解释缺少字段: {', '.join(missing)}")
    return {key: payload[key] for key in required}
