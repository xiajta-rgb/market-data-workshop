#!/usr/bin/env python3
"""Product-layout workflow: source-bound style, category and launch analysis."""
from __future__ import annotations

# Allow direct execution from a categorized subdirectory.
import sys as _sys
from pathlib import Path as _Path
_SCRIPTS_ROOT = _Path(__file__).resolve().parents[1]
if str(_SCRIPTS_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_SCRIPTS_ROOT))

import csv
import json
import re
from pathlib import Path
from typing import Any

from core.approval_contract import load_analysis_approval, validate_approved_sources
from core.foundry_core import now, number, sha256, split_workbook_selector, write_csv


def _text(value: Any) -> str:
    if isinstance(value, (list, tuple, set)):
        return "、".join(item for item in (_text(v) for v in value) if item)
    return str(value or "").strip()


def _launch_date(value: Any) -> str:
    match = re.search(r"(19\d{2}|20\d{2})[-/年.](\d{1,2})(?:[-/月.](\d{1,2}))?", _text(value))
    return f"{match.group(1)}-{int(match.group(2)):02d}-{int(match.group(3) or 1):02d}" if match else ""


def _read_table(raw: str) -> tuple[Path, list[dict[str, Any]], list[str]]:
    path, sheet_name = split_workbook_selector(raw)
    if path.suffix.lower() in {".csv", ".tsv"}:
        delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
        for encoding in ("utf-8-sig", "utf-8", "gb18030"):
            try:
                with path.open("r", encoding=encoding, newline="") as handle:
                    reader = csv.DictReader(handle, delimiter=delimiter)
                    headers = [str(v or "").strip() for v in (reader.fieldnames or []) if str(v or "").strip()]
                    return path, [{k: v for k, v in row.items() if k} for row in reader], headers
            except UnicodeDecodeError:
                continue
        raise ValueError(f"无法读取文本编码：{path}")
    if path.suffix.lower() not in {".xlsx", ".xlsm"}:
        raise ValueError(f"不支持的输入格式：{path.suffix}")
    from openpyxl import load_workbook
    book = load_workbook(path, read_only=True, data_only=True)
    if sheet_name and sheet_name not in book.sheetnames:
        raise ValueError(f"工作表不存在：{sheet_name}；可用：{book.sheetnames}")
    sheet = book[sheet_name] if sheet_name else book.active
    values = list(sheet.iter_rows(values_only=True))
    if not values:
        raise ValueError(f"空工作表：{sheet.title}")
    headers = [str(v or "").strip() for v in values[0] if str(v or "").strip()]
    indexes = [i for i, v in enumerate(values[0]) if str(v or "").strip()]
    rows = [{header: row[i] if i < len(row) else "" for header, i in zip(headers, indexes)} for row in values[1:]]
    return path, rows, headers


