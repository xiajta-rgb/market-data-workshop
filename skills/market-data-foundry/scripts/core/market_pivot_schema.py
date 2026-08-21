"""Shared column schemas for market pivots and comparable HTML/report modules."""
from __future__ import annotations

# Allow direct execution from a categorized subdirectory.
import sys as _sys
from pathlib import Path as _Path
_SCRIPTS_ROOT = _Path(__file__).resolve().parents[1]
if str(_SCRIPTS_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_SCRIPTS_ROOT))

from core.market_field_registry import FIELD_REGISTRY_VERSION, PIVOT_METRIC_KEYS, metric_labels

SCHEMA_VERSION = "MDF-PIVOT-SCHEMA-2"
# 款数是样本的固有规模，不随左/右期间重复展开，也不计算款数同比。
COMPARATIVE_PRODUCT_COUNT_KEY = "product_count"
COMPARATIVE_METRIC_KEYS = tuple(key for key in PIVOT_METRIC_KEYS if key != COMPARATIVE_PRODUCT_COUNT_KEY)
SINGLE_PERIOD_METRIC_KEYS = PIVOT_METRIC_KEYS
COMPARATIVE_PRODUCT_COUNT = metric_labels((COMPARATIVE_PRODUCT_COUNT_KEY,))[0]
COMPARATIVE_METRICS = metric_labels(COMPARATIVE_METRIC_KEYS)
SINGLE_PERIOD_METRICS = metric_labels(SINGLE_PERIOD_METRIC_KEYS)


def comparative_headers(row_label: str, left_period: str, right_period: str) -> list[str]:
    """Return the canonical two-period order used by brand/property pivots."""
    headers = [row_label, COMPARATIVE_PRODUCT_COUNT]
    for metric in COMPARATIVE_METRICS:
        headers.extend((f"{left_period}{metric}", f"{right_period}{metric}", f"{metric}同比"))
    return headers


def comparative_multi_headers(row_label: str, period_pairs: list[tuple[str, str]]) -> list[str]:
    """Return one shared table schema containing multiple period families."""
    headers = [row_label, COMPARATIVE_PRODUCT_COUNT]
    for left_period, right_period in period_pairs:
        for metric in COMPARATIVE_METRICS:
            headers.extend((f"{left_period}{metric}", f"{right_period}{metric}", f"{metric}同比"))
    return headers


def comparative_hierarchical_headers(row_labels: list[str] | tuple[str, ...], period_pairs: list[tuple[str, str]]) -> list[str]:
    """Return the canonical schema for a two-level (or deeper) comparative pivot."""
    labels = list(row_labels)
    if not labels:
        raise ValueError("row_labels must contain at least one dimension")
    flat = comparative_multi_headers(labels[0], period_pairs)
    return [*labels, *flat[1:]]


def single_period_headers(row_label: str) -> list[str]:
    """Return the canonical one-period order used by price/category pivots."""
    return [row_label, *SINGLE_PERIOD_METRICS]


def schema_name(headers: list[str]) -> str:
    """Classify a rendered header list for manifests and regression checks."""
    if len(headers) == 7 and headers[2] == COMPARATIVE_PRODUCT_COUNT and headers[3:] == list(SINGLE_PERIOD_METRICS[1:]):
        return "hierarchical_single_period_v1"
    if len(headers) == 15 and len(headers) > 2 and headers[2] == COMPARATIVE_PRODUCT_COUNT:
        return "comparative_hierarchical_v1"
    if len(headers) > 15 and len(headers) > 2 and headers[2] == COMPARATIVE_PRODUCT_COUNT and (len(headers) - 3) % 12 == 0:
        return "comparative_hierarchical_multi_v1"
    if len(headers) == 14 and headers[1] == COMPARATIVE_PRODUCT_COUNT:
        return "comparative_v1"
    if len(headers) > 14 and headers[1] == COMPARATIVE_PRODUCT_COUNT and (len(headers) - 2) % 12 == 0:
        return "comparative_multi_v1"
    if len(headers) == 6 and headers[1:] == list(SINGLE_PERIOD_METRICS):
        return "single_period_v1"
    return "custom"


def schema_snapshot() -> dict[str, object]:
    """Return schema provenance for delivery manifests and regression checks."""
    return {
        "schema_version": SCHEMA_VERSION,
        "field_registry_version": FIELD_REGISTRY_VERSION,
        "comparative_product_count_key": COMPARATIVE_PRODUCT_COUNT_KEY,
        "comparative_product_count": COMPARATIVE_PRODUCT_COUNT,
        "comparative_metric_keys": list(COMPARATIVE_METRIC_KEYS),
        "comparative_metrics": list(COMPARATIVE_METRICS),
        "comparative_multi_block_size": 12,
        "hierarchical_single_period_schema": "hierarchical_single_period_v1",
        "single_period_metric_keys": list(SINGLE_PERIOD_METRIC_KEYS),
        "single_period_metrics": list(SINGLE_PERIOD_METRICS),
    }
