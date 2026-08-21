#!/usr/bin/env python3
"""Validate the unified MDF-DELIVERY-DATA-2 package envelope."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


REQUIRED = {
    "schema_version", "run", "mode", "sources", "populations", "periods",
    "decision_value", "metrics", "evidence", "artifacts", "publication",
}
MODES = {"standard_category", "nonstandard_cross_category"}


def validate(payload: dict, *, allow_planned: bool = False) -> list[str]:
    errors: list[str] = []
    if payload.get("schema_version") != "MDF-DELIVERY-DATA-2":
        errors.append("schema_version 必须为 MDF-DELIVERY-DATA-2")
    errors.extend(f"缺少顶层字段: {key}" for key in sorted(REQUIRED - payload.keys()))
    mode = payload.get("mode", {}).get("id")
    if mode not in MODES:
        errors.append(f"mode.id 不合法: {mode}")
    run = payload.get("run", {})
    if not run.get("run_id"):
        errors.append("run.run_id 不能为空")
    decision_value = payload.get("decision_value", {}) or {}
    if decision_value.get("schema_version") != "MDF-DECISION-VALUE-V1":
        errors.append("decision_value.schema_version 必须为 MDF-DECISION-VALUE-V1")
    dimensions = decision_value.get("dimensions")
    required_dimensions = {"market_force", "innovation_force", "hit_product", "enterprise_matrix"}
    actual_dimensions = {str(item.get("dimension_id")) for item in dimensions if isinstance(item, dict)} if isinstance(dimensions, list) else set()
    if actual_dimensions != required_dimensions:
        errors.append("decision_value.dimensions 必须覆盖四个顶层维度")
    sources = payload.get("sources")
    if not isinstance(sources, list) or not sources:
        errors.append("sources 必须是非空数组")
    else:
        for index, source in enumerate(sources):
            if not source.get("path") or not source.get("sha256"):
                errors.append(f"sources[{index}] 缺少 path 或 sha256")
    populations = payload.get("populations", {})
    for name in ("overall", "strict"):
        if name not in populations:
            errors.append(f"缺少 populations.{name}")
    publication = payload.get("publication", {})
    for key in ("preflight", "approval", "readback"):
        if publication.get(key) != "required":
            errors.append(f"publication.{key} 必须为 required")
    if not allow_planned:
        if run.get("status") in (None, "planned"):
            errors.append("delivery-data.json 仍是初始化骨架，不能作为产物或发布输入")
        periods = payload.get("periods", {}) or {}
        if periods.get("status") != "populated" or not periods.get("selected"):
            errors.append("periods 尚未完成填充，不能进入产物或发布阶段")
        for name in ("overall", "strict"):
            if payload.get("populations", {}).get(name, {}).get("count") is None:
                errors.append(f"populations.{name}.count 尚未确认")
        join_status = (payload.get("evidence", {}).get("join", {}) or {}).get("status")
        if join_status in (None, "pending", "not_started"):
            errors.append("evidence.join 尚未完成确认")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--allow-planned", action="store_true", help="仅校验初始化骨架；不可用于产物或发布前门禁")
    args = parser.parse_args()
    try:
        payload = json.loads(args.data.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print(json.dumps({"ok": False, "errors": [str(error)]}, ensure_ascii=False))
        return 2
    errors = validate(payload, allow_planned=args.allow_planned)
    print(json.dumps({"ok": not errors, "errors": errors, "run_id": payload.get("run", {}).get("run_id")}, ensure_ascii=False))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
