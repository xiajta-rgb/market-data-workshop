"""Validate a generated market-history HTML card and write reusable audit artifacts."""
from __future__ import annotations

import argparse
import hashlib
import html as html_lib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from core.market_field_registry import FIELD_REGISTRY_VERSION, LEGACY_VISIBLE_METRIC_LABELS, PIVOT_METRIC_KEYS, registry_snapshot
from core.market_pivot_schema import schema_name
from core.market_attribute_schema import field_coverage, field_specs, load_attribute_registry, usable_count as attribute_usable_count
from core.analysis_cache import load_frame
from core.market_period_schema import period_families
from core.delivery_data_view import legacy_view
from core.html_schema import (
    HTML_PROFILE,
    HTML_SCHEMA_VERSION,
    HTML_TEMPLATE_VERSION,
    LEGACY_OPPORTUNITY_HEADERS,
    LEGACY_OPPORTUNITY_TITLES,
    OPPORTUNITY_CARD_HEADERS,
    OPPORTUNITY_CARD_SCHEMA,
    OPPORTUNITY_CARD_TITLE,
    PRODUCTION_GENERATOR,
    REPORT_TABS,
    TOP_LEVEL_SECTIONS,
    MODULE_SLOTS,
    profile_snapshot,
)


SCHEMA_VERSION = "MDF-HTML-MANIFEST-2"
ATTRIBUTE_REGISTRY = load_attribute_registry()
ATTRIBUTE_FIELDS = tuple(spec[2]["name"] for spec in field_specs(ATTRIBUTE_REGISTRY))
MODULES = MODULE_SLOTS
SINGLE_PERIOD_MODULE_TITLES = {
    "竞品小类结构",
    "竞品价格带透视",
    "我司历史商品品类",
    "我司历史研发组别透视",
    "我司历史面料透视",
    "我司老品最早上架布局",
    "我司历史布局透视",
}
CHANGE_SURFACE_CONTRACT = Path(__file__).resolve().parents[1] / "assets" / "registries/change-surface-contract.json"
CHANGE_SURFACE_VALIDATOR = Path(__file__).resolve().parent / "validate_change_surface.py"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_source(path: Path) -> pd.DataFrame:
    frame, _ = load_frame(path)
    return frame


def usable_count(series: pd.Series) -> int:
    values = series.astype("string").str.strip()
    return int(values.notna().sum() - values.isin(("", "nan", "None", "NaN")).sum())


def visible_text(source: str) -> str:
    without_style = re.sub(r"<style.*?</style>|<script.*?</script>", " ", source, flags=re.I | re.S)
    return html_lib.unescape(re.sub(r"<[^>]+>", " ", without_style))


def metric_naming_checks(source: str) -> dict[str, Any]:
    """Reject legacy metric names from visible HTML while allowing raw sources."""
    shell = re.sub(r"data:image/[^;]+;base64,[A-Za-z0-9+/=]+", "", source)
    text = visible_text(shell)
    found = sorted({label for label in LEGACY_VISIBLE_METRIC_LABELS if label in text})
    return {"forbidden_visible_labels": list(LEGACY_VISIBLE_METRIC_LABELS), "found": found, "violations": [f"legacy_visible_metric_label:{label}" for label in found]}


def time_context_checks(source: str) -> dict[str, Any]:
    """Ensure single-period metric tables disclose their period context."""
    checks: list[dict[str, Any]] = []
    violations: list[str] = []
    for section in re.findall(r'<section class="section pivot-card">.*?</section>', source, flags=re.I | re.S):
        title_match = re.search(r"<span>([^<]+)</span>", section)
        if not title_match:
            continue
        title = html_lib.unescape(title_match.group(1))
        if title not in SINGLE_PERIOD_MODULE_TITLES:
            continue
        text = visible_text(section)
        present = "统计周期：" in text
        checks.append({"title": title, "present": present})
        if not present:
            violations.append(f"period_context_missing:{title}")
    return {"checks": checks, "violations": violations}


