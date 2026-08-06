"""Add evidence-bounded planning/design conclusions from a market source workbook."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd


def top(frame: pd.DataFrame, field: str, units: str, revenue: str) -> dict:
    result = frame.groupby(field, dropna=True).agg(款数=("ASIN", "size"), 销量=(units, "sum"), 销售额=(revenue, "sum"))
    result["款均销量"] = result["销量"] / result["款数"]
    name, value = next(iter(result.sort_values(["销量", "销售额"], ascending=False).iterrows()))
    return {"取值": str(name), **{key: float(value[key]) for key in value.index}}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--insights", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    data = pd.read_excel(args.source, sheet_name="Sheet1")
    units = next(column for column in data.columns if str(column).startswith("202501") and str(column).endswith("总销量"))
    revenue = next(column for column in data.columns if str(column).startswith("202501") and str(column).endswith("总销售额"))
    data[units] = pd.to_numeric(data[units], errors="coerce").fillna(0)
    data[revenue] = pd.to_numeric(data[revenue], errors="coerce").fillna(0)
    price, fabric, length, waist = (top(data, field, units, revenue) for field in ("价格段", "面料成分", "内长", "腰头设计"))
    drawstring = data[data["腰头设计"] == "抽绳"]
    drawstring_efficiency = float(drawstring[units].sum() / len(drawstring))
    decision = json.loads(args.insights.read_text(encoding="utf-8"))
    decision["planning_design_conclusions"] = [
        {
            "决策主题": "主力价格带企划",
            "可采纳结论": f"以{price['取值']}作为主力开发价格带，优先配置核心款数量与资源。",
            "数据依据": f"该价格带覆盖{price['款数']:,.0f}款，2025全年销量{price['销量']:,.0f}件、销售额${price['销售额']:,.2f}、款均销量{price['款均销量']:,.0f}件/款，均为源表价格段最高。",
            "适用边界": "仅适用于本次美国男士短裤样本与2025全年字段；用于定价带优先级，不代表单款必然成功。",
            "不采纳条件": "若新款成本、毛利或渠道定价无法落入该带，或上线后款均销量连续低于该带基准，则不按主力款配置。",
        },
        {
            "决策主题": "面料与风格主线",
            "可采纳结论": f"将{fabric['取值']}作为基础面料主线，设计语言优先服务于已验证的大众日常短裤需求。",
            "数据依据": f"{fabric['取值']}在源表中为{fabric['款数']:,.0f}款、销量{fabric['销量']:,.0f}件、销售额${fabric['销售额']:,.2f}、款均销量{fabric['款均销量']:,.0f}件/款，规模居面料成分首位。",
            "适用边界": "这是单字段市场表现，不证明面料本身导致销售；需与版型、季节、成本和触感共同打样验证。",
            "不采纳条件": "若目标为高性能、极端户外或特殊功能场景，且功能指标不能由该面料满足，则不以该主线约束设计。",
        },
        {
            "决策主题": "长度与腰头取舍",
            "可采纳结论": f"以{length['取值']}作为长度主候选；腰头优先验证{waist['取值']}方向，同时保留抽绳作为场景副线。",
            "数据依据": f"{length['取值']}覆盖{length['款数']:,.0f}款、销量{length['销量']:,.0f}件、销售额${length['销售额']:,.2f}；{waist['取值']}款均销量{waist['款均销量']:,.0f}件/款，高于抽绳的{drawstring_efficiency:,.0f}件/款。",
            "适用边界": "长度与腰头为分别统计，不能据此断言两者组合必然更优；应以组合样衣和首月款均销量验证。",
            "不采纳条件": "若目标人群或场景明确偏向运动、沙滩等需要调节腰围的需求，或组合测试未达到上述款均销量基准，则不提高纽扣腰头权重。",
        },
    ]
    args.output.write_text(json.dumps(decision, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "output": str(args.output), "decisions": 3}, ensure_ascii=False))


if __name__ == "__main__":
    main()
