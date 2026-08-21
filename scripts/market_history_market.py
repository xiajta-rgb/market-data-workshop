"""Pure competitor-market evidence calculations."""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from pathlib import Path
import re
from typing import Any

import pandas as pd

from core.market_attribute_schema import display_value, prepare_design_tags
from core.market_field_registry import field_label
from market_history_common import money, number, numeric_or_none, ratio, revenue_money, units
from core.market_period_schema import period_column


MONTHLY_SIGNATURE_RE = re.compile(r"^-(\d{2})$")


def monthly_window_diagnostics(frame: pd.DataFrame, *, as_of: date | None = None) -> dict[str, Any]:
    """Describe whether monthly source columns can form two equal windows.

    Annual source fields are often pre-aggregated and can have unequal
    coverage (for example, 2024 has only five months).  In that case the
    report must use the monthly columns instead of comparing unequal annual
    totals.  The current calendar month is treated as potentially partial and
    excluded from the default two-window comparison; the diagnostic tells the
    caller exactly what the user should adjust or confirm.
    """
    as_of = as_of or date.today()
    month_fields: dict[tuple[int, int], dict[str, str]] = {}
    for column in frame.columns:
        parsed = period_column(column)
        if not parsed:
            continue
        match = MONTHLY_SIGNATURE_RE.fullmatch(str(parsed.get("signature") or ""))
        if not match:
            continue
        month_fields.setdefault((int(parsed["year"]), int(match.group(1))), {})[parsed["measure"]] = parsed["label"]
    observed = sorted(month_fields)
    complete = [key for key in observed if {"units", "revenue"} <= set(month_fields[key])]
    trailing_partial: list[tuple[int, int]] = []
    if complete and complete[-1] == (as_of.year, as_of.month):
        trailing_partial = [complete[-1]]
        complete = complete[:-1]

    def month_text(key: tuple[int, int]) -> str:
        return f"{key[0]}-{key[1]:02d}"

    missing: list[str] = []
    if complete:
        start_year, start_month = complete[0]
        end_year, end_month = complete[-1]
        cursor = (start_year, start_month)
        expected: list[tuple[int, int]] = []
        while cursor <= (end_year, end_month):
            expected.append(cursor)
            year, month = cursor
            cursor = (year + 1, 1) if month == 12 else (year, month + 1)
        missing = [month_text(key) for key in expected if key not in complete]

    diagnostics: dict[str, Any] = {
        "status": "insufficient",
        "observed_months": [month_text(key) for key in observed],
        "complete_months": [month_text(key) for key in complete],
        "missing_months": missing,
        "excluded_trailing_months": [month_text(key) for key in trailing_partial],
        "required_months_per_window": 12,
        "message": "月销字段不足以形成两个可比的12个月窗口，请补充月销数据或调整统计范围。",
    }
    if len(complete) < 24:
        diagnostics["message"] = f"当前仅有 {len(complete)} 个可用于比较的完整月份，少于两个12个月窗口；请补充月销数据或调整统计范围。"
        return diagnostics
    if missing:
        diagnostics["message"] = "月销字段存在缺失月份：" + "、".join(missing) + "；请补充数据或调整统计范围后再做同比。"
        return diagnostics
    window_months = complete[-24:]
    diagnostics.update({
        "status": "ready",
        "left_months": [month_text(key) for key in window_months[:12]],
        "right_months": [month_text(key) for key in window_months[12:]],
        "message": "已按两个相同长度的12个月窗口比较；被排除的当前月只作为单月观察，不参与同比。",
    })
    return diagnostics


def _monthly_window_pair(frame: pd.DataFrame, diagnostics: dict[str, Any]) -> tuple[pd.DataFrame, dict[str, Any] | None]:
    if diagnostics.get("status") != "ready":
        return frame, None
    month_fields: dict[str, str] = {}
    for column in frame.columns:
        parsed = period_column(column)
        if not parsed:
            continue
        match = MONTHLY_SIGNATURE_RE.fullmatch(str(parsed.get("signature") or ""))
        if match:
            month_fields[f"{parsed['year']}-{int(match.group(1)):02d}-{parsed['measure']}"] = parsed["label"]
    work = frame.copy()
    left_months = list(diagnostics["left_months"])
    right_months = list(diagnostics["right_months"])

    def add_window(label: str, months: list[str], measure: str) -> str:
        column = f"__MDF_{label}_{measure}"
        source_columns = [month_fields[f"{month}-{measure}"] for month in months]
        values = work[source_columns].apply(pd.to_numeric, errors="coerce")
        work[column] = values.sum(axis=1, min_count=1)
        return column

    left_start, left_end = left_months[0], left_months[-1]
    right_start, right_end = right_months[0], right_months[-1]
    left_units = add_window("LEFT", left_months, "units")
    left_revenue = add_window("LEFT", left_months, "revenue")
    right_units = add_window("RIGHT", right_months, "units")
    right_revenue = add_window("RIGHT", right_months, "revenue")
    pair = {
        "signature": "rolling-12",
        "left_year": int(left_start[:4]),
        "right_year": int(right_start[:4]),
        "left": {"units": left_units, "revenue": left_revenue, "label": f"{left_start}至{left_end}（12个月）"},
        "right": {"units": right_units, "revenue": right_revenue, "label": f"{right_start}至{right_end}（12个月）"},
        "frame": work,
        "comparison_status": "comparable_window",
        "window_months": {"left": left_months, "right": right_months},
        "period_diagnostics": diagnostics,
    }
    return work, pair


