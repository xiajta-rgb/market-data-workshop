"""Basic governed pivot workflow; richer historical pivots remain a separate route."""
from __future__ import annotations
import json, uuid
from pathlib import Path

def run(args, *, split_selector, read_rows, canonical, load_approval, validate_sources, approved_pivot, product_count, units, revenue, weighted_price, number, descriptor, concentration, write_csv, write_json, now):
    input_path, sheet = split_selector(args.input); rows, headers = read_rows(input_path, sheet)
    dimensions = [canonical(x) for x in args.rows.split(",") if x.strip()]; metrics = [canonical(x) for x in args.metrics.split(",") if x.strip()]
    validate_sources(load_approval(args.analysis_approval))
    if not approved_pivot(load_approval(args.analysis_approval), dimensions, metrics): raise ValueError("该透视维度/指标组合未在用户确认的分析规划中；请先更新规划并确认")
    if not dimensions or len(dimensions) > 3: raise ValueError("透视必须指定 1–3 个行维度")
    missing = [field for field in [*dimensions, *metrics] if field not in headers]
    if missing: raise ValueError(f"输入表缺少字段: {missing}; 可用字段: {headers}")
    groups = {}
    for row in rows:
        key = tuple(str(row.get(dim, "") or "未设置").strip() for dim in dimensions)
        target = groups.setdefault(key, {**dict(zip(dimensions, key)), product_count: 0, **{metric: 0.0 for metric in metrics}})
        target[product_count] += 1
        for metric in metrics: target[metric] += number(row.get(metric))
    result = list(groups.values())
    if units in metrics and revenue in metrics:
        for row in result: row[weighted_price] = round(row[revenue] / row[units], 4) if row[units] else None
    sort_metric = canonical(args.sort_by or metrics[0]); result.sort(key=lambda row: number(row.get(sort_metric)), reverse=not args.ascending)
    output_dir = Path(args.output_dir); output_dir.mkdir(parents=True, exist_ok=True); pivot_path = output_dir / "pivot.csv"
    price_header = [weighted_price] if result and weighted_price in result[0] else []; write_csv(pivot_path, result, [*dimensions, product_count, *metrics, *price_header])
    summary = {"run_id": f"pivot-{uuid.uuid4()}", "generated_at": now(), "workflow": "pivot", "source": descriptor(input_path, rows, headers, sheet), "dimensions": dimensions, "metrics": metrics, "sort": {"metric": sort_metric, "ascending": bool(args.ascending)}, "row_count": len(rows), "group_count": len(result), "results": result, "concentration": [concentration(result, metric) for metric in metrics], "limitations": ["汇总基于提供的输入行；未证明全市场覆盖。", "未从横截面聚合推断因果关系。"]}
    write_json(output_dir / "analysis_summary.json", summary); write_json(output_dir / "run_manifest.json", {k: summary[k] for k in ("run_id", "generated_at", "workflow", "source", "dimensions", "metrics", "row_count", "group_count")})
    print(json.dumps({"ok": True, "output": str(pivot_path), "summary": str(output_dir / 'analysis_summary.json'), "groups": len(result)}, ensure_ascii=False)); return 0
