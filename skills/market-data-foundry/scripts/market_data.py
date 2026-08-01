#!/usr/bin/env python3
"""Deterministic /merge, /pivot, /ask, and /feishu-schema workflows."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sys
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


FIELD_ALIASES = {
    "asin": "ASIN", "父asin": "父ASIN", "brand": "品牌", "category": "类目",
    "sales": "销量", "月销量": "销量", "revenue": "销售额", "销售额($)": "销售额",
    "月销售额": "销售额", "price": "价格", "价格($)": "价格",
}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_header(name: str) -> str:
    clean = str(name or "").strip()
    return FIELD_ALIASES.get(clean.lower(), clean)


def metric_for_question(metrics: list[str], question: str) -> str | None:
    """Choose an evidence metric from a Chinese question without guessing units.

    A common source column is ``月销售额($)`` while a colleague will naturally ask
    for ``销售额``.  Match the full header first, then a shared market-metric term;
    preserve the first pivot metric only when the question did not name one.
    """
    normalized_question = question.casefold()
    metric_terms = ("销售额", "销量", "成交价", "市场容量", "商品款数", "cr3", "cr5", "hhi")
    requested_years = {int(value) for value in re.findall(r"20\d{2}", question)}
    scored: list[tuple[int, int, int, int, str]] = []
    for index, metric in enumerate(metrics):
        normalized_metric = metric.casefold()
        years = [int(value) for value in re.findall(r"20\d{2}", metric)]
        score = 0
        if normalized_metric and normalized_metric in normalized_question:
            score = 100
        else:
            shared_terms = [term for term in metric_terms if term in normalized_metric and term in normalized_question]
            if shared_terms:
                score = 10 + len(max(shared_terms, key=len))
        # With a multi-year evidence pack, prefer the explicitly requested year;
        # otherwise use the latest period rather than silently answering for the
        # first (oldest) metric in the JSON list.
        year_match = 1 if requested_years and requested_years.intersection(years) else 0
        latest_year = max(years, default=0)
        scored.append((score, year_match, latest_year, -index, metric))
    if not scored:
        return None
    best_score, _, _, _, best_metric = max(scored)
    return best_metric if best_score > 0 else (metrics[0] if len(metrics) == 1 else None)


def metric_for_term(metrics: list[str], term: str) -> str | None:
    """Select a concrete output column for a canonical snapshot metric."""
    exact = next((metric for metric in metrics if metric.casefold() == term.casefold()), None)
    if exact:
        return exact
    candidates = [metric for metric in metrics if term.casefold() in metric.casefold()]
    if not candidates:
        return None
    return max(candidates, key=lambda metric: (max((int(year) for year in re.findall(r"20\d{2}", metric)), default=0), metrics.index(metric)))


def key_value(value: Any) -> str:
    return str(value or "").strip().upper()


def number(value: Any) -> float:
    if value is None or value == "":
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    stripped = re.sub(r"[^0-9.\-]", "", str(value))
    try:
        return float(stripped) if stripped else 0.0
    except ValueError:
        return 0.0


def split_input_selector(raw_path: str) -> tuple[Path, str | None]:
    """Accept `workbook.xlsx::Sheet Name` without making sheet order a contract."""
    path_text, separator, sheet_name = raw_path.rpartition("::")
    if separator and Path(path_text).suffix.lower() in {".xlsx", ".xlsm"}:
        return Path(path_text), sheet_name.strip() or None
    return Path(raw_path), None


def read_rows(path: Path, sheet_name: str | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    suffix = path.suffix.lower()
    if suffix in {".csv", ".tsv"}:
        delimiter = "\t" if suffix == ".tsv" else ","
        last_error = None
        for encoding in ("utf-8-sig", "utf-8", "gb18030"):
            try:
                with path.open("r", encoding=encoding, newline="") as source:
                    reader = csv.DictReader(source, delimiter=delimiter)
                    raw_headers = [canonical_header(x) for x in (reader.fieldnames or [])]
                    headers = [header for header in raw_headers if header]
                    if len(headers) != len(set(headers)):
                        raise ValueError(f"字段别名归一后重名: {headers}")
                    rows = [{canonical_header(k): v for k, v in row.items() if canonical_header(k)} for row in reader]
                    return rows, headers
            except UnicodeDecodeError as error:
                last_error = error
        raise ValueError(f"无法读取文本编码: {last_error}")
    if suffix == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, list) or not all(isinstance(item, dict) for item in payload):
            raise ValueError("JSON 输入必须是对象数组")
        headers = list(dict.fromkeys(canonical_header(k) for item in payload for k in item))
        return [{canonical_header(k): v for k, v in item.items()} for item in payload], headers
    if suffix in {".xlsx", ".xlsm"}:
        try:
            from openpyxl import load_workbook  # type: ignore
        except ImportError as error:
            raise ValueError("读取 xlsx 需要 `pip install -r requirements.txt`") from error
        book = load_workbook(path, read_only=True, data_only=True)
        if sheet_name and sheet_name not in book.sheetnames:
            raise ValueError(f"Excel 不存在工作表 `{sheet_name}`；可用工作表: {book.sheetnames}")
        sheet = book[sheet_name] if sheet_name else book.active
        values = list(sheet.iter_rows(values_only=True))
        if not values:
            raise ValueError("Excel 没有任何数据")
        indexed_headers = [(index, canonical_header(value)) for index, value in enumerate(values[0])]
        indexed_headers = [(index, header) for index, header in indexed_headers if header]
        headers = [header for _, header in indexed_headers]
        if len(headers) != len(set(headers)):
            raise ValueError(f"字段别名归一后重名: {headers}")
        rows = [{header: row[index] if index < len(row) else "" for index, header in indexed_headers} for row in values[1:]]
        return rows, headers
    raise ValueError(f"不支持的输入格式: {suffix}")


def write_csv(path: Path, rows: list[dict[str, Any]], headers: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=headers, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def source_descriptor(path: Path, rows: list[dict[str, Any]], headers: list[str]) -> dict[str, Any]:
    return {"path": str(path), "sha256": sha256(path), "rows": len(rows), "headers": headers}


def duplicate_keys(rows: list[dict[str, Any]], key: str) -> list[str]:
    seen, duplicates = set(), []
    for row in rows:
        value = key_value(row.get(key))
        if not value:
            duplicates.append("<empty>")
        elif value in seen:
            duplicates.append(value)
        else:
            seen.add(value)
    return list(dict.fromkeys(duplicates))


def merge(args: argparse.Namespace) -> int:
    sources = []
    for raw_path in args.inputs:
        path, sheet_name = split_input_selector(raw_path)
        rows, headers = read_rows(path, sheet_name)
        sources.append((path, rows, headers))
    if len(sources) < 2:
        raise ValueError("/merge 至少需要两个输入表")
    if args.mode == "append":
        headers = list(dict.fromkeys(["__source", *[h for _, _, hs in sources for h in hs]]))
        merged = [{"__source": str(path), **row} for path, rows, _ in sources for row in rows]
        report = {"mode": "append", "sources": [source_descriptor(*item) for item in sources], "output_rows": len(merged)}
    else:
        key = canonical_header(args.key)
        primary_path, primary, primary_headers = sources[0]
        primary_duplicates = duplicate_keys(primary, key)
        if primary_duplicates:
            raise ValueError(f"主表 `{key}` 存在重复/空键: {primary_duplicates[:10]}")
        merged = [dict(row) for row in primary]
        headers = list(primary_headers)
        join_reports = []
        for position, (secondary_path, secondary, secondary_headers) in enumerate(sources[1:], start=2):
            duplicates = duplicate_keys(secondary, key)
            if duplicates and args.duplicate_policy == "error":
                raise ValueError(f"输入 {secondary_path} 的 `{key}` 存在重复/空键: {duplicates[:10]}")
            index: dict[str, dict[str, Any]] = {}
            for row in secondary:
                normalized = key_value(row.get(key))
                if normalized and normalized not in index:
                    index[normalized] = row
            additions = []
            for header in secondary_headers:
                if header == key:
                    continue
                output_header = header if header not in headers else f"source{position}__{header}"
                additions.append((header, output_header))
                headers.append(output_header)
            matched = 0
            primary_keys = {key_value(row.get(key)) for row in primary if key_value(row.get(key))}
            for row in merged:
                source_row = index.get(key_value(row.get(key)))
                if source_row:
                    matched += 1
                    for source_header, output_header in additions:
                        row[output_header] = source_row.get(source_header, "")
                else:
                    for _, output_header in additions:
                        row[output_header] = ""
            if matched == 0:
                raise ValueError(f"输入 {secondary_path} 与主表按 `{key}` 零匹配，已阻断")
            join_reports.append({
                "source": str(secondary_path), "matched_rows": matched, "coverage": round(matched / len(primary), 6) if primary else 0,
                "secondary_unmatched_key_sample": list(index.keys() - primary_keys)[:20], "duplicate_key_sample": duplicates[:20],
            })
        report = {"mode": "join", "key": key, "sources": [source_descriptor(*item) for item in sources], "joins": join_reports, "output_rows": len(merged)}
    output = Path(args.output)
    write_csv(output, merged, headers)
    report_path = output.with_name("merge_report.json")
    run_path = output.with_name("run_manifest.json")
    report.update({"generated_at": now(), "output": str(output), "run_id": f"merge-{uuid.uuid4()}"})
    write_json(report_path, report)
    write_json(run_path, {"workflow": "merge", **report})
    print(json.dumps({"ok": True, "output": str(output), "report": str(report_path), "rows": len(merged)}, ensure_ascii=False))
    return 0


def concentration(rows: list[dict[str, Any]], metric: str) -> dict[str, Any]:
    values = sorted((number(row.get(metric)) for row in rows), reverse=True)
    total = sum(values)
    if total <= 0:
        return {"metric": metric, "status": "unknown", "reason": "非正数总量"}
    share = lambda n: round(sum(values[:n]) / total * 100, 4)
    hhi = round(sum((value / total) ** 2 for value in values) * 10000, 4)
    return {"metric": metric, "total": total, "CR3": share(3), "CR5": share(5), "CR10": share(10), "HHI": hhi}


def pivot(args: argparse.Namespace) -> int:
    input_path, sheet_name = split_input_selector(args.input)
    rows, headers = read_rows(input_path, sheet_name)
    dimensions = [canonical_header(item) for item in args.rows.split(",") if item.strip()]
    metrics = [canonical_header(item) for item in args.metrics.split(",") if item.strip()]
    if not dimensions or len(dimensions) > 3:
        raise ValueError("/pivot 必须指定 1–3 个 --rows 维度")
    missing = [field for field in [*dimensions, *metrics] if field not in headers]
    if missing:
        raise ValueError(f"输入表缺少字段: {missing}; 可用字段: {headers}")
    groups: dict[tuple[str, ...], dict[str, Any]] = {}
    for row in rows:
        group_key = tuple(str(row.get(dim, "") or "未设置").strip() for dim in dimensions)
        target = groups.setdefault(group_key, {**dict(zip(dimensions, group_key)), "商品款数": 0, **{metric: 0.0 for metric in metrics}})
        target["商品款数"] += 1
        for metric in metrics:
            target[metric] += number(row.get(metric))
    result = list(groups.values())
    if "销量" in metrics and "销售额" in metrics:
        for row in result:
            row["平均成交价"] = round(row["销售额"] / row["销量"], 4) if row["销量"] else None
    sort_metric = canonical_header(args.sort_by or metrics[0])
    result.sort(key=lambda row: number(row.get(sort_metric)), reverse=not args.ascending)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    pivot_path = output_dir / "pivot.csv"
    price_header = ["平均成交价"] if result and "平均成交价" in result[0] else []
    output_headers = [*dimensions, "商品款数", *metrics, *price_header]
    write_csv(pivot_path, result, output_headers)
    run_id = f"pivot-{uuid.uuid4()}"
    summary = {
        "run_id": run_id, "generated_at": now(), "workflow": "pivot", "source": source_descriptor(input_path, rows, headers),
        "dimensions": dimensions, "metrics": metrics, "sort": {"metric": sort_metric, "ascending": bool(args.ascending)},
        "row_count": len(rows), "group_count": len(result), "results": result,
        "concentration": [concentration(result, metric) for metric in metrics],
        "limitations": ["汇总基于提供的输入行；未证明全市场覆盖。", "未从横截面聚合推断因果关系。"],
    }
    write_json(output_dir / "analysis_summary.json", summary)
    write_json(output_dir / "run_manifest.json", {k: summary[k] for k in ("run_id", "generated_at", "workflow", "source", "dimensions", "metrics", "row_count", "group_count")})
    print(json.dumps({"ok": True, "output": str(pivot_path), "summary": str(output_dir / "analysis_summary.json"), "groups": len(result)}, ensure_ascii=False))
    return 0


def ask(args: argparse.Namespace) -> int:
    summary = json.loads(Path(args.summary).read_text(encoding="utf-8"))
    if args.pivot:
        pivots = summary.get("pivots", [])
        selected = None
        if args.pivot.isdigit():
            index = int(args.pivot) - 1
            selected = pivots[index] if 0 <= index < len(pivots) else None
        else:
            selected = next((item for item in pivots if args.pivot in ",".join(item.get("dimensions", []))), None)
        if not selected:
            return_error = {"status": "unknown", "reason": f"未找到透视 `{args.pivot}`", "available_pivots": [item.get("dimensions", []) for item in pivots]}
            print(json.dumps(return_error, ensure_ascii=False, indent=2))
            return 2
        summary = {**summary, "dimensions": selected.get("dimensions", []), "results": selected.get("results", [])}
    question = args.question.strip()
    metrics = summary.get("metrics", [])
    metric = metric_for_question(metrics, question)
    answer: dict[str, Any] = {"question": question, "evidence_run_id": summary.get("run_id"), "scope": {"dimensions": summary.get("dimensions"), "source": summary.get("source", {}).get("path")}}
    if not metric:
        answer.update({"status": "unknown", "reason": "证据包没有可回答的指标"})
    elif "集中" in question.upper() or "CR" in question.upper() or "HHI" in question.upper():
        result = next((item for item in summary.get("concentration", []) if item.get("metric") == metric), None)
        answer.update({"status": "ok" if result and result.get("status") != "unknown" else "unknown", "metric": metric, "answer": result})
    elif any(token in question.lower() for token in ("前", "top", "最高", "排名")):
        match = re.search(r"(?:前|top\s*)(\d+)", question.lower())
        limit = int(match.group(1)) if match else 5
        rows = sorted(summary.get("results", []), key=lambda row: number(row.get(metric)), reverse=True)[:limit]
        answer.update({"status": "ok", "metric": metric, "grouping": summary.get("dimensions"), "answer": rows})
    elif any(token in question for token in ("概览", "总", "多少", "规模")):
        total = sum(number(row.get(metric)) for row in summary.get("results", []))
        answer.update({"status": "ok", "metric": metric, "aggregation": "sum", "answer": total})
    else:
        answer.update({"status": "unknown", "reason": "当前确定性问答仅支持概览、Top N 和集中度；请明确指标与聚合。", "available_metrics": metrics})
    answer["limitations"] = summary.get("limitations", [])
    print(json.dumps(answer, ensure_ascii=False, indent=2))
    return 0 if answer["status"] == "ok" else 2


def fields(*items: tuple[str, str, dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"name": name, "type": kind, **extra} for name, kind, extra in items]


FEISHU_SCHEMA = {
    "base_name": "市场类目分析数据基建",
    "time_zone": "Asia/Shanghai",
    "tables": [
        {"name": "T1 类目主表", "fields": fields(
            ("类目ID", "text", {}), ("类目名称", "text", {}), ("类目中文名", "text", {}), ("站点", "text", {}), ("类目层级", "text", {}),
            ("市场容量（万元）", "number", {"style": {"type": "plain", "precision": 2, "thousands_separator": True}}),
            ("类目链接", "text", {"style": {"type": "url"}}), ("类目标签", "text", {}),
            ("状态", "select", {"multiple": False, "options": [{"name": "启用"}, {"name": "停用"}]}),
            ("创建时间", "created_at", {}), ("更新时间", "updated_at", {}),
        )},
        {"name": "T2 类目分析批次表", "fields": fields(
            ("分析批次ID", "text", {}), ("关联类目", "link", {"link_table": "T1 类目主表", "bidirectional": True, "bidirectional_link_field_name": "分析批次"}),
            ("研发组", "select", {"multiple": False, "options": [{"name": "未分组"}]}), ("归属年度", "number", {"style": {"type": "plain", "precision": 0}}), ("分析周期", "text", {}), ("分析目的", "text", {}),
            ("状态", "select", {"multiple": False, "options": [{"name": "草稿"}, {"name": "处理中"}, {"name": "待复核"}, {"name": "有效"}, {"name": "归档"}, {"name": "失败"}]}), ("负责人", "user", {"multiple": True}),
            ("产出文件", "attachment", {"description": "首次上传快照：完整市场分析 XLSX（含合并明细、透视表与数据洞察）。"}), ("在线工作簿", "text", {"style": {"type": "url"}, "description": "飞书在线电子表格链接；可实时编辑。"}), ("报告文档", "text", {"style": {"type": "url"}}), ("指标快照", "text", {}),
            ("创建时间", "created_at", {}), ("更新时间", "updated_at", {}),
        )},
    ],
}


def feishu_schema(args: argparse.Namespace) -> int:
    payload: Any = FEISHU_SCHEMA
    if args.table:
        table = next((item for item in FEISHU_SCHEMA["tables"] if item["name"] == args.table), None)
        if not table:
            raise ValueError(f"未知的 Base 表: {args.table}")
        payload = table["fields"]
    output = Path(args.output) if args.output else None
    if output:
        write_json(output, payload)
    print(json.dumps({"ok": True, "schema": payload, "output": str(output) if output else None}, ensure_ascii=False, indent=2))
    return 0


def feishu(args: argparse.Namespace) -> int:
    """Create a write-ready, but non-executing, two-table publication plan."""
    summary_path = Path(args.summary)
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    results = summary.get("results", [])
    total = lambda field: round(sum(number(row.get(field)) for row in results), 4)
    category_id, group, batch_no = args.category_id.strip(), args.rd_group.strip(), args.batch_no.strip()
    workbook_file = Path(args.workbook_file).expanduser()
    if not all((category_id, group, batch_no)):
        raise ValueError("/feishu 需要 category-id、rd-group 与 batch-no")
    if workbook_file.suffix.lower() not in {".xlsx", ".xlsm"}:
        raise ValueError("/feishu 只接受 --workbook-file 的 .xlsx 或 .xlsm 完整分析工作簿")
    if not workbook_file.is_file():
        raise FileNotFoundError(f"找不到 --workbook-file: {workbook_file}")
    online_workbook = args.online_workbook_url.strip()
    if not (online_workbook.startswith("https://") and "/sheets/" in online_workbook):
        raise ValueError("/feishu 需要有效的 --online-workbook-url 飞书电子表格链接")
    source_metrics = summary.get("metrics", [])
    unit_metric = metric_for_term(source_metrics, "销量")
    revenue_metric = metric_for_term(source_metrics, "销售额")
    metrics = {
        "销量": total(unit_metric) if unit_metric else None,
        "销售额": total(revenue_metric) if revenue_metric else None, "商品款数": total("商品款数"),
        "活跃品牌数": len({str(row.get("品牌")) for row in results if row.get("品牌") not in (None, "")}),
    }
    metrics["平均成交价"] = round(metrics["销售额"] / metrics["销量"], 4) if metrics["销量"] and metrics["销售额"] is not None else None
    concentration_map = {item.get("metric"): item for item in summary.get("concentration", [])}
    sales_concentration = concentration_map.get(revenue_metric or unit_metric, {})
    metrics["CR3"] = sales_concentration.get("CR3") / 100 if sales_concentration.get("CR3") is not None else None
    metrics["HHI"] = sales_concentration.get("HHI")
    status = args.status
    snapshot = {
        "evidence_run_id": summary.get("run_id"), "metrics": metrics,
        "metric_sources": {"销量": unit_metric, "销售额": revenue_metric},
        "limitations": summary.get("limitations", []),
        "source_sha256": summary.get("source", {}).get("sha256"),
    }
    report_document = args.report_url.strip()
    plan = {
        "schema_version": "3.0", "generated_at": now(), "source_summary": str(summary_path), "source_run_id": summary.get("run_id"),
        "publication_gate": {"status": status, "requires_readback": True, "raw_rows_in_base": False, "single_xlsx_attachment": True},
        "T1": {"key": category_id, "fields": {"类目ID": category_id, "类目名称": args.category_name, "状态": "启用"}},
        "T2": {"key": f"{category_id}::{group}::{batch_no}", "fields": {
            "分析批次ID": f"{category_id}::{group}::{batch_no}", "研发组": group, "归属年度": args.year,
            "分析周期": args.period, "分析目的": args.purpose, "状态": status,
            "在线工作簿": online_workbook, "报告文档": report_document, "指标快照": json.dumps(snapshot, ensure_ascii=False),
        }},
        "attachments": {"T2.产出文件": [str(workbook_file)]},
        "view": {"name": "类目分析频次", "table": "T2 类目分析批次表", "group_by": ["关联类目", "研发组"], "sort_by": [{"field": "更新时间", "desc": True}]},
        "write_sequence": ["read T1/T2 fields", "upsert T1 and read back", "resolve T1 record_id", "upsert T2 with T1 link", "upload exactly one workbook through +record-upload-attachment", "read back T2 attachment", "create or refresh 类目分析频次 view"],
    }
    output = Path(args.output)
    write_json(output, plan)
    print(json.dumps({"ok": True, "output": str(output), "batch_key": plan["T2"]["key"], "status": status}, ensure_ascii=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    command = parser.add_subparsers(dest="command", required=True)
    merge_parser = command.add_parser("merge", help="/merge: join or append data tables")
    merge_parser.add_argument("inputs", nargs="+")
    merge_parser.add_argument("--key", default="ASIN")
    merge_parser.add_argument("--mode", choices=("join", "append"), default="join")
    merge_parser.add_argument("--duplicate-policy", choices=("error", "first"), default="error")
    merge_parser.add_argument("--output", required=True)
    merge_parser.set_defaults(handler=merge)
    pivot_parser = command.add_parser("pivot", help="/pivot: generate a governed category pivot")
    pivot_parser.add_argument("input")
    pivot_parser.add_argument("--rows", required=True)
    pivot_parser.add_argument("--metrics", default="销量,销售额")
    pivot_parser.add_argument("--sort-by")
    pivot_parser.add_argument("--ascending", action="store_true")
    pivot_parser.add_argument("--output-dir", required=True)
    pivot_parser.set_defaults(handler=pivot)
    ask_parser = command.add_parser("ask", help="/ask: evidence-bound question answering")
    ask_parser.add_argument("summary")
    ask_parser.add_argument("--question", required=True)
    ask_parser.add_argument("--pivot", default="", help="select a pivot by 1-based index or dimension name when the evidence pack contains multiple pivots")
    ask_parser.set_defaults(handler=ask)
    schema_parser = command.add_parser("feishu-schema", help="/feishu: emit the Base deployment schema")
    schema_parser.add_argument("--output")
    schema_parser.add_argument("--table", help="emit one table's fields as a JSON array")
    schema_parser.set_defaults(handler=feishu_schema)
    feishu_parser = command.add_parser("feishu", help="/feishu: create a validated Base publication plan")
    feishu_parser.add_argument("--summary", required=True)
    feishu_parser.add_argument("--category-id", required=True)
    feishu_parser.add_argument("--category-name", required=True)
    feishu_parser.add_argument("--rd-group", required=True)
    feishu_parser.add_argument("--batch-no", required=True)
    feishu_parser.add_argument("--year", type=int, required=True)
    feishu_parser.add_argument("--period-type", choices=("年度", "季度", "月度", "自定义"), default="年度")
    feishu_parser.add_argument("--period", default="")
    feishu_parser.add_argument("--purpose", default="市场类目分析")
    feishu_parser.add_argument("--workbook-file", required=True, help="the sole T2 attachment: a complete .xlsx/.xlsm market-analysis workbook")
    feishu_parser.add_argument("--online-workbook-url", required=True, help="editable Feishu Sheets URL for the same analysis workbook")
    feishu_parser.add_argument("--report-url", default="", help="Feishu report document URL")
    feishu_parser.add_argument("--status", choices=("草稿", "处理中", "待复核", "有效", "归档", "失败"), default="待复核")
    feishu_parser.add_argument("--output", required=True)
    feishu_parser.set_defaults(handler=feishu)
    args = parser.parse_args()
    try:
        return args.handler(args)
    except (ValueError, FileNotFoundError, json.JSONDecodeError) as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
