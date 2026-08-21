"""Shared numeric and display-value primitives for market analysis."""
from __future__ import annotations

import re


def text(value: object, default: str = "未提供/不可计算") -> str:
    value = "" if value is None else str(value).strip()
    return value or default

def number(value: object) -> float:
    try:
        raw = str(value or "").replace(",", "").replace("$", "").replace("%", "").strip()
        multiplier = 10000 if raw.endswith("万") else 1
        return float(raw.rstrip("万")) * multiplier
    except (TypeError, ValueError):
        return 0.0

def money(value: object) -> str:
    return f"${number(value):,.2f}"

def revenue_money(value: object) -> str:
    amount = number(value)
    return f"{amount / 10000:,.2f}万" if abs(amount) >= 10000 else f"${amount:,.2f}"

def units(value: object) -> str:
    return f"{number(value):,.0f}"

def ratio(value: object) -> str:
    return f"{number(value):.1%}"

def numeric_or_none(value: object) -> float | None:
    if value is None or str(value).strip() in {"", "nan", "None", "NaN"}:
        return None
    try:
        raw = str(value).replace(",", "").replace("$", "").replace("%", "").strip()
        multiplier = 10000 if raw.endswith("万") else 1
        return float(raw.rstrip("万")) * multiplier
    except (TypeError, ValueError):
        return None

def rank_number(value: object) -> float | None:
    numeric = numeric_or_none(value)
    if numeric is not None:
        return numeric
    match = re.search(r"\d+(?:\.\d+)?", str(value or ""))
    return float(match.group(0)) if match else None


def format_metric(key: str, value: object) -> str:
    """Apply the shared visible precision policy for registered metrics."""
    numeric = numeric_or_none(value)
    if numeric is None:
        return text(value)
    try:
        from core.market_field_registry import metric_display_policy

        policy = metric_display_policy(key)
    except (ImportError, KeyError):
        policy = {"kind": "decimal", "decimals": 2}
    kind = policy.get("kind")
    if kind == "integer":
        return f"{numeric:,.0f}"
    if kind == "decimal":
        return f"{numeric:.{int(policy.get('decimals', 1))}f}"
    if kind == "percent":
        return f"{numeric:.1%}"
    if key == "revenue":
        return revenue_money(numeric)
    if key == "weighted_price":
        return money(numeric)
    if key == "per_style_units":
        return f"{numeric:,.0f}"
    return f"{numeric:,.2f}"
