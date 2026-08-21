"""Compatibility facade for evidence-first opportunity planning.

Business roles, thresholds, audiences, and launch policies do not belong in
the HTML renderer or this module. They live in the versioned insight policy
and are interpreted by the AI insight stage after same-record evidence has
been materialized.
"""
from __future__ import annotations

from typing import Any

def planning_candidates(*_args: Any, **_kwargs: Any) -> list[dict[str, Any]]:
    """Fail closed for legacy callers instead of reintroducing heuristics."""
    return []