def source_period_pairs(source_path: str, frame: pd.DataFrame | None = None) -> list[dict[str, Any]]:
    """Find comparable two-period sales/revenue families from source headers."""
    path = Path(source_path)
    if frame is None:
        frame = pd.read_csv(path, encoding="utf-8-sig") if path.suffix.lower() == ".csv" else pd.read_excel(path)
    groups: dict[str, dict[int, dict[str, str]]] = defaultdict(lambda: defaultdict(dict))
    for column in frame.columns:
        parsed = period_column(column)
        if parsed is None:
            continue
        # Keep the source family label, only remove the leading year token.
        groups[parsed["signature"]][parsed["year"]][parsed["measure"]] = parsed["label"]
    pairs = []
    for signature, years in groups.items():
        ordered = sorted(years)
        if len(ordered) < 2:
            continue
        for left_year, right_year in zip(ordered[:-1], ordered[1:]):
            left, right = years[left_year], years[right_year]
            if not (left.get("units") or left.get("revenue")) or not (right.get("units") or right.get("revenue")):
                continue
            pairs.append({
                "signature": signature,
                "left_year": left_year,
                "right_year": right_year,
                "left": left,
                "right": right,
                "frame": frame,
                "comparison_status": (
                    "complete_annual"
                    if "01-12" in signature and "覆盖" not in str(left.get("units") or left.get("revenue") or "") and "覆盖" not in str(right.get("units") or right.get("revenue") or "")
                    else "non_comparable"
                    if "01-12" in signature
                    else "source_period"
                ),
            })
    diagnostics = monthly_window_diagnostics(frame)
    has_complete_annual = any(pair.get("comparison_status") == "complete_annual" for pair in pairs)
    dynamic_frame, dynamic_pair = _monthly_window_pair(frame, diagnostics) if not has_complete_annual else (frame, None)
    if dynamic_pair is not None:
        frame = dynamic_frame
        for pair in pairs:
            pair["frame"] = frame
        pairs.insert(0, dynamic_pair)
    # The workbook keeps monthly fields for traceability, while the default
    # report compares the two business windows (summer Jun–Aug and winter
    # Nov–Jan).  Prefer those explicit aggregate families when present so a
    # malformed monthly label cannot leak into the visible period table.
    preferred = [pair for pair in pairs if any(token in pair["signature"] for token in ("rolling-12", "01-12", "06-08", "11-01"))]
    return preferred or pairs

def period_display(pair: dict[str, Any], side: str) -> str:
    if pair.get("comparison_status") == "comparable_window":
        return str(pair[side].get("label") or f"{pair[side + '_year']}周期")
    year = pair[f"{side}_year"]
    signature = pair["signature"]
    if "01-12" in signature or "总" in signature:
        source_label = str(pair[side].get("units") or pair[side].get("revenue") or "")
        coverage = re.search(r"覆盖(\d+)个月", source_label)
        if coverage and coverage.group(1) != "12":
            return f"{year}年源覆盖（{coverage.group(1)}个月）"
        return f"{year}年度（1–12月）"
    if "06-08" in signature:
        return f"{year}年6–8月"
    if "11-01" in signature:
        return f"{year}年11月–{year + 1}年1月"
    source_label = pair[side].get("units") or pair[side].get("revenue") or f"{year}周期"
    return re.sub(r"(?:销量|销售额)$", "", str(source_label))

