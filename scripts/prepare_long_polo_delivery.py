from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import json
import mimetypes
import os
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "config" / "long-polo.json"

# Keep the historical source contract in one place.  The previous successful
# history refresh treated 研发组别 as a first-class Product Performance field;
# the delivery preparation step must preserve it instead of silently dropping
# it while producing the layout CSV.
HISTORY_LAYOUT_FIELDS = [
    "品名", "商品品类", "最早上架", "销售额", "销量", "图片",
    "产品等级", "爆款等级", "季节", "主面料", "研发组别", "父asin",
]
RD_GROUP_ALIASES = ("研发组别", "研发小组", "开发组别")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def stable_hash(payload: object) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def clean(value: object) -> str:
    return "" if value is None else " ".join(str(value).replace("\r", " ").replace("\n", " ").split()).strip()


def normalize_owned_fields(row: dict) -> dict:
    """Restore the canonical RD-group field used by all downstream modules."""
    if not clean(row.get("研发组别")):
        for alias in RD_GROUP_ALIASES[1:]:
            value = clean(row.get(alias))
            if value:
                row["研发组别"] = value
                break
    return row


def load_config(path: Path) -> dict:
    config = json.loads(path.read_text(encoding="utf-8"))
    required = ("market_source", "base_snapshot", "output_root", "history_category_contains", "title")
    missing = [key for key in required if not config.get(key)]
    if missing:
        raise RuntimeError(f"运行配置缺少字段: {', '.join(missing)}")
    return config


