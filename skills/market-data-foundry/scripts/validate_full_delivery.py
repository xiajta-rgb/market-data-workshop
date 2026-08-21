"""One fail-closed gate for the fixed FULL_DELIVERY_V1 cloud artifacts."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def run(script: str, args: list[str]) -> dict:
    completed = subprocess.run(
        [sys.executable, "-X", "utf8", str(ROOT / script), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    lines = [line for line in completed.stdout.splitlines() if line.strip()]
    payload = json.loads(lines[-1]) if lines else {"ok": False, "errors": [completed.stderr.strip() or "no validator output"]}
    if completed.returncode and payload.get("ok", False):
        payload = {"ok": False, "errors": [completed.stderr.strip() or "validator exited unsuccessfully"]}
    return payload


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--doc", required=True)
    parser.add_argument("--history-images", required=True, type=int)
    parser.add_argument("--spreadsheet-token", required=True)
    parser.add_argument("--delivery-data", default="", help="正式批次必须提供 MDF-DELIVERY-DATA-2 的统一 delivery-data.json")
    parser.add_argument("--insights", default="", help="必须提供通过深度门禁的洞察 JSON")
    parser.add_argument("--required-sheets", default="", help="已废弃：V2 只接受固定模板子表")
    args = parser.parse_args()
    workbook = run("validate_online_workbook.py", ["--spreadsheet-token", args.spreadsheet_token])
    brief = run("validate_cloud_brief.py", [
        "--doc", args.doc,
        "--require-history-images", str(args.history_images),
        "--require-deep-insights",
    ])
    template = run("governance/validate_delivery_template.py", [
        "--doc", args.doc, "--spreadsheet-token", args.spreadsheet_token,
    ])
    canonical = run("governance/validate_delivery_data_v2.py", ["--data", args.delivery_data]) if args.delivery_data else {"ok": False, "errors": ["missing canonical delivery-data.json"]}
    data = run("governance/validate_delivery_data.py", ["--data", args.delivery_data]) if args.delivery_data else {"ok": False, "errors": ["missing canonical delivery-data.json"]}
    insights = run("governance/validate_insight_depth.py", ["--insights", args.insights]) if args.insights else {"ok": False, "errors": ["missing validated insights.json"]}
    insight_alignment = run("governance/validate_insight_alignment.py", ["--data", args.delivery_data, "--insights", args.insights]) if args.delivery_data and args.insights else {"ok": False, "errors": ["missing data or insights for alignment validation"]}
    decision_quality = run("governance/audit_decision_quality.py", ["--data", args.delivery_data, "--insights", args.insights, "--strict"]) if args.delivery_data and args.insights else {"ok": False, "errors": ["missing data or insights for decision-quality audit"]}
    presented = run("governance/validate_delivery_data_presented.py", ["--doc", args.doc, "--data", args.delivery_data]) if args.delivery_data else {"ok": False, "errors": ["missing canonical delivery-data.json"]}
    planning = run("governance/validate_project_decision_chain.py", ["--doc", args.doc])
    research_summary = run("governance/validate_research_summary.py", ["--doc", args.doc])
    result = {
        "ok": bool(canonical.get("ok")) and bool(workbook.get("ok")) and bool(brief.get("ok")) and bool(template.get("ok")) and bool(data.get("ok")) and bool(insights.get("ok")) and bool(insight_alignment.get("ok")) and bool(decision_quality.get("ok")) and bool(presented.get("ok")) and bool(planning.get("ok")) and bool(research_summary.get("ok")),
        "full_delivery_version": "FULL_DELIVERY_V2",
        "workbook": workbook,
        "canonical_data": canonical,
        "brief": brief,
        "template": template,
        "data": data,
        "insights": insights,
        "insight_alignment": insight_alignment,
        "decision_quality": decision_quality,
        "presented": presented,
        "planning": planning,
        "research_summary": research_summary,
    }
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
