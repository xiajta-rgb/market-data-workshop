#!/usr/bin/env python3
"""Fail closed when available apparel material evidence is omitted from analysis."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--insights", type=Path, required=True)
    parser.add_argument("--history", type=Path, default=None)
    args = parser.parse_args()
    data = json.loads(args.data.read_text(encoding="utf-8"))
    insights = json.loads(args.insights.read_text(encoding="utf-8"))
    errors: list[str] = []
    structure = data.get("structure_summary", {}) or data.get("metrics", {}).get("structures", {})
    material_rows = structure.get("materials", []) or structure.get("top_materials", [])
    material_field = data.get("structure_dimensions", {}).get("material") or data.get("metrics", {}).get("lineage", {}).get("material_field")
    material_available = bool(material_field and material_rows)
    history_summary = data.get("history_structure_summary", {}) or data.get("evidence", {}).get("history_structure_summary", {})
    history_material_available = bool(history_summary.get("by_material"))
    if args.history and args.history.is_file():
        payload = json.loads(args.history.read_text(encoding="utf-8"))
        products = payload if isinstance(payload, list) else payload.get("products", [])
        candidates = {"面料", "面料成分", "面料风格", "面料组织", "材质", "Fabric type", "Material"}
        history_material_available = history_material_available or any(c in row for row in products for c in candidates)
    searchable = json.dumps(insights, ensure_ascii=False)
    if material_available and not any(term in searchable for term in ("面料成分", "面料风格", "材质", "面料")):
        errors.append("市场数据存在面料维度，但洞察没有形成面料战略结论")
    if history_material_available and not any(term in searchable for term in ("我司历史面料", "历史面料", "面料承接", "面料空白", "面料收缩")):
        errors.append("我司历史数据存在面料字段，但洞察没有形成历史面料承接解读")
    result = {
        "ok": not errors,
        "material_available": material_available,
        "history_material_available": history_material_available,
        "errors": errors,
    }
    print(json.dumps(result, ensure_ascii=False))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
