#!/usr/bin/env python3
"""Validate the explicit allowlist for reusable HTML cases.

The case pool is intentionally allowlist-only. Existing output files are not
implicitly reusable merely because they look complete or live under outputs/.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[4]
DEFAULT_REGISTRY = ROOT / "skills" / "market-data-foundry" / "assets" / "registries/case-pool-registry.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalize(path: str) -> str:
    return path.replace("\\", "/").lstrip("./")


def read_status(checklist: str) -> tuple[str | None, str | None]:
    status_match = re.search(r"^- 状态：`([^`]+)`", checklist, flags=re.MULTILINE)
    run_match = re.search(r"^- run_id：`([^`]+)`", checklist, flags=re.MULTILINE)
    return (status_match.group(1) if status_match else None, run_match.group(1) if run_match else None)


def validate(registry_path: Path, candidate_html: str | None = None) -> dict:
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    blockers: list[str] = []
    approved = registry.get("approved_cases", [])
    ids: set[str] = set()
    checked: list[dict] = []
    approved_paths: set[str] = set()
    excluded_prefixes = [normalize(str(item)) for item in registry.get("excluded_path_prefixes", [])]

    if registry.get("schema_version") != "MDF-CASE-POOL-1":
        blockers.append("案例注册表 schema_version 不正确")
    if registry.get("policy", {}).get("default_status") != "excluded":
        blockers.append("案例池必须默认排除未登记产物")

    for case in approved:
        case_id = str(case.get("case_id", ""))
        if not case_id or case_id in ids:
            blockers.append(f"case_id 缺失或重复：{case_id or '<empty>'}")
        ids.add(case_id)
        if case.get("status") != "approved":
            blockers.append(f"案例未标记 approved：{case_id}")

        html_rel = normalize(str(case.get("html_path", "")))
        approved_paths.add(html_rel)
        if any(html_rel.startswith(prefix) for prefix in excluded_prefixes):
            blockers.append(f"{case_id} 位于默认排除路径，不能登记为 approved")
        manifest_rel = normalize(str(case.get("manifest_path", "")))
        checklist_rel = normalize(str(case.get("checklist_path", "")))
        html_path = ROOT / html_rel
        manifest_path = ROOT / manifest_rel
        checklist_path = ROOT / checklist_rel
        for label, path in (("HTML", html_path), ("manifest", manifest_path), ("checklist", checklist_path)):
            if not path.is_file():
                blockers.append(f"{case_id} 缺少 {label}：{path}")
        if not (html_path.is_file() and manifest_path.is_file() and checklist_path.is_file()):
            continue

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        checklist_status, checklist_run_id = read_status(checklist_path.read_text(encoding="utf-8"))
        expected_run_id = str(case.get("validation_run_id", ""))
        if manifest.get("status") != "PASS":
            blockers.append(f"{case_id} manifest 不是 PASS")
        if manifest.get("blockers"):
            blockers.append(f"{case_id} manifest 仍有 blockers")
        if manifest.get("structural_checks", {}).get("style_contract", {}).get("violations"):
            blockers.append(f"{case_id} CSS/style contract 仍有 violations")
        if checklist_status != "PASS":
            blockers.append(f"{case_id} checklist 不是 PASS")
        if manifest.get("run_id") != expected_run_id or checklist_run_id != expected_run_id:
            blockers.append(f"{case_id} manifest/checklist/run_id 不一致")
        manifest_html = normalize(str(manifest.get("inputs", {}).get("html", {}).get("path", "")))
        if manifest_html != html_rel:
            blockers.append(f"{case_id} manifest HTML 路径与注册表不一致")
        actual_hash = sha256(html_path)
        manifest_hash = str(manifest.get("inputs", {}).get("html", {}).get("sha256", ""))
        if actual_hash != manifest_hash:
            blockers.append(f"{case_id} HTML 哈希与 manifest 不一致")
        registered_hash = str(case.get("html_sha256", ""))
        if actual_hash != registered_hash:
            blockers.append(f"{case_id} HTML 哈希与案例注册表不一致，需要重新验收")
        package_rel = normalize(str(case.get("package_path", "")))
        case_manifest_rel = normalize(str(case.get("case_manifest_path", "")))
        capability_rel = normalize(str(case.get("capability_map_path", "")))
        demo_rel = normalize(str(case.get("demo_path", "")))
        package_path = ROOT / package_rel if package_rel else None
        package_files = [
            ("case_manifest", ROOT / case_manifest_rel),
            ("capability_map", ROOT / capability_rel),
            ("demo_script", ROOT / demo_rel),
        ]
        if package_path is None or not package_path.is_dir():
            blockers.append(f"{case_id} 缺少案例包目录：{package_rel or '<empty>'}")
        for label, path in package_files:
            if not path.is_file():
                blockers.append(f"{case_id} 缺少案例包文件 {label}：{path}")
        if package_files[0][1].is_file():
            package_manifest = json.loads(package_files[0][1].read_text(encoding="utf-8"))
            if package_manifest.get("case_id") != case_id:
                blockers.append(f"{case_id} 案例包 case_id 不一致")
            if package_manifest.get("status") != "approved":
                blockers.append(f"{case_id} 案例包尚未标记 approved")
            screenshot_paths = package_manifest.get("screenshots", [])
            for screenshot in screenshot_paths:
                screenshot_path = (package_path / screenshot) if package_path else ROOT / str(screenshot)
                if not screenshot_path.is_file():
                    blockers.append(f"{case_id} 缺少案例截图：{screenshot_path}")
        checked.append({"case_id": case_id, "category": case.get("category"), "run_id": expected_run_id, "sha256": actual_hash})

    if candidate_html is not None:
        candidate_rel = normalize(candidate_html)
        if candidate_rel not in approved_paths:
            blockers.append(f"候选 HTML 未在 approved 案例白名单中：{candidate_rel}")

    return {
        "ok": not blockers,
        "schema_version": registry.get("schema_version"),
        "registry": normalize(str(registry_path.relative_to(ROOT))) if registry_path.is_relative_to(ROOT) else str(registry_path),
        "approved_count": len(approved),
        "checked_count": len(checked),
        "excluded_by_default": True,
        "candidate_checked": normalize(candidate_html) if candidate_html is not None else None,
        "blockers": blockers,
        "approved_cases": checked,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument("--candidate-html", help="可选：检查某个 HTML 是否在 approved 案例白名单中")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = validate(args.registry.resolve(), args.candidate_html)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)


if __name__ == "__main__":
    main()
