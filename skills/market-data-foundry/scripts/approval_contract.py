#!/usr/bin/env python3
"""Immutable analysis-approval contract shared by all analysis routes."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from foundry_core import sha256, stable_json_hash


SCHEMA_VERSION = "analysis-approval-1.0"


def load_analysis_approval(path: str | Path) -> dict[str, Any]:
    """Load an approval only when its signed payload has not changed."""
    approval = json.loads(Path(path).read_text(encoding="utf-8"))
    unsigned = {key: value for key, value in approval.items() if key != "approval_hash"}
    if approval.get("schema_version") != SCHEMA_VERSION or stable_json_hash(unsigned) != approval.get("approval_hash"):
        raise ValueError("分析确认文件无效或已被修改")
    return approval


def validate_approved_sources(approval: dict[str, Any]) -> None:
    """Reject a route when any source changed after the user decision."""
    for raw_path, expected_hash in approval.get("source_hashes", {}).items():
        path = Path(raw_path)
        if not path.is_file() or sha256(path) != expected_hash:
            raise ValueError(f"用户确认后的源数据已变化：{path}；必须重新规划并确认")


def approved_pivot(approval: dict[str, Any], dimensions: list[str], metrics: list[str]) -> bool:
    """Check the exact approved pivot rather than inferring user intent."""
    return any(item.get("rows") == dimensions and item.get("metrics") == metrics for item in approval.get("selected_pivots", []))
