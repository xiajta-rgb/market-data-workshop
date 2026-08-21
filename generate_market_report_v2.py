"""Compatibility wrapper for the canonical MDF HTML production pipeline.

The historical v2 renderer is retired. This file remains as a stable local
command name, but delegates preparation, facts generation, layout analysis,
HTML rendering, and manifest creation to the registered Market Data Foundry
entrypoints.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "config" / "long-polo.json"
CHANGE_SURFACE_CONTRACT = ROOT / "skills" / "market-data-foundry" / "assets" / "change-surface-contract.json"
PYTHON = Path(os.environ.get("MDF_PYTHON") or sys.executable)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_project_dotenv() -> None:
    """Load the workspace .env without overriding explicit shell variables."""
    env_path = ROOT / ".env"
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def run(command: list[str]) -> None:
    subprocess.run(command, cwd=ROOT, check=True)


def load_config() -> dict:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    required = ("market_source", "output_root", "history_category_contains", "title")
    missing = [key for key in required if not config.get(key)]
    if missing:
        raise RuntimeError(f"运行配置缺少字段: {', '.join(missing)}")
    return config


def resolve_path(value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else ROOT / path


def main() -> int:
    load_project_dotenv()
    config = load_config()
    run_id = f"mdf-standard_category-{uuid.uuid4().hex[:12]}"
    # Fail closed before touching an output directory if the registered
    # generator/Skill/renderer/validator architecture has drifted.
    run([
        str(PYTHON), "-X", "utf8",
        str(ROOT / "skills" / "market-data-foundry" / "scripts" / "validate_change_surface.py"),
        "--contract", str(CHANGE_SURFACE_CONTRACT),
    ])
    run([str(PYTHON), "-X", "utf8", str(ROOT / "scripts" / "prepare_long_polo_delivery.py"), "--config", str(CONFIG), "--run-id", run_id])
    canonical_dir = resolve_path(str(config["output_root"])) / run_id
    report_dir = canonical_dir / "report"
    history = canonical_dir / "history-products.json"
    layout = canonical_dir / "layout-summary" / "product_layout_summary.json"
    canonical_delivery = canonical_dir / "full-delivery" / "delivery-data.json"
    html_path = report_dir / "长polo_站内站外市场分析报告.html"
    delivery_path = report_dir / "delivery-data.json"
    manifest_path = report_dir / "长polo_站内站外市场分析报告.html-delivery-manifest.json"
    facts_path = report_dir / "analysis-facts.json"
    insight_policy = resolve_path(str(config.get("insight_policy", "config/insight-policy.json")))
    evidence_path = report_dir / "insight-evidence.json"
    insights_path = report_dir / "insights.json"
    context_path = canonical_dir / "run-context.json"
    source = resolve_path(str(config["market_source"]))
    scope = str(config["history_category_contains"])
    report_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(canonical_delivery, delivery_path)
    run([
        str(PYTHON), "-X", "utf8", str(ROOT / "scripts" / "build_market_history_html.py"),
        "--market-delivery", str(delivery_path), "--market-source", str(source), "--history", str(history),
        "--layout-summary", str(layout), "--history-category-contains", scope,
        "--title", str(config["title"]), "--output", str(html_path),
        "--insight-policy", str(insight_policy),
    ])
    insight_status = {
        "mode": "evidence_only",
        "status": "not_attempted",
        "reason": "AI 洞察尚未生成；HTML 保持证据报告模式",
        "policy": str(insight_policy),
    }
    # Never let a previous run's insight payload leak into an evidence-only run.
    insights_path.unlink(missing_ok=True)
    token = os.environ.get("ANTHROPIC_AUTH_TOKEN") or os.environ.get("OPENAI_API_KEY")
    base_url = os.environ.get("ANTHROPIC_BASE_URL") or os.environ.get("OPENAI_BASE_URL")
    generator = ROOT / "skills" / "market-data-foundry" / "scripts" / "generate_module_insights.py"
    evidence_validator = ROOT / "skills" / "market-data-foundry" / "scripts" / "validate_insight_evidence.py"
    depth_validator = ROOT / "skills" / "market-data-foundry" / "scripts" / "validate_insight_depth.py"
    if token and base_url and evidence_path.exists():
        result = subprocess.run([
            str(PYTHON), "-X", "utf8", str(generator),
            "--delivery-data", str(delivery_path), "--evidence", str(evidence_path),
            "--policy", str(insight_policy), "--output", str(insights_path),
        ], cwd=ROOT, text=True, capture_output=True)
        if result.returncode == 0 and insights_path.exists():
            depth = subprocess.run([
                str(PYTHON), "-X", "utf8", str(depth_validator), "--insights", str(insights_path), "--policy", str(insight_policy),
            ], cwd=ROOT, text=True, capture_output=True)
            refs = subprocess.run([
                str(PYTHON), "-X", "utf8", str(evidence_validator), "--evidence", str(evidence_path), "--insights", str(insights_path),
            ], cwd=ROOT, text=True, capture_output=True)
            if depth.returncode == 0 and refs.returncode == 0:
                insight_status = {"mode": "ai_validated", "status": "validated", "policy": str(insight_policy), "generator": str(generator)}
                run([
                    str(PYTHON), "-X", "utf8", str(ROOT / "scripts" / "build_market_history_html.py"),
                    "--market-delivery", str(delivery_path), "--market-source", str(source), "--history", str(history),
                    "--layout-summary", str(layout), "--history-category-contains", scope,
                    "--title", str(config["title"]), "--output", str(html_path),
                    "--insights", str(insights_path), "--insight-policy", str(insight_policy),
                ])
            else:
                insights_path.unlink(missing_ok=True)
                insight_status = {"mode": "evidence_only", "status": "rejected", "reason": "AI 输出未通过深度或事实引用校验", "policy": str(insight_policy)}
        else:
            insights_path.unlink(missing_ok=True)
            detail = (result.stdout or result.stderr or "").strip().replace("\r", " ").replace("\n", " ")[-500:]
            insight_status = {"mode": "evidence_only", "status": "generation_failed", "reason": "AI 网关未返回可用洞察", "detail": detail, "policy": str(insight_policy)}
    elif not token or not base_url:
        insight_status = {"mode": "evidence_only", "status": "not_configured", "reason": "未配置 AI 网关凭证或地址", "policy": str(insight_policy)}
    else:
        insight_status = {"mode": "evidence_only", "status": "evidence_missing", "reason": "未生成同源组合证据包", "policy": str(insight_policy)}
    context = json.loads(context_path.read_text(encoding="utf-8")) if context_path.exists() else {"run_id": run_id}
    context["insight"] = insight_status
    context["insight_policy"] = {"path": str(insight_policy), "sha256": sha256(insight_policy) if insight_policy.exists() else "missing"}
    context["change_surface_contract"] = {
        "path": str(CHANGE_SURFACE_CONTRACT),
        "schema_version": "MDF-CHANGE-SURFACE-1",
        "sha256": sha256(CHANGE_SURFACE_CONTRACT) if CHANGE_SURFACE_CONTRACT.exists() else "missing",
    }
    context_path.write_text(json.dumps(context, ensure_ascii=False, indent=2), encoding="utf-8")
    delivery = json.loads(delivery_path.read_text(encoding="utf-8"))
    if delivery.get("run", {}).get("run_id") != run_id:
        raise RuntimeError("报告副本的 delivery run_id 与本次运行不一致")
    history_payload = json.loads(history.read_text(encoding="utf-8"))
    facts = json.loads(facts_path.read_text(encoding="utf-8")) if facts_path.exists() else {}
    html = html_path.read_text(encoding="utf-8")
    slot_ids = re.findall(r'data-mdf-module-slot="([^"]+)"', html)
    modules = []
    for slot_id in dict.fromkeys(slot_ids):
        block = re.search(rf'<!-- MDF-MODULE:{re.escape(slot_id)}:START -->(.*?)<!-- MDF-MODULE:{re.escape(slot_id)}:END -->', html, flags=re.S)
        snippet = block.group(1) if block else ""
        modules.append({"id": slot_id, "status": "omitted_by_policy" if 'data-mdf-empty="true"' in snippet[:5000] else "rendered"})
    manifest = {
        "schema_version": "MDF-HTML-PRODUCT-DEFINITION-V1",
        "template_version": "1.0.0",
        "run_id": run_id,
        "title": str(config["title"]),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scope": {"history_category_contains": scope, "history_records": len(history_payload.get("products", [])), "history_layout": "按品名完全相同值合并"},
        "sources": {
            "market_source": {"path": str(source), "sha256": sha256(source)},
            "delivery_data": {"path": str(delivery_path), "sha256": sha256(delivery_path)},
            "history_source": {"path": str(history), "sha256": sha256(history)},
            "layout_summary": {"path": str(layout), "sha256": sha256(layout)},
            "analysis_facts": {"path": str(facts_path), "sha256": sha256(facts_path) if facts_path.exists() else "missing", "facts_hash": facts.get("facts_hash")},
            "insight_evidence": {"path": str(evidence_path), "sha256": sha256(evidence_path) if evidence_path.exists() else "missing"},
            "insights": {"path": str(insights_path), "sha256": sha256(insights_path) if insights_path.exists() else "not_generated"},
        },
        "run_context": {"path": str(context_path), "sha256": sha256(context_path) if context_path.exists() else "missing"},
        "architecture_contract": {
            "path": str(CHANGE_SURFACE_CONTRACT),
            "schema_version": "MDF-CHANGE-SURFACE-1",
            "sha256": sha256(CHANGE_SURFACE_CONTRACT) if CHANGE_SURFACE_CONTRACT.exists() else "missing",
        },
        "modules": modules,
        "insight": insight_status,
        "structure": {
            "tables": html.count("<table"),
            "conclusions": html.count('class="conclusions"'),
            "images": html.count("<img"),
            "visible_url_count": len(re.findall(r"https?://", re.sub(r"data:image/[^;]+;base64,[A-Za-z0-9+/=]+", "", html))),
            "required_visual_primitives": [".wrap", ".table-wrap", ".bar-track/.bar-fill", ".conclusions/.conclusion", "@media"],
        },
        "missing_fields": ([
            {"field": "我司历史/研发组别", "action": "源表未提供，历史研发组别模块按政策省略"},
        ] if not any(str(item.get("研发组别") or "").strip() for item in history_payload.get("products", [])) else []) + [
            {"field": "我司历史/成功规则", "action": "未声明成功字段和值集合，不计算成功率"},
        ],
        "reusable_assets": {
            "profile": "MDF-HTML-PRODUCT-DEFINITION-V1",
            "generator": "scripts/build_market_history_html.py",
            "wrapper": "generate_market_report_v2.py",
            "insight_generator": "skills/market-data-foundry/scripts/generate_module_insights.py",
            "insight_validators": ["skills/market-data-foundry/scripts/validate_insight_depth.py", "skills/market-data-foundry/scripts/validate_insight_evidence.py"],
            "skill": "skills/market-data-foundry/SKILL.md",
            "change_surface_contract": "skills/market-data-foundry/assets/change-surface-contract.json",
        },
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    latest_pointer = resolve_path(str(config["output_root"])) / "latest-run.json"
    latest_pointer.write_text(json.dumps({"run_id": run_id, "report": str(html_path), "manifest": str(manifest_path), "updated_at": datetime.now(timezone.utc).isoformat()}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "html": str(html_path), "manifest": str(manifest_path), "run_id": manifest["run_id"], "history_records": len(history_payload.get("products", [])), "tables": manifest["structure"]["tables"], "images": manifest["structure"]["images"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
