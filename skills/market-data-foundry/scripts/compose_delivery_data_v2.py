#!/usr/bin/env python3
"""Wrap an existing MDF-DATA-CONTRACT-1 summary in the unified v2 envelope."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from foundry_core import stable_json_hash


def compose(legacy_path: Path, package_path: Path, output: Path) -> dict[str, Any]:
    legacy = json.loads(legacy_path.read_text(encoding="utf-8"))
    package = json.loads(package_path.read_text(encoding="utf-8"))
    if legacy.get("schema_version") != "MDF-DATA-CONTRACT-1":
        raise ValueError("legacy 数据包必须是 MDF-DATA-CONTRACT-1")
    package["periods"] = {
        "selected": legacy.get("market_periods", []),
        "comparison": [],
        "status": "populated",
    }
    package["metrics"] = {
        "summary": legacy.get("history_metrics", {}),
        "structures": legacy.get("structure_summary", {}),
        "lineage": {
            "legacy_contract": "MDF-DATA-CONTRACT-1",
            "legacy_source": str(legacy_path.resolve()),
        },
    }
    package["evidence"]["legacy_contract"] = {
        "schema_version": legacy.get("schema_version"),
        "history_style_count": legacy.get("history_style_count"),
        "structure_dimensions": legacy.get("structure_dimensions", {}),
        "history_structure_summary": legacy.get("history_structure_summary", {}),
    }
    package["run"]["status"] = "composed"
    package["run"]["source_contract"] = "MDF-DATA-CONTRACT-1"
    package["run"]["package_hash"] = None
    package["run"]["package_hash"] = stable_json_hash(package)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(package, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True, "output": str(output), "run_id": package["run"]["run_id"], "mode": package["mode"]["id"]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--legacy-data", type=Path, required=True)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = compose(args.legacy_data, args.package, args.output)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
