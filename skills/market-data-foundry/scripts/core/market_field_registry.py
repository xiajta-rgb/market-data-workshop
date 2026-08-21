"""Canonical semantic fields shared by market-data reports and pivots.

Source columns keep their original period and provenance.  Rendered modules
must use the canonical keys below and obtain their visible labels from this
registry; a period or row dimension belongs in context, not in a new metric
name such as ``总销量`` or ``品牌均价``.
"""
from __future__ import annotations

from dataclasses import dataclass


FIELD_REGISTRY_VERSION = "MDF-FIELDS-3"

# These labels are retained only as historical/source vocabulary.  They must
# never appear as visible metric names in a new report or workbook.
LEGACY_VISIBLE_METRIC_LABELS = (
    "样本款数",
    "有销量款数",
    "有销量款式数",
    "有销量款数占比",
    "有销量款式占比",
    "动销率",
    "有销量款均价",
    "有销量款均销量",
)


@dataclass(frozen=True)
class FieldSpec:
    key: str
    display: str
    aliases: tuple[str, ...]
    unit: str
    formula: str = ""
    semantic_note: str = ""


FIELD_REGISTRY: dict[str, FieldSpec] = {
    "product_count": FieldSpec(
        "product_count",
        "款数",
        ("款数", "商品款数", "商品数量", "样本款数"),
        "款",
        "去重 ASIN 数量",
        "市场透视优先使用去重 ASIN；不要与历史明细记录数混用。",
    ),
    "record_count": FieldSpec(
        "record_count",
        "记录数",
        ("记录数", "明细数", "历史记录数", "ASIN或记录数"),
        "条",
        "记录行数",
        "产品表现历史源的记录量；仅在对象确为记录时使用。",
    ),
    "units": FieldSpec(
        "units",
        "销量",
        ("销量", "总销量", "月销量", "旺季月均销量", "全年总销量", "近一年销量", "近一年累计销量"),
        "件",
        "指定期间销量加总或源表快照值",
        "期间由列名前缀、分析周期或数据包声明；不要把期间写进指标显示名。",
    ),
    "revenue": FieldSpec(
        "revenue",
        "销售额",
        ("销售额", "总销售额", "销售额_USD", "总销售额_USD", "月销售额($)", "旺季月均销售额", "全年总销售额", "近一年销售额", "近一年累计销售额", "sales"),
        "USD",
        "指定期间销售额加总或源表快照值",
        "币种和期间沿用源字段或数据包声明；不要用总销售额另建指标。",
    ),
    "weighted_price": FieldSpec(
        "weighted_price",
        "均价",
        ("均价", "平均成交价", "类目均价", "类目均价_USD", "带内均价", "价格段均价", "品牌均价"),
        "USD/件",
        "销售额 ÷ 销量",
        "这是销量加权成交价；类目、品牌、价格带属于行维度或上下文。",
    ),
    "per_style_units": FieldSpec(
        "per_style_units",
        "款均销量",
        ("款均销量", "全年款均销量", "旺季款均销量"),
        "件/款",
        "销量 ÷ 款数",
        "分母是市场透视中的去重款数。",
    ),
    "per_style_revenue": FieldSpec(
        "per_style_revenue",
        "款均销售额",
        ("款均销售额", "全年款均销售额", "旺季款均销售额"),
        "USD/款",
        "销售额 ÷ 款数",
        "用于比较单款商业产出；分母必须是同一透视口径的去重款数。",
    ),
    "per_record_units": FieldSpec(
        "per_record_units",
        "件/记录",
        ("件/记录", "记录均值"),
        "件/记录",
        "销量 ÷ 记录数",
        "仅用于历史记录汇总；不应改名为款均销量。",
    ),
    "yoy": FieldSpec(
        "yoy",
        "同比",
        ("同比", "同比变化"),
        "%",
        "(本期值 - 对比期值) ÷ 对比期值",
        "只在同一指标、同一期间族内计算；对比期为 0 时不可计算。",
    ),
    "share": FieldSpec(
        "share",
        "占比",
        ("占比", "销量占比", "销售额占比", "份额"),
        "%",
        "分组值 ÷ 总值",
        "分母必须与当前分析口径一致。",
    ),
    "rating": FieldSpec(
        "rating",
        "评分",
        ("评分", "星级"),
        "分",
        "产品表现表评分字段",
        "直接沿用我司产品表现源；不使用竞品评分替代。",
    ),
    "review_count": FieldSpec(
        "review_count",
        "评论数",
        ("评论数", "评价数"),
        "条",
        "产品表现表评论数",
        "直接沿用我司产品表现源；合并款按记录求和。",
    ),
    "large_rank": FieldSpec(
        "large_rank",
        "大类排名",
        ("大类排名",),
        "名次",
        "产品表现表大类排名",
        "同一合并款展示记录中的最优名次（数值最小）。",
    ),
    "small_rank": FieldSpec(
        "small_rank",
        "小类排名",
        ("小类排名",),
        "名次",
        "产品表现表小类排名",
        "同一合并款展示记录中的最优名次（数值最小）。",
    ),
    "return_rate": FieldSpec(
        "return_rate",
        "退款率",
        ("退款率", "近1年退款率", "近一年退款率", "退货率"),
        "%",
        "产品表现表近1年退款率",
        "页面明确标注为退款率；不把退款率改写为未提供的退货率口径。",
    ),
    "hit_product_count": FieldSpec(
        "hit_product_count",
        "爆款款数",
        ("爆款款数", "爆款SKU数", "成功款数", "已判定成功款数"),
        "款",
        "按已声明的成功字段、成功值和聚合规则计数",
        "没有显式成功规则时不可计算；不得把高销量或高增长默认当成爆款。",
    ),
    "hit_rate": FieldSpec(
        "hit_rate",
        "爆款率",
        ("爆款率", "成功率"),
        "%",
        "爆款款数 ÷ 款数",
        "仅在爆款规则、分母粒度和统计期间完整时计算；状态必须可回溯。",
    ),
}

