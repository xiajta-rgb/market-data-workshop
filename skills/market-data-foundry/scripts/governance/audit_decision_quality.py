"""Review whether insight JSON forms a decision-ready planning chain."""

from __future__ import annotations

# Allow direct execution from a categorized subdirectory.
import sys as _sys
from pathlib import Path as _Path
_SCRIPTS_ROOT = _Path(__file__).resolve().parents[1]
if str(_SCRIPTS_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_SCRIPTS_ROOT))

import argparse
import json
import re
import sys
from pathlib import Path
from core.delivery_data_view import legacy_view


ROOT = Path(__file__).resolve().parents[2]


def read_rubric() -> dict:
    return json.loads((ROOT / "assets" / "registries/decision-quality-rubric-v1.json").read_text(encoding="utf-8"))


def has_number(value: str) -> bool:
    return bool(re.search(r"\d", value))


def contains_any(value: str, values: list[str]) -> bool:
    return any(item in value for item in values)


def normalize(value: str) -> str:
    return value.replace("\\", "").replace("–", "-").replace("—", "-").replace("“", '"').replace("”", '"')


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--insights", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    data = legacy_view(json.loads(args.data.read_text(encoding="utf-8")))
    insight = json.loads(args.insights.read_text(encoding="utf-8"))
    rubric = read_rubric()
    verbs = rubric["decision_verbs"]
    internal = rubric["internal_phrases"]
    vague = rubric["vague_phrases"]
    blockers: list[str] = []
    warnings: list[str] = []
    candidates: list[dict] = []
    cards = insight.get("product_definition_cards")
    module_sources = {
        "市场机会": " ".join(str(insight.get(key, "")) for key in ("signal_analysis", "structure_analysis")),
        "组合机会": str(insight.get("structure_analysis", "")) + " " + " ".join(str(item.get("组合证据", "")) for item in (cards or [])),
        "我司承接": str(insight.get("history_analysis", "")) + " " + " ".join(str(item.get("我司承接", "")) for item in (cards or [])),
        "商品定义": " ".join(str(item.get("商品定义", "")) + " " + str(item.get("组合证据", "")) for item in (cards or [])) if cards else " ".join(str(item.get("可采纳结论", "")) + " " + str(item.get("数据依据", "")) for item in insight.get("planning_design_conclusions", [])),
    }
    module_results: dict[str, dict] = {}
    for name, text in module_sources.items():
        factual = has_number(text)
        decisive = contains_any(text, verbs)
        status = "通过" if factual and decisive else "待修正"
        module_results[name] = {"status": status, "has_numeric_fact": factual, "has_decision": decisive}
        if not factual:
            blockers.append(f"{name}缺少可回溯数值事实")
        if not decisive:
            blockers.append(f"{name}没有形成明确项目取舍")
            candidates.append({"rule_id": "decision-expression", "类型": "决策表达", "模块": name, "候选经验": "将数据展示改写为明确的企划取舍，并保留对应数值依据。"})
    all_text = " ".join(str(value) for value in insight.values())
    for phrase in internal:
        if phrase in all_text:
            blockers.append(f"洞察出现内部分析语言：{phrase}")
            candidates.append({"rule_id": "internal-analysis-language", "类型": "报告语言", "模块": "全局", "候选经验": "内部数据健康、口径或字段语言不得进入洞察和立项报告，改写为商品定义取舍边界。"})
    for phrase in vague:
        if phrase in all_text:
            blockers.append(f"洞察出现空泛表达：{phrase}")
            candidates.append({"rule_id": f"vague-{phrase}", "类型": "表达禁用", "模块": "全局", "候选经验": f"禁止使用“{phrase}”，必须改为带数值比较的商品定义取舍。"})
    planning = insight.get("planning_design_conclusions", [])
    if isinstance(cards, list):
        if len(cards) != 3:
            blockers.append("商品定义缺少三张商品定义卡")
            candidates.append({"rule_id": "product-definition-card-completeness", "类型": "商品定义", "模块": "商品定义", "候选经验": "每批默认形成三张包含同源组合证据和商品配方字段的商品定义卡。"})
        else:
            definition_keys = {"具体开发什么", "目标人群", "穿着场景", "版型", "面料", "内长", "功能设计", "建议价格带", "产品角色"}
            for index, item in enumerate(cards, 1):
                definition = item.get("商品定义") if isinstance(item.get("商品定义"), dict) else {}
                evidence = str(item.get("组合证据", ""))
                if not definition_keys <= set(definition):
                    blockers.append(f"第{index}张商品定义卡缺少商品配方字段")
                if not has_number(evidence):
                    blockers.append(f"第{index}张商品定义卡缺少数值组合依据")
                if not contains_any(str(item.get("机会分层", "")), ["规模主线", "增长主线", "效率补位", "收缩反证"]):
                    blockers.append(f"第{index}张商品定义卡缺少机会分层")
    elif not isinstance(planning, list) or len(planning) != 3:
        blockers.append("商品定义缺少三条兼容企划结论")
        candidates.append({"rule_id": "product-definition-completeness", "类型": "模块完整性", "模块": "商品定义", "候选经验": "旧批次可用企划结论兼容，但新批次必须形成商品定义卡。"})
    else:
        for index, item in enumerate(planning, 1):
            decision = str(item.get("可采纳结论", ""))
            evidence = str(item.get("数据依据", ""))
            if not contains_any(decision, verbs):
                blockers.append(f"第{index}条企划设计采纳结论没有明确取舍")
                candidates.append({"rule_id": "planning-decision-expression", "类型": "企划结论", "模块": "商品定义", "候选经验": "每条商品定义兼容结论必须用明确动词表达商品取舍，并给出数值依据。"})
            if not has_number(evidence):
                blockers.append(f"第{index}条企划设计采纳结论缺少数值依据")
    categories = data.get("structure_summary", {}).get("top_categories", [])
    prices = data.get("structure_summary", {}).get("price_bands", [])
    history = data.get("history_structure_summary", {}).get("by_product_category", [])
    evidence_text = json.dumps(insight, ensure_ascii=False)
    for label, rows, key, module in (("类目", categories, "小类目", "市场机会"), ("价格带", prices, "价格段", "市场机会"), ("历史商品平台", history, "商品品类", "我司承接")):
        if rows:
            first = str(rows[0].get(key, ""))
            if first and normalize(first) not in normalize(evidence_text):
                warnings.append(f"{module}未直接引用领先{label}：{first}")
                candidates.append({"rule_id": f"evidence-coverage-{label}", "类型": "证据覆盖", "模块": module, "候选经验": f"下次优先把领先{label}“{first}”写入结论或取舍表。"})
    score = max(0, 100 - len(blockers) * 12 - len(warnings) * 3)
    result = {
        "ok": not blockers,
        "rubric_id": rubric["rubric_id"],
        "score": score,
        "status": "通过" if not blockers else "需修正",
        "module_results": module_results,
        "blockers": blockers,
        "warnings": warnings,
        "candidate_lessons": candidates,
        "promotion_rule": rubric["promotion_rule"],
    }
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 1 if args.strict and blockers else 0


if __name__ == "__main__":
    raise SystemExit(main())
