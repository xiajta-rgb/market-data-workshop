"""Pure owned-history aggregation functions."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from market_history_common import number, numeric_or_none, rank_number, text


def group_history(products: list[dict[str, Any]], field: str, fallback_fields: tuple[str, ...] = ("商品品类", "类目")) -> list[dict[str, Any]]:
    """Aggregate owned history by merged styles, keeping the shared market vocabulary."""
    groups: dict[str, dict[str, Any]] = defaultdict(lambda: {"styles": set(), "units": 0.0, "sales": 0.0})
    for product in products:
        raw_key = next((product.get(candidate) for candidate in (field, *fallback_fields) if str(product.get(candidate) or "").strip()), None)
        key = text(raw_key)
        name = str(product.get("品名") or product.get("名称") or "").strip()
        if name:
            groups[key]["styles"].add(name)
        groups[key]["units"] += number(product.get("近一年销量", product.get("销量")))
        groups[key]["sales"] += number(product.get("近一年销售额", product.get("销售额")))
    result = []
    for key, values in groups.items():
        style_count = len(values["styles"])
        result.append({"value": key, "styles": style_count, "units": values["units"], "sales": values["sales"], "per_style": values["units"] / style_count if style_count else 0})
    return sorted(result, key=lambda item: (item["sales"], item["units"]), reverse=True)

def available_history_field(products: list[dict[str, Any]], candidates: tuple[str, ...]) -> str | None:
    for candidate in candidates:
        if any(str(item.get(candidate) or "").strip() for item in products):
            return candidate
    return None

def aggregate_owned_products(records: list[dict[str, Any]], image_fn, source_image_fn) -> dict[str, dict[str, Any]]:
    """Merge same-name owned records while retaining available operating fields."""
    groups: dict[str, dict[str, Any]] = {}
    for record in records:
        name = str(record.get("品名") or record.get("名称") or "").strip()
        if not name:
            continue
        launch_value = str(record.get("最早上架") or "").strip().split(" ")[0]
        group = groups.setdefault(
            name,
            {
                "品名": name,
                "类目": text(record.get("商品品类") or record.get("类目")),
                "最早上架": launch_value or "未提供/不可计算",
                "图片": image_fn(record),
                "图片源URL": source_image_fn(record),
                "销量": 0.0,
                "销售额": 0.0,
                "记录数": 0,
                "评论数": 0.0,
                "评分加权和": 0.0,
                "评分权重": 0.0,
                "退款率加权和": 0.0,
                "退款率权重": 0.0,
                "大类排名值": [],
                "小类排名值": [],
                "主面料": str(record.get("主面料") or record.get("面料成分") or record.get("面料") or "").strip(),
                "研发组别": str(record.get("研发组别") or record.get("研发小组") or record.get("开发组别") or "").strip(),
            },
        )
        sales = number(record.get("近一年销售额", record.get("销售额")))
        units_value = number(record.get("近一年销量", record.get("销量")))
        group["销量"] += units_value
        group["销售额"] += sales
        group["记录数"] += 1
        if not group["图片"]:
            group["图片"] = image_fn(record)
        if not group["图片源URL"]:
            group["图片源URL"] = source_image_fn(record)
        if not group["主面料"]:
            group["主面料"] = str(record.get("主面料") or record.get("面料成分") or record.get("面料") or "").strip()
        if not group["研发组别"]:
            group["研发组别"] = str(record.get("研发组别") or record.get("研发小组") or record.get("开发组别") or "").strip()
        launch = launch_value
        if launch and (not group["最早上架"] or launch < group["最早上架"]):
            group["最早上架"] = launch
        rating = numeric_or_none(record.get("评分"))
        rating_weight = sales if sales > 0 else 1.0
        if rating is not None:
            group["评分加权和"] += rating * rating_weight
            group["评分权重"] += rating_weight
        reviews = numeric_or_none(record.get("评论数"))
        if reviews is not None:
            group["评论数"] += reviews
        refund_rate = numeric_or_none(record.get("近1年退款率", record.get("退款率")))
        if refund_rate is not None:
            group["退款率加权和"] += refund_rate * rating_weight
            group["退款率权重"] += rating_weight
        for source_key, target_key in (("大类排名", "大类排名值"), ("小类排名", "小类排名值")):
            rank = rank_number(record.get(source_key))
            if rank is not None:
                group[target_key].append(rank)

    result = {}
    for name, group in groups.items():
        group["评分"] = group["评分加权和"] / group["评分权重"] if group["评分权重"] else None
        group["评分"] = round(group["评分"], 1) if group["评分"] is not None else None
        group["退款率"] = group["退款率加权和"] / group["退款率权重"] if group["退款率权重"] else None
        group["大类排名"] = int(round(min(group["大类排名值"]))) if group["大类排名值"] else None
        group["小类排名"] = int(round(min(group["小类排名值"]))) if group["小类排名值"] else None
        group["评论数"] = int(round(group["评论数"])) if group["评论数"] else 0
        result[name] = group
    return result
