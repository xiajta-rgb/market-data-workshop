"""Canonical analysis-facts envelope shared by renderers and validators."""
from __future__ import annotations

# Allow direct execution from a categorized subdirectory.
import sys as _sys
from pathlib import Path as _Path
_SCRIPTS_ROOT = _Path(__file__).resolve().parents[1]
if str(_SCRIPTS_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_SCRIPTS_ROOT))

import hashlib
import json
from pathlib import Path
from typing import Any

from core.analysis_cache import file_sha256, load_frame
from core.delivery_data_view import legacy_view


FACTS_SCHEMA = "MDF-ANALYSIS-FACTS-1"


def stable_hash(payload: Any) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def build_facts(
    market_source: str | Path,
    market_delivery: str | Path,
    history: str | Path,
    layout_summary: str | Path,
    *,
    history_scope: str = "",
    cache_dir: str | Path | None = None,
) -> tuple[Any, dict[str, Any], dict[str, Any]]:
    """Load the source once and expose a compact, hash-bound fact envelope."""
    frame, cache = load_frame(market_source, cache_dir=cache_dir)
    source_path = Path(market_source).expanduser().resolve()
    delivery_path = Path(market_delivery).expanduser().resolve()
    history_path = Path(history).expanduser().resolve()
    layout_path = Path(layout_summary).expanduser().resolve()
    delivery_payload = json.loads(delivery_path.read_text(encoding="utf-8"))
    # Canonical MDF-DELIVERY-DATA-2 is the persisted authority. Renderers may
    # consume only this in-memory compatibility view for legacy field names;
    # they must never persist a second market fact source.
    delivery = legacy_view(delivery_payload)
    history_payload = json.loads(history_path.read_text(encoding="utf-8"))
    layout = json.loads(layout_path.read_text(encoding="utf-8"))
    history_records = [item for item in history_payload.get("products", []) if isinstance(item, dict)]
    scoped_history = [
        item for item in history_records
        if not history_scope or history_scope in str(item.get("商品品类") or item.get("类目") or item.get("小类类目") or "")
    ]
    facts: dict[str, Any] = {
        "schema_version": FACTS_SCHEMA,
        "source": {
            "path": str(source_path),
            "sha256": cache.get("source_sha256") or file_sha256(source_path),
            "rows": int(len(frame)),
            "columns": [str(column) for column in frame.columns],
        },
        "inputs": {
            "market_delivery_sha256": file_sha256(delivery_path),
            "market_delivery_schema": delivery_payload.get("schema_version"),
            "history_sha256": file_sha256(history_path),
            "layout_summary_sha256": file_sha256(layout_path),
        },
        "scope": {"history_category_contains": history_scope or ""},
        "market_periods": delivery.get("market_periods", []),
        "structure_summary": delivery.get("structure_summary", {}),
        "history_summary": delivery.get("history_structure_summary", {}),
        "history_records": len(scoped_history),
        "layout_products": len(layout.get("products", [])),
        "cache": {"hit": bool(cache.get("cache_hit")), "path": cache.get("cache_path")},
    }
    facts["facts_hash"] = stable_hash({key: value for key, value in facts.items() if key != "facts_hash"})
    return frame, facts, {"market": delivery, "history": history_payload, "layout": layout}


def write_facts(path: str | Path, facts: dict[str, Any]) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(facts, ensure_ascii=False, indent=2), encoding="utf-8")
    return target