def change_surface_checks() -> dict[str, Any]:
    """Keep direct HTML validation behind the same Skill architecture gate."""
    completed = subprocess.run(
        [sys.executable, "-X", "utf8", str(CHANGE_SURFACE_VALIDATOR), "--contract", str(CHANGE_SURFACE_CONTRACT), "--json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {"ok": False, "errors": [(completed.stdout or completed.stderr).strip() or "跨层校验无 JSON 输出"]}
    return {
        "ok": completed.returncode == 0 and bool(payload.get("ok")),
        "contract": str(CHANGE_SURFACE_CONTRACT),
        "schema_version": payload.get("schema_version"),
        "layer_count": payload.get("layer_count"),
        "errors": payload.get("errors", []),
    }


def pivot_schema_checks(source: str) -> dict[str, Any]:
    tables = []
    for section in re.findall(r'<section class="section pivot-card">.*?</section>', source, flags=re.I | re.S):
        title_match = re.search(r"<span>([^<]+)</span>", section)
        headers = [html_lib.unescape(re.sub(r"<[^>]+>", "", value)) for value in re.findall(r"<th>(.*?)</th>", section, flags=re.I | re.S)]
        if title_match and headers:
            tables.append({"title": html_lib.unescape(title_match.group(1)), "headers": headers, "schema": schema_name(headers)})
    comparative = [item for item in tables if "属性透视" in item["title"] or "组合透视" in item["title"] or "品牌透视" in item["title"] or "属性两年透视" in item["title"] or "品牌两年透视" in item["title"] or "上架年份 × 面料" in item["title"]]
    prices = [item for item in tables if "价格带透视" in item["title"]]
    violations = []
    if comparative and any(item["schema"] not in {"comparative_v1", "comparative_multi_v1", "comparative_hierarchical_v1", "comparative_hierarchical_multi_v1", "hierarchical_single_period_v1"} for item in comparative):
        violations.append("comparative_module_schema_drift")
    if comparative and any(
        item["headers"].count("款数") != 1 or any("款数同比" in header for header in item["headers"])
        for item in comparative
    ):
        violations.append("comparative_product_count_not_single")
    combo_tables = [item for item in comparative if "组合透视" in item["title"]]
    if combo_tables and any(
        len(item["headers"]) < 3 or item["headers"][2] != "款数" or item["schema"] not in {"comparative_hierarchical_v1", "comparative_hierarchical_multi_v1"}
        for item in combo_tables
    ):
        violations.append("combination_pivot_not_hierarchical")
    if prices and any(item["schema"] != "single_period_v1" for item in prices):
        violations.append("price_module_schema_drift")
    if prices and 'id="third-party-only"' not in source and "exclude-amazon-brands" not in source:
        violations.append("price_amazon_filter_missing")
    return {"tables": tables, "comparative_modules": comparative, "price_modules": prices, "violations": violations}


def attribute_coverage_checks(source: pd.DataFrame, html_source: str) -> dict[str, Any]:
    """Fail closed when a usable registered apparel dimension is absent from HTML."""
    profile = field_coverage(source, ATTRIBUTE_REGISTRY)
    raw_source_columns = {str(column) for column in source.columns}
    # Derived registry helpers (for example 设计点标签) are audit inputs only
    # unless the submitted workbook actually contains that column.  They must
    # never become mandatory front-end pivots when absent from the source.
    profile = {
        **profile,
        "fields": [item for item in profile.get("fields", []) if str(item.get("field") or "") in raw_source_columns],
        "combinations": [
            item for item in profile.get("combinations", [])
            if all(str(field) in raw_source_columns for field in item.get("fields", []))
        ],
    }
    # Without a comparable period there is no valid attribute pivot to render;
    # the fixed module slot remains visible with an empty-state placeholder.
    if not period_families(list(source.columns)):
        profile = {**profile, "fields": [], "combinations": []}
    rendered_titles = set(re.findall(r"<span>([^<]+)</span>", html_source, flags=re.I))
    expected_fields = [item["field"] for item in profile["fields"]]
    rendered_fields = [field for field in expected_fields if f"竞品属性透视｜{field}" in rendered_titles]
    missing_fields = [field for field in expected_fields if field not in rendered_fields]
    expected_combinations = [
        {"label": item["label"], "fields": item["fields"], "title": f"竞品组合透视｜{' × '.join(item['fields'])}"}
        for item in profile["combinations"]
    ]
    rendered_combinations = [item for item in expected_combinations if item["title"] in rendered_titles]
    missing_combinations = [item["title"] for item in expected_combinations if item["title"] not in {item["title"] for item in rendered_combinations}]
    deferred = profile["deferred_text_fields"]
    violations = [f"attribute_pivot_missing:{field}" for field in missing_fields]
    violations.extend(f"attribute_combination_missing:{title}" for title in missing_combinations)
    return {
        "registry_version": profile["registry_version"],
        "registry_path": profile["registry_path"],
        "expected_single_fields": expected_fields,
        "rendered_single_fields": rendered_fields,
        "expected_combinations": expected_combinations,
        "rendered_combinations": rendered_combinations,
        "deferred_text_fields": deferred,
        "violations": violations,
    }


def style_contract_checks(source: str) -> dict[str, Any]:
    """Check the stable HTML layout primitives without depending on a browser."""
    bar_count = len(re.findall(r'<td class="bar-cell(?:\s|\")', source, flags=re.I))
    detail_bar_count = len(re.findall(r'<td class="bar-cell[^>]*data-detail-row=', source, flags=re.I))
    required = {
        "wrap": ".wrap",
        "single_scroll_context": ".table-wrap" in source and "overflow-x:auto" in source,
        "data_bars": ".bar-track" in source and ".bar-fill" in source,
        "conclusion_cards": ".conclusions" in source and ".conclusion" in source,
        "responsive_layout": "@media" in source,
        "bounded_content": "max-width:" in source,
        "pivot_bar_details": bar_count > 0 and bar_count == detail_bar_count,
        "detail_modal": "mdf-detail-store" in source and "renderMdfDetail" in source and "td.bar-cell[data-detail-row]" in source,
        "owned_rd_group_filter": 'data-mdf-action="filter-owned-rd-group"' in source and "data-rd-group=" in source,
    }
    violations = [name for name, present in required.items() if not present]
    return {"checks": required, "bar_count": bar_count, "detail_bar_count": detail_bar_count, "violations": violations}


def asset_contract_checks(html_path: Path, source: str) -> dict[str, Any]:
    """Validate inline/package CSS and JS resources without loading a browser."""
    mode = meta_content(source, "mdf-html-asset-mode") or "inline"
    assets: list[dict[str, Any]] = []
    violations: list[str] = []
    css_text = ""
    links = re.findall(r'<link\s+[^>]*rel="stylesheet"[^>]*href="([^"]+)"', source, flags=re.I)
    scripts = re.findall(r'<script\s+[^>]*src="([^"]+)"[^>]*>', source, flags=re.I)
    if mode == "inline":
        if links or scripts:
            violations.append("inline_asset_mode_has_external_assets")
        css_text = "\n".join(re.findall(r"<style>(.*?)</style>", source, flags=re.I | re.S))
    elif mode == "package":
        if len(links) != 1:
            violations.append("package_css_link_count")
        if len(scripts) != 1:
            violations.append("package_js_link_count")
        for asset_type, values in (("css", links), ("js", scripts)):
            for href in values:
                if re.match(r"https?://", href, flags=re.I):
                    violations.append(f"package_remote_{asset_type}_asset")
                    continue
                asset_path = (html_path.parent / href).resolve()
                if not asset_path.is_file():
                    violations.append(f"package_missing_{asset_type}_asset:{href}")
                    continue
                payload = asset_path.read_bytes()
                item = {"type": asset_type, "path": href, "sha256": hashlib.sha256(payload).hexdigest(), "bytes": len(payload)}
                assets.append(item)
                if asset_type == "css":
                    css_text = asset_path.read_text(encoding="utf-8")
    else:
        violations.append(f"unknown_html_asset_mode:{mode}")
    return {"mode": mode, "assets": assets, "css_text": css_text, "violations": violations}


def insight_quality_checks(source: str) -> dict[str, Any]:
    """Ensure attribute tables carry table-specific evidence rather than boilerplate cards."""
    checks: list[dict[str, Any]] = []
    violations: list[str] = []
    for section in re.findall(r'<section class="section pivot-card">.*?</section>', source, flags=re.I | re.S):
        title_match = re.search(r"<span>([^<]+)</span>", section)
        if not title_match:
            continue
        title = html_lib.unescape(title_match.group(1))
        if "属性透视" not in title and "组合透视" not in title:
            continue
        labels = [html_lib.unescape(re.sub(r"<[^>]+>", "", value)) for value in re.findall(r'<article class="conclusion [^"]+"><h3>(.*?)</h3>', section, flags=re.I | re.S)]
        has_specific_signal = bool({"主力结构", "增长信号", "增长信号（小样本）", "收缩信号", "收缩信号（小样本）", "效率信号"}.intersection(labels))
        item = {"title": title, "conclusion_labels": labels, "pass": len(labels) >= 2 and has_specific_signal}
        checks.append(item)
        if len(labels) < 2:
            violations.append(f"insight_conclusion_count:{title}")
        if not has_specific_signal:
            violations.append(f"insight_generic_only:{title}")
    return {"checks": checks, "violations": violations}


def meta_content(source: str, name: str) -> str | None:
    match = re.search(
        rf'<meta\s+name="{re.escape(name)}"\s+content="([^"]*)"',
        source,
        flags=re.I,
    )
    return html_lib.unescape(match.group(1)) if match else None


def html_profile_checks(source: str) -> dict[str, Any]:
    """Require the one current HTML profile and reject superseded structures."""
    values = {
        "html_profile": meta_content(source, "mdf-html-profile"),
        "template_version": meta_content(source, "mdf-html-template-version"),
        "html_schema_version": meta_content(source, "mdf-html-schema-version"),
        "opportunity_card_schema": meta_content(source, "mdf-opportunity-card-schema"),
    }
    expected = {
        "html_profile": HTML_PROFILE,
        "template_version": HTML_TEMPLATE_VERSION,
        "html_schema_version": HTML_SCHEMA_VERSION,
        "opportunity_card_schema": OPPORTUNITY_CARD_SCHEMA,
    }
    violations = [
        f"html_profile_{key}_mismatch:expected={expected[key]} actual={values[key] or 'missing'}"
        for key in expected
        if values[key] != expected[key]
    ]
    missing_sections = [title for title in TOP_LEVEL_SECTIONS if f"<h2>{title}</h2>" not in source]
    violations.extend(f"html_required_section_missing:{title}" for title in missing_sections)
    legacy_titles = [title for title in LEGACY_OPPORTUNITY_TITLES if title in source]
    violations.extend(f"html_legacy_opportunity_title:{title}" for title in legacy_titles)
    return {
        "expected": expected,
        "actual": values,
        "required_sections": list(TOP_LEVEL_SECTIONS),
        "missing_sections": missing_sections,
        "legacy_titles": legacy_titles,
        "violations": violations,
    }


def module_slot_checks(source: str) -> dict[str, Any]:
    """Ensure every canonical DOM slot is emitted exactly once and ordered."""
    expected = [key for key, _ in MODULE_SLOTS]
    starts = re.findall(r"<!-- MDF-MODULE:([a-z0-9_-]+):START -->", source)
    ends = re.findall(r"<!-- MDF-MODULE:([a-z0-9_-]+):END -->", source)
    violations: list[str] = []
    if starts != expected:
        violations.append("html_module_slot_order_drift")
    if ends != expected:
        violations.append("html_module_slot_end_order_drift")
    for key in expected:
        if starts.count(key) != 1 or ends.count(key) != 1:
            violations.append(f"html_module_slot_count:{key}")
    return {
        "expected": expected,
        "starts": starts,
        "ends": ends,
        "violations": violations,
    }


def report_tab_checks(source: str) -> dict[str, Any]:
    """Validate the page-local tabs without coupling them to analysis data."""
    nav_match = re.search(r'<nav class="mdf-tab-nav"[^>]*>(.*?)</nav>', source, flags=re.I | re.S)
    nav = nav_match.group(1) if nav_match else ""
    tab_ids = re.findall(r'data-mdf-tab="([^"]+)"', nav)
    panel_ids = re.findall(r'data-mdf-tab-panel="([^"]+)"', source)
    expected = [str(item["id"]) for item in REPORT_TABS]
    active_tabs = re.findall(r'class="mdf-tab[^" ]*\s+is-active[^" ]*"[^>]*data-mdf-tab="([^"]+)"', nav)
    active_panels = re.findall(r'class="mdf-tab-panel[^" ]*\s+is-active[^" ]*"[^>]*data-mdf-tab-panel="([^"]+)"', source)
    violations: list[str] = []
    if not nav_match:
        violations.append("report_tab_nav_missing")
    if tab_ids != expected:
        violations.append("report_tab_order_or_ids_drift")
    if panel_ids != expected:
        violations.append("report_tab_panel_order_or_ids_drift")
    if len(active_tabs) != 1 or len(active_panels) != 1 or active_tabs != active_panels:
        violations.append("report_tab_active_state_invalid")
    return {
        "expected": expected,
        "tabs": tab_ids,
        "panels": panel_ids,
        "active_tabs": active_tabs,
        "active_panels": active_panels,
        "violations": violations,
    }


def product_definition_checks(source: str) -> dict[str, Any]:
    """Require the exact product-definition opportunity-card schema."""
    # Scope parsing to the registered module slot.  Searching from the first
    # decision-card section can accidentally absorb the preceding decision
    # signal matrix and report its headers as product-definition drift.
    opportunity = ""
    slot = re.search(
        r'<div class="module-slot" data-mdf-module-slot="opportunity_card">(.*?)<!-- MDF-MODULE:opportunity_card:END -->',
        source,
        flags=re.I | re.S,
    )
    if slot and OPPORTUNITY_CARD_TITLE in slot.group(1):
        opportunity = slot.group(1)
    # The visible product-definition cards may be merged into the final
    # selection module.  In that layout the canonical field contract lives in
    # the opportunity_chain slot, while opportunity_card remains as an empty
    # compatibility marker.
    if not opportunity or not re.search(r"<th>.*?</th>", opportunity, flags=re.I | re.S):
        merged_slot = re.search(
            r'<div class="module-slot" data-mdf-module-slot="opportunity_chain">(.*?)<!-- MDF-MODULE:opportunity_chain:END -->',
            source,
            flags=re.I | re.S,
        )
        if merged_slot and 'data-mdf-product-definition-contract="true"' in merged_slot.group(1):
            opportunity = merged_slot.group(1)
    rendered_headers = [
        html_lib.unescape(re.sub(r"<[^>]+>", "", value)).strip()
        for value in re.findall(r"<th>(.*?)</th>", opportunity, flags=re.I | re.S)
    ]
    optional = {"穿着场景", "建议价格"}
    required = [label for label in OPPORTUNITY_CARD_HEADERS if label not in optional]
    missing = [label for label in required if label not in rendered_headers]
    extra = [label for label in rendered_headers if label not in set(required) | optional]
    legacy_headers = [label for label in LEGACY_OPPORTUNITY_HEADERS if label in rendered_headers]
    violations: list[str] = []
    blocked_without_definition = "未形成经验证商品定义" in opportunity
    if not opportunity:
        violations.append("product_definition_card_missing")
    if blocked_without_definition and not rendered_headers:
        return {
            "schema": OPPORTUNITY_CARD_SCHEMA,
            "required_fields": required,
            "optional_fields": sorted(optional),
            "rendered_fields": rendered_headers,
            "missing_fields": [],
            "extra_fields": [],
            "legacy_headers": legacy_headers,
            "blocked_without_definition": True,
            "violations": violations,
        }
    expected_order = [label for label in OPPORTUNITY_CARD_HEADERS if label in rendered_headers]
    if rendered_headers != expected_order:
        violations.append("product_definition_headers_drift")
    violations.extend(f"product_definition_missing:{label}" for label in missing)
    violations.extend(f"product_definition_extra:{label}" for label in extra)
    violations.extend(f"product_definition_legacy_header:{label}" for label in legacy_headers)
    return {
        "schema": OPPORTUNITY_CARD_SCHEMA,
        "required_fields": required,
        "optional_fields": sorted(optional),
        "rendered_fields": rendered_headers,
        "missing_fields": missing,
        "extra_fields": extra,
        "legacy_headers": legacy_headers,
        "blocked_without_definition": False,
        "violations": violations,
    }


def decision_signal_checks(source: str) -> dict[str, Any]:
    """Require interpreted signal conclusions, not a signal-name inventory."""
    match = re.search(r'<section class="section decision-card">.*?决策信号矩阵.*?</section>', source, flags=re.I | re.S)
    block = match.group(0) if match else ""
    required = ["数据综合结论（含综合依据）", "落地动作", "缺失输入/边界"]
    missing = [label for label in required if f"<th>{label}</th>" not in block]
    violations = []
    if not match:
        violations.append("decision_signal_matrix_missing")
    violations.extend(f"decision_signal_column_missing:{label}" for label in missing)
    if "立项落点与收尾" in source:
        violations.append("obsolete_final_conclusion_section_present")
    # The four-dimensional value view is intentionally merged into the
    # decision signal matrix.  A second value matrix would duplicate the same
    # evidence and is therefore rejected rather than required.
    if "四维决策价值矩阵" in source:
        violations.append("decision_value_matrix_duplicate")
    value_required = []
    value_missing = []
    return {
        "required_columns": required,
        "missing_columns": missing,
        "value_required_columns": value_required,
        "value_missing_columns": value_missing,
        "violations": violations,
    }


def module_available(key: str, market: dict[str, Any], history: list[dict[str, Any]], layout: dict[str, Any], frame: pd.DataFrame, pairs: list[str]) -> bool:
    if key == "competitor_period":
        return bool(market.get("market_periods"))
    if key == "competitor_category":
        return bool(market.get("structure_summary", {}).get("top_categories"))
    if key == "competitor_attributes":
        return bool(field_coverage(frame, ATTRIBUTE_REGISTRY)["fields"]) and bool(pairs)
    if key == "competitor_brand":
        return "品牌" in frame.columns and usable_count(frame["品牌"]) > 0 and bool(pairs)
    if key == "competitor_launch_material":
        return {"上架年份", "面料成分"}.issubset(frame.columns) and usable_count(frame["上架年份"]) > 0 and usable_count(frame["面料成分"]) > 0 and bool(pairs)
    if key == "competitor_price":
        numeric_price = any(
            field in frame.columns and pd.to_numeric(frame[field], errors="coerce").notna().sum() > 0
            for field in ("价格($)", "价格", "今年均价", "今年旺季月均价", "2411-01均价")
        )
        unit_fields = [field for field in frame.columns if "销量" in str(field)]
        revenue_fields = [field for field in frame.columns if "销售额" in str(field)]
        ratio_price = any(
            ((pd.to_numeric(frame[unit_field], errors="coerce") > 0) & pd.to_numeric(frame[revenue_field], errors="coerce").notna()).any()
            for unit_field in unit_fields
            for revenue_field in revenue_fields
        )
        return numeric_price or ratio_price
    if key == "third_party_brand_layout":
        required = {"品牌", "Buybox卖家类型"}
        if not required.issubset(frame.columns):
            return False
        third_party = frame[frame["Buybox卖家类型"].astype(str).str.contains("三方|第三方|third[- ]?party|marketplace", case=False, na=False)]
        if third_party.empty:
            return False
        identity_field = next((field for field in ("ASIN", "asin", "父ASIN") if field in third_party.columns), None)
        if identity_field is None:
            return False
        counts = third_party.assign(__identity=third_party[identity_field].astype(str)).groupby("品牌")["__identity"].nunique()
        return bool((counts >= 2).any())
    if key == "owned_category":
        return bool(history)
    if key == "owned_rd_group":
        return any(any(str(item.get(field) or "").strip() for item in history) for field in ("研发组别", "研发小组", "开发组别"))
    if key == "owned_material":
        return any(any(str(item.get(field) or "").strip() for item in history) for field in ("主面料", "面料成分", "面料"))
    if key == "owned_launch_layout":
        return bool(layout.get("launch_layout"))
    if key == "owned_products":
        return bool(layout.get("products"))
    if key in {"opportunity_chain", "opportunity_card"}:
        return bool(pairs) and bool(field_coverage(frame, ATTRIBUTE_REGISTRY).get("combinations"))
    return True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--html", required=True)
    parser.add_argument("--market-source", required=True)
    parser.add_argument("--market-delivery", required=True)
    parser.add_argument("--history", required=True)
    parser.add_argument("--layout-summary", required=True)
    parser.add_argument("--history-category-contains", default="", help="与生成器一致的历史商品品类筛选词")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--artifact-name", required=True)
    parser.add_argument("--analysis-facts", default="", help="可选的统一分析事实层；默认查找 HTML 同目录 analysis-facts.json")
    args = parser.parse_args()

    html_path = Path(args.html)
    source_path = Path(args.market_source)
    delivery_path = Path(args.market_delivery)
    history_path = Path(args.history)
    layout_path = Path(args.layout_summary)
    inferred_facts_path = Path(args.analysis_facts) if args.analysis_facts else html_path.with_name(f"{html_path.stem}-analysis-facts.json")
    if not inferred_facts_path.is_file() and not args.analysis_facts:
        inferred_facts_path = html_path.parent / "analysis-facts.json"
    paths = {
        "html": html_path,
        "market_source": source_path,
        "market_delivery": delivery_path,
        "history": history_path,
        "layout_summary": layout_path,
    }
    if inferred_facts_path.is_file():
        paths["analysis_facts"] = inferred_facts_path
    missing_inputs = [name for name, path in paths.items() if not path.exists()]
    if missing_inputs:
        raise SystemExit(f"missing inputs: {', '.join(missing_inputs)}")

    source = read_source(source_path)
    market = legacy_view(json.loads(delivery_path.read_text(encoding="utf-8")))
    history_payload = json.loads(history_path.read_text(encoding="utf-8"))
    layout = json.loads(layout_path.read_text(encoding="utf-8"))
    history_scope_term = str(args.history_category_contains or "").strip()
    history = [
        item for item in history_payload.get("products", [])
        if isinstance(item, dict)
        and (
            not history_scope_term
            or history_scope_term in str(item.get("商品品类") or item.get("类目") or item.get("小类类目") or "")
        )
    ]
    html_text = html_path.read_text(encoding="utf-8")
    facts_payload = json.loads(inferred_facts_path.read_text(encoding="utf-8")) if inferred_facts_path.is_file() else None
    pairs = period_families(list(source.columns))
    asset_profile = asset_contract_checks(html_path, html_text)
    attribute_profile = attribute_coverage_checks(source, html_text)

    source_fields = {}
    deferred_fields = tuple(item["field"] for item in attribute_profile["deferred_text_fields"])
    tracked_fields = ATTRIBUTE_FIELDS + deferred_fields + ("品牌", "价格($)", "价格", "上架时间", "上架年份")
    for field in tracked_fields:
        if field in source.columns:
            source_fields[field] = {"present": True, "usable_count": usable_count(source[field])}
    missing_fields = []
    for field in tracked_fields:
        if field == "设计点标签":
            continue
        if field not in source.columns:
            missing_fields.append({"field": field, "status": "absent", "action": "audit_only_and_omit_from_html"})
        elif source_fields[field]["usable_count"] == 0:
            missing_fields.append({"field": field, "status": "present_but_empty", "action": "audit_only_and_omit_from_html"})
    for item in attribute_profile["deferred_text_fields"]:
        if item["present"] and item["usable_count"]:
            item["action"] = "used_for_design_tag_normalization"
    history_field_aliases = {
        "销量": ("近一年销量", "销量"),
        "销售额": ("近一年销售额", "销售额"),
        "评分": ("评分",),
        "评论数": ("评论数",),
        "大类排名": ("大类排名",),
        "小类排名": ("小类排名",),
        "近1年退款率": ("近1年退款率", "退款率"),
        "研发组别": ("研发组别", "研发小组", "开发组别"),
        "主面料": ("主面料", "面料成分", "面料"),
    }
    history_fields = {}
    for label, candidates in history_field_aliases.items():
        matched = next((candidate for candidate in candidates if any(item.get(candidate) not in (None, "") for item in history)), None)
        history_fields[label] = {"present": matched is not None, "source_field": matched, "usable_count": sum(item.get(matched) not in (None, "") for item in history) if matched else 0}
        if matched is None:
            missing_fields.append({"field": f"我司历史/{label}", "status": "absent_or_empty", "action": "audit_only_and_omit_from_html"})

    module_checks = []
    for key, title in MODULES:
        available = module_available(key, market, history, layout, source, pairs)
        rendered = f"<!-- MDF-MODULE:{key}:START -->" in html_text and f"<!-- MDF-MODULE:{key}:END -->" in html_text
        if available and not rendered:
            status = "BLOCK"
            reason = "available_data_not_rendered"
        elif not available and rendered:
            status = "WARN"
            reason = "empty_module_rendered"
        elif available:
            status = "PASS"
            reason = "rendered"
        else:
            status = "PASS"
            reason = "omitted_by_policy"
        module_checks.append({"id": key, "title": title, "available": available, "rendered": rendered, "status": status, "reason": reason})

    positions = [html_text.find(f"<!-- MDF-MODULE:{key}:START -->") for key, _ in MODULES]
    order_ok = all(position >= 0 for position in positions) and positions == sorted(positions)
    table_count = len(re.findall(r"<table\b", html_text, flags=re.I))
    conclusion_count = html_text.count('class="conclusions"')
    image_count = len(re.findall(r"<img\b", html_text, flags=re.I))
    # Embedded image payloads are opaque binary data encoded as base64; they
    # can legitimately contain the character sequences "NaN" or "Infinity".
    # Apply leakage checks to the rendered HTML shell, not the image bytes.
    html_shell = re.sub(r"data:image/[^;]+;base64,[A-Za-z0-9+/=]+", "", html_text)
    visible_url_count = len(re.findall(r"https?://", visible_text(html_shell)))
    leak_count = html_shell.count("NaN") + html_shell.count("Infinity")
    structural_checks = {
        "module_order": {"pass": order_ok, "positions": positions},
        "table_count": table_count,
        "conclusion_region_count": conclusion_count,
        "image_count": image_count,
        "visible_url_count": visible_url_count,
        "nan_or_infinity_count": leak_count,
        "has_meta_charset": "charset=\"utf-8\"" in html_text.lower(),
    }
    structural_checks["pivot_schemas"] = pivot_schema_checks(html_text)
    structural_checks["metric_naming"] = metric_naming_checks(html_text)
    structural_checks["time_context"] = time_context_checks(html_text)
    structural_checks["assets"] = asset_profile
    structural_checks["style_contract"] = style_contract_checks(html_text + "\n" + asset_profile["css_text"])
    structural_checks["insight_quality"] = insight_quality_checks(html_text)
    structural_checks["html_profile"] = html_profile_checks(html_text)
    structural_checks["module_slots"] = module_slot_checks(html_text)
    structural_checks["report_tabs"] = report_tab_checks(html_text)
    structural_checks["product_definition"] = product_definition_checks(html_text)
    structural_checks["decision_signals"] = decision_signal_checks(html_text)
    structural_checks["change_surface"] = change_surface_checks()
    blockers = [item["reason"] for item in module_checks if item["status"] == "BLOCK"]
    blockers.extend(asset_profile["violations"])
    if facts_payload is not None:
        source_hash = sha256(source_path)
        if facts_payload.get("source", {}).get("sha256") != source_hash:
            blockers.append("analysis_facts_source_hash_mismatch")
    if not order_ok:
        blockers.append("module_order_drift")
    if visible_url_count:
        blockers.append("visible_url_leak")
    if leak_count:
        blockers.append("nan_or_infinity_leak")
    blockers.extend(structural_checks["pivot_schemas"]["violations"])
    blockers.extend(structural_checks["metric_naming"]["violations"])
    blockers.extend(structural_checks["time_context"]["violations"])
    blockers.extend(f"html_style_{item}" for item in structural_checks["style_contract"]["violations"])
    blockers.extend(structural_checks["insight_quality"]["violations"])
    blockers.extend(structural_checks["html_profile"]["violations"])
    blockers.extend(structural_checks["module_slots"]["violations"])
    blockers.extend(structural_checks["report_tabs"]["violations"])
    blockers.extend(structural_checks["product_definition"]["violations"])
    blockers.extend(structural_checks["decision_signals"]["violations"])
    if not structural_checks["change_surface"]["ok"]:
        blockers.append("change_surface_contract_invalid")
    blockers.extend(attribute_profile["violations"])
    status = "BLOCK" if blockers else "PASS"
    for asset in asset_profile["assets"]:
        paths[f"asset_{asset['type']}"] = (html_path.parent / asset["path"]).resolve()
    input_hashes = {name: sha256(path) for name, path in paths.items()}
    run_seed = json.dumps({"title": args.artifact_name, "inputs": input_hashes}, ensure_ascii=False, sort_keys=True).encode("utf-8")
    run_id = "html-" + hashlib.sha256(run_seed).hexdigest()[:16]
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "html_profile": HTML_PROFILE,
        "template_version": HTML_TEMPLATE_VERSION,
        "html_schema_version": HTML_SCHEMA_VERSION,
        "html_profile_snapshot": profile_snapshot(),
        "field_registry_version": FIELD_REGISTRY_VERSION,
        "canonical_pivot_fields": list(PIVOT_METRIC_KEYS),
        "field_registry": registry_snapshot(),
        "run_id": run_id,
        "status": status,
        "artifact_name": args.artifact_name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "inputs": {name: {"path": str(path), "sha256": input_hashes[name], "bytes": path.stat().st_size} for name, path in paths.items()},
        "source": {"rows": len(source), "columns": list(source.columns), "period_families": pairs, "usable_fields": source_fields},
        "attribute_pivots": attribute_profile,
        "history_source": {"rows": len(history), "usable_fields": history_fields},
        "history_scope": {"field": "商品品类", "contains": history_scope_term or "未筛选"},
        "asset_mode": asset_profile["mode"],
        "assets": asset_profile["assets"],
        "analysis_facts": {"path": str(inferred_facts_path) if inferred_facts_path.is_file() else None, "facts_hash": facts_payload.get("facts_hash") if facts_payload else None, "source_hash_match": bool(facts_payload and facts_payload.get("source", {}).get("sha256") == sha256(source_path)) if facts_payload else None},
        "missing_fields": missing_fields,
        "modules": module_checks,
        "structural_checks": structural_checks,
        "blockers": blockers,
        "reusable_assets": {
            "generator": "scripts/build_market_history_html.py",
            "facts_layer": "skills/market-data-foundry/scripts/core/analysis_facts.py",
            "source_cache": "skills/market-data-foundry/scripts/core/analysis_cache.py",
            "contract": "skills/market-data-foundry/references/delivery/html-delivery-contract.md",
            "validator": "skills/market-data-foundry/scripts/validate_market_history_html.py",
            "change_surface_contract": str(CHANGE_SURFACE_CONTRACT),
            "css": "skills/market-data-foundry/assets/html/mdf-product-definition-v1.css",
            "js": "skills/market-data-foundry/assets/html/mdf-product-definition-v1.js",
            "visual_reference": "C:/Users/xmls/Documents/trae_projects/amazon_crawl/frontend/market-analysis/pivotTableViewer.css",
        },
    }
    manifest["inputs"]["html"]["sha256"] = sha256(html_path)
    manifest_path = output_dir / f"{args.artifact_name}.html-delivery-manifest.json"
    checklist_path = output_dir / f"{args.artifact_name}.html-delivery-checklist.md"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    checklist_lines = [
        f"# HTML 交付清单｜{args.artifact_name}",
        "",
        f"- 状态：`{status}`",
        f"- run_id：`{run_id}`",
        f"- 输入源：{len(source)} 行，周期族：{', '.join(pairs) or '未识别'}",
        f"- 我司历史范围：商品品类包含 `{history_scope_term}`" if history_scope_term else "- 我司历史范围：未额外筛选",
        "",
        "## 模块稳定性",
        "",
    ]
    checklist_lines.extend(f"- [{'x' if item['status'] == 'PASS' else ' '}] {item['title']}：{item['reason']}" for item in module_checks)
    checklist_lines.extend([
        "",
        "## 缺失字段（只进审计，不硬塞进 HTML）",
        "",
    ])
    if missing_fields:
        checklist_lines.extend(f"- `{item['field']}`：{item['status']} → {item['action']}" for item in missing_fields)
    else:
        checklist_lines.append("- 无")
    checklist_lines.extend([
        "",
        "## 属性 / 版型 / 设计点覆盖",
        "",
        f"- 注册表：`{attribute_profile['registry_version']}`",
        f"- 单字段透视：{len(attribute_profile['rendered_single_fields'])}/{len(attribute_profile['expected_single_fields'])}；组合透视：{len(attribute_profile['rendered_combinations'])}/{len(attribute_profile['expected_combinations'])}",
        f"- 延后文本字段：{', '.join(item['field'] for item in attribute_profile['deferred_text_fields'] if item['present'] and item['usable_count']) or '无'}",
        f"- 覆盖门禁：{'通过' if not attribute_profile['violations'] else '失败：' + '、'.join(attribute_profile['violations'])}",
        "",
        "",
        "## 结构检查",
        "",
        f"- 表格：{table_count}；结论区：{conclusion_count}；图片：{image_count}",
        f"- 资源模式：{asset_profile['mode']}；外置 CSS/JS：{len(asset_profile['assets'])}；资源门禁：{'通过' if not asset_profile['violations'] else '失败：' + '、'.join(asset_profile['violations'])}",
        f"- 模块顺序：{'通过' if order_ok else '失败'}；可见 URL：{visible_url_count}；NaN/Infinity：{leak_count}",
        f"- 透视 schema：{', '.join(sorted({item['schema'] for item in structural_checks['pivot_schemas']['tables']})) or '无'}；字段顺序漂移：{'无' if not structural_checks['pivot_schemas']['violations'] else '有'}",
        f"- HTML Profile：`{HTML_PROFILE}`；模板版本：`{HTML_TEMPLATE_VERSION}`；页面契约：{'通过' if not structural_checks['html_profile']['violations'] else '失败：' + '、'.join(structural_checks['html_profile']['violations'])}",
        f"- 固定模块槽位：{'通过' if not structural_checks['module_slots']['violations'] else '失败：' + '、'.join(structural_checks['module_slots']['violations'])}",
        f"- 商品定义卡字段：{'通过' if not structural_checks['product_definition']['violations'] else '失败：' + '、'.join(structural_checks['product_definition']['violations'])}",
        f"- 跨层变更门禁：{'通过' if structural_checks['change_surface']['ok'] else '失败：' + '、'.join(structural_checks['change_surface']['errors'])}",
        f"- 分析事实层：{'已绑定，源哈希匹配' if facts_payload and manifest.get('analysis_facts', {}).get('source_hash_match') else '未绑定，回退原始源读取'}",
        f"- 洞察质量：{'通过' if not structural_checks['insight_quality']['violations'] else '失败：' + '、'.join(structural_checks['insight_quality']['violations'])}",
        f"- 字段注册表：`{FIELD_REGISTRY_VERSION}`；通用透视指标：{ '、'.join(registry_snapshot()['fields'][key]['display'] for key in PIVOT_METRIC_KEYS) }",
        "",
        "## 复用资产",
        "",
        f"- 唯一 HTML 生成器：`{PRODUCTION_GENERATOR}`",
        "- 契约：`skills/market-data-foundry/references/delivery/html-delivery-contract.md`",
        "- 校验器：`skills/market-data-foundry/scripts/validate_market_history_html.py`",
    ])
    checklist_path.write_text("\n".join(checklist_lines) + "\n", encoding="utf-8")
    print(json.dumps({"status": status, "run_id": run_id, "manifest": str(manifest_path), "checklist": str(checklist_path), "blockers": blockers}, ensure_ascii=False))
    return 0 if status != "BLOCK" else 2


if __name__ == "__main__":
    raise SystemExit(main())
