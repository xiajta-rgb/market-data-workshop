"""Shared apparel attribute-pivot schema and deterministic value normalization."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd


ROOT = Path(__file__).resolve().parents[4]
REGISTRY_PATH = ROOT / "skills" / "market-data-foundry" / "assets" / "registries/attribute-pivot-registry.json"


def load_attribute_registry() -> dict[str, Any]:
    return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))


def missing_tokens(registry: dict[str, Any]) -> set[str]:
    return {str(item).strip() for item in registry.get("missing_tokens", [])}


def normalize_value(value: object, registry: dict[str, Any] | None = None) -> str | None:
    registry = registry or load_attribute_registry()
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    value = str(value).strip()
    if value in missing_tokens(registry) or value.casefold() in {"nan", "none", "null"}:
        return None
    return value


def display_value(field: str, value: object, registry: dict[str, Any] | None = None) -> str | None:
    normalized = normalize_value(value, registry)
    if normalized is None:
        return None
    if field == "含棉量":
        try:
            numeric = float(normalized.replace("%", ""))
            if numeric <= 1:
                return f"{numeric:.0%}"
            return f"{numeric:.0f}%"
        except ValueError:
            return normalized
    return normalized


def field_specs(registry: dict[str, Any] | None = None) -> list[tuple[str, str, dict[str, Any]]]:
    registry = registry or load_attribute_registry()
    result: list[tuple[str, str, dict[str, Any]]] = []
    for group in registry.get("groups", []):
        for field in group.get("fields", []):
            result.append((str(group.get("id")), str(group.get("label")), field))
    return result


def usable_count(frame: pd.DataFrame, field: str, registry: dict[str, Any] | None = None) -> int:
    if field not in frame.columns:
        return 0
    registry = registry or load_attribute_registry()
    return sum(normalize_value(value, registry) is not None for value in frame[field].tolist())


def prepare_design_tags(frame: pd.DataFrame, registry: dict[str, Any] | None = None) -> pd.DataFrame:
    """Add a traceable multi-value design tag column from declared source text fields."""
    registry = registry or load_attribute_registry()
    rules = registry.get("design_tag_rules", [])
    text_fields = [item.get("name") for item in registry.get("deferred_text_fields", [])]
    output = frame.copy()
    tags: list[str] = []
    for _, row in output.iterrows():
        blob = " ".join(normalize_value(row.get(field), registry) or "" for field in text_fields).casefold()
        found: list[str] = []
        for rule in rules:
            if any(str(keyword).casefold() in blob for keyword in rule.get("keywords", [])):
                found.append(str(rule.get("tag")))
        tags.append("；".join(dict.fromkeys(found)))
    output["设计点标签"] = tags
    return output


def pivotable_fields(frame: pd.DataFrame, registry: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    registry = registry or load_attribute_registry()
    prepared = prepare_design_tags(frame, registry)
    fields: list[dict[str, Any]] = []
    for group_id, group_label, spec in field_specs(registry):
        field = str(spec.get("name"))
        count = usable_count(prepared, field, registry)
        if not spec.get("direct_pivot", False) or count <= 0:
            continue
        values: list[str | None] = []
        for raw_value in prepared[field].tolist():
            normalized = display_value(field, raw_value, registry)
            if field == "设计点标签" and normalized:
                values.extend(item.strip() for item in normalized.split("；") if item.strip())
            else:
                values.append(normalized)
        unique_count = len({value for value in values if value is not None})
        fields.append({"field": field, "group_id": group_id, "group_label": group_label, "usable_count": count, "unique_count": unique_count, "derived": bool(spec.get("derived_from")), "derived_from": spec.get("derived_from", [])})
    return fields


def choose_combo_fields(frame: pd.DataFrame, registry: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    registry = registry or load_attribute_registry()
    prepared = prepare_design_tags(frame, registry)
    by_group: dict[str, list[dict[str, Any]]] = {}
    for item in pivotable_fields(prepared, registry):
        by_group.setdefault(item["group_id"], []).append(item)
    combinations: list[dict[str, Any]] = []
    primary_fields = {"material": "面料成分", "fit": "版型", "design": "设计点标签", "scene": "风格场景"}

    def resolve_field(spec: str) -> dict[str, Any] | None:
        candidates = by_group.get(spec, []) if spec in by_group else [item for item in sum(by_group.values(), []) if item["field"] == spec]
        if not candidates:
            return None
        preferred = next((item for item in candidates if item["unique_count"] > 1), None)
        return preferred or candidates[0]

    category_blob = " ".join(
        str(value or "")
        for field in ("小类目", "商品类型", "商品标题", "类目路径")
        if field in prepared.columns
        for value in prepared[field].head(80).tolist()
    ).casefold()
    preferred_defs = []
    matched_keyword_defs = [
        item for item in registry.get("category_combination_preferences", [])
        if item.get("keywords") and any(str(keyword).casefold() in category_blob for keyword in item.get("keywords", []))
    ]
    preferred_defs.extend(matched_keyword_defs)
    if not matched_keyword_defs:
        preferred_defs.extend([item for item in registry.get("category_combination_preferences", []) if not item.get("keywords")])
    for combo in preferred_defs:
        selected = []
        for spec in combo.get("fields", []):
            selected_item = resolve_field(str(spec))
            if selected_item is None:
                selected = []
                break
            selected.append(selected_item["field"])
        if len(selected) == len(combo.get("fields", [])) and len(set(selected)) == len(selected):
            combinations.append({"id": combo.get("id"), "label": combo.get("label"), "fields": selected, "max_rows": combo.get("max_rows", 80), "preference": True})
    if combinations:
        return combinations
    for combo in registry.get("combination_pivots", []):
        selected: list[str] = []
        for group_id in combo.get("groups", []):
            candidates = by_group.get(group_id, [])
            if not candidates:
                selected = []
                break
            preferred = primary_fields.get(group_id)
            selected_item = next((item for item in candidates if item["field"] == preferred and item["unique_count"] > 1), None)
            if selected_item is None:
                selected_item = next((item for item in candidates if item["unique_count"] > 1), candidates[0])
            selected.append(selected_item["field"])
        if len(selected) == len(combo.get("groups", [])):
            combinations.append({"id": combo.get("id"), "label": combo.get("label"), "fields": selected, "max_rows": combo.get("max_rows", 80), "preference": False})
    return combinations


def combo_label(row: pd.Series, fields: list[str], registry: dict[str, Any] | None = None) -> str | None:
    registry = registry or load_attribute_registry()
    values = [display_value(field, row.get(field), registry) for field in fields]
    if any(value is None for value in values):
        return None
    return " × ".join(str(value) for value in values)


def field_coverage(frame: pd.DataFrame, registry: dict[str, Any] | None = None) -> dict[str, Any]:
    registry = registry or load_attribute_registry()
    prepared = prepare_design_tags(frame, registry)
    return {
        "fields": pivotable_fields(prepared, registry),
        "combinations": choose_combo_fields(prepared, registry),
        "deferred_text_fields": [
            {"field": item.get("name"), "reason": item.get("reason"), "present": item.get("name") in frame.columns, "usable_count": usable_count(frame, str(item.get("name")), registry)}
            for item in registry.get("deferred_text_fields", [])
        ],
        "registry_path": str(REGISTRY_PATH),
        "registry_version": registry.get("schema_version"),
    }
