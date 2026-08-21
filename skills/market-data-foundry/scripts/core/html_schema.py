"""Canonical HTML profile for the market-data-foundry product-definition report.

There is intentionally one production HTML profile.  Historical HTML files may
remain in the case pool, but they are not valid inputs for a new run and are
not allowed to define fields for the current report.
"""
from __future__ import annotations

from typing import Any


HTML_PROFILE = "MDF-HTML-PRODUCT-DEFINITION-V1"
HTML_TEMPLATE_VERSION = "1.2.0"
HTML_SCHEMA_VERSION = "MDF-HTML-SCHEMA-1"
OPPORTUNITY_CARD_SCHEMA = "product_definition_v1"
OPPORTUNITY_CARD_TITLE = "商品洞察机会卡｜商品定义"

# The complete-v2 shorts page is the visual/module baseline. The opportunity
# card is the final business block: it is product definition only and does not
# mix in development actions, validation gates, or a redundant closing section.
TOP_LEVEL_SECTIONS = (
    "一、竞品市场透视",
    "二、我司历史产品表现",
    "三、商品洞察机会卡",
)

# The report is a single evidence-bound page, but its overview and three
# analytical layers are independently switchable for readability. Tab IDs are
# stable DOM contracts; analysis logic must not depend on the active tab.
REPORT_TABS = (
    {"id": "overview", "label": "项目总览", "section": "项目总览"},
    {"id": "market", "label": "竞品市场透视", "section": TOP_LEVEL_SECTIONS[0]},
    {"id": "third_party_brand", "label": "第三方品牌布局", "section": "第三方卖家 Top 品牌产品布局"},
    {"id": "owned", "label": "我司历史产品", "section": TOP_LEVEL_SECTIONS[1]},
    {"id": "insight", "label": "洞察与商品定义", "section": TOP_LEVEL_SECTIONS[2]},
)

# Fixed DOM slots. Data-bearing tables inside a slot may change with source
# coverage, but the slot itself must always remain in the generated page.
MODULE_SLOTS = (
    ("competitor_period", "竞品市场周期"),
    ("competitor_trend", "竞品近两年月度趋势与评分"),
    ("competitor_category", "竞品小类结构"),
    ("competitor_attributes", "竞品属性透视"),
    ("competitor_brand", "竞品品牌透视"),
    ("competitor_launch_material", "竞品上架年份 × 面料透视"),
    ("competitor_price", "竞品价格带透视"),
    ("third_party_brand_layout", "第三方卖家 Top 品牌产品布局"),
    ("owned_category", "我司历史商品品类"),
    ("owned_rd_group", "我司历史研发组别透视"),
    ("owned_material", "我司历史面料透视"),
    ("owned_launch_layout", "我司老品最早上架布局"),
    ("owned_products", "我司历史布局透视"),
    ("opportunity_chain", "商品洞察机会卡｜证据链"),
    ("opportunity_card", OPPORTUNITY_CARD_TITLE),
)
MODULE_TITLES = dict(MODULE_SLOTS)

OPPORTUNITY_CARD_HEADERS = (
    "机会层级",
    "交叉组合证据",
    "组合洞察",
    "我司缺口/承接",
    "商品定义（具体开发什么 / 商品配方）",
    "穿着场景",
    "建议价格",
    "证据状态",
    "适用边界",
    "缺失输入/边界",
)

# These strings identify outputs from superseded HTML contracts.  They are
# blocked instead of being silently accepted as the current product-definition
# report.
LEGACY_OPPORTUNITY_TITLES = (
    "商品洞察机会卡｜开发机会分层与验证",
    "商品机会｜从组合证据到开发动作",
)
LEGACY_OPPORTUNITY_HEADERS = (
    "首批策略",
    "开发动作",
    "验证门槛",
    "给谁/场景",
)

PRODUCTION_GENERATOR = "scripts/build_market_history_html.py"


def profile_snapshot() -> dict[str, Any]:
    """Return a serialisable snapshot embedded in manifests and checklists."""
    return {
        "html_profile": HTML_PROFILE,
        "template_version": HTML_TEMPLATE_VERSION,
        "html_schema_version": HTML_SCHEMA_VERSION,
        "opportunity_card_schema": OPPORTUNITY_CARD_SCHEMA,
        "opportunity_card_title": OPPORTUNITY_CARD_TITLE,
        "opportunity_card_headers": list(OPPORTUNITY_CARD_HEADERS),
        "top_level_sections": list(TOP_LEVEL_SECTIONS),
        "report_tabs": [dict(item) for item in REPORT_TABS],
        "module_slots": [{"id": key, "title": title} for key, title in MODULE_SLOTS],
        "production_generator": PRODUCTION_GENERATOR,
    }
