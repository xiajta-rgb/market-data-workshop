#!/usr/bin/env python3
"""Capture and reuse approved user business practices without model training."""
from __future__ import annotations

# Allow direct execution from a categorized subdirectory.
import sys as _sys
from pathlib import Path as _Path
_SCRIPTS_ROOT = _Path(__file__).resolve().parents[1]
if str(_SCRIPTS_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_SCRIPTS_ROOT))

import argparse
import json
import re
from pathlib import Path
from typing import Any

from core.foundry_core import now, stable_json_hash


ROOT = Path(__file__).resolve().parents[4]
DEFAULT_LEDGER = ROOT / "memory" / "learning-ledger.jsonl"
AREA_RE = re.compile(r"^[a-z][a-z0-9-]{1,39}$")


def clean(value: str, label: str, limit: int) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if not text:
        raise ValueError(f"{label} 不能为空")
    if len(text) > limit:
        raise ValueError(f"{label} 不能超过 {limit} 个字符")
    return text


def area(value: str) -> str:
    result = clean(value, "area", 40).lower()
    if not AREA_RE.fullmatch(result):
        raise ValueError("area 只能使用小写字母、数字和连字符，例如 market-profile 或 feishu-publication")
    return result


def load(ledger: Path) -> list[dict[str, Any]]:
    if not ledger.is_file():
        return []
    entries: list[dict[str, Any]] = []
    for number, line in enumerate(ledger.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f"学习账本第 {number} 行不是合法 JSON") from error
        if not isinstance(item, dict):
            raise ValueError(f"学习账本第 {number} 行必须是对象")
        item.setdefault("practice_id", f"legacy-{number:03d}")
        item.setdefault("event", item.get("status", "adopted"))
        entries.append(item)
    return entries


def append(ledger: Path, entry: dict[str, Any]) -> None:
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")


