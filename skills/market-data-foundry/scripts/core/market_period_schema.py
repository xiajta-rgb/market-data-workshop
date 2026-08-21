"""Shared period-column parsing for HTML generation and validation."""
from __future__ import annotations

import re
from typing import Any


PERIOD_COLUMN_RE = re.compile(r"^(20\d{2}|\d{2})(.*?)(?:销量|销售额.*)$")


def period_column(column: object) -> dict[str, Any] | None:
    """Parse one source column into the canonical year/family/measure shape."""
    label = str(column)
    measure = "units" if "销量" in label else "revenue" if "销售额" in label else ""
    if not measure:
        return None
    match = PERIOD_COLUMN_RE.match(label)
    if not match:
        return None
    raw_year, rest = match.groups()
    year = int(raw_year) if len(raw_year) == 4 else 2000 + int(raw_year)
    signature = rest.strip()
    # Annual source fields may carry row-independent coverage annotations;
    # normalize those annotations out of the family key so 2024 and 2025 can
    # be compared while retaining the original label for display/audit.
    if "01-12" in signature:
        signature = re.sub(r"（[^）]*覆盖[^）]*）", "", signature).strip()
    return {"label": label, "measure": measure, "year": year, "signature": signature}


def period_families(columns: list[object]) -> list[str]:
    """Return sorted source period families using the same parser as the builder."""
    return sorted({item["signature"] for column in columns if (item := period_column(column))})
