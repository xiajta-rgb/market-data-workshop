"""Aggregate decision-review candidate lessons without auto-promoting any rule."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reviews", type=Path, nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    grouped: dict[str, dict] = {}
    for path in args.reviews:
        review = json.loads(path.read_text(encoding="utf-8"))
        batch_id = path.parent.name
        for item in review.get("candidate_lessons", []):
            key = str(item.get("rule_id") or "|".join(str(item.get(field, "")) for field in ("类型", "模块", "候选经验")))
            entry = grouped.setdefault(key, {"rule_id": key, "类型": item.get("类型", ""), "模块": set(), "候选经验": item.get("候选经验", ""), "batches": set()})
            entry["batches"].add(batch_id)
            entry["模块"].add(str(item.get("模块", "")))
    pool = []
    for item in grouped.values():
        batches = sorted(item.pop("batches"))
        item["模块"] = "、".join(sorted(item["模块"]))
        count = len(batches)
        item["batch_count"] = count
        item["batches"] = batches
        item["status"] = "可人工晋升" if count >= 2 else "待跨批复核"
        item["auto_promote"] = False
        pool.append(item)
    pool.sort(key=lambda item: (-item["batch_count"], item["rule_id"]))
    result = {
        "schema_version": "MDF-DECISION-LESSON-POOL-1",
        "review_count": len(args.reviews),
        "candidate_pool": pool,
        "promotion_rule": "只有同类候选经验在至少两个独立批次复现，并经人工复核后，才允许写入模板、脚本或硬门禁；本工具绝不自动晋升。",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "review_count": len(args.reviews), "candidate_count": len(pool), "eligible_count": sum(item["batch_count"] >= 2 for item in pool)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
