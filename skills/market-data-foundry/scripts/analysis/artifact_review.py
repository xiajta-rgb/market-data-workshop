#!/usr/bin/env python3
"""Read-only publication gate for reviewed delivery artifacts."""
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

from core.foundry_core import sha256


def reviewed_artifact_state(manifest_path: Path, artifact_type: str | None = None) -> dict[str, Any]:
    """Validate a delivery manifest without importing visual generation code."""
    if not manifest_path.is_file():
        return {"approved": False, "reason": f"找不到视觉复核清单：{manifest_path}"}
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    if artifact_type and payload.get("artifact_type") != artifact_type:
        return {"approved": False, "reason": f"视觉复核清单类型不是 {artifact_type}"}
    artifact = Path(payload.get("artifact_path", ""))
    if not artifact.is_file() or sha256(artifact) != payload.get("artifact_sha256"):
        return {"approved": False, "reason": "复核后产物已变更或不存在"}
    reviewed = (
        payload.get("automatic_review", {}).get("automatic_status") == "passed"
        and payload.get("render_review", {}).get("status") == "reviewed"
        and payload.get("human_review", {}).get("status") == "approved"
        and payload.get("publication_gate", {}).get("status") == "approved"
    )
    return {"approved": reviewed, "reason": "approved" if reviewed else "视觉复核尚未完整通过", "manifest": payload}
