#!/usr/bin/env python3
"""Independent boundary for legacy delivery migration and repair bookkeeping."""
from __future__ import annotations

# Allow direct execution from a categorized subdirectory.
import sys as _sys
from pathlib import Path as _Path
_SCRIPTS_ROOT = _Path(__file__).resolve().parents[1]
if str(_SCRIPTS_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_SCRIPTS_ROOT))

import json
from pathlib import Path
from typing import Any

from core.foundry_core import now, sha256, stable_json_hash


def migration_manifest(source: str | Path, target: str | Path, *, run_id: str, operation: str) -> dict[str, Any]:
    """Create a hash-bound migration receipt; transformation remains explicit in its adapter."""
    source_path, target_path = Path(source), Path(target)
    if not source_path.is_file():
        raise FileNotFoundError(f"找不到迁移源: {source_path}")
    payload = {
        "schema_version": "migration-repair-1.0",
        "operation": operation,
        "run_id": run_id,
        "source": {"path": str(source_path), "sha256": sha256(source_path)},
        "target": {"path": str(target_path), "sha256": sha256(target_path) if target_path.is_file() else None},
        "generated_at": now(),
    }
    payload["manifest_hash"] = stable_json_hash(payload)
    return payload


def write_migration_manifest(path: str | Path, payload: dict[str, Any]) -> None:
    Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
