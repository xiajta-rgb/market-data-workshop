#!/usr/bin/env python3
"""Market-specific /merge and /pivot workflow with governed field and period contracts."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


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
    "颜色", "color", "图案", "pattern", "裤长", "长度", "length", "腰", "口袋", "pocket", "工艺", "craft",
    "款式", "成分", "门襟", "领型", "袖型", "裙长", "鞋跟", "闭合", "适用", "occasion", "feature",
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


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def norm(value: Any) -> str:
    return re.sub(r"[\s_\-—－()（）\[\]【】$￥:：.]", "", str(value or "").casefold())


def number(value: Any) -> float:
    if value in (None, ""):
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    text = re.sub(r"[^0-9.\-]", "", str(value))
    try:
        return float(text) if text else 0.0
    except ValueError:
        return 0.0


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


def selector(raw: str) -> tuple[Path, str | None]:
    base, mark, sheet = raw.rpartition("::")
    if mark and Path(base).suffix.lower() in {".xlsx", ".xlsm"}:
        return Path(base), sheet.strip() or None
    return Path(raw), None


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
    path, sheet_name = selector(raw)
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


def write_csv(path: Path, rows: list[dict[str, Any]], headers: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=headers, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_xlsx(path: Path, sheets: list[tuple[str, list[dict[str, Any]], list[str]]]) -> None:
    from openpyxl import Workbook
    from openpyxl.formatting.rule import DataBarRule
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    book = Workbook()
    book.remove(book.active)
    for sheet_name, rows, headers in sheets:
        sheet = book.create_sheet(sheet_name[:31])
        sheet.append(headers)
        for row in rows:
            sheet.append([row.get(header, "") for header in headers])
        for cell in sheet[1]:
            cell.font = Font(color="FFFFFF", bold=True)
            cell.fill = PatternFill("solid", fgColor="1F4E78")
        sheet.freeze_panes = "A2"
        for index, header in enumerate(headers, start=1):
            values = [str(row.get(header, "") or "") for row in rows]
            sheet.column_dimensions[get_column_letter(index)].width = min(42, max(12, max([len(header), *map(len, values)], default=12) + 2))
            if any(token in header for token in ("销量", "销售额", "款数", "评分数")) and rows:
                sheet.conditional_formatting.add(f"{get_column_letter(index)}2:{get_column_letter(index)}{len(rows)+1}", DataBarRule(start_type="min", end_type="max", color="5B9BD5"))
    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(path)


def resolve(headers: list[str], canonical: str) -> str | None:
    wanted = {norm(canonical), *(norm(item) for item in ALIASES[canonical])}
    return next((header for header in headers if norm(header) in wanted), None)


def key(value: Any) -> str:
    return str(value or "").strip().upper()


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
        asin = key(row.get(asin_header))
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


def period_columns(mode: str, sales_periods: set[tuple[int, int]], revenue_periods: set[tuple[int, int]], peak_months: list[int]) -> tuple[list[int], list[tuple[int, int]]]:
    common = sales_periods & revenue_periods
    if mode == "full":
        years = sorted({year for year, _ in common if all((year, month) in common for month in range(1, 13))})[-2:]
        if len(years) != 2:
            raise ValueError("全年模式需要两年完整的 01-12 月销量和销售额数据")
        return years, [(year, month) for year in years for month in range(1, 13)]
    if not 1 <= len(peak_months) <= 4 or len(set(peak_months)) != len(peak_months) or any(month not in range(1, 13) for month in peak_months):
        raise ValueError("旺季模式需要 1–4 个不重复的月份，例如 --peak-months 5,6,7")
    # Preserve entered month order. A descending step denotes an explicit
    # cross-year season (for example 11,12,1).
    years = sorted({year for year, _ in common if all(period in common for period in seasonal_periods(year, peak_months))})[-2:]
    if len(years) != 2:
        raise ValueError("旺季模式需要两年都具备所选月份的销量和销售额数据")
    return years, [period for year in years for period in seasonal_periods(year, peak_months)]


def calculated_labels(mode: str, years: list[int], peak_months: list[int]) -> list[str]:
    if mode == "full":
        return [label for year in years for label in (f"{year}年01-12月总销量", f"{year}年01-12月总销售额($)")]
    month_label = "-".join(f"{month:02d}" for month in peak_months)
    return [label for year in years for label in (f"{year}年旺季({month_label})月均销量", f"{year}年旺季({month_label})月均销售额($)")]


def merge(args: argparse.Namespace) -> int:
    market_path, market_rows, market_headers = read_table(args.market)
    asin_header = resolve(market_headers, "ASIN")
    if not asin_header:
        raise ValueError("市场表缺少 ASIN，不能按行号兜底合并")
    seen = set()
    for row in market_rows:
        value = key(row.get(asin_header))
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
    calculation_periods: list[tuple[int, int]] = []
    calculated: list[str] = []
    if args.analysis_mode != "current":
        if not args.history_sales or not args.history_revenue:
            raise ValueError("全年/旺季模式必须同时提供 --history-sales 与 --history-revenue")
        _, sales_rows, sales_headers = read_table(args.history_sales)
        _, revenue_rows, revenue_headers = read_table(args.history_revenue)
        history_sales, sales_periods = history_index(sales_rows, sales_headers)
        history_revenue, revenue_periods = history_index(revenue_rows, revenue_headers)
        peak_months = [int(item) for item in args.peak_months.split(",") if item.strip()] if args.peak_months else []
        years, calculation_periods = period_columns(args.analysis_mode, sales_periods, revenue_periods, peak_months)
        calculated = calculated_labels(args.analysis_mode, years, peak_months)
    elif args.history_sales or args.history_revenue or args.peak_months:
        raise ValueError("近30天/近一月模式不计算历史字段；删除历史参数。若需历史分析，请显式指定 --analysis-mode seasonal 或 full")
    core_headers = [field for field in CORE_FIELDS if resolved_core[field]]
    output_headers = [*core_headers, *output_attributes.values(), *calculated]
    merged: list[dict[str, Any]] = []
    missing_history_asins: list[str] = []
    incomplete_history: dict[str, list[str]] = {}
    for row in market_rows:
        item = {field: normalized_value(field, row.get(source, "")) for field, source in resolved_core.items() if source}
        item.update({label: row.get(source, "") for source, label in output_attributes.items()})
        if calculated:
            asin = key(row.get(asin_header))
            sales = history_sales.get(asin, {})
            revenue = history_revenue.get(asin, {})
            if not sales or not revenue:
                missing_history_asins.append(asin)
            missing_periods = [
                f"{year}-{month:02d}"
                for year, month in calculation_periods
                if sales.get((year, month)) is None or revenue.get((year, month)) is None
            ]
            if missing_periods:
                incomplete_history[asin] = missing_periods
            for index, year in enumerate(years):
                periods = [period for period in calculation_periods if period[0] == year]
                divisor = len(periods) if args.analysis_mode == "seasonal" else 1
                item[calculated[index * 2]] = round(sum(float(sales.get(period) or 0.0) for period in periods) / divisor, 4)
                item[calculated[index * 2 + 1]] = round(sum(float(revenue.get(period) or 0.0) for period in periods) / divisor, 4)
        merged.append(item)
    output = Path(args.output)
    if output.suffix.lower() == ".xlsx":
        write_xlsx(output, [("合并明细", merged, output_headers)])
    else:
        write_csv(output, merged, output_headers)
    report = {
        "workflow": "market-merge", "generated_at": now(), "market_source": str(market_path), "rows": len(merged),
        "key": "ASIN", "kept_fields": core_headers, "attribute_fields": list(output_attributes.values()),
        "period": {"mode": args.analysis_mode, "years": years, "months": [int(item) for item in args.peak_months.split(",") if item.strip()] if args.analysis_mode == "seasonal" else sorted({month for _, month in calculation_periods}) if calculation_periods else [], "season_anchor": "first-entered-month year" if args.analysis_mode == "seasonal" else None},
        "calculated_fields": calculated,
        "history_coverage": {"matched_asins": len(merged) - len(missing_history_asins), "market_asins": len(merged), "missing_history_asin_sample": missing_history_asins[:20], "selected_month_values_complete": not bool(incomplete_history), "missing_month_value_asin_count": len(incomplete_history), "missing_month_value_sample": {asin: periods for asin, periods in list(incomplete_history.items())[:10]}, "null_value_policy": "按项目原模块口径计为 0，并在证据包披露"},
    }
    output.with_name("merge_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    merge_inputs = [market_path]
    if args.analysis_mode != "current":
        merge_inputs.extend([selector(args.history_sales)[0], selector(args.history_revenue)[0]])
    output.with_name("run_manifest.json").write_text(json.dumps({
        "workflow": "market-merge", "generated_at": report["generated_at"], "output": str(output),
        "inputs": [{"path": str(path), "sha256": file_sha256(path)} for path in merge_inputs],
        "key": "ASIN", "kept_fields": core_headers, "period": report["period"],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "output": str(output), "rows": len(merged), "period": report["period"]}, ensure_ascii=False))
    return 0


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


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
    sales = [metric for metric in metrics if "销量" in metric]
    revenue = [metric for metric in metrics if "销售额" in metric]
    for sales_metric in sales:
        sales_year = re.search(r"(20\d{2})", sales_metric)
        candidate = next((item for item in revenue if (not sales_year or sales_year.group(1) in item)), None)
        if candidate:
            header = f"{sales_metric}平均成交价($)"
            for row in rows:
                units = number(row.get(sales_metric))
                row[header] = round(number(row.get(candidate)) / units, 4) if units > 0 else None
            added.append(header)
    for suffix, family in (("销量", sales), ("销售额($)", revenue)):
        dated = sorted(((int(match.group(1)), metric) for metric in family if (match := re.search(r"(20\d{2})", metric))))
        if len(dated) >= 2:
            previous_year, previous = dated[-2]
            current_year, current = dated[-1]
            header = f"{current_year} vs {previous_year} {suffix}同比"
            for row in rows:
                baseline = number(row.get(previous))
                row[header] = round((number(row.get(current)) - baseline) / baseline, 6) if baseline > 0 else None
            added.append(header)
    return added


def concentration(rows: list[dict[str, Any]], metric: str) -> dict[str, Any]:
    values = sorted((number(row.get(metric)) for row in rows), reverse=True)
    total = sum(values)
    if total <= 0:
        return {"metric": metric, "status": "unknown", "reason": "非正数总量"}
    share = lambda limit: round(sum(values[:limit]) / total * 100, 4)
    return {"metric": metric, "total": total, "CR3": share(3), "CR5": share(5), "CR10": share(10), "HHI": round(sum((value / total) ** 2 for value in values) * 10000, 4)}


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


def pivot(args: argparse.Namespace) -> int:
    input_path, rows, headers = read_table(args.input)
    requested = [item.strip() for item in args.metrics.split(",") if item.strip()] if args.metrics else []
    metrics = requested or default_metrics(headers)
    if not metrics or any(metric not in headers for metric in metrics):
        raise ValueError(f"无法确定透视指标；可用字段：{headers}")
    dimensions = [resolve_pivot_dimension(item.strip(), headers) for item in args.rows.split(",") if item.strip()]
    price_band = parse_price_band(args.price_band) if args.price_band else None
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
        write_csv(path, result, output_headers)
        artifacts.append({"dimensions": list(dimension_set), "display_dimensions": ["价格段（价格($)）" if item == "价格段" else "上架年份（由上架时间派生）" if item == "上架年份" else display_attribute(item) for item in dimension_set], "output": str(path), "groups": len(result), "results": result, "derived_metrics": derived})
    primary = artifacts[0]
    # Concentration is a property of one competitive entity. Never calculate
    # CR/HHI on a brand × attribute cross-pivot, because that splits one brand
    # into several rows and understates concentration.
    concentration_dimension = "品牌" if "品牌" in headers else primary["dimensions"][0]
    concentration_rows = pivot_rows(rows, [concentration_dimension], metrics, price_band)
    run_id = f"market-pivot-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    summary = {
        "run_id": run_id, "workflow": "market-pivot", "generated_at": now(), "metrics": metrics,
        "dimensions": primary["dimensions"], "results": primary["results"], "concentration": [concentration(concentration_rows, metric) for metric in metrics],
        "concentration_scope": {"dimension": concentration_dimension, "meaning": "品牌集中度" if concentration_dimension == "品牌" else f"{concentration_dimension}集中度", "formula_basis": "按单一竞争主体汇总后计算"},
        "pivots": artifacts, "source_rows": len(rows), "source": {"path": str(input_path), "sha256": file_sha256(input_path), "headers": headers},
        "period": {"note": "字段名即分析口径；历史旺季按 merge_report.json 的 months 与 anchor years 解释。"},
        "limitations": ["汇总仅基于本次输入 ASIN，未证明全市场覆盖。", "同比基线为 0 时为未知，不写成 100%。", "价格与销量的横截面关系不用于因果推断。"],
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
    _, merged_rows, merged_headers = read_table(args.merged)
    sheets = [("合并明细", merged_rows, merged_headers)]
    used_names = {"合并明细"}
    for raw in args.pivots:
        _, rows, headers = read_table(raw)
        base = f"透视_{headers[0]}" if headers else Path(selector(raw)[0]).stem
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
    write_xlsx(output, sheets)
    print(json.dumps({"ok": True, "output": str(output), "sheets": [name for name, _, _ in sheets]}, ensure_ascii=False))
    return 0


def report(args: argparse.Namespace) -> int:
    """Create a readable, evidence-bound market report from a pivot evidence pack."""
    summary_path = Path(args.summary)
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    metrics = summary.get("metrics", [])
    results = summary.get("results", [])
    lines = [
        "# 市场数据分析洞察", "",
        f"- 证据运行 ID：`{summary.get('run_id', 'unknown')}`",
        f"- 透视维度：{' × '.join(summary.get('dimensions', [])) or 'unknown'}",
        f"- 数据源：{summary.get('source', {}).get('path', 'unknown')}",
        f"- 数据源 SHA-256：`{summary.get('source', {}).get('sha256', 'unknown')}`", "",
        "## 市场概览", "",
    ]
    for metric in metrics:
        total = sum(number(row.get(metric)) for row in results)
        lines.append(f"- {metric}合计：{total:,.4f}")
    lines.extend(["", "## 竞争集中度", ""])
    scope = summary.get("concentration_scope", {})
    lines.append(f"- 统计对象：{scope.get('meaning', '未知')}（{scope.get('formula_basis', '未知')}）。")
    for item in summary.get("concentration", []):
        if item.get("status") == "unknown":
            lines.append(f"- {item.get('metric')}：未知（{item.get('reason', '无可用总量')}）。")
        else:
            label = concentration_label(item["CR3"], item["HHI"])
            lines.append(f"- {item['metric']}：CR3 {item['CR3']:.2f}%，CR5 {item['CR5']:.2f}%，CR10 {item['CR10']:.2f}%，HHI {item['HHI']:.2f}（{label}）。")
    lines.extend(["", "## Top 5", ""])
    for metric in metrics:
        lines.append(f"### 按 {metric}")
        for rank, row in enumerate(sorted(results, key=lambda item: number(item.get(metric)), reverse=True)[:5], start=1):
            label = " / ".join(str(row.get(dim, "未设置")) for dim in summary.get("dimensions", []))
            lines.append(f"{rank}. {label}：{number(row.get(metric)):,.4f}")
        lines.append("")
    lines.extend(["## 异常值复核", ""])
    for metric in metrics:
        lines.append(f"- {metric}：检测到 {outlier_count(results, metric)} 个超过 2σ 的分组；仅供人工复核，不直接判定数据错误或商业原因。")
    lines.append("")
    lines.extend([
        "## 指标说明", "",
        "- **CR3/CR5/CR10（前 3/5/10 名集中度）** = 前 N 个竞争主体的指标合计 ÷ 全部竞争主体指标合计 × 100%。",
        "- **HHI（赫芬达尔—赫希曼指数）** = Σ(竞争主体份额²) × 10,000；数值越高，集中度越高。",
        "- **平均成交价** = 销售额 ÷ 销量；销量为 0 时显示为空，不作估计。",
        "- **同比** =（本期 − 对比期）÷ 对比期；对比期为 0 时为未知，不写作 100%。", "",
        "## 解读边界", "",
        *[f"- {item}" for item in summary.get("limitations", [])],
    ])
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "output": str(output), "run_id": summary.get("run_id")}, ensure_ascii=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    merge_parser = commands.add_parser("merge")
    merge_parser.add_argument("--market", required=True, help="competitor/current-market table, optionally workbook.xlsx::Sheet")
    merge_parser.add_argument("--analysis-mode", choices=("current", "seasonal", "full"), default="current")
    merge_parser.add_argument("--peak-months", default="", help="seasonal mode only: 1-4 comma-separated months")
    merge_parser.add_argument("--history-sales", default="")
    merge_parser.add_argument("--history-revenue", default="")
    merge_parser.add_argument("--attribute-field", action="append", default=[])
    merge_parser.add_argument("--output", required=True)
    merge_parser.set_defaults(handler=merge)
    pivot_parser = commands.add_parser("pivot")
    pivot_parser.add_argument("input")
    pivot_parser.add_argument("--rows", default="auto", help="comma-separated attributes or auto")
    pivot_parser.add_argument("--metrics", default="")
    pivot_parser.add_argument("--price-band", default="", help="enable 价格段 dimension with min,max,step, e.g. 0,200,5")
    pivot_parser.add_argument("--output-dir", required=True)
    pivot_parser.set_defaults(handler=pivot)
    workbook_parser = commands.add_parser("workbook")
    workbook_parser.add_argument("--merged", required=True)
    workbook_parser.add_argument("--pivots", nargs="*", default=[])
    workbook_parser.add_argument("--output", required=True)
    workbook_parser.set_defaults(handler=workbook)
    report_parser = commands.add_parser("report", help="create an evidence-bound Chinese market insight report")
    report_parser.add_argument("--summary", required=True)
    report_parser.add_argument("--output", required=True)
    report_parser.set_defaults(handler=report)
    args = parser.parse_args()
    try:
        return args.handler(args)
    except (ValueError, FileNotFoundError) as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
