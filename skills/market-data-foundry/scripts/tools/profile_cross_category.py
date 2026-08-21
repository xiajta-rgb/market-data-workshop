#!/usr/bin/env python3
"""Profile mixed Amazon category coverage for non-standard product research."""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def pick(row: dict[str, str], names: tuple[str, ...]) -> str:
    for name in names:
        value = str(row.get(name, "") or "").strip()
        if value:
            return value
    return ""


def profile(rows: list[dict[str, str]], target_pattern: str | None) -> dict:
    asin_values = [pick(row, ("ASIN", "asin", "父ASIN")) for row in rows]
    unique_asins = {value for value in asin_values if value}
    categories = [
        pick(row, ("所属类目", "小类目", "类目路径", "category")) or "（空白）"
        for row in rows
    ]
    counts = Counter(categories)
    total = len(rows)
    primary_category, primary_count = counts.most_common(1)[0] if counts else ("", 0)
    pattern = re.compile(target_pattern, re.IGNORECASE) if target_pattern else None
    matched_rows = []
    if pattern:
        for row, category in zip(rows, categories):
            searchable = " | ".join(
                pick(row, (name,))
                for name in ("所属类目", "小类目", "类目路径", "商品标题", "详细参数")
            )
            if pattern.search(searchable):
                matched_rows.append(row)

    return {
        "mode": "dual_view" if target_pattern else "cross_category_total",
        "row_count": total,
        "unique_asin_count": len(unique_asins),
        "duplicate_asin_row_count": total - len(unique_asins),
        "category_count": len(counts),
        "primary_category": primary_category,
        "primary_category_count": primary_count,
        "primary_category_share": round(primary_count / total, 6) if total else 0,
        "mixed_category_share": round(1 - primary_count / total, 6) if total else 0,
        "category_distribution": [
            {
                "category": category,
                "row_count": count,
                "share": round(count / total, 6) if total else 0,
            }
            for category, count in counts.most_common()
        ],
        "strict_target": {
            "pattern": target_pattern,
            "matched_row_count": len(matched_rows),
            "matched_unique_asin_count": len(
                {pick(row, ("ASIN", "asin", "父ASIN")) for row in matched_rows if pick(row, ("ASIN", "asin", "父ASIN"))}
            ),
            "coverage_share": round(len(matched_rows) / total, 6) if total else 0,
            "excluded_row_count": total - len(matched_rows),
        }
        if target_pattern
        else None,
        "warnings": [
            "跨类目混合样本不得直接命名为单一亚马逊类目。"
            if len(counts) > 1
            else "未发现多个类目路径。",
            "存在重复 ASIN 行，发布前必须按 ASIN 明确去重规则。"
            if total != len(unique_asins)
            else "ASIN 行级唯一。",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--target-pattern")
    args = parser.parse_args()
    result = profile(read_rows(args.input), args.target_pattern)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
