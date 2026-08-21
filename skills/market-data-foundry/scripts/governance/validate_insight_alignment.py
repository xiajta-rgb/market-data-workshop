"""Reject insight claims that contradict populated delivery-data summaries."""

from __future__ import annotations

# Allow direct execution from a categorized subdirectory.
import sys as _sys
from pathlib import Path as _Path
_SCRIPTS_ROOT = _Path(__file__).resolve().parents[1]
if str(_SCRIPTS_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_SCRIPTS_ROOT))

import argparse
import json
from pathlib import Path
from core.delivery_data_view import legacy_view


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--insights", type=Path, required=True)
    args = parser.parse_args()
    data = legacy_view(json.loads(args.data.read_text(encoding="utf-8")))
    insight = json.loads(args.insights.read_text(encoding="utf-8"))
    errors: list[str] = []
    structure = data.get("structure_summary", {})
    structure_text = str(insight.get("structure_analysis", "")) + json.dumps(insight.get("evidence_chain", []), ensure_ascii=False)
    if any(structure.get(key) for key in ("top_categories", "top_attributes", "top_brands", "price_bands")):
        for banned in ("无法计算经营贡献", "结构无明细", "类目、品牌排名及价格段分布均为空", "类目与品牌仅给出计数"):
            if banned in structure_text:
                errors.append(f"结构汇总已提供，洞察仍错误声明：{banned}")
    history_text = str(insight.get("history_analysis", "")) + json.dumps(insight.get("evidence_chain", []), ensure_ascii=False)
    if data.get("history_structure_summary"):
        for banned in ("未提供逐条字段", "未提供86款与市场193款的款号、类目、品牌或价格段对应关系"):
            if banned in history_text:
                errors.append(f"历史款分组已提供，洞察仍错误声明：{banned}")
    print(json.dumps({"ok": not errors, "errors": errors}, ensure_ascii=False))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
