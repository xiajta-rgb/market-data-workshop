"""Stable, category-aware names for generated market HTML artifacts."""
from __future__ import annotations

import re


KNOWN_CATEGORY_SLUGS = {
    "短裤": "shorts",
    "卫衣": "hoodies",
    "polo": "polo",
    "长裤": "pants",
    "夹克": "jackets",
    "衬衫": "shirts",
    "半身裙": "skirts",
    "连衣裙": "dresses",
}


def category_slug(category: str, title: str = "") -> str:
    """Return a deterministic human-readable slug from scope/title context."""
    source = str(category or "").strip() or str(title or "").strip()
    lowered = source.casefold()
    for token, slug in KNOWN_CATEGORY_SLUGS.items():
        if token.casefold() in lowered:
            return slug
    ascii_tokens = re.findall(r"[a-z0-9]+", lowered)
    if ascii_tokens:
        return "-".join(ascii_tokens[:3])
    chinese = re.sub(r"[^\u3400-\u9fff0-9]+", "-", source).strip("-")
    return chinese or "market"


def default_html_name(category: str, title: str = "") -> str:
    return f"{category_slug(category, title)}-market-analysis.html"
