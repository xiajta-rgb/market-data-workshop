#!/usr/bin/env python3
"""Market-specific /merge and /pivot workflow with governed field and period contracts."""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from approval_contract import load_analysis_approval, validate_approved_sources
from foundry_core import concentration_metrics, normalized_key, now, number, sha256, split_workbook_selector, write_csv
from market_visuals import approve_visual_review, write_market_report_docx, write_market_workbook, write_visual_review_manifest


CORE_FIELDS = [
    "ASIN", "详细参数", "品牌", "商品标题", "商品详情页链接", "商品主图", "风格场景", "父ASIN",
    "大类目", "大类BSR", "小类目", "小类BSR", "月销量", "月销售额($)", "价格($)",
    "评分数", "评分", "上架时间", "卖家所属地",
]

ALIASES = {
    "ASIN": ("asin", "子asin", "product asin"),
    "详细参数": ("详细参数", "产品参数", "product details", "details"),
    "品牌": ("品牌", "brand", "brand name"),
    "商品标题": ("商品标题", "产品标题", "title", "product title"),
    "商品详情页链接": ("商品详情页链接", "商品链接", "详情页链接", "url", "product url", "detail link"),
    "商品主图": ("商品主图", "主图", "商品主图url", "image", "main image", "image url"),
    "风格场景": ("风格场景", "风格", "场景", "style", "scene", "style scene"),
    "父ASIN": ("父asin", "parent asin", "parentasin"),
    "大类目": ("大类目", "大类", "主类目", "main category"),
    "大类BSR": ("大类bsr", "main bsr", "category bsr", "大类排名"),
    "小类目": ("小类目", "子类目", "subcategory", "sub category"),
    "小类BSR": ("小类bsr", "sub bsr", "subcategory bsr", "小类排名"),
    "月销量": ("月销量", "月销", "销量", "monthly sales", "monthly units", "units sold"),
    "月销售额($)": ("月销售额($)", "月销售额", "月销售金额", "销售额", "revenue", "gmv", "monthly revenue"),
    "价格($)": ("价格($)", "价格", "售价", "price", "selling price"),
    "评分数": ("评分数", "评论数", "review count", "reviews", "rating count"),
    "评分": ("评分", "rating", "score"),
    "上架时间": ("上架时间", "上架日期", "date first available", "first available", "launch date"),
    "卖家所属地": ("卖家所属地", "卖家所在地", "seller location", "seller country"),
}

ATTRIBUTE_TERMS = (
    "面料", "材质", "material", "fabric", "设计", "design", "版型", "fit", "风格", "style", "场景", "scene",
    "颜色", "color", "图案", "pattern", "纹理", "花型", "裤长", "长度", "内长", "length", "腰", "腰头", "口袋", "pocket", "工艺", "craft",
    "款式", "成分", "面料组织", "廓形", "轮廓", "门襟", "领型", "领口", "袖型", "袖长", "裙长", "鞋跟", "闭合", "功能", "卖点", "尺码", "季节", "生命周期", "适用", "occasion", "feature",
)
AUTO_PIVOT_EXCLUDE_TERMS = (
    "sku", "链接", "link", "url", "卖家", "seller", "广告", "ad", "coupon", "qa", "q&a",
    "评分", "review", "重量", "尺寸", "包装", "配送", "运费", "上架天数", "buybox", "prime",
)
ATTRIBUTE_LABELS = {
    "material": "Material（面料）", "fabric": "Fabric（面料）", "design": "Design（设计点）",
    "style": "Style（风格）", "scene": "Scene（场景）", "fit": "Fit（版型）", "color": "Color（颜色）",
    "pattern": "Pattern（图案）", "bsr": "BSR（类目排名）", "gmv": "GMV（销售额）",
}
COMPUTED_METRIC_TERMS = (
    "销量", "销售额", "revenue", "sales", "gmv", "同比", "yoy", "均价", "average price",
    "总量", "total", "月均", "monthly", "季度", "quarter", "年度", "annual",
)
# Excel may expose a `YYYY-MM` header as a real date (`YYYY-MM-01 00:00:00`).
MONTH_RE = re.compile(r"(?P<year>20\d{2})\D+(?P<month>0?[1-9]|1[0-2])(?:\D|$)")


def norm(value: Any) -> str:
    return re.sub(r"[\s_\-—－()（）\[\]【】$￥:：.]", "", str(value or "").casefold())


def normalized_value(field: str, value: Any) -> Any:
    """Apply the source module's stable cleaners to canonical output fields."""
    if value in (None, ""):
        return ""
    if field in {"价格($)", "月销售额($)"}:
        return number(value)
    if field in {"大类BSR", "小类BSR", "评分数", "月销量"}:
        return int(round(number(value)))
    if field == "评分":
        return round(number(value), 1)
    if field == "上架时间":
        match = re.search(r"(19\d{2}|20\d{2})[\-/年.](\d{1,2})[\-/月.](\d{1,2})", str(value))
        if match:
            return f"{match.group(1)}-{int(match.group(2)):02d}-{int(match.group(3)):02d}"
    return str(value).strip()


def detected_header_row(values: list[tuple[Any, ...]]) -> int:
    """Reuse the source module's header-row discovery for history exports."""
    for index, row in enumerate(values[:50]):
        cells = [str(value or "").strip() for value in row]
        has_asin = any(norm(cell) == norm("ASIN") for cell in cells)
        month_count = sum(1 for cell in cells if MONTH_RE.search(cell))
        if has_asin or month_count >= 3:
            return index
    return 0


def read_table(raw: str) -> tuple[Path, list[dict[str, Any]], list[str]]:
    path, sheet_name = split_workbook_selector(raw)
    suffix = path.suffix.lower()
    if suffix in {".csv", ".tsv"}:
        delimiter = "\t" if suffix == ".tsv" else ","
        for encoding in ("utf-8-sig", "utf-8", "gb18030"):
            try:
                with path.open("r", encoding=encoding, newline="") as handle:
                    reader = csv.DictReader(handle, delimiter=delimiter)
                    headers = [str(item or "").strip() for item in (reader.fieldnames or []) if str(item or "").strip()]
                    return path, [{key: value for key, value in row.items() if key} for row in reader], headers
            except UnicodeDecodeError:
                continue
        raise ValueError(f"无法读取文本编码：{path}")
    if suffix not in {".xlsx", ".xlsm"}:
        raise ValueError(f"不支持的输入格式：{path.suffix}")
    from openpyxl import load_workbook
    book = load_workbook(path, read_only=True, data_only=True)
    if sheet_name and sheet_name not in book.sheetnames:
        raise ValueError(f"工作表不存在：{sheet_name}；可用：{book.sheetnames}")
    sheet = book[sheet_name] if sheet_name else book.active
    values = list(sheet.iter_rows(values_only=True))
    if not values:
        raise ValueError(f"空工作表：{sheet.title}")
    header_index = detected_header_row(values)
    indexed = [(index, str(value).strip()) for index, value in enumerate(values[header_index]) if value not in (None, "") and str(value).strip()]
    headers = [header for _, header in indexed]
    rows = [{header: row[index] if index < len(row) else "" for index, header in indexed} for row in values[header_index + 1:]]
    return path, rows, headers


