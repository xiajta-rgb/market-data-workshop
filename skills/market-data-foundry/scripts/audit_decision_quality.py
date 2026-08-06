"""Review whether insight JSON forms a decision-ready planning chain."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def read_rubric() -> dict:
    return json.loads((ROOT / "assets" / "decision-quality-rubric-v1.json").read_text(encoding="utf-8"))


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
    data = json.loads(args.data.read_text(encoding="utf-8"))
    insight = json.loads(args.insights.read_text(encoding="utf-8"))
    rubric = read_rubric()
    verbs = rubric["decision_verbs"]
    internal = rubric["internal_phrases"]
    vague = rubric["vague_phrases"]
    blockers: list[str] = []
    warnings: list[str] = []
    candidates: list[dict] = []
    module_sources = {
        "市场机会": " ".join(str(insight.get(key, "")) for key in ("signal_analysis", "structure_analysis")),
        "商品机会": str(insight.get("structure_analysis", "")),
        "我司承接": str(insight.get("history_analysis", "")),
        "项目商品架构": " ".join(str(item.get("可采纳结论", "")) + " " + str(item.get("数据依据", "")) for item in insight.get("planning_design_conclusions", [])),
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
            candidates.append({"rule_id": "internal-analysis-language", "类型": "报告语言", "模块": "全局", "候选经验": "内部数据健康、口径或字段语言不得进入洞察和立项报告，改写为商品取舍或开发验证门槛。"})
    for phrase in vague:
        if phrase in all_text:
            blockers.append(f"洞察出现空泛表达：{phrase}")
            candidates.append({"rule_id": f"vague-{phrase}", "类型": "表达禁用", "模块": "全局", "候选经验": f"禁止使用“{phrase}”，必须改为带门槛的商品取舍。"})
    planning = insight.get("planning_design_conclusions", [])
    if not isinstance(planning, list) or len(planning) != 3:
        blockers.append("项目商品架构缺少三条企划设计采纳结论")
        candidates.append({"rule_id": "project-architecture-completeness", "类型": "模块完整性", "模块": "项目商品架构", "候选经验": "调研总结必须形成三条企划设计采纳结论与项目商品架构，不得以一般性总结替代。"})
    else:
        for index, item in enumerate(planning, 1):
            decision = str(item.get("可采纳结论", ""))
            evidence = str(item.get("数据依据", ""))
            if not contains_any(decision, verbs):
                blockers.append(f"第{index}条企划设计采纳结论没有明确取舍")
                candidates.append({"rule_id": "planning-decision-expression", "类型": "企划结论", "模块": "项目商品架构", "候选经验": "每条企划设计采纳结论必须用明确动词表达商品取舍，并给出数值依据。"})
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