def aggregate_field(frame: pd.DataFrame, attribute_field: str, pair: dict[str, Any]) -> tuple[list[list[object]], str]:
    groups: dict[str, dict[str, Any]] = {}
    product_key_field = next((field for field in ("ASIN", "asin", "父ASIN") if field in frame.columns), None)
    for row_index, source_row in frame.iterrows():
        attribute_value = display_value(attribute_field, source_row.get(attribute_field))
        if attribute_value is None:
            continue
        raw_product_key = source_row.get(product_key_field) if product_key_field else row_index
        product_key = "" if pd.isna(raw_product_key) else str(raw_product_key).strip()
        attributes = [item.strip() for item in attribute_value.split("；") if item.strip()] if attribute_field == "设计点标签" else [attribute_value]
        for attribute in attributes:
            bucket = groups.setdefault(attribute, {"product_keys": set(), "left_units": 0.0, "right_units": 0.0, "left_revenue": 0.0, "right_revenue": 0.0, "left_units_n": 0, "right_units_n": 0, "left_revenue_n": 0, "right_revenue_n": 0})
            if product_key:
                bucket["product_keys"].add(product_key)
            for side in ("left", "right"):
                for measure in ("units", "revenue"):
                    column = pair[side].get(measure)
                    if not column:
                        continue
                    value = pd.to_numeric(source_row.get(column), errors="coerce")
                    if pd.notna(value):
                        bucket[f"{side}_{measure}"] += float(value)
                        bucket[f"{side}_{measure}_n"] += 1
    left_label, right_label = period_display(pair, "left"), period_display(pair, "right")
    rows: list[list[object]] = []
    for attribute, bucket in sorted(groups.items(), key=lambda item: item[1]["right_revenue"], reverse=True):
        left_units = bucket["left_units"] if bucket["left_units_n"] else None
        right_units = bucket["right_units"] if bucket["right_units_n"] else None
        left_revenue = bucket["left_revenue"] if bucket["left_revenue_n"] else None
        right_revenue = bucket["right_revenue"] if bucket["right_revenue_n"] else None
        product_count = len(bucket["product_keys"]) or None
        units_yoy = ((right_units / left_units) - 1) if left_units not in (None, 0) and right_units is not None else None
        revenue_yoy = ((right_revenue / left_revenue) - 1) if left_revenue not in (None, 0) and right_revenue is not None else None
        left_price = (left_revenue / left_units) if left_revenue is not None and left_units not in (None, 0) else None
        right_price = (right_revenue / right_units) if right_revenue is not None and right_units not in (None, 0) else None
        price_yoy = ((right_price / left_price) - 1) if left_price not in (None, 0) and right_price is not None else None
        left_per_style = (left_units / product_count) if left_units is not None and product_count not in (None, 0) else None
        right_per_style = (right_units / product_count) if right_units is not None and product_count not in (None, 0) else None
        per_style_yoy = ((right_per_style / left_per_style) - 1) if left_per_style not in (None, 0) and right_per_style is not None else None
        rows.append([
            attribute,
            "未提供/不可计算" if product_count is None else str(product_count),
            "未提供/不可计算" if left_units is None else units(left_units),
            "未提供/不可计算" if right_units is None else units(right_units),
            "未提供/不可计算" if units_yoy is None else f"{units_yoy:+.1%}",
            "未提供/不可计算" if left_revenue is None else revenue_money(left_revenue),
            "未提供/不可计算" if right_revenue is None else revenue_money(right_revenue),
            "未提供/不可计算" if revenue_yoy is None else f"{revenue_yoy:+.1%}",
            "未提供/不可计算" if left_price is None else money(left_price),
            "未提供/不可计算" if right_price is None else money(right_price),
            "未提供/不可计算" if price_yoy is None else f"{price_yoy:+.1%}",
            "未提供/不可计算" if left_per_style is None else units(left_per_style),
            "未提供/不可计算" if right_per_style is None else units(right_per_style),
            "未提供/不可计算" if per_style_yoy is None else f"{per_style_yoy:+.1%}",
        ])
    return rows, f"{left_label} → {right_label} · 同比按源字段计算"

def aggregate_field_multi(frame: pd.DataFrame, attribute_field: str, period_pairs: list[dict[str, Any]]) -> tuple[list[list[object]], str]:
    """Combine旺季、全年等期间族 into one comparable pivot with one款数 column."""
    pair_rows: list[dict[str, list[object]]] = []
    for pair in period_pairs:
        rows, _ = aggregate_field(frame, attribute_field, pair)
        pair_rows.append({str(row[0]): row for row in rows})
    attributes = set().union(*(mapping.keys() for mapping in pair_rows)) if pair_rows else set()
    combined_rows: list[list[object]] = []
    for attribute in attributes:
        source_rows = [mapping.get(attribute) for mapping in pair_rows]
        common_count = next((row[1] for row in source_rows if row and len(row) > 1), "未提供/不可计算")
        combined = [attribute, common_count]
        for row in source_rows:
            combined.extend(row[2:] if row else ["未提供/不可计算"] * 12)
        combined_rows.append(combined)
    last_block_start = 2 + max(0, len(period_pairs) - 1) * 12
    combined_rows.sort(key=lambda row: number(row[last_block_start + 4]) if len(row) > last_block_start + 4 else 0.0, reverse=True)
    labels = [f"{period_display(pair, 'left')} → {period_display(pair, 'right')}" for pair in period_pairs]
    return combined_rows, "；".join(labels) + " · 同比按源字段计算"