def resolve(headers: list[str], canonical: str) -> str | None:
    wanted = {norm(canonical), *(norm(item) for item in ALIASES[canonical])}
    return next((header for header in headers if norm(header) in wanted), None)


def monthly_headers(headers: list[str]) -> dict[tuple[int, int], str]:
    output: dict[tuple[int, int], str] = {}
    for header in headers:
        match = MONTH_RE.search(str(header).strip())
        if match:
            period = (int(match["year"]), int(match["month"]))
            if period in output:
                raise ValueError(f"历史表存在重复月份表头：{period[0]}-{period[1]:02d}（{output[period]} / {header}）")
            output[period] = header
    return output


def inline_measure(header: str) -> str | None:
    """Map differently named source columns to a comparable commercial measure."""
    value = norm(header)
    if any(token in value for token in (norm("销售额"), "revenue", "gmv", "salesamount")):
        return "revenue"
    if any(token in value for token in (norm("销量"), norm("销售量"), "units", "unitssold", "salesvolume")):
        return "units"
    return None


def inline_period_profile(rows: list[dict[str, Any]], headers: list[str]) -> dict[str, Any]:
    """Materialize comparable period metrics from the fields actually supplied.

    A single source table may contain annual fields, or only a small set of
    seasonal monthly fields.  Names can vary by year; matching is by detected
    measure + year + month, never by a hard-coded "近12月" assumption.
    """
    monthly: dict[tuple[str, int, int], str] = {}
    annual: dict[tuple[str, int], str] = {}
    seasonal_summaries: dict[tuple[str, int, tuple[int, ...]], str] = {}
    source_fields: list[str] = []
    for header in headers:
        measure = inline_measure(header)
        # Some established planning workbooks store a whole winter season as
        # `2311-01销量` / `2411-01销售额`, rather than exposing individual
        # monthly columns.  It is a declared seasonal aggregate, not a month
        # value and must not be expanded or relabelled as an annual measure.
        season_summary = re.search(r"(?<!\d)(\d{2})11\s*-\s*0?1", header)
        if measure and season_summary:
            year = 2000 + int(season_summary.group(1))
            key = (measure, year, (11, 12, 1))
            if key in seasonal_summaries:
                raise ValueError(f"同一年度旺季汇总指标重复：{seasonal_summaries[key]} / {header}")
            seasonal_summaries[key] = header
            source_fields.append(header)
            continue
        # A source may provide a declared within-year aggregate such as
        # `202406-08春夏旺季月均销量`. It is already a seasonal average and
        # must remain a single source metric rather than being expanded into
        # three monthly values or confused with an annual total.
        seasonal_range = re.search(r"(20\d{2})(0?[1-9]|1[0-2])\s*-\s*(0?[1-9]|1[0-2])", header)
        if measure and seasonal_range:
            year = int(seasonal_range.group(1))
            start, end = int(seasonal_range.group(2)), int(seasonal_range.group(3))
            months = tuple(range(start, end + 1)) if start <= end else tuple([*range(start, 13), *range(1, end + 1)])
            key = (measure, year, months)
            if key in seasonal_summaries:
                raise ValueError(f"同一年度旺季汇总指标重复：{seasonal_summaries[key]} / {header}")
            seasonal_summaries[key] = header
            source_fields.append(header)
            continue
        year_match = re.search(r"(20\d{2})", header)
        if not measure or not year_match:
            continue
        year = int(year_match.group(1))
        month_match = MONTH_RE.search(header)
        if month_match:
            key = (measure, year, int(month_match.group("month")))
            if key in monthly:
                raise ValueError(f"同一期间存在重复指标字段，无法判断是否应相加：{monthly[key]} / {header}")
            monthly[key] = header
        else:
            key = (measure, year)
            if key in annual:
                raise ValueError(f"同一年份存在重复年度指标字段，无法判断是否应相加：{annual[key]} / {header}")
            annual[key] = header
        source_fields.append(header)

    calculated: list[str] = []
    families: list[dict[str, Any]] = []
    for measure in ("units", "revenue"):
        label = "销量" if measure == "units" else "销售额($)"
        for (kind, year, months), field in sorted(seasonal_summaries.items(), key=lambda item: item[0][1]):
            if kind != measure:
                continue
            month_label = "-".join(f"{month:02d}" for month in months)
            target = f"{year}年旺季({month_label})月均{label}"
            for row in rows:
                row[target] = number(row.get(field))
            calculated.append(target)
            families.append({"mode": "seasonal", "measure": measure, "year": year, "months": list(months), "source_fields": [field], "source_granularity": "declared_season_aggregate"})
        by_year: dict[int, list[int]] = {}
        for kind, year, month in monthly:
            if kind == measure:
                by_year.setdefault(year, []).append(month)
        for year, months in sorted(by_year.items()):
            ordered = sorted(set(months))
            fields = [monthly[(measure, year, month)] for month in ordered]
            if ordered == list(range(1, 13)):
                target = f"{year}年01-12月总{label}"
                for row in rows:
                    row[target] = round(sum(number(row.get(field)) for field in fields), 4)
                families.append({"mode": "full", "measure": measure, "year": year, "months": ordered, "source_fields": fields})
            else:
                month_label = "-".join(f"{month:02d}" for month in ordered)
                target = f"{year}年旺季({month_label})月均{label}"
                for row in rows:
                    row[target] = round(sum(number(row.get(field)) for field in fields) / len(fields), 4)
                families.append({"mode": "seasonal", "measure": measure, "year": year, "months": ordered, "source_fields": fields})
            calculated.append(target)
        for (kind, year), field in sorted(annual.items(), key=lambda item: item[0][1]):
            if kind != measure:
                continue
            target = f"{year}年01-12月总{label}"
            if target in calculated:
                raise ValueError(f"{target} 同时由月度字段和年度字段提供，需先明确唯一数据源")
            for row in rows:
                row[target] = number(row.get(field))
            calculated.append(target)
            families.append({"mode": "full", "measure": measure, "year": year, "months": list(range(1, 13)), "source_fields": [field]})
    return {
        "detected": bool(calculated),
        "source_fields": source_fields,
        "calculated_fields": calculated,
        "families": families,
        "note": "按输入字段识别：完整 01-12 月或年度字段归为全年；其余同年月份归为旺季月度。仅相同月份集合、相同指标的年份会计算同比。",
    }


