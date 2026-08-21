#!/usr/bin/env python3
"""Validate the governed cross-layer change surface for Market Data Foundry.

This is intentionally a small, static gate. It does not decide whether a
particular patch is semantically correct; it verifies that the registered
generator, contracts, renderer, validators and regression surfaces exist and
are linked to the Skill.  Generated HTML is therefore never treated as the
source of truth for an implementation change.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


SKILL_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = SKILL_ROOT.parents[1]
DEFAULT_CONTRACT = SKILL_ROOT / "assets" / "registries/change-surface-contract.json"


def _resolve_registered_path(value: str) -> Path:
    """Resolve a path in the contract, accepting Skill or repository roots."""
    relative = Path(value)
    candidate = (SKILL_ROOT / relative).resolve()
    if candidate.is_file():
        return candidate
    return (REPOSITORY_ROOT / relative).resolve()


def validate(contract_path: Path) -> dict[str, Any]:
    errors: list[str] = []
    if not contract_path.is_file():
        return {"ok": False, "errors": [f"change surface contract 不存在: {contract_path}"]}
    try:
        contract = json.loads(contract_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"ok": False, "errors": [f"change surface contract 无法读取: {exc}"]}

    if contract.get("schema_version") != "MDF-CHANGE-SURFACE-1":
        errors.append("change surface contract schema_version 不正确")
    layers = contract.get("layers")
    if not isinstance(layers, list) or not layers:
        errors.append("change surface contract 缺少 layers")
        layers = []

    ids: set[str] = set()
    registered_paths: set[str] = set()
    for layer in layers:
        if not isinstance(layer, dict) or not layer.get("id") or not layer.get("paths"):
            errors.append(f"层登记不完整: {layer!r}")
            continue
        layer_id = str(layer["id"])
        if layer_id in ids:
            errors.append(f"层 ID 重复: {layer_id}")
        ids.add(layer_id)
        for raw_path in layer.get("paths", []):
            value = str(raw_path)
            if value in registered_paths:
                errors.append(f"层路径重复登记: {value}")
            registered_paths.add(value)
            path = _resolve_registered_path(value)
            if not path.is_file():
                errors.append(f"跨层登记文件不存在: {value}")

    for raw_path in contract.get("entrypoints", []):
        path = (REPOSITORY_ROOT / str(raw_path)).resolve()
        if not path.is_file():
            errors.append(f"统一生成入口不存在: {raw_path}")

    skill_text = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8") if (SKILL_ROOT / "SKILL.md").is_file() else ""
    for marker in contract.get("required_markers", []):
        if str(marker) not in skill_text:
            errors.append(f"SKILL.md 未声明跨层门禁标记: {marker}")

    result = {
        "ok": not errors,
        "schema_version": contract.get("schema_version"),
        "contract": str(contract_path),
        "layer_count": len(layers),
        "registered_path_count": len(registered_paths),
        "errors": errors,
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Market Data Foundry cross-layer change surface")
    parser.add_argument("--contract", type=Path, default=DEFAULT_CONTRACT)
    parser.add_argument("--json", action="store_true", help="输出 JSON 结果")
    args = parser.parse_args()
    result = validate(args.contract.resolve())
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif result["ok"]:
        print(f"cross-layer change surface validation passed ({result['layer_count']} layers, {result['registered_path_count']} files)")
    else:
        print("cross-layer change surface validation failed")
        for error in result["errors"]:
            print(f"- {error}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
