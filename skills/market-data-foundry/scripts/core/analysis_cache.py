"""Shared, hash-bound source loading for the Market Data Foundry hot path.

The cache is an implementation detail. It never replaces the source file and
is invalidated automatically when the source hash changes.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pandas as pd


ROOT = Path(__file__).resolve().parents[4]
DEFAULT_CACHE_DIR = ROOT / "outputs" / ".mdf-cache"
CACHE_SCHEMA = "MDF-SOURCE-CACHE-1"


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _cache_paths(path: Path, cache_dir: Path) -> tuple[Path, Path]:
    digest = file_sha256(path)[:24]
    stem = f"{path.stem}-{digest}"
    return cache_dir / f"{stem}.pkl", cache_dir / f"{stem}.json"


def load_frame(path: str | Path, cache_dir: str | Path | None = None) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load one market table, reusing a hash-addressed local dataframe cache."""
    source = Path(path).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(source)
    target_dir = Path(cache_dir or DEFAULT_CACHE_DIR).expanduser().resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    pickle_path, metadata_path = _cache_paths(source, target_dir)
    metadata: dict[str, Any] = {}
    if pickle_path.is_file() and metadata_path.is_file():
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            if metadata.get("schema_version") == CACHE_SCHEMA and metadata.get("source_sha256") == file_sha256(source):
                frame = pd.read_pickle(pickle_path)
                return frame, {**metadata, "cache_hit": True, "cache_path": str(pickle_path)}
        except (OSError, ValueError, EOFError, ImportError, NotImplementedError, AttributeError, TypeError):
            # Pandas may reject a pickle created by another pandas/Python
            # runtime (notably extension dtypes).  Treat that as a stale cache
            # and fall back to the source file instead of blocking the report.
            pass

    suffix = source.suffix.lower()
    if suffix == ".csv":
        frame = pd.read_csv(source, encoding="utf-8-sig")
    elif suffix in {".xlsx", ".xlsm", ".xls"}:
        frame = pd.read_excel(source)
    else:
        raise ValueError(f"不支持的市场源格式：{source.suffix}")
    source_hash = file_sha256(source)
    frame.to_pickle(pickle_path)
    metadata = {
        "schema_version": CACHE_SCHEMA,
        "source_path": str(source),
        "source_sha256": source_hash,
        "rows": int(len(frame)),
        "columns": [str(column) for column in frame.columns],
        "cache_hit": False,
        "cache_path": str(pickle_path),
    }
    metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    return frame, metadata