def resolve_path(value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else ROOT / path


def audit_snapshot(path: Path, max_age_hours: float) -> tuple[dict, list[dict], dict]:
    if not path.is_file():
        raise RuntimeError(f"Base 快照不存在: {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    source = payload.get("source") or {}
    rows = payload.get("records")
    if not isinstance(rows, list) or not rows:
        raise RuntimeError("Base 快照没有记录，拒绝生成")
    if source.get("has_more") is not False:
        raise RuntimeError("Base 快照未确认 has_more=false，拒绝使用不完整历史源")
    pages = source.get("pages") or []
    if not pages or any(page.get("has_more") is not False for page in pages):
        raise RuntimeError("Base 快照分页元数据不完整，拒绝使用")
    if source.get("rev") in (None, "") or not source.get("fetched_at"):
        raise RuntimeError("Base 快照缺少 rev 或 fetched_at，拒绝使用")
    try:
        fetched_at = datetime.fromisoformat(str(source["fetched_at"]).replace("Z", "+00:00"))
        if fetched_at.tzinfo is None:
            fetched_at = fetched_at.replace(tzinfo=timezone.utc)
    except ValueError as error:
        raise RuntimeError("Base 快照 fetched_at 无法解析，拒绝使用") from error
    age_hours = max(0.0, (datetime.now(timezone.utc) - fetched_at.astimezone(timezone.utc)).total_seconds() / 3600)
    if age_hours > max_age_hours:
        raise RuntimeError(
            f"Base 快照已过期: age_hours={age_hours:.1f}, limit={max_age_hours:.1f}; "
            "请先运行 scripts/fetch_product_performance_by_market_categories.py 刷新快照"
        )
    audit = {
        "path": str(path.resolve()),
        "sha256": sha256(path),
        "base_token": source.get("base_token"),
        "table_id": source.get("table_id"),
        "rev": source.get("rev"),
        "fetched_at": source.get("fetched_at"),
        "age_hours": round(age_hours, 3),
        "pages": pages,
        "records": len(rows),
        "has_more": False,
    }
    return source, rows, audit


def embed_images(rows: list[dict]) -> list[str]:
    failures: list[str] = []
    for row in rows:
        url = clean(row.get("图片"))
        if not url:
            row["图片内嵌"] = ""
            continue
        payload = b""
        last_error: Exception | None = None
        for _ in range(3):
            try:
                request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urlopen(request, timeout=20) as response:
                    payload = response.read()
                    mime = response.headers.get_content_type() or mimetypes.guess_type(url)[0] or "image/jpeg"
                if len(payload) >= 100:
                    row["图片内嵌"] = f"data:{mime};base64,{base64.b64encode(payload).decode('ascii')}"
                    break
            except Exception as error:  # preserve the source row and audit the failure
                last_error = error
        if not row.get("图片内嵌"):
            failures.append(f"{url} ({type(last_error).__name__ if last_error else 'invalid_payload'})")
            row["图片内嵌"] = ""
    return failures


def write_layout_csv(rows: list[dict]) -> None:
    with HISTORY_CSV.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=HISTORY_LAYOUT_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare one governed long-Polo delivery run.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--run-id", default="")
    args = parser.parse_args()
    config = load_config(args.config.resolve())
    run_id = args.run_id or f"mdf-standard_category-{uuid.uuid4().hex[:12]}"
    output_root = resolve_path(str(config["output_root"]))
    out = output_root / run_id
    history = out / "history-products.json"
    history_csv = out / "history-products-layout.csv"
    approval = out / "analysis-approval.json"
    layout_dir = out / "layout-summary"
    delivery_dir = out / "full-delivery"
    context_path = out / "run-context.json"
    snapshot_path = resolve_path(str(config["base_snapshot"]))
    source_path = resolve_path(str(config["market_source"]))
    scope = str(config["history_category_contains"]).strip()
    max_age_hours = float(config.get("max_snapshot_age_hours", 72))
    python = Path(os.environ.get("MDF_PYTHON") or sys.executable)
    if not source_path.is_file():
        raise RuntimeError(f"市场源文件不存在: {source_path}")
    source, rows, snapshot_audit = audit_snapshot(snapshot_path, max_age_hours)
    out.mkdir(parents=True, exist_ok=True)
    scoped = [normalize_owned_fields(row) for row in rows if scope in clean(row.get("商品品类"))]
    if not scoped:
        raise RuntimeError(f"多维表历史源没有匹配 {scope} 的记录，拒绝生成")
    failures = embed_images(scoped)
    rd_group_values = [clean(row.get("研发组别")) for row in scoped]
    rd_group_coverage = {
        "field": "研发组别",
        "records": len(scoped),
        "usable_records": sum(bool(value) for value in rd_group_values),
        "blank_records": sum(not value for value in rd_group_values),
        "groups": sorted({value for value in rd_group_values if value}),
        "aliases": list(RD_GROUP_ALIASES),
    }
    history.write_text(json.dumps({"products": scoped}, ensure_ascii=False, indent=2), encoding="utf-8")
    with history_csv.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=HISTORY_LAYOUT_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(scoped)
    approval = {
        "schema_version": "analysis-approval-1.0",
        "source_hashes": {str(history_csv.resolve()): sha256(history_csv), str(snapshot_path.resolve()): sha256(snapshot_path), str(source_path.resolve()): sha256(source_path)},
        "selected_pivots": [],
        "period_confirmation": {"history_metric_period": "近一年累计"},
        "scope": {"history_category_contains": scope, "reason": "长Polo项目只纳入商品品类含长袖Polo的我司历史源"},
    }
    approval["approval_hash"] = stable_hash(approval)
    (out / "analysis-approval.json").write_text(json.dumps(approval, ensure_ascii=False, indent=2), encoding="utf-8")
    layout_dir.mkdir(parents=True, exist_ok=True)
    layout_cmd = [
        str(python), "-X", "utf8", str(ROOT / "skills" / "market-data-foundry" / "scripts" / "market_profile.py"),
        "product-layout", str(history_csv), "--product-name-field", "品名", "--category-field", "商品品类",
        "--launch-field", "最早上架", "--metric-field", "销售额", "--period-label", "近一年累计", "--image-field", "图片",
        "--analysis-approval", str(out / "analysis-approval.json"), "--output-dir", str(layout_dir),
    ]
    subprocess.run(layout_cmd, check=True)
    delivery_dir.mkdir(parents=True, exist_ok=True)
    delivery_cmd = [
        str(python), "-X", "utf8", str(ROOT / "skills" / "market-data-foundry" / "scripts" / "build_full_delivery_v2.py"),
        "--source", str(source_path), "--history", str(history),
        "--history-category-contains", scope, "--title", str(config["title"]),
        "--output-dir", str(delivery_dir), "--run-id", run_id,
    ]
    subprocess.run(delivery_cmd, check=True)
    delivery_path = delivery_dir / "delivery-data.json"
    delivery = json.loads(delivery_path.read_text(encoding="utf-8"))
    if delivery.get("run", {}).get("run_id") != run_id:
        raise RuntimeError("交付包 run_id 与本次运行不一致，拒绝继续")
    delivery["owned_history_scope"] = {"category_contains": scope, "records": len(scoped), "image_embedded": len(scoped) - len(failures), "image_failures": failures, "rd_group_coverage": rd_group_coverage}
    delivery["run"]["base_snapshot"] = snapshot_audit
    delivery_path.write_text(json.dumps(delivery, ensure_ascii=False, indent=2), encoding="utf-8")
    context = {
        "schema_version": "MDF-RUN-CONTEXT-1",
        "run_id": run_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "config": {"path": str(args.config.resolve()), "sha256": sha256(args.config.resolve()), "project_key": config["project_key"], "scope": scope, "title": config["title"]},
        "market_source": {"path": str(source_path.resolve()), "sha256": sha256(source_path)},
        "base_snapshot": snapshot_audit,
        "history": {"records_scoped": len(scoped), "image_embedded": len(scoped) - len(failures), "image_failures": failures, "rd_group_coverage": rd_group_coverage},
        "artifacts": {"history": str(history), "layout": str(layout_dir / "product_layout_summary.json"), "delivery": str(delivery_path)},
    }
    context_path.write_text(json.dumps(context, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "run_id": run_id, "history_records": len(scoped), "image_embedded": len(scoped) - len(failures), "image_failures": failures, "history": str(history), "layout": str(layout_dir / "product_layout_summary.json"), "delivery": str(delivery_path), "run_context": str(context_path)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
