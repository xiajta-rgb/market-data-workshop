#!/usr/bin/env python3
"""Independent delivery-artifact audit and human approval boundary."""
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

from core.foundry_core import sha256, now
from core.market_visuals import approve_visual_review


def record_visual_review(manifest: str | Path, reviewer: str, approval_id: str, notes: str = "") -> dict[str, Any]:
    """Record a human review without importing market-analysis logic."""
    return approve_visual_review(Path(manifest), reviewer, approval_id, notes)


def audit_manifest(manifest: str | Path, artifact_type: str | None = None) -> dict[str, Any]:
    """Read-only audit of artifact hash, automatic checks, render review and approval."""
    manifest_path = Path(manifest)
    if not manifest_path.is_file():
        return {"ok": False, "reason": f"找不到审计清单：{manifest_path}"}
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    if artifact_type and payload.get("artifact_type") != artifact_type:
        return {"ok": False, "reason": f"审计清单类型不是 {artifact_type}"}
    artifact = Path(payload.get("artifact_path", ""))
    if not artifact.is_file() or sha256(artifact) != payload.get("artifact_sha256"):
        return {"ok": False, "reason": "产物不存在或哈希已变化"}
    checks = {
        "automatic": payload.get("automatic_review", {}).get("automatic_status") == "passed",
        "render": payload.get("render_review", {}).get("status") == "reviewed",
        "human": payload.get("human_review", {}).get("status") == "approved",
        "publication": payload.get("publication_gate", {}).get("status") == "approved",
    }
    return {"ok": all(checks.values()), "checks": checks, "artifact_sha256": payload.get("artifact_sha256"), "manifest": payload}


def write_audit_receipt(path: str | Path, result: dict[str, Any], run_id: str = "") -> None:
    payload = {"schema_version": "delivery-audit-1.0", "generated_at": now(), "run_id": run_id, **result}
    Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