# Visible precision is a semantic contract, not a renderer preference.
METRIC_DISPLAY_POLICY = {
    "product_count": {"kind": "integer", "decimals": 0},
    "record_count": {"kind": "integer", "decimals": 0},
    "units": {"kind": "integer", "decimals": 0},
    "revenue": {"kind": "currency", "decimals": 2},
    "weighted_price": {"kind": "currency", "decimals": 2},
    "per_style_units": {"kind": "integer", "decimals": 0},
    "per_style_revenue": {"kind": "currency", "decimals": 2},
    "per_record_units": {"kind": "integer", "decimals": 0},
    "yoy": {"kind": "percent", "decimals": 1},
    "share": {"kind": "percent", "decimals": 1},
    "rating": {"kind": "decimal", "decimals": 1},
    "review_count": {"kind": "integer", "decimals": 0},
    "large_rank": {"kind": "integer", "decimals": 0},
    "small_rank": {"kind": "integer", "decimals": 0},
    "return_rate": {"kind": "percent", "decimals": 1},
    "hit_product_count": {"kind": "integer", "decimals": 0},
    "hit_rate": {"kind": "percent", "decimals": 1},
}


PIVOT_METRIC_KEYS = (
    "product_count",
    "units",
    "revenue",
    "weighted_price",
    "per_style_units",
)

# Decision-factor metrics are registered and auditable, but are not added to
# every legacy pivot by default.  ``per_style_revenue`` remains an optional
# compatibility field; the canonical HTML efficiency factor is
# ``per_style_units``.  Hit factors may opt in once the success rule and
# denominator are explicit.
DECISION_METRIC_KEYS = (
    "hit_product_count",
    "hit_rate",
)

# Stable internal keys retained for compatibility with the existing delivery
# contract.  New code should refer to these through ``storage_key`` rather
# than repeating the literal in each engine.
STORAGE_KEYS = {
    "product_count": "商品款数",
    "record_count": "记录数",
    "units": "销量",
    "revenue": "销售额",
    "weighted_price": "平均成交价",
    "per_style_units": "款均销量",
    "per_style_revenue": "款均销售额",
    "per_record_units": "件/记录",
    "yoy": "同比",
    "share": "占比",
    "rating": "评分",
    "review_count": "评论数",
    "large_rank": "大类排名",
    "small_rank": "小类排名",
    "return_rate": "退款率",
    "hit_product_count": "爆款款数",
    "hit_rate": "爆款率",
}


def field_spec(key: str) -> FieldSpec:
    """Return a registered field or fail early on an ungoverned metric."""
    try:
        return FIELD_REGISTRY[key]
    except KeyError as error:
        raise KeyError(f"未注册的语义字段: {key}") from error


def field_label(key: str) -> str:
    """Return the single preferred visible label for a canonical field key."""
    return field_spec(key).display


def field_aliases(key: str) -> tuple[str, ...]:
    return field_spec(key).aliases


def storage_key(key: str) -> str:
    """Return the stable internal key used by the legacy delivery contract."""
    try:
        return STORAGE_KEYS[key]
    except KeyError as error:
        raise KeyError(f"未注册的内部字段: {key}") from error


def canonical_key(label: str) -> str | None:
    """Resolve an exact display/source alias without destroying period context."""
    clean = str(label or "").strip()
    for key, spec in FIELD_REGISTRY.items():
        if clean == key or clean in spec.aliases:
            return key
    return None


def metric_labels(keys: tuple[str, ...] | list[str]) -> tuple[str, ...]:
    return tuple(field_label(key) for key in keys)


def metric_display_policy(key: str) -> dict[str, object]:
    try:
        return dict(METRIC_DISPLAY_POLICY[key])
    except KeyError as error:
        raise KeyError(f"未注册的显示口径: {key}") from error


def registry_snapshot() -> dict[str, object]:
    """Return a serialisable registry summary for manifests and audits."""
    return {
        "version": FIELD_REGISTRY_VERSION,
        "legacy_visible_metric_labels": list(LEGACY_VISIBLE_METRIC_LABELS),
        "fields": {
            key: {
                "display": spec.display,
                "aliases": list(spec.aliases),
                "unit": spec.unit,
                "formula": spec.formula,
                "storage_key": storage_key(key),
            }
            for key, spec in FIELD_REGISTRY.items()
        },
        "display_policy": {key: dict(value) for key, value in METRIC_DISPLAY_POLICY.items()},
        "pivot_metric_keys": list(PIVOT_METRIC_KEYS),
        "decision_metric_keys": list(DECISION_METRIC_KEYS),
    }