def latest(entries: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for item in entries:
        practice_id = str(item.get("practice_id") or "").strip()
        if practice_id:
            result[practice_id] = item
    return result


def active_practices(ledger: Path, requested_area: str) -> list[dict[str, Any]]:
    """Return only practices that remain adopted after later lifecycle events."""
    entries = latest(load(ledger))
    active = [
        item for item in entries.values()
        if item.get("status") == "adopted" and item.get("area") in {requested_area, "workflow"}
    ]
    active.sort(key=lambda item: (str(item.get("adopted_at") or item.get("observed_at") or ""), str(item.get("practice_id"))))
    return active


def practice_id(practice: str) -> str:
    digest = stable_json_hash({"captured_at": now(), "practice": practice})[:10]
    return f"practice-{now()[:10].replace('-', '')}-{digest}"


def capture(args: argparse.Namespace) -> int:
    practice = clean(args.practice, "practice", 280)
    entry = {
        "schema_version": "mdf-business-practice-1.0",
        "event": "captured",
        "status": "candidate",
        "practice_id": practice_id(practice),
        "captured_at": now(),
        "area": area(args.area),
        "practice": practice,
        "evidence": clean(args.evidence, "evidence", 360),
        "source_run_id": re.sub(r"\s+", " ", args.source_run_id).strip(),
        "owner": clean(args.owner, "owner", 80),
    }
    append(Path(args.ledger), entry)
    print(json.dumps({"ok": True, "candidate": entry, "next": "用 adopt 显式纳入后续同类流程"}, ensure_ascii=False))
    return 0


def adopt(args: argparse.Namespace) -> int:
    ledger = Path(args.ledger)
    entries = latest(load(ledger))
    candidate = entries.get(args.practice_id)
    if not candidate:
        raise ValueError("找不到 practice_id")
    if candidate.get("status") != "candidate":
        raise ValueError("只有 candidate 状态的实践可以采用")
    entry = {
        "schema_version": "mdf-business-practice-1.0",
        "event": "adopted",
        "status": "adopted",
        "practice_id": args.practice_id,
        "adopted_at": now(),
        "area": candidate.get("area"),
        "practice": candidate.get("practice"),
        "evidence": candidate.get("evidence"),
        "source_run_id": candidate.get("source_run_id", ""),
        "owner": candidate.get("owner", ""),
        "reviewer": clean(args.reviewer, "reviewer", 80),
        "approval_id": clean(args.approval_id, "approval_id", 80),
        "notes": re.sub(r"\s+", " ", args.notes).strip()[:280],
    }
    append(ledger, entry)
    print(json.dumps({"ok": True, "adopted": entry, "next": f"后续 {entry['area']} 路由会读取该实践"}, ensure_ascii=False))
    return 0


def context(args: argparse.Namespace) -> int:
    requested_area = area(args.area)
    active = active_practices(Path(args.ledger), requested_area)
    practices = [{
        "practice_id": item["practice_id"], "area": item.get("area"), "practice": item.get("practice") or item.get("decision"),
        "evidence": item.get("evidence", ""), "approval_id": item.get("approval_id", "legacy-adopted"),
    } for item in active]
    print(json.dumps({"ok": True, "area": requested_area, "active_practices": practices, "apply_rule": "仅在不与当前数据契约、证据边界和用户本次指令冲突时采用"}, ensure_ascii=False, indent=2))
    return 0


def retire(args: argparse.Namespace) -> int:
    ledger = Path(args.ledger)
    current = latest(load(ledger)).get(args.practice_id)
    if not current or current.get("status") != "adopted":
        raise ValueError("只有当前 adopted 状态的实践可以停用")
    entry = {
        "schema_version": "mdf-business-practice-1.1", "event": "retired", "status": "retired",
        "practice_id": args.practice_id, "retired_at": now(), "area": current.get("area"),
        "practice": current.get("practice"), "reviewer": clean(args.reviewer, "reviewer", 80),
        "approval_id": clean(args.approval_id, "approval_id", 80), "reason": clean(args.reason, "reason", 280),
    }
    append(ledger, entry)
    print(json.dumps({"ok": True, "retired": entry}, ensure_ascii=False))
    return 0


def supersede(args: argparse.Namespace) -> int:
    ledger = Path(args.ledger)
    current = latest(load(ledger)).get(args.practice_id)
    if not current or current.get("status") != "adopted":
        raise ValueError("只有当前 adopted 状态的实践可以替代")
    replacement = clean(args.replacement, "replacement", 280)
    replacement_id = practice_id(replacement)
    retired = {
        "schema_version": "mdf-business-practice-1.1", "event": "superseded", "status": "superseded",
        "practice_id": args.practice_id, "superseded_at": now(), "area": current.get("area"), "practice": current.get("practice"),
        "superseded_by": replacement_id, "reviewer": clean(args.reviewer, "reviewer", 80),
        "approval_id": clean(args.approval_id, "approval_id", 80), "reason": clean(args.reason, "reason", 280),
    }
    adopted = {
        "schema_version": "mdf-business-practice-1.1", "event": "adopted", "status": "adopted",
        "practice_id": replacement_id, "adopted_at": now(), "area": current.get("area"), "practice": replacement,
        "evidence": current.get("evidence", ""), "source_run_id": current.get("source_run_id", ""),
        "owner": current.get("owner", ""), "reviewer": retired["reviewer"], "approval_id": retired["approval_id"],
        "supersedes": args.practice_id, "notes": re.sub(r"\s+", " ", args.notes).strip()[:280],
    }
    append(ledger, retired)
    append(ledger, adopted)
    print(json.dumps({"ok": True, "superseded": retired, "adopted": adopted}, ensure_ascii=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", default=str(DEFAULT_LEDGER), help="append-only JSONL ledger; defaults to this repository's memory/learning-ledger.jsonl")
    commands = parser.add_subparsers(dest="command", required=True)
    capture_parser = commands.add_parser("capture", help="capture a user-endorsed practice as a candidate")
    capture_parser.add_argument("--area", required=True)
    capture_parser.add_argument("--practice", required=True)
    capture_parser.add_argument("--evidence", required=True)
    capture_parser.add_argument("--source-run-id", default="")
    capture_parser.add_argument("--owner", default="user")
    capture_parser.set_defaults(handler=capture)
    adopt_parser = commands.add_parser("adopt", help="make one captured practice active for future matching routes")
    adopt_parser.add_argument("--practice-id", required=True)
    adopt_parser.add_argument("--reviewer", required=True)
    adopt_parser.add_argument("--approval-id", required=True)
    adopt_parser.add_argument("--notes", default="")
    adopt_parser.set_defaults(handler=adopt)
    context_parser = commands.add_parser("context", help="return approved practices for one workflow area")
    context_parser.add_argument("--area", required=True)
    context_parser.set_defaults(handler=context)
    retire_parser = commands.add_parser("retire", help="stop applying an adopted practice without deleting its audit history")
    retire_parser.add_argument("--practice-id", required=True)
    retire_parser.add_argument("--reviewer", required=True)
    retire_parser.add_argument("--approval-id", required=True)
    retire_parser.add_argument("--reason", required=True)
    retire_parser.set_defaults(handler=retire)
    supersede_parser = commands.add_parser("supersede", help="replace one adopted practice with a new adopted practice")
    supersede_parser.add_argument("--practice-id", required=True)
    supersede_parser.add_argument("--replacement", required=True)
    supersede_parser.add_argument("--reviewer", required=True)
    supersede_parser.add_argument("--approval-id", required=True)
    supersede_parser.add_argument("--reason", required=True)
    supersede_parser.add_argument("--notes", default="")
    supersede_parser.set_defaults(handler=supersede)
    args = parser.parse_args()
    try:
        return args.handler(args)
    except (ValueError, FileNotFoundError) as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