def aggregate_combo_multi(frame: pd.DataFrame, fields: list[str], period_pairs: list[dict[str, Any]]) -> tuple[list[list[object]], str]:
    """Aggregate a two-way combination as primary/secondary tree rows."""
    prepared = prepare_design_tags(frame)
    primary_field, secondary_field = fields
    primary_values = [display_value(primary_field, row.get(primary_field)) for _, row in prepared.iterrows()]
    secondary_values = [display_value(secondary_field, row.get(secondary_field)) for _, row in prepared.iterrows()]
    prepared["__组合键"] = [f"{primary}\x1f{secondary}" if primary is not None and secondary is not None else None for primary, secondary in zip(primary_values, secondary_values)]
    prepared = prepared[prepared["__组合键"].notna()].copy()
    combined_rows, subtitle = aggregate_field_multi(prepared, "__组合键", period_pairs)
    latest_revenue_index = 2 + max(0, len(period_pairs) - 1) * 12 + 4
    hierarchical_rows: list[list[object]] = []
    for row in combined_rows:
        primary, secondary = str(row[0]).split("\x1f", 1)
        hierarchical_rows.append([primary, secondary, *row[1:]])
    group_totals: dict[str, float] = defaultdict(float)
    for row in hierarchical_rows:
        group_totals[str(row[0])] += number(row[latest_revenue_index + 1]) if len(row) > latest_revenue_index + 1 else 0.0
    hierarchical_rows.sort(key=lambda row: (-(group_totals.get(str(row[0]), 0.0)), -number(row[latest_revenue_index + 1]) if len(row) > latest_revenue_index + 1 else 0.0, str(row[1])))
    return hierarchical_rows, subtitle

def comparative_insight_conclusions(rows: list[list[object]], period_pairs: list[dict[str, Any]]) -> list[tuple[str, str, str]]:
    """Produce table-specific insights instead of repeating a generic latest-row summary."""
    if not rows or not period_pairs:
        return []
    latest_pair_index = len(period_pairs) - 1
    latest_pair = period_pairs[latest_pair_index]
    latest_right = period_display(latest_pair, "right")

    entries: list[dict[str, Any]] = []
    for row in rows:
        block = comparative_block_values(row, latest_pair_index)
        count = numeric_or_none(row[1])
        right_revenue = numeric_or_none(block.get("right_revenue"))
        right_units = numeric_or_none(block.get("right_units"))
        left_revenue = numeric_or_none(block.get("left_revenue"))
        per_style = numeric_or_none(block.get("right_per_style"))
        yoy = numeric_or_none(block.get("revenue_yoy"))
        entries.append({
            "label": str(row[0]),
            "count": count,
            "right_revenue": right_revenue,
            "right_units": right_units,
            "left_revenue": left_revenue,
            "per_style": per_style,
            "yoy": yoy,
            "block": block,
        })

    revenue_entries = [item for item in entries if item["right_revenue"] is not None]
    total_revenue = sum(item["right_revenue"] or 0.0 for item in revenue_entries)
    total_units = sum(item["right_units"] or 0.0 for item in entries)
    total_count = sum(item["count"] or 0.0 for item in entries)
    overall_per_style = total_units / total_count if total_count else None
    cards: list[tuple[str, str, str]] = []

    if revenue_entries:
        leader = max(revenue_entries, key=lambda item: item["right_revenue"] or 0.0)
        share = (leader["right_revenue"] / total_revenue) if total_revenue else None
        cards.append((
            "主力结构",
            f"{leader['label']}：{latest_right}{field_label('revenue')} {revenue_money(leader['right_revenue'])}，占本表 {ratio(share)}；{field_label('product_count')} {units(leader['count'])} 款。",
            "green",
        ))

    growth_entries = [item for item in entries if item["yoy"] is not None and (item["left_revenue"] or 0.0) > 0 and (item["count"] or 0.0) >= 2]
    small_sample_growth = False
    if not growth_entries:
        growth_entries = [item for item in entries if item["yoy"] is not None and (item["left_revenue"] or 0.0) > 0]
        small_sample_growth = bool(growth_entries)
    if growth_entries:
        growth = max(growth_entries, key=lambda item: item["yoy"] or 0.0)
        if (growth["yoy"] or 0.0) < 0:
            growth_title = "收缩信号（小样本）" if small_sample_growth or (growth["count"] or 0.0) < 2 else "收缩信号"
        else:
            growth_title = "增长信号（小样本）" if small_sample_growth or (growth["count"] or 0.0) < 2 else "增长信号"
        left_period = period_display(latest_pair, "left")
        cards.append((
            growth_title,
            f"{growth['label']}：{left_period}{field_label('revenue')} {revenue_money(growth['left_revenue'])} → {latest_right}{field_label('revenue')} {revenue_money(growth['right_revenue'])}，同比 {growth['block']['revenue_yoy']}；样本 {units(growth['count'])} 款。",
            "orange",
        ))

    efficiency_entries = [item for item in entries if item["per_style"] is not None and (item["count"] or 0.0) >= 2]
    if efficiency_entries:
        efficiency = max(efficiency_entries, key=lambda item: item["per_style"] or 0.0)
        benchmark = ""
        if overall_per_style is not None:
            delta = (efficiency["per_style"] or 0.0) - overall_per_style
            if abs(delta) < 0.5:
                benchmark = f"，与本表整体 {units(overall_per_style)} 件/款持平"
            elif delta > 0:
                benchmark = f"，高于本表整体 {units(overall_per_style)} 件/款"
            else:
                benchmark = f"，低于本表整体 {units(overall_per_style)} 件/款"
        cards.append((
            "效率信号",
            f"{efficiency['label']}：{latest_right}{field_label('per_style_units')} {units(efficiency['per_style'])} 件/款{benchmark}；样本 {units(efficiency['count'])} 款。",
            "purple",
        ))

    if revenue_entries and efficiency_entries:
        leader_label = max(revenue_entries, key=lambda item: item["right_revenue"] or 0.0)["label"]
        efficiency_label = max(efficiency_entries, key=lambda item: item["per_style"] or 0.0)["label"]
        if leader_label != efficiency_label:
            cards.append((
                "结构分化",
                f"销售额主力是 {leader_label}，款均效率最高是 {efficiency_label}；立项判断不能只按销售额排序，应同时看规模与款均产出。",
                "purple",
            ))
    return cards[:4]

