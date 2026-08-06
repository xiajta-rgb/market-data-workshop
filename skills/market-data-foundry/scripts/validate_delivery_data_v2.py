#!/usr/bin/env python3
"""Validate the unified MDF-DELIVERY-DATA-2 package envelope."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


REQUIRED = {
    "schema_version", "run", "mode", "sources", "populations", "periods",
    "metrics", "evidence", "artifacts", "publication",
}
MODES = {"standard_category", "nonstandard_cross_category"}


def validate(payload: dict) -> list[str]:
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
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    args = parser.parse_args()
    try:
        payload = json.loads(args.data.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print(json.dumps({"ok": False, "errors": [str(error)]}, ensure_ascii=False))
        return 2
    errors = validate(payload)
    print(json.dumps({"ok": not errors, "errors": errors, "run_id": payload.get("run", {}).get("run_id")}, ensure_ascii=False))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
