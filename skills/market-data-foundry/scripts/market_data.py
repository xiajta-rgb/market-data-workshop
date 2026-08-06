#!/usr/bin/env python3
"""Deterministic /merge, /pivot, /ask, and /feishu-schema workflows."""
from __future__ import annotations

import argparse
import csv
import itertools
import json
import re
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from approval_contract import approved_pivot, load_analysis_approval, validate_approved_sources
from artifact_review import reviewed_artifact_state
from business_practices import DEFAULT_LEDGER, active_practices
from foundry_core import concentration_metrics, normalized_key, now, number, sha256, split_workbook_selector, stable_json_hash, write_csv, write_json


FIELD_ALIASES = {
    "asin": "ASIN", "父asin": "父ASIN", "brand": "品牌", "category": "类目",
    "小类目": "小类目", "子类目": "小类目", "subcategory": "小类目", "sub category": "小类目",
    "sales": "销量", "月销量": "销量", "revenue": "销售额", "销售额($)": "销售额",
    "月销售额": "销售额", "price": "价格", "价格($)": "价格",
}


def canonical_header(name: str) -> str:
    clean = str(name or "").strip()
    return FIELD_ALIASES.get(clean.lower(), clean)


def metric_for_question(metrics: list[str], question: str) -> str | None:
    """Choose an evidence metric without silently choosing a historical year."""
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
        year_match = 1 if requested_years and requested_years.intersection(years) else 0
        latest_year = max(years, default=0)
        scored.append((score, year_match, latest_year, -index, metric))
    if not scored:
        return None
    named = [item for item in scored if item[0] > 0]
    years_in_named = {year for _, _, _, _, metric in named for year in re.findall(r"20\d{2}", metric)}
    if len(years_in_named) > 1:
        if not requested_years:
            return None
        matching_year = [item for item in named if item[1]]
        if not matching_year:
            return None
        return max(matching_year)[-1]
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


def source_descriptor(path: Path, rows: list[dict[str, Any]], headers: list[str], sheet_name: str | None = None) -> dict[str, Any]:
    descriptor = {"path": str(path), "sha256": sha256(path), "rows": len(rows), "headers": headers}
    if sheet_name:
        descriptor["sheet_name"] = sheet_name
    return descriptor


def duplicate_keys(rows: list[dict[str, Any]], key: str) -> list[str]:
    seen, duplicates = set(), []
    for row in rows:
        value = normalized_key(row.get(key))
        if not value:
            duplicates.append("<empty>")
        elif value in seen:
            duplicates.append(value)
        else:
            seen.add(value)
    return list(dict.fromkeys(duplicates))


def metric_headers(headers: list[str], rows: list[dict[str, Any]]) -> list[str]:
    named = [header for header in headers if any(token in header.casefold() for token in ("销量", "销售额", "revenue", "sales", "gmv", "price", "价格", "评分"))]
    return list(dict.fromkeys(named))


