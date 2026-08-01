#!/usr/bin/env python3
"""Validate knowledge and generated-asset registries without creating artifacts."""
from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = ROOT.parents[1]
knowledge = json.loads((ROOT / "references" / "knowledge-index.json").read_text(encoding="utf-8"))
assert knowledge.get("schema_version") == "market-data-foundry-knowledge-1.0"
entries = knowledge.get("entries", [])
assert entries and len({entry["id"] for entry in entries}) == len(entries)
for entry in entries:
    assert (ROOT / "references" / entry["path"]).is_file(), entry["path"]
    assert entry.get("authority") and entry.get("applies_to") and entry.get("validated_by"), entry["id"]
asset_root = REPOSITORY / "assets" / "generated-market-data-foundry"
assets = json.loads((asset_root / "manifest.json").read_text(encoding="utf-8"))
current = [item for item in assets.get("collections", []) if item.get("status") == "current"]
assert len(current) == 1, "资产库必须只有一个 current 集合"
for relative in assets.get("required_current_files", []):
    assert (asset_root / relative).is_file(), relative
print("governance registry validation passed")
