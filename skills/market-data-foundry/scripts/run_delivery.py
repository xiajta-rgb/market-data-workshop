#!/usr/bin/env python3
"""Unified router and canonical delivery-data package initializer."""
from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

from core.foundry_core import now, sha256, stable_json_hash, write_json  # noqa: E402


MODES = {
    "standard_category": {
        "label": "标准类目分析",
        "workflow": "full-delivery-v2",
        "population_policy": "single_category_or_explicit_scope",
    },
    "nonstandard_cross_category": {
        "label": "非标品跨类目分析",
        "workflow": "nonstandard-dual-view",
        "population_policy": "overall_plus_strict_subset",
    },
}


def decision_value_skeleton() -> dict[str, Any]:
    """Seed the canonical package with the four decision dimensions."""
    policy_path = ROOT.parents[1] / "config" / "insight-policy.json"
    try:
        policy = json.loads(policy_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        policy = {}
    framework = policy.get("decision_value_framework", {}) or {}
    specs = framework.get("dimension_specs", {}) or {}
    dimensions = []
    for dimension_id in framework.get("top_level_dimensions", []):
        spec = specs.get(dimension_id, {}) or {}
        dimensions.append({
            "dimension_id": dimension_id,
            "label": spec.get("label", dimension_id),
            "decision_question": spec.get("decision_question", ""),
            "metric_keys": list(spec.get("metric_keys", [])),
            "execution_families": list(spec.get("execution_families", [])),
            "decision_inputs": list(spec.get("decision_inputs", [])),
            "status": "planned",
            "missing_inputs": ["分析阶段尚未填充"],
        })
    return {
        "schema_version": framework.get("schema_version", "MDF-DECISION-VALUE-V1"),
        "status": "planned",
        "dimensions": dimensions,
        "factor_registry_version": "MDF-FIELDS-3",
        "source_policy": str(policy_path),
        "commercial_realization": framework.get("commercial_realization_policy", {
            "default_mode": "reserved",
            "activation": "explicit_user_request",
            "skill": "profit-calculator",
        }),
    }


def source_entry(raw: str) -> dict[str, Any]:
    path_text, separator, sheet = raw.rpartition("::")
    path = Path(path_text if separator else raw).expanduser().resolve()
    if not path.is_file():
        raise ValueError(f"来源文件不存在: {path}")
    return {
        "path": str(path),
        "selector": f"{path}::{sheet}" if separator else str(path),
        "sheet": sheet.strip() if separator and sheet.strip() else None,
        "sha256": sha256(path),
        "role": "unassigned",
    }


def build_package(mode: str, inputs: list[str], output_dir: Path, key: str, run_id: str | None = None) -> dict[str, Any]:
    if mode not in MODES:
        raise ValueError(f"不支持的一级分析模式: {mode}")
    if not inputs:
        raise ValueError("至少需要一个来源文件")
    sources = [source_entry(item) for item in inputs]
    run_id = run_id or f"mdf-{mode}-{uuid.uuid4().hex[:12]}"
    package: dict[str, Any] = {
        "schema_version": "MDF-DELIVERY-DATA-2",
        "run": {
            "run_id": run_id,
            "orchestrator": "run_delivery.py",
            "orchestrator_version": "1.0",
            "generated_at": now(),
            "join_key": key,
            "status": "planned",
        },
        "mode": {
            "id": mode,
            **MODES[mode],
        },
        "sources": sources,
        "populations": {
            "overall": {
                "type": "overall",
                "count": None,
                "rule": "待模式执行器写入；不得从行号推断",
            },
            "strict": {
                "type": "strict",
                "count": None,
                "rule": "标准模式由类目范围决定；非标品模式由显式 target rule 决定",
            },
            "excluded": [],
        },
        "periods": {"selected": [], "comparison": [], "status": "pending"},
        "decision_value": decision_value_skeleton(),
        "metrics": {"summary": {}, "structures": {}, "lineage": {}},
        "evidence": {
            "join": {"key": key, "status": "pending", "matched": None, "coverage": None},
            "field_mapping": [],
            "limitations": [],
        },
        "artifacts": {
            "local_workbook": None,
            "online_workbook": None,
            "report_docx": None,
            "base_record": None,
        },
        "publication": {
            "target_config": str(ROOT / "assets" / "targets/default-feishu-target.json"),
            "preflight": "required",
            "approval": "required",
            "readback": "required",
            "status": "not_started",
        },
        "stages": [
            {"id": "discover", "status": "planned"},
            {"id": "evidence", "status": "planned"},
            {"id": "analysis", "status": "planned"},
            {"id": "artifacts", "status": "planned"},
            {"id": "publication", "status": "planned"},
            {"id": "readback", "status": "planned"},
        ],
    }
    package["run"]["package_hash"] = stable_json_hash(package)
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / "delivery-data.json"
    write_json(output, package)
    return {"ok": True, "output": str(output), "run_id": run_id, "mode": mode, "source_count": len(sources)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=sorted(MODES), required=True)
    parser.add_argument("--inputs", nargs="+", required=True, help="文件路径，可使用 workbook.xlsx::工作表名")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--key", default="ASIN")
    parser.add_argument("--run-id", default="", help="可选；由上层运行编排器统一分配的 run_id")
    args = parser.parse_args()
    try:
        result = build_package(args.mode, args.inputs, Path(args.output_dir), args.key, args.run_id or None)
    except (OSError, ValueError) as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