def dimension_candidates(headers: list[str], rows: list[dict[str, Any]], metrics: list[str], key: str) -> list[dict[str, Any]]:
    candidates = []
    excluded = {key, *metrics}
    for header in headers:
        if header in excluded or any(token in header.casefold() for token in ("链接", "url", "image", "图片", "详情", "asin", "sku")):
            continue
        values = {str(row.get(header, "") or "").strip() for row in rows}
        values.discard("")
        if not values or len(values) > min(50, max(8, len(rows) // 2)):
            continue
        role = "业务拆解" if any(token in header.casefold() for token in ("类目", "品牌", "面料", "material", "设计", "design", "风格", "style", "场景", "颜色", "color", "版型", "fit")) else "候选业务维度"
        candidates.append({"field": header, "distinct_values": len(values), "role": role})
    return candidates


def season_signal(headers: list[str], rows: list[dict[str, Any]]) -> dict[str, Any]:
    fields = [header for header in headers if any(token in header.casefold() for token in ("季节", "season"))]
    values = {str(row.get(field, "") or "").strip().casefold() for field in fields for row in rows}
    values.discard("")
    winter = any("冬" in value or "winter" in value for value in values)
    summer = any("夏" in value or "summer" in value for value in values)
    if winter and not summer:
        return {"state": "winter", "fields": fields, "value_sample": sorted(values)[:12]}
    if summer and not winter:
        return {"state": "summer", "fields": fields, "value_sample": sorted(values)[:12]}
    return {"state": "ambiguous" if fields else "unknown", "fields": fields, "value_sample": sorted(values)[:12]}


def period_confirmation_proposal(signals: list[dict[str, Any]]) -> dict[str, Any]:
    states = {item["state"] for item in signals}
    if states == {"summer"}:
        seasonal_months, basis = [6, 7, 8], "产品季节字段识别为夏季"
    elif states == {"winter"}:
        seasonal_months, basis = [11, 12, 1], "产品季节字段识别为冬季"
    else:
        seasonal_months, basis = None, "产品季节字段缺失、混合或无法可靠判定"
    return {
        "status": "proposed" if seasonal_months else "requires_user_input",
        "recommended": {
            "include_full_year": True,
            "include_seasonal": True,
            "seasonal_months": seasonal_months,
            "annual_year_rule": "previous_two_complete_calendar_years",
        },
        "basis": basis,
        "rule": "夏季默认 06-07-08；冬季默认 11-12-01；全年默认前两个完整自然年 01-12。用户可在确认时调整。",
    }


def validate_period_confirmation(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("必须确认销量/销售额统计区间：period_confirmation")
    if value.get("mode") == "rolling_30_days":
        label = str(value.get("label") or "").strip()
        if label != "近30天":
            raise ValueError("近30天口径必须使用 label=近30天")
        return {"mode": "rolling_30_days", "label": "近30天", "basis": str(value.get("basis") or "用户确认的近30天竞品快照").strip()}
    full, seasonal = value.get("include_full_year"), value.get("include_seasonal")
    if not isinstance(full, bool) or not isinstance(seasonal, bool) or not (full or seasonal):
        raise ValueError("period_confirmation 必须选择全年、旺季，或两者均选")
    months = value.get("seasonal_months")
    if seasonal and (not isinstance(months, list) or not 1 <= len(months) <= 4 or len(set(months)) != len(months) or any(not isinstance(month, int) or month not in range(1, 13) for month in months)):
        raise ValueError("旺季确认必须提供 1–4 个按业务顺序排列的不重复自然月")
    if not seasonal:
        months = []
    if full and value.get("annual_year_rule") != "previous_two_complete_calendar_years":
        raise ValueError("全年确认必须使用 annual_year_rule=previous_two_complete_calendar_years")
    return {"include_full_year": full, "include_seasonal": seasonal, "seasonal_months": months, "annual_year_rule": value.get("annual_year_rule") if full else ""}


def analysis_plan(args: argparse.Namespace) -> int:
    if not 1 <= len(args.inputs) <= 2:
        raise ValueError("analysis-plan 仅接受一张直接分析表，或两张待合并的基础/销售表")
    sources = []
    season_signals = []
    key = canonical_header(args.key)
    for raw_path in args.inputs:
        path, sheet_name = split_workbook_selector(raw_path)
        rows, headers = read_rows(path, sheet_name)
        if not rows:
            raise ValueError(f"源表为空：{path}")
        source_metrics = metric_headers(headers, rows)
        # A narrative cover or conclusion sheet can be a non-empty worksheet, but it is
        # never a valid analysis input.  Do not emit an approval-looking plan for it.
        # Requiring both the declared join key and at least one measurable field makes
        # workbook selection errors visible before any approval, pivot, or Base write.
        # For structured CSV/JSON inputs, a caller can intentionally choose a
        # different business key later in the workflow.  The unsafe ambiguity is
        # specific to a workbook with no explicitly selected worksheet: its active
        # sheet may be a cover page rather than the table the user supplied.
        unsafe_implicit_workbook = path.suffix.lower() in {".xlsx", ".xlsm"} and not sheet_name
        if unsafe_implicit_workbook and (key not in headers or not source_metrics):
            location = f"{path}::{sheet_name}" if sheet_name else str(path)
            missing = []
            if key not in headers:
                missing.append(f"连接键 {key}")
            if not source_metrics:
                missing.append("可计算指标字段")
            raise ValueError(
                f"工作表不是可分析明细源：{location}；缺少{'、'.join(missing)}。"
                "请显式选择包含真实字段行的工作表后重试。"
            )
        sources.append({**source_descriptor(path, rows, headers, sheet_name), "key_present": True, "metric_headers": source_metrics})
        season_signals.append(season_signal(headers, rows))
    if len(sources) == 2 and not all(source["key_present"] for source in sources):
        raise ValueError(f"两表规划要求两张源表都包含明确连接键 `{key}`")
    if len(sources) == 1:
        intake = {"mode": "direct", "analysis_source": sources[0]["path"], "merge_required": False}
        plan_rows, plan_headers = read_rows(Path(sources[0]["path"]), sources[0].get("sheet_name"))
    else:
        metric_counts = [len(source["metric_headers"]) for source in sources]
        if metric_counts[0] == metric_counts[1]:
            roles = ["待用户确认", "待用户确认"]
            role_state = "ambiguous"
        else:
            performance_index = 0 if metric_counts[0] > metric_counts[1] else 1
            roles = ["销售销量表" if index == performance_index else "基础信息表" for index in range(2)]
            role_state = "recommended"
        intake = {"mode": "merge", "merge_required": True, "join_key": key, "source_roles": roles, "role_state": role_state, "primary_source": sources[0]["path"]}
        plan_rows, plan_headers = read_rows(Path(sources[0]["path"]), sources[0].get("sheet_name"))
        plan_headers = list(dict.fromkeys(header for source in sources for header in source["headers"]))
    metrics = list(dict.fromkeys(header for source in sources for header in source["metric_headers"]))
    dimensions = dimension_candidates(plan_headers, plan_rows, metrics, key)
    fields = [item["field"] for item in dimensions]
    recommendations: list[dict[str, Any]] = []
    for index, field in enumerate(fields[:8], start=1):
        recommendations.append({"id": f"B{index}", "kind": "business_breakdown", "rows": [field], "metrics": metrics, "purpose": "按业务维度拆解基础指标"})
    for index, pair in enumerate(itertools.combinations(fields[:5], 2), start=1):
        recommendations.append({"id": f"X{index}", "kind": "cross_analysis", "rows": list(pair), "metrics": metrics, "purpose": "检验两个业务维度的结构性交叉"})
    for index, field in enumerate(fields[:5], start=1):
        recommendations.append({"id": f"L1-{index}", "kind": "level_1_composite", "rows": [field], "metrics": [*metrics, "商品款数"], "purpose": "一级维度与基础/派生指标组合"})
    for index, pair in enumerate(itertools.combinations(fields[:4], 2), start=1):
        recommendations.append({"id": f"L2-{index}", "kind": "level_2_composite", "rows": list(pair), "metrics": [*metrics, "商品款数"], "purpose": "一级业务维度下的二级复合拆解"})
    practices = active_practices(DEFAULT_LEDGER, "analysis-planning")
    plan = {"schema_version": "analysis-plan-1.2", "generated_at": now(), "state": "awaiting_user_confirmation", "sources": sources, "intake": intake, "key": key, "metrics": metrics, "candidate_dimensions": dimensions, "recommended_pivots": recommendations, "period_confirmation": period_confirmation_proposal(season_signals), "active_practices": [{"practice_id": item["practice_id"], "practice": item.get("practice"), "approval_id": item.get("approval_id", "legacy-adopted")} for item in practices], "confirmation_contract": {"require_selected_pivot_ids": True, "require_period_confirmation": True, "require_reviewer": True, "require_approval_id": True, "no_merge_or_pivot_before_approval": True}}
    plan["plan_hash"] = stable_json_hash(plan)
    write_json(Path(args.output), plan)
    print(json.dumps({"ok": True, "output": args.output, "plan_hash": plan["plan_hash"], "source_count": len(sources), "recommendation_count": len(recommendations), "state": plan["state"]}, ensure_ascii=False))
    return 0


def analysis_approve(args: argparse.Namespace) -> int:
    plan_path, decision_path = Path(args.plan), Path(args.decision)
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    unsigned = {key: value for key, value in plan.items() if key != "plan_hash"}
    if plan.get("state") != "awaiting_user_confirmation" or stable_json_hash(unsigned) != plan.get("plan_hash"):
        raise ValueError("分析规划无效或已变更；请重新生成后再确认")
    decision = json.loads(decision_path.read_text(encoding="utf-8"))
    if decision.get("plan_hash") != plan["plan_hash"] or not str(decision.get("reviewer") or "").strip() or not str(decision.get("approval_id") or "").strip():
        raise ValueError("确认文件必须包含匹配的 plan_hash、reviewer 与 approval_id")
    allowed = {item["id"] for item in plan["recommended_pivots"]}
    selected = [str(item).strip() for item in decision.get("selected_pivot_ids", [])]
    if not selected or len(selected) != len(set(selected)) or not set(selected).issubset(allowed):
        raise ValueError("selected_pivot_ids 必须为规划内、不重复且至少一个的透视项")
    period_confirmation = validate_period_confirmation(decision.get("period_confirmation"))
    for source in plan["sources"]:
        path = Path(source["path"])
        if not path.is_file() or sha256(path) != source["sha256"]:
            raise ValueError(f"源数据已变化：{path}；请重新规划并确认")
    approval = {"schema_version": "analysis-approval-1.0", "approved_at": now(), "plan_path": str(plan_path), "plan_hash": plan["plan_hash"], "source_hashes": {source["path"]: source["sha256"] for source in plan["sources"]}, "intake": plan["intake"], "selected_pivot_ids": selected, "selected_pivots": [item for item in plan["recommended_pivots"] if item["id"] in selected], "period_confirmation": period_confirmation, "reviewer": decision["reviewer"].strip(), "approval_id": decision["approval_id"].strip(), "notes": str(decision.get("notes") or "").strip()}
    approval["approval_hash"] = stable_json_hash(approval)
    write_json(Path(args.output), approval)
    print(json.dumps({"ok": True, "output": args.output, "approval_hash": approval["approval_hash"], "selected_count": len(selected)}, ensure_ascii=False))
    return 0


def merge(args: argparse.Namespace) -> int:
    approval = load_analysis_approval(args.analysis_approval)
    validate_approved_sources(approval)
    if approval.get("intake", {}).get("mode") != "merge":
        raise ValueError("此合并未获得两表合并分析规划的用户确认")
    if canonical_header(args.key) != approval.get("intake", {}).get("join_key"):
        raise ValueError("合并键与用户确认的分析规划不一致")
    sources = []
    for raw_path in args.inputs:
        path, sheet_name = split_workbook_selector(raw_path)
        rows, headers = read_rows(path, sheet_name)
        rows = [row for row in rows if any(str(value or "").strip() for value in row.values())]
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
                normalized = normalized_key(row.get(key))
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
            primary_keys = {normalized_key(row.get(key)) for row in primary if normalized_key(row.get(key))}
            for row in merged:
                source_row = index.get(normalized_key(row.get(key)))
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


def pivot(args: argparse.Namespace) -> int:
    input_path, sheet_name = split_workbook_selector(args.input)
    rows, headers = read_rows(input_path, sheet_name)
    dimensions = [canonical_header(item) for item in args.rows.split(",") if item.strip()]
    metrics = [canonical_header(item) for item in args.metrics.split(",") if item.strip()]
    approval = load_analysis_approval(args.analysis_approval)
    validate_approved_sources(approval)
    if not approved_pivot(approval, dimensions, metrics):
        raise ValueError("该透视维度/指标组合未在用户确认的分析规划中；请先更新规划并确认")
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
        "run_id": run_id, "generated_at": now(), "workflow": "pivot", "source": source_descriptor(input_path, rows, headers, sheet_name),
        "dimensions": dimensions, "metrics": metrics, "sort": {"metric": sort_metric, "ascending": bool(args.ascending)},
        "row_count": len(rows), "group_count": len(result), "results": result,
        "concentration": [concentration_metrics(result, metric) for metric in metrics],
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


ACTIVE_RD_GROUPS = ("男休闲", "女优先", "男运动", "女运动", "登山组")
# Retained in the schema solely to preserve historical records during migration.
RD_GROUPS = (*ACTIVE_RD_GROUPS, "未分组")
PUBLICATION_STATUSES = ("草稿", "处理中", "待复核")
PERIOD_TYPES = ("年度", "季度", "月度", "自定义")
SUBCATEGORY_FIELD = "小类目"
AUTO_NUMBER_RULES = [
    {"type": "text", "text": "MDF-"},
    {"type": "created_time", "date_format": "yyyyMM"},
    {"type": "text", "text": "-"},
    {"type": "incremental_number", "length": 4},
]


FEISHU_SCHEMA = {
    "base_name": "市场类目分析数据基建",
    "time_zone": "Asia/Shanghai",
    "tables": [
        {"name": "T1 类目主表", "fields": fields(
            ("编号", "auto_number", {"style": {"rules": AUTO_NUMBER_RULES}}),
            ("外部类目ID", "text", {"description": "平台或来源提供的稳定类目 ID；不是 Base 的人工编号。"}),
            ("类目名称", "text", {}), ("类目中文名", "text", {}), ("站点", "text", {}), ("类目层级", "text", {}),
            ("市场容量（万元）", "number", {"style": {"type": "plain", "precision": 2, "thousands_separator": True}}),
            ("类目链接", "text", {"style": {"type": "url"}}), ("类目标签", "text", {}),
            ("状态", "select", {"multiple": False, "options": [{"name": "启用"}, {"name": "停用"}]}),
            ("创建时间", "created_at", {}), ("更新时间", "updated_at", {}),
        )},
        {"name": "T2 类目分析批次表", "fields": fields(
            ("编号", "auto_number", {"style": {"rules": AUTO_NUMBER_RULES}}),
            ("关联类目", "link", {"link_table": "T1 类目主表", "bidirectional": True, "bidirectional_link_field_name": "分析批次", "description": "可关联一个或多个已识别的小类目；T1 的“分析批次”反向显示同一批次。"}),
            ("研发组", "select", {"multiple": False, "options": [{"name": name} for name in RD_GROUPS], "description": "标准研发组字典；未分组仅用于尚未完成归属迁移的历史记录。"}),
            ("批次号", "text", {"description": "业务批次后缀，例如 US-SHORTS-20260210-01。"}),
            ("完成时间", "datetime", {"style": {"format": "yyyy-MM-dd HH:mm"}, "default_value": {"$slot": "record_created_time"}, "description": "新建记录默认等于创建时间；完成后可按实际完成时刻调整。"}),
            ("归属年度", "formula", {"expression": "IF(ISBLANK([完成时间]), \"\", YEAR([完成时间]))", "description": "由完成时间自动提取，禁止手工填写。"}),
            ("分析批次ID", "formula", {"expression": "IF(OR(ISBLANK([研发组]), ISBLANK([批次号])), \"\", [研发组] & \"::\" & [批次号])", "description": "由研发组和批次号自动生成的批次键；关联类目可为多个，不参与该批次的唯一性。"}),
            ("分析周期类型", "select", {"multiple": False, "options": [{"name": name} for name in PERIOD_TYPES], "description": "分析时间口径；必须与证据包和报告一致。"}),
            ("分析周期", "text", {"description": "例如 2025 全年、2025 旺季(11-12-01) 或 近30天截至 2026-08-01。"}), ("分析目的", "text", {}),
            ("状态", "select", {"multiple": False, "options": [{"name": "草稿"}, {"name": "处理中"}, {"name": "待复核"}, {"name": "有效"}, {"name": "归档"}, {"name": "失败"}]}), ("负责人", "user", {"multiple": True}),
            ("产出文件", "attachment", {"description": "唯一附件：完整市场分析 XLSX/XLSM，含源数据、合并明细、透视分析与数据洞察；每批次仅保留一份。"}), ("在线工作簿", "text", {"style": {"type": "url"}, "description": "唯一可编辑飞书工作簿链接，含合并明细、指标总览和原生透视。"}), ("报告文档", "text", {"style": {"type": "url"}, "description": "唯一飞书云文档的链接；用于组件化决策简报。"}), ("指标快照", "text", {}),
            ("创建时间", "created_at", {}), ("更新时间", "updated_at", {}),
        )},
    ],
}


def normal_category_name(value: Any) -> str:
    """Normalize a source category label without inventing a category identity."""
    return re.sub(r"\s+", " ", str(value or "").strip())


def detected_subcategories(summary: dict[str, Any]) -> list[dict[str, str]]:
    """Read unique source subcategories from the evidence source named by a summary.

    The summary hash is checked before a publication plan is produced.  This
    makes category identification reproducible and prevents a later-edited
    workbook from silently changing the T1/T2 links.
    """
    source = summary.get("source", {})
    raw_path = str(source.get("path") or "").strip()
    if not raw_path:
        raise ValueError("分析摘要缺少 source.path，无法识别本批次的小类目")
    input_path, selector = split_workbook_selector(raw_path)
    if not input_path.is_file():
        raise FileNotFoundError(f"分析摘要引用的源文件不存在: {input_path}")
    expected_hash = str(source.get("sha256") or "").strip()
    if expected_hash and sha256(input_path) != expected_hash:
        raise ValueError("分析摘要的源文件哈希已变化；请重新运行透视后再发布，避免类目关联漂移")
    rows, headers = read_rows(input_path, selector or source.get("sheet_name"))
    if SUBCATEGORY_FIELD not in headers:
        raise ValueError(f"源数据不含 `{SUBCATEGORY_FIELD}`，无法自动识别多小类目；请补齐该列后重新生成分析摘要")
    seen: set[str] = set()
    categories: list[dict[str, str]] = []
    for row in rows:
        name = normal_category_name(row.get(SUBCATEGORY_FIELD))
        normalized = name.casefold()
        if not name or normalized in {"未设置", "unknown", "none", "nan", "n/a"} or normalized in seen:
            continue
        seen.add(normalized)
        categories.append({"source_name": name, "normalized_name": normalized})
    if not categories:
        raise ValueError(f"`{SUBCATEGORY_FIELD}` 列没有可用于关联的有效值")
    return sorted(categories, key=lambda item: item["normalized_name"])


def read_category_map(path: str, detected: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Resolve detected labels to explicit, stable T1 identities.

    A map is mandatory for a multi-category batch.  The workflow never turns a
    display label into a fabricated platform ID: a caller must supply the
    stable `external_category_id` for every detected source value.
    """
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    entries = payload.get("categories") if isinstance(payload, dict) else payload
    if not isinstance(entries, list) or not all(isinstance(item, dict) for item in entries):
        raise ValueError("--category-map 必须是类别对象数组，或包含 categories 数组的 JSON 对象")
    mapped: dict[str, dict[str, Any]] = {}
    for item in entries:
        source_name = normal_category_name(item.get("source_name"))
        category_id = str(item.get("external_category_id") or "").strip()
        if not source_name or not category_id:
            raise ValueError("--category-map 的每项必须包含 source_name、external_category_id；external_category_id 必须已存在于 T1")
        key = source_name.casefold()
        if key in mapped:
            raise ValueError(f"--category-map 存在重复 source_name: {source_name}")
        mapped[key] = {"source_name": source_name, "external_category_id": category_id}
    detected_keys = {item["normalized_name"] for item in detected}
    missing = sorted(detected_keys - mapped.keys())
    extra = sorted(mapped.keys() - detected_keys)
    if missing or extra:
        detail = []
        if missing:
            detail.append(f"未映射检测到的小类目: {missing}")
        if extra:
            detail.append(f"映射中不存在于本次源数据的小类目: {extra}")
        raise ValueError("；".join(detail))
    ordered = [mapped[item["normalized_name"]] for item in detected]
    external_ids = [item["external_category_id"] for item in ordered]
    if len(external_ids) != len(set(external_ids)):
        raise ValueError("--category-map 将多个源小类目映射到同一 external_category_id；请先确认并合并源口径")
    return ordered


def require_https_url(value: str, label: str) -> str:
    cleaned = value.strip()
    if not cleaned.startswith("https://"):
        raise ValueError(f"{label} 必须是 https:// 链接")
    return cleaned


def validate_completed_at(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        return ""
    try:
        datetime.strptime(cleaned, "%Y-%m-%d %H:%M:%S")
    except ValueError as error:
        raise ValueError("--completed-at 必须为 YYYY-MM-DD HH:mm:ss（Asia/Shanghai）") from error
    return cleaned


def validate_publication_summary(summary: dict[str, Any]) -> None:
    if summary.get("workflow") not in {"pivot", "market-pivot"}:
        raise ValueError("/feishu 只接受由 /pivot 生成的 analysis_summary.json")
    if not str(summary.get("run_id") or "").strip():
        raise ValueError("分析摘要缺少 run_id，不能发布")
    source = summary.get("source")
    if not isinstance(source, dict) or not str(source.get("path") or "").strip() or not str(source.get("sha256") or "").strip():
        raise ValueError("分析摘要缺少可校验的 source.path/source.sha256，不能发布")
    if not summary.get("metrics") or not isinstance(summary.get("results"), list) or not summary["results"]:
        raise ValueError("分析摘要没有可发布的指标或结果行")
    coverage = summary.get("history_coverage")
    if isinstance(coverage, dict) and coverage and not coverage.get("selected_month_values_complete", True):
        raise ValueError("历史选定月份存在缺失值；请修复源数据并重新生成证据包，禁止发布到 Base")


def validate_period_alignment(summary: dict[str, Any], period_type: str, period: str) -> None:
    """Reject a Base label that contradicts a profile-derived calculation mode."""
    detail = summary.get("period")
    mode = detail.get("mode") if isinstance(detail, dict) else None
    allowed = {
        "full": {"年度"},
        "seasonal": {"自定义"},
        "current": {"月度", "自定义"},
    }
    if mode in allowed and period_type not in allowed[mode]:
        raise ValueError(f"证据包为 {mode} 口径，--period-type 必须为 {sorted(allowed[mode])}，当前为 {period_type}")
    if mode == "seasonal":
        months = detail.get("months", [])
        if months and "-".join(f"{int(month):02d}" for month in months) not in period.replace(" ", ""):
            raise ValueError("旺季 --period 必须包含按输入顺序写出的月份，例如 11-12-01")


def multi_category_scope_approval(path: str, summary: dict[str, Any], categories: list[dict[str, Any]]) -> dict[str, Any]:
    """Require a user-recorded decision before one T2 aggregates categories."""
    if len(categories) <= 1:
        return {"required": False, "approved": True}
    if not path:
        raise ValueError("多小类目汇总到一条 T2 前必须提供 --scope-approval-file；不可隐式改变事实粒度")
    approval_path = Path(path)
    payload = json.loads(approval_path.read_text(encoding="utf-8"))
    if payload.get("decision") != "one_t2_multi_category_aggregate":
        raise ValueError("scope approval 的 decision 必须为 one_t2_multi_category_aggregate")
    if payload.get("source_run_id") != summary.get("run_id"):
        raise ValueError("scope approval 必须绑定本次 source_run_id")
    if not str(payload.get("reviewer") or "").strip() or not str(payload.get("approval_id") or "").strip():
        raise ValueError("scope approval 必须记录 reviewer 与 approval_id")
    expected = {item["external_category_id"] for item in categories}
    approved = {str(item).strip() for item in payload.get("external_category_ids", [])}
    if approved != expected:
        raise ValueError("scope approval 的 external_category_ids 必须与本批次映射完全一致")
    return {"required": True, "approved": True, "file": str(approval_path), "sha256": sha256(approval_path), "reviewer": payload["reviewer"].strip(), "approval_id": payload["approval_id"].strip()}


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
    validate_publication_summary(summary)
    analysis_approval = load_analysis_approval(args.analysis_approval)
    validate_approved_sources(analysis_approval)
    results = summary.get("results", [])
    total = lambda field: round(sum(number(row.get(field)) for row in results), 4)
    group, batch_no = args.rd_group.strip(), args.batch_no.strip()
    workbook_file = Path(args.workbook_file).expanduser()
    if not all((group, batch_no)):
        raise ValueError("/feishu 需要 rd-group 与 batch-no")
    if group not in ACTIVE_RD_GROUPS:
        raise ValueError(f"新批次研发组必须是以下标准选项之一: {', '.join(ACTIVE_RD_GROUPS)}")
    if len(batch_no) > 80 or any(char.isspace() for char in batch_no):
        raise ValueError("batch-no 必须为不含空白字符且不超过 80 个字符的稳定批次号")
    if workbook_file.suffix.lower() not in {".xlsx", ".xlsm"}:
        raise ValueError("/feishu 只接受 --workbook-file 的 .xlsx 或 .xlsm 完整分析工作簿")
    if not workbook_file.is_file():
        raise FileNotFoundError(f"找不到 --workbook-file: {workbook_file}")
    base_url = require_https_url(args.base_url, "--base-url")
    period = args.period.strip()
    if not period:
        raise ValueError("/feishu 必须明确提供 --period；不可将空周期写入 Base")
    validate_period_alignment(summary, args.period_type, period)
    status = args.status
    if status not in PUBLICATION_STATUSES:
        raise ValueError("新发布计划只能为 草稿、处理中 或 待复核；有效状态必须在人工复核读回后单独提升")
    report_document = require_https_url(args.report_url, "--report-url")
    if "/docx/" not in report_document and "/wiki/" not in report_document:
        raise ValueError("--report-url 必须是飞书云文档（/docx/ 或 /wiki/）链接")
    online_workbook = require_https_url(args.online_workbook_url, "--online-workbook-url")
    if "/sheets/" not in online_workbook:
        raise ValueError("--online-workbook-url 必须是飞书电子表格（/sheets/）链接")
    workbook_review = reviewed_artifact_state(Path(args.visual_review_file), "delivery_workbook") if args.visual_review_file else {"approved": False, "reason": "未提供最终工作簿的视觉复核清单"}
    report_review = reviewed_artifact_state(Path(args.report_visual_review_file), "report_document") if args.report_visual_review_file else {"approved": False, "reason": "未提供报告文档的视觉复核清单"}
    if status == "待复核" and not workbook_review["approved"]:
        raise ValueError(f"进入待复核前必须通过最终工作簿的人工视觉复核：{workbook_review['reason']}")
    if status == "待复核" and not report_review["approved"]:
        raise ValueError(f"进入待复核前必须通过报告文档的人工视觉复核：{report_review['reason']}")
    completed_at = validate_completed_at(args.completed_at)
    detected = detected_subcategories(summary)
    if args.category_map:
        if args.category_id:
            raise ValueError("--category-map 与 --category-id 不能同时使用")
        categories = read_category_map(args.category_map, detected)
    else:
        category_id = args.category_id.strip()
        if len(detected) != 1:
            names = [item["source_name"] for item in detected]
            raise ValueError(f"本批次识别到 {len(detected)} 个小类目: {names}；请提供 --category-map，为每个小类目指定稳定外部类目ID")
        if not category_id:
            raise ValueError("单小类目批次需提供已存在于 T1 的 --category-id，或使用 --category-map")
        categories = [{"source_name": detected[0]["source_name"], "external_category_id": category_id}]
    scope_approval = multi_category_scope_approval(args.scope_approval_file, summary, categories)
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
    snapshot = {
        "evidence_run_id": summary.get("run_id"), "metrics": metrics,
        "metric_sources": {"销量": unit_metric, "销售额": revenue_metric},
        "limitations": summary.get("limitations", []),
        "source_sha256": summary.get("source", {}).get("sha256"),
    }
    plan = {
        "schema_version": "6.1", "generated_at": now(), "target_base_url": base_url, "source_summary": str(summary_path), "source_run_id": summary.get("run_id"),
        "publication_gate": {"status": status, "requires_preflight": True, "requires_explicit_user_approval": True, "requires_readback": True, "raw_rows_in_base": False, "single_xlsx_attachment": True, "require_all_detected_subcategories_linked": True, "analysis_approval": {"file": args.analysis_approval, "sha256": sha256(Path(args.analysis_approval)), "approval_hash": analysis_approval["approval_hash"], "reviewer": analysis_approval["reviewer"], "approval_id": analysis_approval["approval_id"]}, "multi_category_scope": scope_approval, "visual_review": {"workbook": {"approved": workbook_review["approved"], "reason": workbook_review["reason"], "manifest": args.visual_review_file}, "report": {"approved": report_review["approved"], "reason": report_review["reason"], "manifest": args.report_visual_review_file}}},
        "detected_subcategories": detected,
        "T1": {"required_existing_categories": [{
            "key": category["external_category_id"], "source_subcategory": category["source_name"],
        } for category in categories]},
        "T2": {"key": f"{group}::{batch_no}", "candidate_category_link_count": len(categories), "candidate_category_link_keys": [category["external_category_id"] for category in categories], "fields": {
            "研发组": group, "批次号": batch_no,
            "分析周期类型": args.period_type, "分析周期": period, "分析目的": args.purpose, "状态": status,
            "在线工作簿": online_workbook, "报告文档": report_document, "指标快照": json.dumps(snapshot, ensure_ascii=False),
        }, "url_fields": {
            "在线工作簿": {"link": online_workbook, "text": ""},
            "报告文档": {"link": report_document, "text": ""},
        }},
        "artifacts": {"summary_sha256": sha256(summary_path), "workbook_sha256": sha256(workbook_file), "workbook_path": str(workbook_file), "online_workbook_url": online_workbook, "workbook_visual_review": args.visual_review_file, "report_visual_review": args.report_visual_review_file},
        "attachments": {"T2.产出文件": [str(workbook_file)]},
        "view": {"name": "类目分析频次", "table": "T2 类目分析批次表", "group_by": ["关联类目", "研发组"], "sort_by": [{"field": "更新时间", "desc": True}]},
        "write_sequence": ["run automated visual checks, inspect rendered artifacts, and record human visual approval", "read T1/T2 fields", "identify every distinct source 小类目 and map it to a stable external category ID", "reuse only existing T1 records; omit absent categories and return an add-to-T1 reminder", "resolve eligible T1 record_id values", "upsert one T2 batch with the eligible T1 record-id array in 关联类目 and writable fields only", "read back the forward and reverse links; counts must equal the eligible category count", "verify 编号 / 归属年度 / 分析批次ID formulas by readback", "create and read back exactly one online workbook with merged detail, overview, and native pivots", "upload exactly one workbook through +record-upload-attachment", "write 在线工作簿 and 报告文档 through the raw record PUT using T2.url_fields; do not use Base shortcut URL writes", "read raw record GET and verify both link/text objects, then list all T2 records to confirm target record mapping", "create or refresh 类目分析频次 view"],
    }
    if completed_at:
        plan["T2"]["fields"]["完成时间"] = completed_at
    plan["plan_hash"] = stable_json_hash(plan)
    output = Path(args.output)
    write_json(output, plan)
    print(json.dumps({"ok": True, "output": str(output), "batch_key": plan["T2"]["key"], "category_count": len(categories), "status": status}, ensure_ascii=False))
    return 0


def live_field_names(table: dict[str, Any]) -> set[str]:
    fields = table.get("fields", [])
    return {str(item.get("name") if isinstance(item, dict) else item).strip() for item in fields}


def live_field_map(table: dict[str, Any]) -> dict[str, dict[str, Any]]:
    fields = table.get("fields", [])
    if not isinstance(fields, list) or not all(isinstance(item, dict) and item.get("name") and item.get("type") for item in fields):
        raise ValueError("live-state 的 fields 必须提供每个字段的 name 与 type")
    return {str(item["name"]).strip(): item for item in fields}


def option_names(field: dict[str, Any]) -> set[str]:
    return {str(item.get("name") if isinstance(item, dict) else item).strip() for item in field.get("options", [])}


def live_records(table: dict[str, Any]) -> list[dict[str, Any]]:
    records = table.get("records", [])
    if not isinstance(records, list) or not all(isinstance(record, dict) for record in records):
        raise ValueError("live-state 的 records 必须是对象数组")
    return records


def publication_preflight(args: argparse.Namespace) -> int:
    """Validate a plan against a read-only Base export; never writes Feishu."""
    plan_path, live_path = Path(args.plan), Path(args.live_state)
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    live = json.loads(live_path.read_text(encoding="utf-8"))
    plan_hash = str(plan.get("plan_hash") or "")
    unsigned_plan = {key: value for key, value in plan.items() if key != "plan_hash"}
    if not plan_hash or stable_json_hash(unsigned_plan) != plan_hash:
        raise ValueError("发布计划哈希无效或文件已被修改；请重新生成计划")
    artifacts = plan.get("artifacts", {})
    summary_path = Path(plan.get("source_summary", ""))
    workbook_path = Path(artifacts.get("workbook_path", ""))
    if not summary_path.is_file() or not workbook_path.is_file():
        raise FileNotFoundError("发布计划引用的摘要或工作簿不存在；请重新生成计划")
    if sha256(summary_path) != artifacts.get("summary_sha256") or sha256(workbook_path) != artifacts.get("workbook_sha256"):
        raise ValueError("摘要或工作簿在计划生成后发生变化；请重新生成计划并再次预检")
    if str(live.get("base_url") or "").strip() != plan.get("target_base_url"):
        raise ValueError("live-state 的 base_url 与发布计划目标不一致")
    tables = live.get("tables")
    if not isinstance(tables, dict):
        raise ValueError("live-state 必须包含 tables 对象")
    schema_tables = {table["name"]: table for table in FEISHU_SCHEMA["tables"]}
    blockers: list[str] = []
    for table_name, schema in schema_tables.items():
        live_table = tables.get(table_name)
        if not isinstance(live_table, dict):
            blockers.append(f"缺少 Base 表: {table_name}")
            continue
        live_fields = live_field_map(live_table)
        missing_fields = {field["name"] for field in schema["fields"]} - live_fields.keys()
        if missing_fields:
            blockers.append(f"{table_name} 缺少字段: {sorted(missing_fields)}")
            continue
        type_conflicts = [field["name"] for field in schema["fields"] if live_fields[field["name"]].get("type") != field["type"]]
        if type_conflicts:
            blockers.append(f"{table_name} 字段类型不匹配: {type_conflicts}")
    t2_fields = live_field_map(tables.get("T2 类目分析批次表", {})) if isinstance(tables.get("T2 类目分析批次表"), dict) else {}
    for name, required_options in (("研发组", set(ACTIVE_RD_GROUPS)), ("状态", set(PUBLICATION_STATUSES)), ("分析周期类型", set(PERIOD_TYPES))):
        if name in t2_fields and not required_options.issubset(option_names(t2_fields[name])):
            blockers.append(f"T2 {name} 缺少必需选项: {sorted(required_options - option_names(t2_fields[name]))}")
    if blockers:
        result = {"ok": False, "state": "blocked", "plan_hash": plan_hash, "blockers": blockers}
        write_json(Path(args.output), result)
        print(json.dumps(result, ensure_ascii=False))
        return 2
    t1_records = live_records(tables["T1 类目主表"])
    t2_records = live_records(tables["T2 类目分析批次表"])
    preview: list[dict[str, Any]] = []
    omitted_categories: list[dict[str, str]] = []
    eligible_category_link_keys: list[str] = []
    for planned in plan["T1"]["required_existing_categories"]:
        category_id = planned["key"]
        matches = [record for record in t1_records if str(record.get("fields", {}).get("外部类目ID") or "").strip() == category_id]
        if len(matches) > 1:
            blockers.append(f"T1 外部类目ID 重复: {category_id}")
            continue
        if not matches:
            omitted_categories.append({"external_category_id": category_id, "source_subcategory": planned["source_subcategory"], "reason": "T1 类目主表不存在该类目；本批次不纳入，建议先补充主表后再分析"})
            continue
        existing_fields = matches[0].get("fields", {})
        eligible_category_link_keys.append(category_id)
        preview.append({"table": "T1 类目主表", "action": "reuse", "key": category_id, "record_id": matches[0].get("record_id"), "fields_readback": {"类目名称": existing_fields.get("类目名称"), "类目层级": existing_fields.get("类目层级"), "市场容量（万元）": existing_fields.get("市场容量（万元）")}})
    if not eligible_category_link_keys:
        blockers.append("本批次没有可关联的 T1 现有类目；未创建 T2，请先在类目主表补充需要的类目")
    batch_key = plan["T2"]["key"]
    batch_matches = [record for record in t2_records if str(record.get("fields", {}).get("分析批次ID") or "").strip() == batch_key]
    if batch_matches:
        blockers.append(f"T2 分析批次ID 已存在: {batch_key}；禁止覆盖，请归档旧批次或使用新批次号")
    if blockers:
        result = {"ok": False, "state": "blocked", "plan_hash": plan_hash, "blockers": blockers, "write_preview": preview, "omitted_categories": omitted_categories}
        write_json(Path(args.output), result)
        print(json.dumps(result, ensure_ascii=False))
        return 2
    preview.append({"table": "T2 类目分析批次表", "action": "create", "key": batch_key, "fields": plan["T2"]["fields"], "category_link_keys": eligible_category_link_keys, "attachment_sha256": artifacts["workbook_sha256"]})
    approval_hash = stable_json_hash({"plan_hash": plan_hash, "live_state_sha256": sha256(live_path), "write_preview": preview})
    result = {"ok": True, "state": "awaiting_user_approval", "plan_hash": plan_hash, "approval_hash": approval_hash, "write_preview": preview, "eligible_category_link_keys": eligible_category_link_keys, "omitted_categories": omitted_categories, "required_readback": plan["write_sequence"]}
    write_json(Path(args.output), result)
    print(json.dumps({"ok": True, "output": str(args.output), "approval_hash": approval_hash, "write_count": len(preview)}, ensure_ascii=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    command = parser.add_subparsers(dest="command", required=True)
    analysis_plan_parser = command.add_parser("analysis-plan", help="inspect one/two source tables and propose pivots; no merge, pivot, or Base write")
    analysis_plan_parser.add_argument("inputs", nargs="+")
    analysis_plan_parser.add_argument("--key", default="ASIN")
    analysis_plan_parser.add_argument("--output", required=True)
    analysis_plan_parser.set_defaults(handler=analysis_plan)
    analysis_approve_parser = command.add_parser("analysis-approve", help="bind a user's selected pivot plan to unchanged source hashes")
    analysis_approve_parser.add_argument("--plan", required=True)
    analysis_approve_parser.add_argument("--decision", required=True)
    analysis_approve_parser.add_argument("--output", required=True)
    analysis_approve_parser.set_defaults(handler=analysis_approve)
    merge_parser = command.add_parser("merge", help="/merge: join or append data tables")
    merge_parser.add_argument("inputs", nargs="+")
    merge_parser.add_argument("--key", default="ASIN")
    merge_parser.add_argument("--mode", choices=("join", "append"), default="join")
    merge_parser.add_argument("--duplicate-policy", choices=("error", "first"), default="error")
    merge_parser.add_argument("--analysis-approval", required=True, help="approved analysis-approval.json from analysis-plan")
    merge_parser.add_argument("--output", required=True)
    merge_parser.set_defaults(handler=merge)
    pivot_parser = command.add_parser("pivot", help="/pivot: generate a governed category pivot")
    pivot_parser.add_argument("input")
    pivot_parser.add_argument("--rows", required=True)
    pivot_parser.add_argument("--metrics", default="销量,销售额")
    pivot_parser.add_argument("--sort-by")
    pivot_parser.add_argument("--ascending", action="store_true")
    pivot_parser.add_argument("--analysis-approval", required=True, help="approved analysis-approval.json from analysis-plan")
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
    feishu_parser.add_argument("--analysis-approval", required=True, help="approved analysis-approval.json that authorized the source analysis")
    feishu_parser.add_argument("--category-map", default="", help="JSON mapping every detected 小类目 to source_name and an existing T1 external_category_id; mandatory when multiple subcategories are detected")
    feishu_parser.add_argument("--scope-approval-file", default="", help="required user approval JSON when one T2 aggregates multiple mapped categories")
    feishu_parser.add_argument("--category-id", default="", help="single-subcategory fallback: existing T1 external category ID")
    feishu_parser.add_argument("--rd-group", required=True)
    feishu_parser.add_argument("--batch-no", required=True)
    feishu_parser.add_argument("--completed-at", default="", help="optional historical completion time: YYYY-MM-DD HH:mm:ss; otherwise Base defaults it to record creation time")
    feishu_parser.add_argument("--period-type", choices=("年度", "季度", "月度", "自定义"), default="年度")
    feishu_parser.add_argument("--period", required=True)
    feishu_parser.add_argument("--purpose", default="市场类目分析")
    feishu_parser.add_argument("--base-url", required=True, help="target Feishu Base URL; resolve and inspect it before any write")
    feishu_parser.add_argument("--workbook-file", required=True, help="the sole T2 attachment: a complete .xlsx/.xlsm market-analysis workbook")
    feishu_parser.add_argument("--online-workbook-url", required=True, help="the sole editable Feishu Sheets workbook URL with merged detail and native pivots")
    feishu_parser.add_argument("--report-url", required=True, help="the sole Feishu Docx/Wiki decision-brief URL for this batch")
    feishu_parser.add_argument("--visual-review-file", default="", help="approved final-workbook .visual-review.json; required for 待复核")
    feishu_parser.add_argument("--report-visual-review-file", default="", help="approved report-document .visual-review.json; required for 待复核")
    feishu_parser.add_argument("--status", choices=PUBLICATION_STATUSES, default="待复核")
    feishu_parser.add_argument("--output", required=True)
    feishu_parser.set_defaults(handler=feishu)
    preflight_parser = command.add_parser("publication-preflight", help="read-only Base schema/conflict preflight; no Feishu writes")
    preflight_parser.add_argument("--plan", required=True)
    preflight_parser.add_argument("--live-state", required=True, help="read-only export of the resolved target Base")
    preflight_parser.add_argument("--output", required=True)
    preflight_parser.set_defaults(handler=publication_preflight)
    args = parser.parse_args()
    try:
        return args.handler(args)
    except (ValueError, FileNotFoundError, json.JSONDecodeError) as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