def apply_period_confirmation(profile: dict[str, Any], confirmation: dict[str, Any]) -> dict[str, Any]:
    """Restrict field-profile metrics to the business owner's confirmed periods."""
    if not profile.get("detected"):
        return profile
    months = "-".join(f"{month:02d}" for month in confirmation.get("seasonal_months", []))
    selected = [
        field for field in profile["calculated_fields"]
        if (confirmation.get("include_full_year") and "01-12月总" in field)
        or (confirmation.get("include_seasonal") and f"旺季({months})" in field)
    ]
    if not selected:
        raise ValueError("已确认的全年/旺季统计区间与输入字段不匹配；请重新确认统计区间或补充数据")
    result = dict(profile)
    result["calculated_fields"] = selected
    result["families"] = [
        item for item in profile["families"]
        if (confirmation.get("include_full_year") and item["mode"] == "full")
        or (confirmation.get("include_seasonal") and item["mode"] == "seasonal" and item["months"] == confirmation.get("seasonal_months", []))
    ]
    result["note"] = f"{profile['note']} 已按用户确认保留统计区间。"
    return result


def manual_attribute(header: str) -> bool:
    """Treat every non-core, non-calculated source column as a user-maintained attribute.

    This preserves the existing market-analysis module's style-field model while
    preventing dates, hidden Excel columns, and derived metrics from becoming
    meaningless pivot dimensions.
    """
    value = str(header or "").strip()
    header_norm = norm(value)
    if not value or value.casefold().startswith("unnamed"):
        return False
    if any(header_norm == norm(value) for values in ALIASES.values() for value in values) or header_norm in {norm(item) for item in CORE_FIELDS}:
        return False
    if MONTH_RE.search(value) or any(term in header_norm for term in COMPUTED_METRIC_TERMS):
        return False
    return True


def display_attribute(header: str) -> str:
    header_norm = norm(header)
    for alias, label in ATTRIBUTE_LABELS.items():
        if norm(alias) == header_norm:
            return label
        if norm(alias) in header_norm and "（" not in header:
            chinese = label.split("（", 1)[-1].rstrip("）")
            return f"{header}（{chinese}）"
    return header


def auto_pivot_attribute(header: str, rows: list[dict[str, Any]]) -> bool:
    """Select human-meaningful, low-risk dimensions for `/pivot --rows auto`.

    The merged file keeps all user-maintained attributes for traceability. Auto
    pivots are deliberately limited to product-semantic fields; identifiers,
    links and operational metadata require an explicit `--rows` choice.
    """
    normalized = norm(header)
    if any(term in normalized for term in AUTO_PIVOT_EXCLUDE_TERMS):
        return False
    return any(term in normalized for term in ATTRIBUTE_TERMS)


def history_index(rows: list[dict[str, Any]], headers: list[str]) -> tuple[dict[str, dict[tuple[int, int], float | None]], set[tuple[int, int]]]:
    asin_header = resolve(headers, "ASIN")
    if not asin_header:
        raise ValueError("历史表缺少 ASIN")
    months = monthly_headers(headers)
    if not months:
        raise ValueError("历史表缺少 YYYY-MM 月份列")
    result: dict[str, dict[tuple[int, int], float | None]] = {}
    for row in rows:
        asin = normalized_key(row.get(asin_header))
        if not asin:
            continue
        if asin in result:
            raise ValueError(f"历史表 ASIN 重复：{asin}")
        result[asin] = {period: None if row.get(column) in (None, "") else number(row.get(column)) for period, column in months.items()}
    return result, set(months)


def seasonal_periods(anchor_year: int, peak_months: list[int]) -> list[tuple[int, int]]:
    """Map user-entered ordered months to calendar periods.

    `11,12,1` is one season anchored at November of `anchor_year`, not three
    disconnected months from the same calendar year. This is the original
    module's cross-year autumn/winter behavior made explicit and auditable.
    """
    year, previous = anchor_year, None
    output: list[tuple[int, int]] = []
    for month in peak_months:
        if previous is not None and month < previous:
            year += 1
        output.append((year, month))
        previous = month
    return output


def period_columns(mode: str, sales_periods: set[tuple[int, int]], revenue_periods: set[tuple[int, int]], peak_months: list[int]) -> tuple[list[int], dict[int, list[tuple[int, int]]]]:
    common = sales_periods & revenue_periods
    if mode == "full":
        years = sorted({year for year, _ in common if all((year, month) in common for month in range(1, 13))})[-2:]
        if len(years) != 2:
            raise ValueError("全年模式需要两年完整的 01-12 月销量和销售额数据")
        return years, {year: [(year, month) for month in range(1, 13)] for year in years}
    if not 1 <= len(peak_months) <= 4 or len(set(peak_months)) != len(peak_months) or any(month not in range(1, 13) for month in peak_months):
        raise ValueError("旺季模式需要 1–4 个不重复的月份，例如 --peak-months 5,6,7")
    # Preserve entered month order. A descending step denotes an explicit
    # cross-year season (for example 11,12,1).
    years = sorted({year for year, _ in common if all(period in common for period in seasonal_periods(year, peak_months))})[-2:]
    if len(years) != 2:
        raise ValueError("旺季模式需要两年都具备所选月份的销量和销售额数据")
    # Keep each period list under its season-anchor year.  Flattening and then
    # grouping by calendar year corrupts cross-year seasons such as 11,12,1.
    return years, {year: seasonal_periods(year, peak_months) for year in years}


def calculated_labels(mode: str, years: list[int], peak_months: list[int]) -> list[str]:
    if mode == "full":
        return [label for year in years for label in (f"{year}年01-12月总销量", f"{year}年01-12月总销售额($)")]
    month_label = "-".join(f"{month:02d}" for month in peak_months)
    return [label for year in years for label in (f"{year}年旺季({month_label})月均销量", f"{year}年旺季({month_label})月均销售额($)")]


def period_groups(mode: str, sales_periods: set[tuple[int, int]], revenue_periods: set[tuple[int, int]], peak_months: list[int]) -> list[tuple[str, list[int], dict[int, list[tuple[int, int]]]]]:
    """Return the independently comparable period families required by a market pivot.

    ``seasonal_full`` is deliberate: the original Amazon market-analysis module
    presents a season view and a full-year view side by side.  Treating them as
    one chronological metric family causes an invalid season-vs-full YoY.
    """
    if mode == "seasonal_full":
        seasonal_years, seasonal = period_columns("seasonal", sales_periods, revenue_periods, peak_months)
        full_years, full = period_columns("full", sales_periods, revenue_periods, peak_months)
        return [("seasonal", seasonal_years, seasonal), ("full", full_years, full)]
    years, periods = period_columns(mode, sales_periods, revenue_periods, peak_months)
    return [(mode, years, periods)]


