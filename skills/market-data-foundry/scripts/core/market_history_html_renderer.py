"""Canonical renderer for the market-history product-definition HTML page.

The builder owns data loading and analytical calculations.  This module owns
the document shell and the stable order of the overview plus three report
sections. Keeping
that boundary explicit prevents a new analysis branch from silently changing
the published HTML architecture.
"""
from __future__ import annotations

from collections.abc import Mapping
from html import escape
import json
from pathlib import Path

from core.html_schema import (
    HTML_PROFILE,
    HTML_SCHEMA_VERSION,
    HTML_TEMPLATE_VERSION,
    OPPORTUNITY_CARD_SCHEMA,
    REPORT_TABS,
    TOP_LEVEL_SECTIONS,
)


ASSET_ROOT = Path(__file__).resolve().parents[2] / "assets" / "html"
CSS_ASSET_NAME = "mdf-product-definition-v1.css"
JS_ASSET_NAME = "mdf-product-definition-v1.js"


def asset_path(name: str) -> Path:
    path = ASSET_ROOT / name
    if not path.is_file():
        raise FileNotFoundError(f"HTML asset missing: {path}")
    return path


def asset_text(name: str) -> str:
    return asset_path(name).read_text(encoding="utf-8")


# Compatibility export for callers that still import BASE_STYLES.  The
# canonical source now lives under assets/html and is shared by both packaging
# modes.
BASE_STYLES = asset_text(CSS_ASSET_NAME)


def asset_sha256(name: str) -> str:
    import hashlib

    return hashlib.sha256(asset_path(name).read_bytes()).hexdigest()


def prepare_html_assets(output_dir: Path, asset_mode: str) -> dict[str, str]:
    if asset_mode not in {"inline", "package"}:
        raise ValueError(f"unsupported HTML asset mode: {asset_mode}")
    assets = {
        "css": CSS_ASSET_NAME,
        "js": JS_ASSET_NAME,
    }
    if asset_mode == "package":
        target_dir = output_dir / "assets"
        target_dir.mkdir(parents=True, exist_ok=True)
        for name in assets.values():
            (target_dir / name).write_bytes(asset_path(name).read_bytes())
        return {
            "css_href": f"assets/{CSS_ASSET_NAME}",
            "js_src": f"assets/{JS_ASSET_NAME}",
            "asset_mode": asset_mode,
        }
    return {"css_href": "", "js_src": "", "asset_mode": asset_mode}


RENDER_PARTS = (
    "overview",
    "market_metrics",
    "competitor_modules",
    "third_party_brand_layout",
    "owned_metrics",
    "owned_modules",
    "opportunity_modules",
)


def _require_parts(parts: Mapping[str, str]) -> None:
    missing = [key for key in RENDER_PARTS if key not in parts]
    if missing:
        raise ValueError(f"render parts missing required keys: {', '.join(missing)}")


def _render_report_tabs(parts: Mapping[str, str]) -> str:
    """Place the fixed architecture layers behind accessible page-local tabs."""
    nav = "".join(
        f'<button type="button" class="mdf-tab{(" is-active" if index == 0 else "")}" '
        f'id="mdf-tab-{tab["id"]}" role="tab" aria-selected="{"true" if index == 0 else "false"}" '
        f'aria-controls="mdf-panel-{tab["id"]}" data-mdf-tab="{tab["id"]}" tabindex="{"0" if index == 0 else "-1"}">{tab["label"]}</button>'
        for index, tab in enumerate(REPORT_TABS)
    )
    panels = (
        (
            REPORT_TABS[0],
            parts["overview"],
        ),
        (
            REPORT_TABS[1],
            f'{parts["market_metrics"]}<h2>{TOP_LEVEL_SECTIONS[0]}</h2>{parts["competitor_modules"]}',
        ),
        (
            REPORT_TABS[2],
            f'<h2>{REPORT_TABS[2]["section"]}</h2>{parts["third_party_brand_layout"]}',
        ),
        (
            REPORT_TABS[3],
            f'{parts["owned_metrics"]}<h2>{TOP_LEVEL_SECTIONS[1]}</h2>{parts["owned_modules"]}',
        ),
        (
            REPORT_TABS[4],
            f'<h2>{TOP_LEVEL_SECTIONS[2]}</h2>{parts["opportunity_modules"]}',
        ),
    )
    panel_html = "".join(
        f'<section class="mdf-tab-panel{(" is-active" if index == 0 else "")}" id="mdf-panel-{tab["id"]}" '
        f'role="tabpanel" aria-labelledby="mdf-tab-{tab["id"]}" data-mdf-tab-panel="{tab["id"]}" '
        f'{"" if index == 0 else "hidden"}>{content}</section>'
        for index, (tab, content) in enumerate(panels)
    )
    return f'<nav class="mdf-tab-nav" role="tablist" aria-label="分析模块切换">{nav}</nav><div class="mdf-tab-panels">{panel_html}</div>'


def render_product_definition_page(
    *,
    title: str,
    parts: Mapping[str, str],
    styles: str = "",
    asset_mode: str = "inline",
    css_href: str = "",
    js_src: str = "",
    detail_store: Mapping[str, object] | None = None,
) -> str:
    """Render one canonical product-definition page.

    ``parts`` contains already-rendered cards/tables.  The renderer deliberately
    does not inspect source data or infer business conclusions; it only places
    the fragments into the fixed template slots.
    """
    _require_parts(parts)
    if asset_mode not in {"inline", "package"}:
        raise ValueError(f"unsupported HTML asset mode: {asset_mode}")
    safe_title = escape(title, quote=True)
    css_text = (styles or BASE_STYLES) if asset_mode == "inline" else ""
    css_head = f"<style>{css_text}</style>" if asset_mode == "inline" else f'<link rel="stylesheet" href="{escape(css_href, quote=True)}">'
    detail_json = json.dumps(detail_store or {}, ensure_ascii=False, separators=(",", ":"))
    # Keep the payload in a non-executable JSON script block.  Escaping '<'
    # prevents a source value from terminating the block and keeps the same
    # contract in inline and packaged asset modes.
    detail_payload = f'<script id="mdf-detail-store" type="application/json">{detail_json.replace("<", "\\u003c")}</script>'
    js_tail = "<script>" + asset_text(JS_ASSET_NAME) + "</script>" if asset_mode == "inline" else f'<script defer src="{escape(js_src, quote=True)}"></script>'
    return f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="mdf-html-profile" content="{HTML_PROFILE}"><meta name="mdf-html-template-version" content="{HTML_TEMPLATE_VERSION}"><meta name="mdf-html-schema-version" content="{HTML_SCHEMA_VERSION}"><meta name="mdf-opportunity-card-schema" content="{OPPORTUNITY_CARD_SCHEMA}"><meta name="mdf-html-asset-mode" content="{asset_mode}"><title>{safe_title}</title>
{css_head}</head><body><main class="wrap">
<section class="hero"><div class="eyebrow">亚马逊市场分析 · COMPETITOR MARKET + OWNED HISTORY</div><h1>{safe_title}</h1></section>
{_render_report_tabs(parts)}
</main>{detail_payload}{js_tail}</body>
</html>'''
