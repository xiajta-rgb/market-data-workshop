#!/usr/bin/env python3
"""Source-parity profit calculator for the supplied 利润测算项目代码 app.

The JavaScript source treats all percentages as decimals (0.15 == 15%).  This
module keeps that convention internally and accepts ``15%``/``15`` as a
convenience at the input boundary.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Iterable


FIXED_PARAMS = {
    "seaTransportRatio": 1,
    "airTransportRatio": 0,
    "expressTransportRatio": 0,
    "seaTransportFee": 12,
    "airTransportFee": 46,
    "expressTransportFee": 46.49,
    "exchangeRate": 7,
    "conversionFactor": 0.992,
    "storageLossRate": 0.01,
    "otherLossRmb": 1,
}

# [size type, min kg, max kg, price > $10 fee, price <= $10 fee, return fee]
FBA_RULES = [
    [1, 0, 0.113, 3.27, 2.50, 1.65],
    [1, 0.113, 0.226, 3.42, 2.65, 1.75],
    [1, 0.226, 0.34, 3.72, 2.95, 1.85],
    [1, 0.34, 0.45, 3.98, 3.21, 1.95],
    [2, 0, 0.113, 4.25, 3.48, 2.04],
    [2, 0.113, 0.226, 4.45, 3.68, 2.12],
    [2, 0.226, 0.34, 4.67, 3.90, 2.19],
    [2, 0.34, 0.45, 5.12, 4.35, 2.27],
    [2, 0.45, 0.68, 5.90, 5.13, 2.62],
    [2, 0.68, 0.90, 6.14, 5.37, 2.98],
    [2, 0.90, 1.13, 6.60, 5.83, 3.33],
    [2, 1.13, 1.36, 6.81, 6.04, 3.69],
    [2, 1.36, 1.59, 7.08, 6.31, 3.99],
    [2, 1.59, 1.81, 7.24, 6.47, 4.09],
    [2, 1.81, 2.04, 7.40, 6.63, 4.19],
    [2, 2.04, 2.27, 7.56, 6.79, 4.29],
    [2, 2.27, 2.49, 7.72, 6.95, 4.39],
    [2, 2.49, 2.72, 7.88, 7.11, 4.49],
    [2, 2.72, 2.95, 8.04, 7.27, 4.59],
    [2, 2.95, 3.18, 8.20, 7.43, 4.69],
    [2, 3.18, 3.40, 8.36, 7.59, 4.79],
    [2, 3.40, 3.63, 8.52, 7.75, 4.89],
    [2, 3.63, 3.86, 8.68, 7.91, 4.99],
]


def number(value: Any) -> float:
    """Best-effort numeric conversion used at the UI boundary."""
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if value is None:
        return 0.0
    if isinstance(value, str):
        text = value.strip().replace(",", "")
        text = re.sub(r"^[\$￥¥]", "", text)
        if text.endswith("%"):
            text = text[:-1].strip()
            try:
                return float(text) / 100
            except ValueError:
                return 0.0
        if not text:
            return 0.0
        try:
            return float(text)
        except ValueError:
            return 0.0
    try:
        result = float(value)
    except (TypeError, ValueError):
        return 0.0
    return result if math.isfinite(result) else 0.0


def source_number(value: Any, fallback: float = 0.0) -> float:
    """Emulate JavaScript ``Number(value) || fallback``."""
    result = number(value)
    return fallback if result == 0 else result


def ratio(value: Any, default: float = 0.0) -> float:
    """Normalize UI percentage input while preserving decimal storage."""
    if value is None or value == "":
        return default
    if isinstance(value, str) and "%" in value:
        return number(value)
    result = number(value)
    return result / 100 if abs(result) > 1 else result


def calculate_commission_rate(price: Any) -> float:
    p = number(price)
    if p < 15:
        return 0.05
    if p < 20:
        return 0.10
    return 0.17


def calculate_head_fee(weight: Any) -> float:
    w = source_number(weight)
    exchange = FIXED_PARAMS["exchangeRate"]
    if exchange == 0:
        return 0.0
    freight = (
        FIXED_PARAMS["seaTransportRatio"] * FIXED_PARAMS["seaTransportFee"]
        + FIXED_PARAMS["airTransportRatio"] * FIXED_PARAMS["airTransportFee"]
        + FIXED_PARAMS["expressTransportRatio"] * FIXED_PARAMS["expressTransportFee"]
    )
    return freight * w / exchange


def calculate_head_cost(head_fee: Any) -> float:
    return source_number(head_fee) * FIXED_PARAMS["exchangeRate"]


def _rule_index(weight: float, size_type: int) -> int:
    for index, rule in enumerate(FBA_RULES):
        if rule[0] == size_type and weight >= rule[1] and weight < rule[2]:
            return index
    for index in range(len(FBA_RULES) - 1, -1, -1):
        if FBA_RULES[index][0] == size_type:
            return index
    return len(FBA_RULES) - 1


def calculate_fba_fee(
    weight: Any,
    size_type: Any = 1,
    price: Any = 0,
    extreme_price: Any = 0,
) -> dict[str, float | int]:
    """Replicate ``src/utils/fba.js::calculateFBAFee`` including edge cases."""
    w = number(weight)
    st = int(number(size_type) or 1)
    p = number(price)
    ep = number(extreme_price)
    regular_amount_type = 1 if p > 10 else 0
    extreme_amount_type = 1 if ep > 10 else 0
    crossing = regular_amount_type != extreme_amount_type
    current = _rule_index(w, st)
    rule = FBA_RULES[current]

    regular_shipping = rule[3] if regular_amount_type else rule[4]
    return_fee = rule[5]
    extreme_shipping = regular_shipping
    extreme_return = return_fee

    if crossing:
        extreme_shipping = rule[3] if extreme_amount_type else rule[4]
    else:
        previous = next(
            (i for i in range(current - 1, -1, -1) if FBA_RULES[i][0] == st),
            None,
        )
        if previous is not None:
            extreme_rule = FBA_RULES[previous]
            extreme_shipping = extreme_rule[3] if extreme_amount_type else extreme_rule[4]
            extreme_return = extreme_rule[5]
        elif st == 2:
            # First large-size tier falls back to the highest small-size tier.
            extreme_shipping = 3.98 if extreme_amount_type else 3.21
            extreme_return = 1.95
        elif current == 3:
            extreme_shipping = 3.72 if extreme_amount_type else 2.95
            extreme_return = 1.85
        elif current == 0:
            extreme_shipping = 3.27 if extreme_amount_type else 2.50
            extreme_return = 1.65

    return {
        "regularShippingFee": regular_shipping,
        "extremeShippingFee": extreme_shipping,
        "returnFee": return_fee,
        "extremeReturnFee": extreme_return,
        "ruleIndex": current,
        "sizeType": st,
        "weightMin": rule[1],
        "weightMax": rule[2],
    }


def calculate_return_loss(
    commission_usd: Any,
    fba_backend_fee: Any,
    price: Any,
    return_rate: Any,
    cost: Any,
    head_cost: Any,
) -> float:
    exchange = FIXED_PARAMS["exchangeRate"]
    if exchange == 0:
        return 0.0
    commission = source_number(commission_usd)
    backend = source_number(fba_backend_fee)
    p = source_number(price)
    rr = source_number(return_rate)
    c = source_number(cost)
    hc = source_number(head_cost)
    part1 = commission * 0.2 * rr + backend * rr
    part2 = p * FIXED_PARAMS["conversionFactor"] * rr
    part3 = (
        commission * FIXED_PARAMS["conversionFactor"] * exchange * rr
        + (c + FIXED_PARAMS["otherLossRmb"] + hc) * rr
    ) / exchange
    return part1 + part2 - part3


def calculate_return_loss_ratio(return_loss: Any, price: Any) -> float:
    loss = source_number(return_loss)
    safe_price = source_number(price, 1)
    return loss / safe_price * 100


def calculate_gross_margin(
    price: Any,
    commission_rate: Any,
    fba_fee: Any,
    cost: Any,
    head_fee: Any,
) -> float:
    exchange = FIXED_PARAMS["exchangeRate"]
    p = source_number(price)
    if exchange == 0 or p == 0:
        return 0.0
    cr = source_number(commission_rate)
    fee = source_number(fba_fee)
    c = source_number(cost)
    hf = source_number(head_fee)
    numerator = (
        (p - p * cr - fee) * exchange * FIXED_PARAMS["conversionFactor"]
        - c
        - FIXED_PARAMS["otherLossRmb"]
        - hf * exchange * FIXED_PARAMS["conversionFactor"]
    )
    return numerator / exchange / p


def calculate_net_profit_margin(
    gross_margin: Any,
    ad_ratio: Any,
    return_loss_ratio_decimal: Any,
    storage_loss_rate: Any = 0.01,
) -> float:
    return (
        source_number(gross_margin)
        - source_number(ad_ratio)
        - source_number(return_loss_ratio_decimal)
        - source_number(storage_loss_rate, 0.01)
    )


def _profit(values: dict[str, Any], extreme: bool = False) -> dict[str, Any]:
    price_key = "extremePrice" if extreme else "price"
    fee_key = "extremeShippingFee" if extreme else "regularShippingFee"
    backend_key = "extremeFbaBackendFee" if extreme else "fbaBackendFee"
    price = values.get(price_key, 0)
    p = number(price)
    cost = values.get("cost", 0)
    weight = values.get("weight", 0)
    monthly_sales = values.get("monthlySales", 0)
    ad_ratio = ratio(values.get("adRatio", 0))
    return_rate = ratio(values.get("returnRate", 0))
    storage_loss_rate = ratio(values.get("storageLossRate", 0.01), 0.01)
    packaging_cost = values.get("packagingCost", 1)
    if packaging_cost in (None, ""):
        packaging_cost = 1
    head_fee = calculate_head_fee(weight)
    head_cost = calculate_head_cost(head_fee)
    commission_rate = calculate_commission_rate(p)
    commission = p * commission_rate
    fba_fee = number(values.get(fee_key, 0))
    backend = number(values.get(backend_key, 0))
    return_loss = calculate_return_loss(commission, backend, p, return_rate, cost, head_cost)
    return_loss_ratio = calculate_return_loss_ratio(return_loss, p)
    gross_margin = calculate_gross_margin(p, commission_rate, fba_fee, cost, head_fee)
    net_margin = calculate_net_profit_margin(
        gross_margin, ad_ratio, return_loss_ratio / 100, storage_loss_rate
    )
    return {
        "productName": values.get("productName", "") or "",
        "quantity": values.get("quantity", 0),
        "price": price,
        "categoryRank": values.get("categoryRank", ""),
        "monthlySales": monthly_sales,
        "monthlyRevenue": p * number(monthly_sales),
        "cost": cost,
        "weight": weight,
        "commissionRate": commission_rate,
        "commission": commission,
        "fbaFee": fba_fee,
        "fbaBackendFee": backend,
        "headFee": head_fee,
        "packagingCost": packaging_cost,
        "headCost": head_cost,
        "adRatio": ad_ratio,
        "returnRate": return_rate,
        "returnLoss": return_loss,
        "returnLossRatio": return_loss_ratio,
        "storageLossRate": storage_loss_rate,
        "grossMargin": gross_margin,
        "netProfitMargin": net_margin,
        "type": "极限测算" if extreme else "常规测算",
    }


def calculate_both(values: dict[str, Any]) -> dict[str, Any]:
    """Return regular/extreme results plus derived routing information."""
    complete = dict(values)
    complete.setdefault("productName", "")
    complete.setdefault("quantity", 0)
    complete.setdefault("categoryRank", "")
    complete.setdefault("monthlySales", 0)
    complete.setdefault("packagingCost", 1)
    # JavaScript uses ``values.extremePrice || values.price * 0.9``.
    if not complete.get("extremePrice"):
        complete["extremePrice"] = number(complete.get("price", 0)) * 0.9

    fees = calculate_fba_fee(
        complete.get("weight", 0),
        complete.get("sizeType", 1),
        complete.get("price", 0),
        complete.get("extremePrice", 0),
    )
    # The app auto-fills missing fees, but preserves explicitly edited fees.
    if complete.get("regularShippingFee") in (None, ""):
        complete["regularShippingFee"] = fees["regularShippingFee"]
    if complete.get("extremeShippingFee") in (None, ""):
        complete["extremeShippingFee"] = fees["extremeShippingFee"]
    if complete.get("fbaBackendFee") in (None, ""):
        complete["fbaBackendFee"] = fees["returnFee"]
    if complete.get("extremeFbaBackendFee") in (None, ""):
        complete["extremeFbaBackendFee"] = fees["extremeReturnFee"]

    regular = _profit(complete, False)
    extreme = _profit(complete, True)
    gross_margin_threshold = source_number(complete.get("grossMarginThreshold"), 0.38)
    return {
        "regular": regular,
        "extreme": extreme,
        "derived": {
            "mainCategoryRank": calculate_main_category_rank(complete.get("monthlySales", 0)),
            "managementFeeRmb": management_fee(complete.get("weight", 0)),
            "grossMarginThreshold": gross_margin_threshold,
            "extremeMarginWarning": extreme["grossMargin"] < gross_margin_threshold,
            "fba": fees,
        },
    }


def management_fee(weight: Any) -> int | None:
    grams = number(weight) * 1000
    if not math.isfinite(grams) or grams < 0:
        return None
    for upper, fee in ((400, 3), (800, 4), (1200, 5), (1600, 6), (2000, 7)):
        if grams <= upper:
            return fee
    return 8


def calculate_main_category_rank(monthly_sales: Any) -> int:
    path = Path(__file__).resolve().parents[1] / "references" / "rank-sales-data.json"
    try:
        points = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        points = []
    sorted_points = sorted(points, key=lambda row: row["sales"])
    sales = number(monthly_sales)
    for row in reversed(sorted_points):
        if sales >= row["sales"]:
            return int(row["rank"])
    return int(sorted_points[0]["rank"]) if sorted_points else 80000


def reference_ranges(records: Iterable[dict[str, Any]], tags: Iterable[str]) -> dict[str, dict[str, float]]:
    """Replicate helpers.js tag-intersection min/max reference ranges."""
    wanted = {str(tag) for tag in tags}
    selected = [
        row for row in records
        if isinstance(row.get("productTags"), list) and wanted.intersection(map(str, row["productTags"]))
    ]

    def bounds(key: str) -> dict[str, float]:
        values = [number(row.get(key, 0)) for row in selected if number(row.get(key, 0)) > 0]
        return {"min": min(values) if values else 0, "max": max(values) if values else 0}

    return {
        "price": bounds("price"),
        "extremePrice": bounds("extremePrice"),
        "cost": bounds("cost"),
        "grossMarginThreshold": bounds("grossMarginThreshold"),
    }


def _load_input(path: str | None) -> Any:
    if path:
        file_path = Path(path)
        text = file_path.read_text(encoding="utf-8-sig")
        if file_path.suffix.lower() in {".tsv", ".txt"}:
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return parse_tsv(text)
        return json.loads(text)
    return json.load(sys.stdin)


TSV_FIELDS = [
    "productName", "quantity", "price", "categoryRank", "mainCategoryRank",
    "monthlySales", "monthlyRevenue", "cost", "weight", "headFee",
    "amazonCommission", "regularShippingFee", "fbaBackendFee", "commission",
    "packagingCost", "headCost", "adRatio", "returnRate", "returnLoss",
    "returnLossRatio", "storageLossRate", "grossMargin", "netProfitMargin",
    "extremePrice", "extremeShippingFee", "existingTag",
]


def parse_tsv(text: str) -> list[dict[str, Any]]:
    """Parse the 25-column export/import shape used by the React app."""
    rows = [line.rstrip("\r") for line in text.splitlines() if line.strip()]
    if not rows:
        return []
    first = rows[0].split("\t")
    if first and (first[0].strip() in {"款号品名", "productName"} or "预估售价" in first[0]):
        rows = rows[1:]
    records: list[dict[str, Any]] = []
    for row in rows:
        cells = row.split("\t")
        record = {key: (cells[i].strip() if i < len(cells) else "") for i, key in enumerate(TSV_FIELDS)}
        records.append(record)
    return records


def main() -> int:
    parser = argparse.ArgumentParser(description="复刻利润测算项目的常规/极限利润模型")
    parser.add_argument("--input", help="JSON 文件；对象为单条记录，数组或 records 字段可批量计算")
    parser.add_argument("--output", help="输出 JSON 文件；不提供则写 stdout")
    parser.add_argument("--pretty", action="store_true", help="格式化 JSON 输出")
    parser.add_argument("--tsv", action="store_true", help="从 stdin 按源项目 25 列 TSV 读取")
    args = parser.parse_args()

    payload = parse_tsv(sys.stdin.read()) if args.tsv else _load_input(args.input)
    if isinstance(payload, list):
        result: Any = [calculate_both(row) for row in payload]
    elif isinstance(payload, dict) and isinstance(payload.get("records"), list):
        result = [calculate_both(row) for row in payload["records"]]
    elif isinstance(payload, dict):
        result = calculate_both(payload)
    else:
        raise SystemExit("输入必须是 JSON 对象、对象数组或 {records: [...]}")

    text = json.dumps(result, ensure_ascii=False, indent=2 if args.pretty else None, allow_nan=False)
    if args.output:
        Path(args.output).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