def comparative_block_values(row: list[object], block_index: int) -> dict[str, object]:
    start = 2 + block_index * 12
    return {
        "right_units": row[start + 1] if len(row) > start + 1 else "未提供/不可计算",
        "left_revenue": row[start + 3] if len(row) > start + 3 else "未提供/不可计算",
        "right_revenue": row[start + 4] if len(row) > start + 4 else "未提供/不可计算",
        "revenue_yoy": row[start + 5] if len(row) > start + 5 else "未提供/不可计算",
        "right_per_style": row[start + 10] if len(row) > start + 10 else "未提供/不可计算",
    }

def price_band_rows(frame: pd.DataFrame, pair: dict[str, Any]) -> tuple[list[list[object]], str]:
    """Build a 5-dollar price pivot from the latest comparable period.

    Prefer realized price = latest-period revenue / latest-period units, which
    keeps the price band tied to the same sales snapshot. Fall back to a raw
    numeric price/average-price field only when the ratio is unavailable.
    """
    raw_price_fields = [
        field for field in ("价格($)", "价格", "今年均价", "今年旺季月均价", "2411-01均价")
        if field in frame.columns
    ]
    latest_label = period_display(pair, "right")
    groups: dict[str, dict[str, Any]] = {}
    numeric_price_count = 0
    ratio_count = 0
    for _, source_row in frame.iterrows():
        latest_units = pd.to_numeric(source_row.get(pair["right"].get("units")), errors="coerce") if pair["right"].get("units") else pd.NA
        latest_revenue = pd.to_numeric(source_row.get(pair["right"].get("revenue")), errors="coerce") if pair["right"].get("revenue") else pd.NA
        price = None
        if pd.notna(latest_units) and pd.notna(latest_revenue) and float(latest_units) > 0:
            price = float(latest_revenue) / float(latest_units)
            ratio_count += 1
        if price is None:
            for field in raw_price_fields:
                candidate = pd.to_numeric(source_row.get(field), errors="coerce")
                if pd.notna(candidate) and float(candidate) >= 0:
                    price = float(candidate)
                    break
        if price is None:
            band = "未提供/不可计算"
        else:
            numeric_price_count += 1
            lower = int(price // 5) * 5
            band = f"${lower}-${lower + 5}"
        bucket = groups.setdefault(band, {"count": 0, "units": 0.0, "revenue": 0.0, "units_n": 0, "revenue_n": 0, "prices": []})
        bucket["count"] += 1
        if pd.notna(latest_units):
            bucket["units"] += float(latest_units)
            bucket["units_n"] += 1
        if pd.notna(latest_revenue):
            bucket["revenue"] += float(latest_revenue)
            bucket["revenue_n"] += 1
        if price is not None:
            bucket["prices"].append(price)
    def sort_key(item: tuple[str, dict[str, Any]]) -> tuple[int, float]:
        label = item[0]
        if label == "未提供/不可计算":
            return (1, float("inf"))
        return (0, float(label.split("$")[1].split("-")[0]))
    rows: list[list[object]] = []
    for band, bucket in sorted(groups.items(), key=sort_key):
        total_units = bucket["units"] if bucket["units_n"] else None
        total_revenue = bucket["revenue"] if bucket["revenue_n"] else None
        avg_price = (total_revenue / total_units) if total_units not in (None, 0) and total_revenue is not None else (sum(bucket["prices"]) / len(bucket["prices"]) if bucket["prices"] else None)
        per_style = total_units / bucket["count"] if total_units is not None and bucket["count"] else None
        rows.append([
            band,
            str(bucket["count"]),
            "未提供/不可计算" if total_units is None else units(total_units),
            "未提供/不可计算" if total_revenue is None else revenue_money(total_revenue),
            "未提供/不可计算" if avg_price is None else money(avg_price),
            "未提供/不可计算" if per_style is None else units(per_style),
        ])
    method = f"统计周期：{latest_label} · 优先按该期销售额 ÷ 销量计算成交均价并分为 5 美元区间"
    if ratio_count == 0 and raw_price_fields:
        method = f"统计周期：{latest_label} · 该期销售额/销量不可用，回退到源字段 {raw_price_fields[0]} 分为 5 美元区间"
    elif ratio_count == 0:
        method = f"统计周期：{latest_label} · 源表没有可解析价格或可计算成交均价，保留未提供/不可计算"
    return (rows if numeric_price_count else []), method

def launch_material_rows(frame: pd.DataFrame, pair: dict[str, Any] | None) -> tuple[list[list[object]], list[tuple[str, str, str]], str]:
    """Build the competitor launch-year × material strategy pivot on one comparable period."""
    if frame.empty or pair is None or not {"上架年份", "面料成分"}.issubset(frame.columns):
        return [], [], ""
    asin_field = next((field for field in ("ASIN", "asin", "父ASIN") if field in frame.columns), None)
    work = frame.copy()
    work["__year"] = work["上架年份"].map(lambda value: str(value).replace(".0", "").strip() if normalize_source_value(value) else None)
    work["__material"] = work["面料成分"].map(lambda value: display_value("面料成分", value))
    work = work[work["__year"].notna() & work["__material"].notna()].copy()
    if work.empty:
        return [], [], ""
    unit_field = pair["right"].get("units")
    revenue_field = pair["right"].get("revenue")
    groups: list[dict[str, Any]] = []
    for (year, material), group in work.groupby(["__year", "__material"], dropna=False):
        units_value = float(pd.to_numeric(group[unit_field], errors="coerce").fillna(0).sum()) if unit_field in group.columns else 0.0
        revenue_value = float(pd.to_numeric(group[revenue_field], errors="coerce").fillna(0).sum()) if revenue_field in group.columns else 0.0
        styles = int(group[asin_field].astype(str).nunique()) if asin_field else len(group)
        groups.append({"year": str(year), "material": str(material), "styles": styles, "units": units_value, "revenue": revenue_value, "price": revenue_value / units_value if units_value else 0.0, "per_style": units_value / styles if styles else 0.0})
    groups.sort(key=lambda item: (int(item["year"]) if item["year"].isdigit() else 9999, -item["revenue"], item["material"]))
    rows = [[item["year"], item["material"], units(item["styles"]), units(item["units"]), revenue_money(item["revenue"]), money(item["price"]), units(item["per_style"])] for item in groups]
    total_revenue = sum(item["revenue"] for item in groups)
    top = max(groups, key=lambda item: item["revenue"], default=None)
    latest_year = max((item["year"] for item in groups if item["year"].isdigit()), default="")
    latest_groups = [item for item in groups if item["year"] == latest_year]
    latest_top = max(latest_groups, key=lambda item: item["revenue"], default=None)
    conclusions: list[tuple[str, str, str]] = []
    if top:
        conclusions.append(("布局主线", f"{top['year']}年 {top['material']}：{units(top['styles'])} 款，销售额 {revenue_money(top['revenue'])}，占上架年份×面料合计 {ratio(top['revenue'] / total_revenue if total_revenue else None)}。", "green"))
    if latest_top:
        year_revenue = sum(item["revenue"] for item in latest_groups)
        conclusions.append(("最近布局", f"{latest_year}年主面料为 {latest_top['material']}，销售额 {revenue_money(latest_top['revenue'])}，占该年 {ratio(latest_top['revenue'] / year_revenue if year_revenue else None)}；用于识别新近面料策略。", "orange"))
    return rows, conclusions, f"{period_display(pair, 'right')} · 上架年份与面料成分同源交叉；销售额按年份内面料组合归集"

def normalize_source_value(value: object) -> str | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    normalized = str(value).strip()
    return normalized if normalized and normalized.casefold() not in {"nan", "none", "null", "未提供/不可计算"} else None

def canonical_category(value: object) -> str:
    """Normalize Amazon's newline/compound category labels without fuzzy merging."""
    normalized = re.sub(r"\s+", " ", str(value or "")).strip()
    if not normalized:
        return "未归类"
    known = (
        "Men's Flat Front Shorts",
        "Men's Cargo Shorts",
        "Men's Hiking Shorts",
        "Men's Athletic Shorts",
        "Men's Pleated Shorts",
        "Men's Shorts",
    )
    for prefix in known:
        if normalized == prefix or normalized.startswith(prefix + " "):
            return prefix
    return normalized

def source_period_pair(period_pairs: list[dict[str, Any]], signature_token: str, *, comparable_only: bool = False) -> dict[str, Any] | None:
    """Select a comparable period family, preferring the latest available pair."""
    matches = [pair for pair in period_pairs if signature_token in pair.get("signature", "")]
    if comparable_only:
        matches = [pair for pair in matches if pair.get("comparison_status") not in {"non_comparable", "insufficient"}]
    return matches[-1] if matches else None

def direct_category_material_rows(frame: pd.DataFrame, pair: dict[str, Any] | None) -> tuple[list[list[object]], dict[str, Any]]:
    """Build a direct same-record category × material pivot for planning decisions."""
    if frame.empty or pair is None or "小类目" not in frame.columns or "面料成分" not in frame.columns:
        return [], {}
    work = frame.copy()
    work["__小类目"] = work["小类目"].map(canonical_category)
    work["__面料成分"] = work["面料成分"].map(lambda value: display_value("面料成分", value))
    work = work[work["__面料成分"].notna()].copy()
    asin_field = next((field for field in ("ASIN", "asin", "父ASIN") if field in work.columns), None)
    if asin_field is None:
        work["__key"] = work.index.astype(str)
        asin_field = "__key"
    left_units_field = pair["left"].get("units")
    right_units_field = pair["right"].get("units")
    left_revenue_field = pair["left"].get("revenue")
    right_revenue_field = pair["right"].get("revenue")

    def aggregate(group: pd.DataFrame) -> dict[str, float]:
        def total(field: str | None) -> float:
            if not field or field not in group.columns:
                return 0.0
            return float(pd.to_numeric(group[field], errors="coerce").fillna(0).sum())

        left_units = total(left_units_field)
        right_units = total(right_units_field)
        left_revenue = total(left_revenue_field)
        right_revenue = total(right_revenue_field)
        left_price = left_revenue / left_units if left_units else 0.0
        styles = int(group[asin_field].astype(str).nunique())
        price = right_revenue / right_units if right_units else 0.0
        left_per_style = left_units / styles if styles else 0.0
        return {
            "styles": styles,
            "left_units": left_units,
            "right_units": right_units,
            "left_revenue": left_revenue,
            "right_revenue": right_revenue,
            "revenue_yoy": right_revenue / left_revenue - 1 if left_revenue else None,
            "units_yoy": right_units / left_units - 1 if left_units else None,
            "left_price": left_price,
            "price": price,
            "price_yoy": price / left_price - 1 if left_price else None,
            "left_per_style": left_per_style,
            "per_style": right_units / styles if styles else 0.0,
            "per_style_yoy": (right_units / styles) / left_per_style - 1 if left_per_style else None,
            "peak_per_style": 0.0,
        }

    groups: list[dict[str, Any]] = []
    for (category, material), group in work.groupby(["__小类目", "__面料成分"], dropna=False):
        metrics = aggregate(group)
        peak_field = next((field for field in group.columns if "旺季" in str(field) and "销量" in str(field)), None)
        if peak_field and metrics["styles"]:
            metrics["peak_per_style"] = float(pd.to_numeric(group[peak_field], errors="coerce").fillna(0).sum()) / metrics["styles"]
        elif metrics["styles"]:
            metrics["peak_per_style"] = metrics["per_style"]
        for field in ("版型", "内长", "口袋", "腰头设计", "设计点标签", "风格场景"):
            if field in group.columns:
                values = group[field].astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
                values = values[values.ne("")]
                metrics[f"mode_{field}"] = values.mode().iloc[0] if not values.empty else "未标注"
            else:
                metrics[f"mode_{field}"] = "未提供"
        metrics.update({"category": category, "material": material})
        groups.append(metrics)
    if not groups:
        return [], {}

    total_revenue = sum(item["right_revenue"] for item in groups)
    total_units = sum(item["right_units"] for item in groups)
    overall_per_style = total_units / sum(item["styles"] for item in groups) if groups else 0.0
    for item in groups:
        item["share"] = item["right_revenue"] / total_revenue if total_revenue else 0.0
        item["evidence"] = "A" if item["styles"] >= 10 else "B" if item["styles"] >= 5 else "C"
        item["efficiency_delta"] = item["per_style"] - overall_per_style
    groups.sort(key=lambda item: item["right_revenue"], reverse=True)
    left_label, right_label = period_display(pair, "left"), period_display(pair, "right")
    rows = []
    for item in groups[:16]:
        rows.append([
            item["category"],
            item["material"],
            str(item["styles"]),
            units(item["left_units"]),
            units(item["right_units"]),
            "未提供/不可计算" if item["units_yoy"] is None else f"{item['units_yoy']:+.1%}",
            revenue_money(item["left_revenue"]),
            revenue_money(item["right_revenue"]),
            "未提供/不可计算" if item["revenue_yoy"] is None else f"{item['revenue_yoy']:+.1%}",
            money(item["left_price"]),
            money(item["price"]),
            "未提供/不可计算" if item["price_yoy"] is None else f"{item['price_yoy']:+.1%}",
            units(item["left_per_style"]),
            units(item["per_style"]),
            "未提供/不可计算" if item["per_style_yoy"] is None else f"{item['per_style_yoy']:+.1%}",
        ])
    return rows, {
        "groups": groups,
        "overall_per_style": overall_per_style,
        "left_label": left_label,
        "right_label": right_label,
        "batch_basis_label": "旺季" if any("旺季" in str(field) and "销量" in str(field) for field in work.columns) else right_label,
    }

def direct_category_summary(frame: pd.DataFrame, pair: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Normalize compound category labels and summarize the same annual source grain."""
    if frame.empty or pair is None or "小类目" not in frame.columns:
        return []
    work = frame.copy()
    work["__小类目"] = work["小类目"].map(canonical_category)
    asin_field = next((field for field in ("ASIN", "asin", "父ASIN") if field in work.columns), None)
    if asin_field is None:
        work["__key"] = work.index.astype(str)
        asin_field = "__key"
    rows: list[dict[str, Any]] = []
    for category, group in work.groupby("__小类目", dropna=False):
        styles = int(group[asin_field].astype(str).nunique())
        units_value = float(pd.to_numeric(group[pair["right"]["units"]], errors="coerce").fillna(0).sum()) if pair["right"].get("units") in group.columns else 0.0
        revenue_value = float(pd.to_numeric(group[pair["right"]["revenue"]], errors="coerce").fillna(0).sum()) if pair["right"].get("revenue") in group.columns else 0.0
        rows.append({
            "小类目": category,
            "款数": styles,
            "销量": units_value,
            "销售额": revenue_value,
            "均价": revenue_value / units_value if units_value else 0.0,
            "款均销量": units_value / styles if styles else 0.0,
        })
    return sorted(rows, key=lambda item: item["销售额"], reverse=True)


def comparative_category_rows(
    frame: pd.DataFrame,
    annual_pair: dict[str, Any] | None,
    peak_pair: dict[str, Any] | None,
) -> tuple[list[str], list[list[object]], str]:
    """Build the compact category view: annual + peak units and YoY in one table."""
    if frame.empty or "小类目" not in frame.columns or not annual_pair or not peak_pair:
        return [], [], ""
    asin_field = next((field for field in ("ASIN", "asin", "父ASIN") if field in frame.columns), None)
    if not asin_field:
        return [], [], ""

    def metric(group: pd.DataFrame, pair: dict[str, Any], side: str, key: str) -> float | None:
        column = pair.get(side, {}).get(key)
        if not column or column not in group.columns:
            return None
        values = pd.to_numeric(group[column], errors="coerce")
        return float(values.sum()) if values.notna().any() else None

    def yoy(left: float | None, right: float | None) -> str:
        if left in (None, 0) or right is None:
            return "未提供/不可计算"
        return f"{(right / left - 1):+.1%}"

    annual_left = period_display(annual_pair, "left")
    annual_right = period_display(annual_pair, "right")
    peak_left = period_display(peak_pair, "left")
    peak_right = period_display(peak_pair, "right")
    annual_left_short = f"{annual_pair['left_year']}全年" if "年度" in annual_left else f"{annual_pair['left_year']}源覆盖"
    annual_right_short = f"{annual_pair['right_year']}全年" if "年度" in annual_right else f"{annual_pair['right_year']}源覆盖"
    peak_left_short = f"{peak_pair['left_year']}旺季"
    peak_right_short = f"{peak_pair['right_year']}旺季"
    headers = [
        "小类目", "款数",
        f"{annual_left_short}销量", f"{annual_right_short}销量", "全年销量同比",
        f"{peak_left_short}销量", f"{peak_right_short}销量", "旺季销量同比",
        f"{annual_left_short}销售额", f"{annual_right_short}销售额", "全年销售额同比",
        f"{peak_left_short}销售额", f"{peak_right_short}销售额", "旺季销售额同比",
    ]
    rows: list[list[object]] = []
    for category, group in frame.groupby(frame["小类目"].map(canonical_category), dropna=False):
        annual_l_units = metric(group, annual_pair, "left", "units")
        annual_r_units = metric(group, annual_pair, "right", "units")
        peak_l_units = metric(group, peak_pair, "left", "units")
        peak_r_units = metric(group, peak_pair, "right", "units")
        annual_l_revenue = metric(group, annual_pair, "left", "revenue")
        annual_r_revenue = metric(group, annual_pair, "right", "revenue")
        peak_l_revenue = metric(group, peak_pair, "left", "revenue")
        peak_r_revenue = metric(group, peak_pair, "right", "revenue")
        rows.append([
            category,
            str(int(group[asin_field].astype(str).nunique())),
            units(annual_l_units), units(annual_r_units), yoy(annual_l_units, annual_r_units),
            units(peak_l_units), units(peak_r_units), yoy(peak_l_units, peak_r_units),
            revenue_money(annual_l_revenue), revenue_money(annual_r_revenue), yoy(annual_l_revenue, annual_r_revenue),
            revenue_money(peak_l_revenue), revenue_money(peak_r_revenue), yoy(peak_l_revenue, peak_r_revenue),
        ])
    rows.sort(key=lambda row: number(row[9]), reverse=True)
    subtitle = f"全年：{annual_left} → {annual_right}；旺季：{peak_left} → {peak_right} · 销量与销售额均按源字段求和"
    return headers, rows, subtitle
