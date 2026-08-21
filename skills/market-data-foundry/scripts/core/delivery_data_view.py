"""Canonical read view for legacy and MDF-DELIVERY-DATA-2 packages."""
from __future__ import annotations

from typing import Any


def legacy_view(payload: dict[str, Any]) -> dict[str, Any]:
    """Expose the historical analysis shape without making it a second source of truth."""
    if payload.get("schema_version") != "MDF-DELIVERY-DATA-2":
        return payload

    metrics = payload.get("metrics", {}) or {}
    structures = metrics.get("structures", {}) or {}
    evidence = payload.get("evidence", {}) or {}
    legacy = evidence.get("legacy_contract", {}) or {}
    periods = payload.get("periods", {}) or {}
    return {
        # This value is deliberately only the in-memory compatibility view;
        # the persisted canonical package remains MDF-DELIVERY-DATA-2.
        "schema_version": "MDF-DATA-CONTRACT-1",
        "market_periods": periods.get("selected", []) or [],
        "history_style_count": legacy.get(
            "history_style_count",
            payload.get("populations", {}).get("strict", {}).get("count"),
        ),
        "structure_dimensions": legacy.get("structure_dimensions", {}) or metrics.get("lineage", {}).get("structure_dimensions", {}),
        "structure_summary": structures,
        "history_structure_summary": legacy.get(
            "history_structure_summary",
            evidence.get("history_structure_summary", {}),
        ) or {},
        "history_metrics": metrics.get("summary", {}) or {},
        "decision_value": payload.get("decision_value", {}) or {},
        "pivot_contract": legacy.get("pivot_contract", {}) or {},
    }
