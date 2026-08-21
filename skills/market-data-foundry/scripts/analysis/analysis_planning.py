#!/usr/bin/env python3
"""Independent source-to-analysis planning and user-confirmation workflow."""
from __future__ import annotations

# Allow direct execution from a categorized subdirectory.
import sys as _sys
from pathlib import Path as _Path
_SCRIPTS_ROOT = _Path(__file__).resolve().parents[1]
if str(_SCRIPTS_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_SCRIPTS_ROOT))

import json
import itertools
from pathlib import Path
from typing import Any, Callable

from core.approval_contract import SCHEMA_VERSION
from core.foundry_core import now, sha256, stable_json_hash, write_json


def build_plan(args: Any, *, read_rows: Callable, source_descriptor: Callable, metric_headers: Callable, dimension_candidates: Callable, season_signal: Callable, period_confirmation_proposal: Callable, canonical_header: Callable, product_count_field: str, active_practices: list[dict[str, Any]]) -> int:
    if len(args.inputs) != 1:
        raise ValueError("分析规划只接受用户已合并的一张明细表；请先在 Excel 中按 ASIN 完成合并后再提交")
    sources: list[dict[str, Any]] = []
    season_signals: list[dict[str, Any]] = []
    key = canonical_header(args.key)
    for raw_path in args.inputs:
        path, sheet_name = raw_path.rpartition("::")[::2] if "::" in raw_path else (raw_path, None)
        path = Path(path)
        rows, headers = read_rows(path, sheet_name.strip() if sheet_name else None)
        if not rows:
            raise ValueError(f"源表为空：{path}")
        metrics = metric_headers(headers, rows)
        key_present = key in headers or (key == "ASIN" and "父ASIN" in headers)
        if path.suffix.lower() in {".xlsx", ".xlsm"} and not sheet_name and (not key_present or not metrics):
            raise ValueError(f"工作表不是可分析明细源：{path}；请显式选择包含连接键和指标字段的工作表")
        if not key_present:
            raise ValueError(f"已合并明细表缺少连接键 `{key}`（或兼容的父ASIN）：请先完成合并并保留该字段")
        sources.append({**source_descriptor(path, rows, headers, sheet_name.strip() if sheet_name else None), "metric_headers": metrics})
        season_signals.append(season_signal(headers, rows))
    intake = {"mode": "direct", "analysis_source": sources[0]["path"], "user_premerged": True}
    plan_rows, plan_headers = read_rows(Path(sources[0]["path"]), sources[0].get("sheet_name"))
    metrics = list(dict.fromkeys(sources[0]["metric_headers"]))
    dimensions = dimension_candidates(plan_headers, plan_rows, metrics, key)
    fields = [item["field"] for item in dimensions]
    recommendations: list[dict[str, Any]] = []
    for index, field in enumerate(fields[:8], start=1):
        recommendations.append({"id": f"B{index}", "kind": "business_breakdown", "rows": [field], "metrics": metrics, "purpose": "按业务维度拆解基础指标"})
    for index, pair in enumerate(itertools.combinations(fields[:5], 2), start=1):
        recommendations.append({"id": f"X{index}", "kind": "cross_analysis", "rows": list(pair), "metrics": metrics, "purpose": "检验两个业务维度的结构性交叉"})
    for index, field in enumerate(fields[:5], start=1):
        recommendations.append({"id": f"L1-{index}", "kind": "level_1_composite", "rows": [field], "metrics": [*metrics, product_count_field], "purpose": "一级维度与基础/派生指标组合"})
    for index, pair in enumerate(itertools.combinations(fields[:4], 2), start=1):
        recommendations.append({"id": f"L2-{index}", "kind": "level_2_composite", "rows": list(pair), "metrics": [*metrics, product_count_field], "purpose": "一级业务维度下的二级复合拆解"})
    plan = {"schema_version": "analysis-plan-1.2", "generated_at": now(), "state": "awaiting_user_confirmation", "sources": sources, "intake": intake, "key": key, "metrics": metrics, "candidate_dimensions": dimensions, "recommended_pivots": recommendations, "period_confirmation": period_confirmation_proposal(season_signals), "active_practices": [{"practice_id": item["practice_id"], "practice": item.get("practice"), "approval_id": item.get("approval_id", "legacy-adopted")} for item in active_practices], "confirmation_contract": {"require_selected_pivot_ids": True, "require_period_confirmation": True, "require_reviewer": True, "require_approval_id": True, "no_pivot_before_approval": True}}
    plan["plan_hash"] = stable_json_hash(plan)
    write_json(Path(args.output), plan)
    print(json.dumps({"ok": True, "output": args.output, "plan_hash": plan["plan_hash"], "source_count": len(sources), "recommendation_count": len(recommendations), "state": plan["state"]}, ensure_ascii=False))
    return 0


def approve(args: Any, *, validate_period_confirmation: Callable) -> int:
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
    approval = {"schema_version": SCHEMA_VERSION, "approved_at": now(), "plan_path": str(plan_path), "plan_hash": plan["plan_hash"], "source_hashes": {source["path"]: source["sha256"] for source in plan["sources"]}, "intake": plan["intake"], "selected_pivot_ids": selected, "selected_pivots": [item for item in plan["recommended_pivots"] if item["id"] in selected], "period_confirmation": period_confirmation, "reviewer": decision["reviewer"].strip(), "approval_id": decision["approval_id"].strip(), "notes": str(decision.get("notes") or "").strip()}
    approval["approval_hash"] = stable_json_hash(approval)
    write_json(Path(args.output), approval)
    print(json.dumps({"ok": True, "output": args.output, "approval_hash": approval["approval_hash"], "selected_count": len(selected)}, ensure_ascii=False))
    return 0
