#!/usr/bin/env python3
"""Validate knowledge and generated-asset registries without creating artifacts."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = ROOT.parents[1]
knowledge = json.loads((ROOT / "references" / "knowledge-index.json").read_text(encoding="utf-8"))
assert knowledge.get("schema_version") == "market-data-foundry-knowledge-1.0"
entries = knowledge.get("entries", [])
assert entries and len({entry["id"] for entry in entries}) == len(entries)
skill_text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
coverage = json.loads((ROOT / "references" / "route-coverage.json").read_text(encoding="utf-8"))
assert coverage.get("schema_version") == "market-data-foundry-route-coverage-1.0"
routes = coverage.get("routes", [])
assert routes and len({route["id"] for route in routes}) == len(routes)
covered_paths: set[str] = set()
for route in routes:
    assert route.get("id") and route.get("label") and route.get("anchor"), route
    assert route["anchor"] in skill_text, f"路由未登记到 SKILL.md: {route['id']}"
    for implementation in route.get("implementations", []):
        assert (ROOT / "scripts" / implementation).is_file(), f"路由实现不存在: {route['id']} -> {implementation}"
    for relative in route.get("references", []):
        covered_paths.add(relative)
        candidate = (ROOT / "references" / relative).resolve()
        if relative.startswith("../"):
            candidate = (ROOT / "references" / relative).resolve()
        assert candidate.is_file(), f"路由引用不存在: {route['id']} -> {relative}"
indexed_paths = {entry["path"] for entry in entries}
assert covered_paths.issubset(indexed_paths), f"路由引用未进入知识索引: {sorted(covered_paths - indexed_paths)}"
reference_root = ROOT / "references"
reference_paths = {
    path.relative_to(reference_root).as_posix()
    for path in reference_root.rglob("*.md")
}
assert reference_paths.issubset(covered_paths), f"参考文件未绑定自然语言路由: {sorted(reference_paths - covered_paths)}"
for entry in entries:
    assert (ROOT / "references" / entry["path"]).is_file(), entry["path"]
    assert entry.get("authority") and entry.get("applies_to") and entry.get("validated_by"), entry["id"]

# Process modules must remain independently importable.  These boundaries
# prevent a compatibility facade from becoming a new dependency cycle.
for module in ("analysis/analysis_planning.py", "analysis/pivot_analysis.py", "core/workbook_delivery.py", "core/report_delivery.py", "core/delivery_audit.py", "delivery/migration_repair.py", "core/product_layout.py"):
    text = (ROOT / "scripts" / module).read_text(encoding="utf-8")
    assert "from market_data import" not in text and "import market_data" not in text, module
    assert "from market_profile import" not in text and "import market_profile" not in text, module
asset_root = REPOSITORY / "assets" / "generated-market-data-foundry"
assets = json.loads((asset_root / "manifest.json").read_text(encoding="utf-8"))
current = [item for item in assets.get("collections", []) if item.get("status") == "current"]
assert len(current) == 1, "资产库必须只有一个 current 集合"
for relative in assets.get("required_current_files", []):
    assert (asset_root / relative).is_file(), relative

# Every implementation change must have a registered Skill/generator/render/
# validation surface.  Keep this as a governance gate so a new HTML-only
# shortcut cannot silently bypass the canonical architecture.
change_surface_validator = ROOT / "scripts" / "validate_change_surface.py"
change_surface_contract = ROOT / "assets" / "registries/change-surface-contract.json"
checked = subprocess.run(
    [sys.executable, "-X", "utf8", str(change_surface_validator), "--contract", str(change_surface_contract)],
    cwd=REPOSITORY,
    capture_output=True,
    text=True,
    encoding="utf-8",
)
assert checked.returncode == 0, checked.stdout + checked.stderr
decision_value_validator = ROOT / "scripts" / "governance" / "validate_decision_value.py"
decision_checked = subprocess.run(
    [sys.executable, "-X", "utf8", str(decision_value_validator)],
    cwd=REPOSITORY,
    capture_output=True,
    text=True,
    encoding="utf-8",
)
assert decision_checked.returncode == 0, decision_checked.stdout + decision_checked.stderr
print("governance registry validation passed")