def merge(args: argparse.Namespace) -> int:
    approval = load_analysis_approval(args.analysis_approval)
    validate_approved_sources(approval)
    market_path, market_rows, market_headers = read_table(args.market)
    asin_header = resolve(market_headers, "ASIN")
    if not asin_header:
        raise ValueError("市场表缺少 ASIN，不能按行号兜底合并")
    seen = set()
    for row in market_rows:
        value = normalized_key(row.get(asin_header))
        if not value or value in seen:
            raise ValueError(f"市场表存在空/重复 ASIN：{value or '<empty>'}")
        seen.add(value)
    resolved_core = {field: resolve(market_headers, field) for field in CORE_FIELDS}
    attributes = [header for header in market_headers if manual_attribute(header)]
    if args.attribute_field:
        for header in args.attribute_field:
            if header not in market_headers:
                raise ValueError(f"指定属性字段不存在：{header}")
            if header not in attributes:
                attributes.append(header)
    output_attributes = {header: display_attribute(header) for header in attributes}
    if len(set(output_attributes.values())) != len(output_attributes):
        raise ValueError("人工属性字段在标准化后重名，请使用 --attribute-field 明确选择")
    history_sales: dict[str, dict[tuple[int, int], float | None]] = {}
    history_revenue: dict[str, dict[tuple[int, int], float | None]] = {}
    years: list[int] = []
    calculation_groups: list[tuple[str, list[int], dict[int, list[tuple[int, int]]]]] = []
    calculated: list[str] = []
    inline_source_fields = inline_period_profile([], market_headers)["source_fields"] if args.analysis_mode == "current" else []
    if args.analysis_mode != "current":
        if not args.history_sales or not args.history_revenue:
            raise ValueError("全年/旺季模式必须同时提供 --history-sales 与 --history-revenue")
        _, sales_rows, sales_headers = read_table(args.history_sales)
        _, revenue_rows, revenue_headers = read_table(args.history_revenue)
        history_sales, sales_periods = history_index(sales_rows, sales_headers)
        history_revenue, revenue_periods = history_index(revenue_rows, revenue_headers)
        peak_months = [int(item) for item in args.peak_months.split(",") if item.strip()] if args.peak_months else []
        calculation_groups = period_groups(args.analysis_mode, sales_periods, revenue_periods, peak_months)
        years = sorted({year for _, group_years, _ in calculation_groups for year in group_years})
        calculated = [
            label
            for group_mode, group_years, _ in calculation_groups
            for label in calculated_labels(group_mode, group_years, peak_months)
        ]
    elif args.history_sales or args.history_revenue or args.peak_months:
        raise ValueError("近30天/近一月模式不计算历史字段；删除历史参数。若需历史分析，请显式指定 --analysis-mode seasonal_full、seasonal 或 full")
    core_headers = [field for field in CORE_FIELDS if resolved_core[field]]
    output_headers = list(dict.fromkeys([*core_headers, *output_attributes.values(), *inline_source_fields, *calculated]))
    merged: list[dict[str, Any]] = []
    missing_history_asins: list[str] = []
    incomplete_history: dict[str, list[str]] = {}
    for row in market_rows:
        item = {field: normalized_value(field, row.get(source, "")) for field, source in resolved_core.items() if source}
        item.update({label: row.get(source, "") for source, label in output_attributes.items()})
        item.update({header: row.get(header, "") for header in inline_source_fields})
        if calculated:
            asin = normalized_key(row.get(asin_header))
            sales = history_sales.get(asin, {})
            revenue = history_revenue.get(asin, {})
            if not sales or not revenue:
                missing_history_asins.append(asin)
            missing_periods = [
                f"{year}-{month:02d}"
                for _, _, group_periods in calculation_groups
                for periods in group_periods.values()
                for year, month in periods
                if sales.get((year, month)) is None or revenue.get((year, month)) is None
            ]
            if missing_periods:
                incomplete_history[asin] = missing_periods
            offset = 0
            for group_mode, group_years, group_periods in calculation_groups:
                for index, year in enumerate(group_years):
                    periods = group_periods[year]
                    divisor = len(periods) if group_mode == "seasonal" else 1
                    item[calculated[offset + index * 2]] = round(sum(float(sales.get(period) or 0.0) for period in periods) / divisor, 4)
                    item[calculated[offset + index * 2 + 1]] = round(sum(float(revenue.get(period) or 0.0) for period in periods) / divisor, 4)
                offset += len(group_years) * 2
        merged.append(item)
    inline_profile = inline_period_profile(merged, inline_source_fields) if inline_source_fields else {"detected": False, "calculated_fields": [], "families": []}
    inline_profile = apply_period_confirmation(inline_profile, approval.get("period_confirmation", {}))
    if inline_profile["detected"]:
        calculated.extend(inline_profile["calculated_fields"])
        output_headers.extend(field for field in inline_profile["calculated_fields"] if field not in output_headers)
    output = Path(args.output)
    source_visual_review = ""
    if output.suffix.lower() == ".xlsx":
        audit = write_market_workbook(output, [("合并明细", merged, output_headers)])
        source_visual_review = str(write_visual_review_manifest(output, audit, artifact_type="source_workbook", delivery=False))
    else:
        write_csv(output, merged, output_headers)
    report = {
        "workflow": "market-merge", "generated_at": now(), "market_source": str(market_path), "rows": len(merged),
        "key": "ASIN", "kept_fields": core_headers, "attribute_fields": list(output_attributes.values()),
        "period": {"mode": "field_profile" if inline_profile["detected"] else args.analysis_mode, "years": years, "months": [int(item) for item in args.peak_months.split(",") if item.strip()] if args.analysis_mode in {"seasonal", "seasonal_full"} else list(range(1, 13)) if calculation_groups else [], "season_anchor": "first-entered-month year" if args.analysis_mode in {"seasonal", "seasonal_full"} else None, "families": inline_profile["families"] if inline_profile["detected"] else [{"mode": group_mode, "years": group_years} for group_mode, group_years, _ in calculation_groups]},
        "calculated_fields": calculated,
        "history_coverage": {"matched_asins": len(merged) - len(missing_history_asins), "market_asins": len(merged), "missing_history_asin_sample": missing_history_asins[:20], "selected_month_values_complete": not bool(incomplete_history), "missing_month_value_asin_count": len(incomplete_history), "missing_month_value_sample": {asin: periods for asin, periods in list(incomplete_history.items())[:10]}, "null_value_policy": "按项目原模块口径计为 0，并在证据包披露"},
    }
    output.with_name("merge_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    merge_inputs = [market_path]
    if args.analysis_mode != "current":
        merge_inputs.extend([split_workbook_selector(args.history_sales)[0], split_workbook_selector(args.history_revenue)[0]])
    output.with_name("run_manifest.json").write_text(json.dumps({
        "workflow": "market-merge", "generated_at": report["generated_at"], "output": str(output),
        "inputs": [{"path": str(path), "sha256": sha256(path)} for path in merge_inputs],
        "key": "ASIN", "kept_fields": core_headers, "period": report["period"],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "output": str(output), "rows": len(merged), "period": report["period"], "visual_review": source_visual_review}, ensure_ascii=False))
    return 0


def parse_price_band(value: str) -> tuple[float, float, float]:
    try:
        low, high, step = (float(part.strip()) for part in value.split(","))
    except ValueError as error:
        raise ValueError("--price-band 必须为 min,max,step，例如 0,200,5") from error
    if step <= 0 or high <= low:
        raise ValueError("--price-band 必须满足 max > min 且 step > 0")
    return low, high, step


def price_segment(value: Any, band: tuple[float, float, float]) -> str:
    low, high, step = band
    price = number(value)
    if price < low:
        return f"<${low:g}"
    if price >= high:
        return f">=${high:g}"
    start = low + int((price - low) // step) * step
    return f"${start:g}-${start + step:g}"


def infer_price_band(rows: list[dict[str, Any]], step: float = 5.0) -> tuple[float, float, float] | None:
    values = [number(row.get("价格($)")) for row in rows if number(row.get("价格($)")) >= 0]
    if not values:
        return None
    low = (min(values) // step) * step
    high = ((max(values) // step) + 1) * step
    return (low, high, step)


def launch_year(value: Any) -> str:
    match = re.search(r"(19\d{2}|20\d{2})", str(value or ""))
    return match.group(1) if match else "未设置"


def pivot_rows(rows: list[dict[str, Any]], dimensions: list[str], metrics: list[str], price_band: tuple[float, float, float] | None = None) -> list[dict[str, Any]]:
    groups: dict[tuple[str, ...], dict[str, Any]] = {}
    for row in rows:
        values: list[str] = []
        for dimension in dimensions:
            if dimension == "价格段":
                values.append(price_segment(row.get("价格($)"), price_band or (0, 200, 5)))
            elif dimension == "上架年份":
                values.append(launch_year(row.get("上架时间")))
            else:
                values.append(str(row.get(dimension, "") or "未设置").strip())
        group = tuple(values)
        target = groups.setdefault(group, {**dict(zip(dimensions, values)), "商品款数": 0, **{metric: 0.0 for metric in metrics}})
        target["商品款数"] += 1
        for metric in metrics:
            target[metric] += number(row.get(metric))
    return sorted(groups.values(), key=lambda item: number(item.get(metrics[0])), reverse=True)


def add_derived_metrics(rows: list[dict[str, Any]], metrics: list[str]) -> list[str]:
    """Add original-module equivalents: transaction price and safe year-over-year.

    Do not turn a zero baseline into 100%; it is undefined and must remain
    blank, which preserves evidence integrity for later Agent answers.
    """
    added: list[str] = []
    def signature(metric: str) -> tuple[str, int, str] | None:
        year = re.search(r"(20\d{2})", metric)
        if not year:
            return None
        seasonal = re.search(r"旺季\(([^)]+)\)", metric)
        family = f"seasonal:{seasonal.group(1)}" if seasonal else "full" if "01-12月总" in metric else "other"
        measure = "revenue" if "销售额" in metric else "units" if "销量" in metric else "other"
        return (family, int(year.group(1)), measure) if family != "other" and measure != "other" else None

    indexed = {signature(metric): metric for metric in metrics if signature(metric)}
    for (family, year, measure), metric in indexed.items():
        if measure != "units":
            continue
        revenue_metric = indexed.get((family, year, "revenue"))
        if not revenue_metric:
            continue
        per_style = metric.replace("月均销量", "月均款均销量").replace("总销量", "全年款均销量")
        avg_price = metric.replace("月均销量", "月均价($)").replace("总销量", "全年均价($)")
        for row in rows:
            units = number(row.get(metric))
            row[per_style] = round(units / number(row.get("商品款数")), 4) if number(row.get("商品款数")) > 0 else None
            row[avg_price] = round(number(row.get(revenue_metric)) / units, 4) if units > 0 else None
        added.extend([per_style, avg_price])
    for family in sorted({family for family, _, _ in indexed if family != "other"}):
        for measure, label in (("units", "销量"), ("revenue", "销售额")):
            values = sorted((year, metric) for (group, year, kind), metric in indexed.items() if group == family and kind == measure)
            if len(values) < 2:
                continue
            previous_year, previous = values[-2]
            current_year, current = values[-1]
            period_name = "旺季" if family.startswith("seasonal:") else "全年"
            header = f"{current_year} vs {previous_year} {period_name}{label}同比"
            for row in rows:
                baseline = number(row.get(previous))
                row[header] = round((number(row.get(current)) - baseline) / baseline, 6) if baseline > 0 else None
            added.append(header)
    return added


def concentration_label(cr3: float, hhi: float) -> str:
    if cr3 >= 70 or hhi >= 2500:
        return "高度集中"
    if cr3 >= 50 or hhi >= 1500:
        return "中度集中"
    if cr3 >= 30 or hhi >= 1000:
        return "低度集中"
    return "分散竞争"


def outlier_count(rows: list[dict[str, Any]], metric: str, threshold: float = 2.0) -> int:
    values = [number(row.get(metric)) for row in rows if number(row.get(metric)) > 0]
    if len(values) < 3:
        return 0
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / len(values)
    std = variance ** 0.5
    return sum(1 for value in values if std > 0 and abs(value - mean) > threshold * std)


def default_metrics(headers: list[str]) -> list[str]:
    historical = [header for header in headers if re.search(r"20\d{2}.*(?:销量|销售额)", header)]
    if historical:
        return sorted(historical, key=lambda value: (int((re.search(r"(20\d{2})", value) or ["0"])[1]), 0 if "销量" in value and "销售额" not in value else 1))
    return [metric for metric in ("月销量", "月销售额($)") if metric in headers]


def resolve_pivot_dimension(requested: str, headers: list[str]) -> str:
    """Accept source-language names while pivoting the normalized merged table."""
    if requested in headers or norm(requested) in {norm("价格段"), norm("price band"), norm("上架年份"), norm("launch year")}:
        if norm(requested) in {norm("价格段"), norm("price band")}:
            return "价格段"
        if norm(requested) in {norm("上架年份"), norm("launch year")}:
            return "上架年份"
        return requested
    for canonical in CORE_FIELDS:
        if norm(requested) in {norm(canonical), *(norm(value) for value in ALIASES[canonical])} and canonical in headers:
            return canonical
    displayed = display_attribute(requested)
    return next((header for header in headers if norm(header) == norm(displayed)), requested)


def merge_context(input_path: Path) -> dict[str, Any]:
    """Return the adjacent merge provenance when it belongs to this artifact."""
    report_path = input_path.with_name("merge_report.json")
    if not report_path.is_file():
        return {}
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    if report.get("workflow") != "market-merge":
        return {}
    return {
        "period": report.get("period", {}),
        "calculated_fields": report.get("calculated_fields", []),
        "history_coverage": report.get("history_coverage", {}),
        "merge_report": str(report_path),
    }


def pivot(args: argparse.Namespace) -> int:
    approval = load_analysis_approval(args.analysis_approval)
    validate_approved_sources(approval)
    input_path, rows, headers = read_table(args.input)
    context = merge_context(input_path)
    if context.get("period", {}).get("mode") == "field_profile":
        inline_profile = {
            "detected": True,
            "calculated_fields": [field for field in context.get("calculated_fields", []) if field in headers],
            "families": context["period"].get("families", []),
            "note": "沿用合并阶段已完成的输入字段期间识别。",
        }
    elif context:
        inline_profile = {"detected": False, "calculated_fields": [], "families": []}
    else:
        inline_profile = inline_period_profile(rows, headers)
    inline_profile = apply_period_confirmation(inline_profile, approval.get("period_confirmation", {}))
    if inline_profile["detected"]:
        headers = [*headers, *[field for field in inline_profile["calculated_fields"] if field not in headers]]
    requested = [item.strip() for item in args.metrics.split(",") if item.strip()] if args.metrics else []
    metrics = requested or inline_profile["calculated_fields"] or default_metrics(headers)
    # Historical market pivots are a governed package, not a pick-and-mix
    # export.  A caller may add measures, but cannot omit the year-over-year
    # comparison bases or the inputs needed to derive style count, average
    # price, and per-style unit sales.  This prevents a seemingly valid pivot
    # from silently losing decision-critical fields in a later batch.
    required_historical_metrics: list[str] = []
    if context.get("period", {}).get("mode") == "seasonal_full":
        required_historical_metrics = [field for field in context.get("calculated_fields", []) if field in headers]
        if not required_historical_metrics:
            raise ValueError("历史双周期透视缺少经验证的计算字段，不能生成不完整透视表")
        metrics = list(dict.fromkeys([*required_historical_metrics, *metrics]))
    elif inline_profile["detected"]:
        # Field profiling chooses the honest period family.  User-requested
        # extras are allowed, but the matched period metrics cannot disappear.
        metrics = list(dict.fromkeys([*inline_profile["calculated_fields"], *metrics]))
    if not metrics or any(metric not in headers for metric in metrics):
        raise ValueError(f"无法确定透视指标；可用字段：{headers}")
    dimensions = [resolve_pivot_dimension(item.strip(), headers) for item in args.rows.split(",") if item.strip()]
    price_band = parse_price_band(args.price_band) if args.price_band else infer_price_band(rows, 5.0)
    if dimensions == ["auto"]:
        dimension_sets = [(header,) for header in headers if manual_attribute(header) and auto_pivot_attribute(header, rows)]
        if not dimension_sets:
            raise ValueError("未发现可自动透视的面料、设计点、风格或低基数人工属性；请用 --rows 明确选择，或不生成伪透视表")
    else:
        if not 1 <= len(dimensions) <= 3:
            raise ValueError("透视维度必须为 1–3 个字段")
        if any(field not in headers and field not in {"价格段", "上架年份"} for field in dimensions):
            raise ValueError("透视维度必须来自合并后的字段；价格段和上架年份为受支持的派生维度")
        if "价格段" in dimensions and "价格($)" not in headers:
            raise ValueError("价格段透视需要 价格($) 字段")
        if "价格段" in dimensions and price_band is None:
            raise ValueError("价格段透视没有可解析的数值价格；不能生成伪价格段")
        if "上架年份" in dimensions and "上架时间" not in headers:
            raise ValueError("上架年份透视需要 上架时间 字段")
        dimension_sets = [tuple(dimensions)]
    if len(dimension_sets) > 12:
        raise ValueError("自动模式最多生成 12 个属性透视")
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    artifacts = []
    for index, dimension_set in enumerate(dimension_sets, start=1):
        result = pivot_rows(rows, list(dimension_set), metrics, price_band)
        derived = add_derived_metrics(result, metrics)
        path = output_dir / f"pivot_{index:02d}.csv"
        output_headers = [*dimension_set, "商品款数", *metrics, *derived]
        if required_historical_metrics:
            missing = {"商品款数", *required_historical_metrics} - set(output_headers)
            if missing:
                raise ValueError(f"历史双周期透视字段审计失败，缺少：{sorted(missing)}")
        write_csv(path, result, output_headers)
        artifacts.append({"dimensions": list(dimension_set), "display_dimensions": ["价格段（价格($)）" if item == "价格段" else "上架年份（由上架时间派生）" if item == "上架年份" else display_attribute(item) for item in dimension_set], "output": str(path), "groups": len(result), "results": result, "derived_metrics": derived})
    primary = artifacts[0]
    # Concentration is a property of one competitive entity. Never calculate
    # CR/HHI on a brand × attribute cross-pivot, because that splits one brand
    # into several rows and understates concentration.
    concentration_dimension = "品牌" if "品牌" in headers else primary["dimensions"][0]
    concentration_rows = pivot_rows(rows, [concentration_dimension], metrics, price_band)
    run_id = f"market-pivot-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    limitations = ["汇总仅基于本次输入 ASIN，未证明全市场覆盖。", "同比基线为 0 时为未知，不写成 100%。", "价格与销量的横截面关系不用于因果推断。"]
    if context.get("history_coverage") and not context["history_coverage"].get("selected_month_values_complete", True):
        limitations.append("历史选定月份存在缺失值并按 0 聚合；该证据包不可发布到 Base。")
    summary = {
        "run_id": run_id, "workflow": "market-pivot", "generated_at": now(), "metrics": metrics,
        "dimensions": primary["dimensions"], "results": primary["results"], "concentration": [concentration_metrics(concentration_rows, metric) for metric in metrics],
        "concentration_scope": {"dimension": concentration_dimension, "meaning": "品牌集中度" if concentration_dimension == "品牌" else f"{concentration_dimension}集中度", "formula_basis": "按单一竞争主体汇总后计算"},
        "pivots": artifacts, "source_rows": len(rows), "source": {"path": str(input_path), "sha256": sha256(input_path), "headers": headers},
        "period": context.get("period") or ({"mode": "field_profile", "families": inline_profile["families"], "note": inline_profile["note"]} if inline_profile["detected"] else {"note": "字段名即分析口径；未发现可验证的 market-merge 周期记录。"}),
        "history_coverage": context.get("history_coverage", {}),
        "merge_report": context.get("merge_report", ""),
        "pivot_contract": {
            "mode": "historical_seasonal_full_required" if required_historical_metrics else "field_profile_required" if inline_profile["detected"] else "standard",
            "required_raw_metrics": required_historical_metrics or inline_profile["calculated_fields"],
            "required_derived_metrics": ["商品款数", "款均价", "款均销", "销量同比", "销售额同比"] if (required_historical_metrics or inline_profile["detected"]) else [],
            "validated": True,
            "price_band": {"step_usd": price_band[2], "min_usd": price_band[0], "max_usd": price_band[1]} if price_band else {"status": "not_applicable"},
            "note": "历史双周期模式会强制保留旺季与全年销量/销售额、同比、商品款数、款均价和款均销；价格段默认按5美元步长推导。",
        },
        "limitations": limitations,
    }
    (output_dir / "analysis_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "run_manifest.json").write_text(json.dumps({
        "run_id": run_id, "workflow": "market-pivot", "generated_at": summary["generated_at"],
        "source": summary["source"], "dimensions": primary["dimensions"], "metrics": metrics,
        "concentration_scope": summary["concentration_scope"],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "pivots": len(artifacts), "summary": str(output_dir / "analysis_summary.json")}, ensure_ascii=False))
    return 0


def workbook(args: argparse.Namespace) -> int:
    validate_approved_sources(load_analysis_approval(args.analysis_approval))
    _, merged_rows, merged_headers = read_table(args.merged)
    sheets = [("合并明细", merged_rows, merged_headers)]
    used_names = {"合并明细"}
    for raw in args.pivots:
        _, rows, headers = read_table(raw)
        base = f"透视_{headers[0]}" if headers else Path(split_workbook_selector(raw)[0]).stem
        name = base[:31]
        suffix = 2
        while name in used_names:
            name = f"{base[:28]}_{suffix}"
            suffix += 1
        used_names.add(name)
        sheets.append((name, rows, headers))
    output = Path(args.output)
    if output.suffix.lower() not in {".xlsx", ".xlsm"}:
        raise ValueError("最终工作簿必须输出为 .xlsx 或 .xlsm")
    audit = write_market_workbook(output, sheets, delivery=True)
    visual_review = write_visual_review_manifest(output, audit, artifact_type="delivery_workbook", delivery=True)
    print(json.dumps({"ok": True, "output": str(output), "sheets": [name for name, _, _ in sheets], "visual_review": str(visual_review)}, ensure_ascii=False))
    return 0


def report(args: argparse.Namespace) -> int:
    """Create a governed market report; DOCX is the publishable presentation artifact."""
    validate_approved_sources(load_analysis_approval(args.analysis_approval))
    summary_path = Path(args.summary)
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    metrics = summary.get("metrics", [])
    results = summary.get("results", [])
    output = Path(args.output)
    if output.suffix.lower() == ".docx":
        audit = write_market_report_docx(summary, output, outlier_counter=outlier_count, concentration_labeler=concentration_label)
        visual_review = write_visual_review_manifest(output, audit, artifact_type="report_document", delivery=True)
        print(json.dumps({"ok": True, "output": str(output), "run_id": summary.get("run_id"), "visual_review": str(visual_review)}, ensure_ascii=False))
        return 0
    raise ValueError("report 仅支持 .docx；批次交付不得生成 Markdown 证据文件，云端简报请按 cloud-delivery-components.md 写入飞书 Docx")


def review_visual(args: argparse.Namespace) -> int:
    approved = approve_visual_review(Path(args.manifest), args.reviewer, args.approval_id, args.notes)
    print(json.dumps({"ok": True, "manifest": args.manifest, "publication_gate": approved["publication_gate"], "reviewer": approved["human_review"]["reviewer"]}, ensure_ascii=False))
    return 0


def cell_text(value: Any) -> str:
    """Render Base-like scalar/list values without inventing a category value."""
    if isinstance(value, (list, tuple, set)):
        return "、".join(part for part in (cell_text(item) for item in value) if part)
    return str(value or "").strip()


def launch_date(value: Any) -> str:
    match = re.search(r"(19\d{2}|20\d{2})[-/年.](\d{1,2})(?:[-/月.](\d{1,2}))?", cell_text(value))
    if not match:
        return ""
    return f"{match.group(1)}-{int(match.group(2)):02d}-{int(match.group(3) or 1):02d}"


def product_layout(args: argparse.Namespace) -> int:
    """Build a source-bound category, launch-time, and optional success layout."""
    approval = load_analysis_approval(args.analysis_approval)
    validate_approved_sources(approval)
    input_path, rows, headers = read_table(args.input)
    required = {
        "--product-name-field": args.product_name_field,
        "--category-field": args.category_field,
        "--metric-field": args.metric_field,
    }
    if args.launch_field:
        required["--launch-field"] = args.launch_field
    missing = [flag for flag, field in required.items() if field not in headers]
    if missing:
        raise ValueError(f"产品布局字段不存在：{', '.join(missing)}；可用字段：{headers}")
    if args.image_field and args.image_field not in headers:
        raise ValueError(f"图片字段不存在：{args.image_field}")
    success_enabled = bool(args.success_field or args.success_values or args.success_aggregation)
    if success_enabled and not (args.success_field and args.success_values and args.success_aggregation):
        raise ValueError("成功率必须同时声明 --success-field、--success-values 与 --success-aggregation；否则仅输出布局，不输出成功率")
    if args.success_field and args.success_field not in headers:
        raise ValueError(f"成功判定字段不存在：{args.success_field}")
    successful_values = {item.strip() for item in args.success_values.split(",") if item.strip()} if args.success_values else set()

    styles: dict[str, dict[str, Any]] = {}
    category_records: dict[str, dict[str, Any]] = {}
    source_metric_total, unclassified_records = 0.0, 0
    for row in rows:
        name = cell_text(row.get(args.product_name_field))
        if not name:
            raise ValueError(f"产品名称字段 {args.product_name_field} 存在空值，不能可靠合并款式")
        category, metric = cell_text(row.get(args.category_field)), number(row.get(args.metric_field))
        source_metric_total += metric
        date = launch_date(row.get(args.launch_field)) if args.launch_field else ""
        image = cell_text(row.get(args.image_field)) if args.image_field else ""
        success_value = cell_text(row.get(args.success_field)) if args.success_field else ""
        style = styles.setdefault(name, {"name": name, "image": image, "categories": set(), "launch": date, "records": 0, "metric": 0.0, "success_values": []})
        style["records"] += 1
        style["metric"] += metric
        style["success_values"].append(success_value)
        if image and not style["image"]:
            style["image"] = image
        if date and (not style["launch"] or date < style["launch"]):
            style["launch"] = date
        if category:
            style["categories"].add(category)
            bucket = category_records.setdefault(category, {"styles": set(), "records": 0, "metric": 0.0})
            bucket["styles"].add(name)
            bucket["records"] += 1
            bucket["metric"] += metric
        else:
            unclassified_records += 1

    products, launches = [], {}
    category_success = {category: {"evaluated": set(), "successful": set()} for category in category_records}
    for style in styles.values():
        values = style["success_values"]
        success: bool | None = None
        if success_enabled and all(values):
            flags = [value in successful_values for value in values]
            success = any(flags) if args.success_aggregation == "any" else all(flags)
        year = style["launch"][:4] if style["launch"] else "未提供上架时间"
        launch = launches.setdefault(year, {"上架年份": year, "款数": 0, args.metric_field: 0.0, "已判定成功款数": 0, "成功款数": 0})
        launch["款数"] += 1
        launch[args.metric_field] += style["metric"]
        if success is not None:
            launch["已判定成功款数"] += 1
            launch["成功款数"] += int(success)
        for category in style["categories"]:
            if success is not None:
                category_success[category]["evaluated"].add(style["name"])
                if success:
                    category_success[category]["successful"].add(style["name"])
        products.append({"图片": style["image"], "品名": style["name"], "类目": "、".join(sorted(style["categories"])), "最早上架": style["launch"], "ASIN或记录数": style["records"], args.metric_field: round(style["metric"], 4), "成功状态": "成功" if success is True else "未成功" if success is False else "未判定"})

    category_layout = []
    for category, bucket in category_records.items():
        evaluated, successful = category_success[category]["evaluated"], category_success[category]["successful"]
        category_layout.append({"类目": category, "款数": len(bucket["styles"]), "记录数": bucket["records"], args.metric_field: round(bucket["metric"], 4), f"{args.metric_field}占比": round(bucket["metric"] / source_metric_total, 6) if source_metric_total else None, "已判定成功款数": len(evaluated) if success_enabled else None, "成功款数": len(successful) if success_enabled else None, "成功率": round(len(successful) / len(evaluated), 6) if success_enabled and evaluated else None})
    for item in launches.values():
        item["成功率"] = round(item["成功款数"] / item["已判定成功款数"], 6) if success_enabled and item["已判定成功款数"] else None
    products.sort(key=lambda item: number(item[args.metric_field]), reverse=True)
    category_layout.sort(key=lambda item: number(item[args.metric_field]), reverse=True)
    launch_layout = sorted(launches.values(), key=lambda item: (item["上架年份"] == "未提供上架时间", item["上架年份"]))
    summary = {
        "schema_version": "product-layout-1.0", "workflow": "product-layout", "generated_at": now(),
        "source": {"path": str(input_path), "sha256": sha256(input_path), "rows": len(rows)},
        "contract": {"style_grain": f"按 {args.product_name_field} 完全相同值合并", "category_field": args.category_field, "launch_field": args.launch_field, "metric_field": args.metric_field, "period_label": args.period_label, "image_field": args.image_field or None, "success": {"status": "configured" if success_enabled else "requires_confirmed_rule", "field": args.success_field or None, "successful_values": sorted(successful_values), "aggregation": args.success_aggregation or None}},
        "kpis": {"合并后款数": len(products), "源记录数": len(rows), args.metric_field: round(source_metric_total, 4), "含类目记录数": len(rows) - unclassified_records, "类目为空记录数": unclassified_records},
        "category_layout": category_layout, "launch_layout": launch_layout, "products": products,
        "limitations": ["类目仅使用本次输入的类目字段；空类目记录不被虚构归类。", "图片保留在每个产品表行的图片字段，云文档交付时应插入该表格单元格，不生成独立图片墙。", "成功率仅描述已明确声明的源字段和值集合，不从销量、上架时长或爆款文本自行推断。" if success_enabled else "未声明成功判定规则，本次不输出成功率。"],
    }
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "product_layout_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    write_csv(output_dir / "product_layout_categories.csv", category_layout, list(category_layout[0]) if category_layout else ["类目"])
    write_csv(output_dir / "product_layout_launch.csv", launch_layout, list(launch_layout[0]) if launch_layout else ["上架年份"])
    write_csv(output_dir / "product_layout_products.csv", products, list(products[0]) if products else ["品名"])
    print(json.dumps({"ok": True, "summary": str(output_dir / "product_layout_summary.json"), "styles": len(products), "success_status": summary["contract"]["success"]["status"]}, ensure_ascii=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    merge_parser = commands.add_parser("merge")
    merge_parser.add_argument("--market", required=True, help="competitor/current-market table, optionally workbook.xlsx::Sheet")
    merge_parser.add_argument("--analysis-mode", choices=("current", "seasonal", "full", "seasonal_full"), default="current")
    merge_parser.add_argument("--peak-months", default="", help="seasonal mode only: 1-4 comma-separated months")
    merge_parser.add_argument("--history-sales", default="")
    merge_parser.add_argument("--history-revenue", default="")
    merge_parser.add_argument("--attribute-field", action="append", default=[])
    merge_parser.add_argument("--analysis-approval", required=True)
    merge_parser.add_argument("--output", required=True)
    merge_parser.set_defaults(handler=merge)
    pivot_parser = commands.add_parser("pivot")
    pivot_parser.add_argument("input")
    pivot_parser.add_argument("--rows", default="auto", help="comma-separated attributes or auto")
    pivot_parser.add_argument("--metrics", default="")
    pivot_parser.add_argument("--price-band", default="", help="enable 价格段 dimension with min,max,step, e.g. 0,200,5")
    pivot_parser.add_argument("--analysis-approval", required=True)
    pivot_parser.add_argument("--output-dir", required=True)
    pivot_parser.set_defaults(handler=pivot)
    workbook_parser = commands.add_parser("workbook")
    workbook_parser.add_argument("--merged", required=True)
    workbook_parser.add_argument("--pivots", nargs="*", default=[])
    workbook_parser.add_argument("--analysis-approval", required=True)
    workbook_parser.add_argument("--output", required=True)
    workbook_parser.set_defaults(handler=workbook)
    report_parser = commands.add_parser("report", help="create a local DOCX review artifact; cloud delivery uses a Feishu Docx component brief")
    report_parser.add_argument("--summary", required=True)
    report_parser.add_argument("--analysis-approval", required=True)
    report_parser.add_argument("--output", required=True)
    report_parser.set_defaults(handler=report)
    review_parser = commands.add_parser("review-visual", help="record the required human visual approval for a delivery artifact")
    review_parser.add_argument("--manifest", required=True)
    review_parser.add_argument("--reviewer", required=True)
    review_parser.add_argument("--approval-id", required=True)
    review_parser.add_argument("--notes", default="")
    review_parser.set_defaults(handler=review_visual)
    layout_parser = commands.add_parser("product-layout", help="merge product names and analyze category, launch timing, and explicitly-defined success rate")
    layout_parser.add_argument("input", help="product performance source, optionally workbook.xlsx::Sheet")
    layout_parser.add_argument("--product-name-field", default="品名")
    layout_parser.add_argument("--category-field", required=True)
    layout_parser.add_argument("--launch-field", default="", help="optional source launch-date field; omit when the product-performance Base has none")
    layout_parser.add_argument("--metric-field", required=True, help="exact source measure; do not relabel its period")
    layout_parser.add_argument("--period-label", required=True, help="user-confirmed measure period; never inferred")
    layout_parser.add_argument("--image-field", default="图片")
    layout_parser.add_argument("--success-field", default="")
    layout_parser.add_argument("--success-values", default="", help="comma-separated source values counted as success")
    layout_parser.add_argument("--success-aggregation", choices=("any", "all"), default="")
    layout_parser.add_argument("--analysis-approval", required=True)
    layout_parser.add_argument("--output-dir", required=True)
    layout_parser.set_defaults(handler=product_layout)
    args = parser.parse_args()
    try:
        return args.handler(args)
    except (ValueError, FileNotFoundError) as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