def product_layout(args) -> int:
    approval = load_analysis_approval(args.analysis_approval)
    validate_approved_sources(approval)
    input_path, rows, headers = _read_table(args.input)
    required = {"--product-name-field": args.product_name_field, "--category-field": args.category_field, "--metric-field": args.metric_field}
    if args.launch_field:
        required["--launch-field"] = args.launch_field
    missing = [flag for flag, field in required.items() if field not in headers]
    if missing:
        raise ValueError(f"产品布局字段不存在：{', '.join(missing)}；可用字段：{headers}")
    if args.image_field and args.image_field not in headers:
        raise ValueError(f"图片字段不存在：{args.image_field}")
    success_enabled = bool(args.success_field or args.success_values or args.success_aggregation)
    if success_enabled and not (args.success_field and args.success_values and args.success_aggregation):
        raise ValueError("成功率必须同时声明成功字段、成功值与聚合规则")
    if args.success_field and args.success_field not in headers:
        raise ValueError(f"成功判定字段不存在：{args.success_field}")
    successful_values = {item.strip() for item in args.success_values.split(",") if item.strip()} if args.success_values else set()
    styles: dict[str, dict[str, Any]] = {}
    category_records: dict[str, dict[str, Any]] = {}
    total, unclassified = 0.0, 0
    for row in rows:
        name = _text(row.get(args.product_name_field))
        if not name:
            raise ValueError(f"产品名称字段 {args.product_name_field} 存在空值，不能可靠合并款式")
        category, metric = _text(row.get(args.category_field)), number(row.get(args.metric_field))
        total += metric
        date = _launch_date(row.get(args.launch_field)) if args.launch_field else ""
        image = _text(row.get(args.image_field)) if args.image_field else ""
        success_value = _text(row.get(args.success_field)) if args.success_field else ""
        style = styles.setdefault(name, {"name": name, "image": image, "categories": set(), "launch": date, "records": 0, "metric": 0.0, "success_values": []})
        style["records"] += 1; style["metric"] += metric; style["success_values"].append(success_value)
        if image and not style["image"]: style["image"] = image
        if date and (not style["launch"] or date < style["launch"]): style["launch"] = date
        if category:
            style["categories"].add(category)
            bucket = category_records.setdefault(category, {"styles": set(), "records": 0, "metric": 0.0})
            bucket["styles"].add(name); bucket["records"] += 1; bucket["metric"] += metric
        else: unclassified += 1
    products, launches = [], {}
    category_success = {category: {"evaluated": set(), "successful": set()} for category in category_records}
    for style in styles.values():
        values = style["success_values"]; success = None
        if success_enabled and all(values):
            flags = [value in successful_values for value in values]
            success = any(flags) if args.success_aggregation == "any" else all(flags)
        year = style["launch"][:4] if style["launch"] else "未提供上架时间"
        launch = launches.setdefault(year, {"上架年份": year, "款数": 0, args.metric_field: 0.0, "已判定成功款数": 0, "成功款数": 0})
        launch["款数"] += 1; launch[args.metric_field] += style["metric"]
        if success is not None: launch["已判定成功款数"] += 1; launch["成功款数"] += int(success)
        for category in style["categories"]:
            if success is not None:
                category_success[category]["evaluated"].add(style["name"])
                if success: category_success[category]["successful"].add(style["name"])
        products.append({"图片": style["image"], "品名": style["name"], "类目": "、".join(sorted(style["categories"])), "最早上架": style["launch"], "ASIN或记录数": style["records"], args.metric_field: round(style["metric"], 4), "成功状态": "成功" if success is True else "未成功" if success is False else "未判定"})
    category_layout = []
    for category, bucket in category_records.items():
        evaluated, successful = category_success[category]["evaluated"], category_success[category]["successful"]
        category_layout.append({"类目": category, "款数": len(bucket["styles"]), "记录数": bucket["records"], args.metric_field: round(bucket["metric"], 4), f"{args.metric_field}占比": round(bucket["metric"] / total, 6) if total else None, "已判定成功款数": len(evaluated) if success_enabled else None, "成功款数": len(successful) if success_enabled else None, "成功率": round(len(successful) / len(evaluated), 6) if success_enabled and evaluated else None})
    for item in launches.values(): item["成功率"] = round(item["成功款数"] / item["已判定成功款数"], 6) if success_enabled and item["已判定成功款数"] else None
    products.sort(key=lambda item: number(item[args.metric_field]), reverse=True); category_layout.sort(key=lambda item: number(item[args.metric_field]), reverse=True)
    summary = {"schema_version": "product-layout-1.0", "workflow": "product-layout", "generated_at": now(), "source": {"path": str(input_path), "sha256": sha256(input_path), "rows": len(rows)}, "contract": {"style_grain": f"按 {args.product_name_field} 完全相同值合并", "category_field": args.category_field, "launch_field": args.launch_field, "metric_field": args.metric_field, "period_label": args.period_label, "image_field": args.image_field or None, "success": {"status": "configured" if success_enabled else "requires_confirmed_rule", "field": args.success_field or None, "successful_values": sorted(successful_values), "aggregation": args.success_aggregation or None}}, "kpis": {"合并后款数": len(products), "源记录数": len(rows), args.metric_field: round(total, 4), "含类目记录数": len(rows) - unclassified, "类目为空记录数": unclassified}, "category_layout": category_layout, "launch_layout": sorted(launches.values(), key=lambda item: (item["上架年份"] == "未提供上架时间", item["上架年份"])), "products": products, "limitations": ["类目仅使用输入字段；空类目不被虚构归类。", "成功率仅描述已明确声明的字段和值集合。"]}
    output_dir = Path(args.output_dir); output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "product_layout_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    write_csv(output_dir / "product_layout_categories.csv", category_layout, list(category_layout[0]) if category_layout else ["类目"])
    write_csv(output_dir / "product_layout_launch.csv", summary["launch_layout"], list(summary["launch_layout"][0]) if summary["launch_layout"] else ["上架年份"])
    write_csv(output_dir / "product_layout_products.csv", products, list(products[0]) if products else ["品名"])
    print(json.dumps({"ok": True, "summary": str(output_dir / "product_layout_summary.json"), "styles": len(products), "success_status": summary["contract"]["success"]["status"]}, ensure_ascii=False))
    return 0
