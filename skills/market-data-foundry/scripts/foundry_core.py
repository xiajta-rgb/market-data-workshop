#!/usr/bin/env python3
"""Small deterministic utilities shared by Foundry command modules."""
from __future__ import annotations

import csv
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def now() -> str:
    """Return an ISO-8601 UTC timestamp for manifests and publication plans."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256(path: Path) -> str:
    """Hash an input artifact without loading it all into memory."""
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def stable_json_hash(payload: Any) -> str:
    """Hash a JSON-compatible payload for explicit human approval gates."""
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def number(value: Any) -> float:
    """Parse a source numeric value conservatively; blanks are zero only for aggregation."""
    if value in (None, ""):
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    stripped = re.sub(r"[^0-9.\-]", "", str(value))
    try:
        return float(stripped) if stripped else 0.0
    except ValueError:
        return 0.0


def normalized_key(value: Any) -> str:
    """Normalize an explicit join key without changing its business meaning."""
    return str(value or "").strip().upper()


def split_workbook_selector(raw_path: str) -> tuple[Path, str | None]:
    """Accept ``workbook.xlsx::Sheet Name`` without making sheet order a contract."""
    path_text, separator, sheet_name = raw_path.rpartition("::")
    if separator and Path(path_text).suffix.lower() in {".xlsx", ".xlsm"}:
        return Path(path_text), sheet_name.strip() or None
    return Path(raw_path), None


def concentration_metrics(rows: list[dict[str, Any]], metric: str) -> dict[str, Any]:
    """Calculate deterministic CR3/CR5/CR10/HHI values for an already-approved metric."""
    values = sorted((number(row.get(metric)) for row in rows), reverse=True)
    total = sum(values)
    if total <= 0:
        return {"metric": metric, "status": "unknown", "reason": "非正数总量"}
    share = lambda limit: round(sum(values[:limit]) / total * 100, 4)
    return {
        "metric": metric,
        "total": total,
        "CR3": share(3),
        "CR5": share(5),
        "CR10": share(10),
        "HHI": round(sum((value / total) ** 2 for value in values) * 10000, 4),
    }


def write_csv(path: Path, rows: list[dict[str, Any]], headers: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=headers, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
