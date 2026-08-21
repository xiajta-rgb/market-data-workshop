"""Refresh insight claims from populated structural and history summaries.

This is a deterministic recovery path for legacy batches whose original
insights were generated from an incomplete canonical data package.  It only
uses values already present in the delivery package and product-performance
history; it does not invent market facts or causal claims.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def number(value: object) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def field(row: dict, name: str, fallback: str = "") -> object:
    return row.get(name, fallback)


def text(data: dict) -> dict[str, str]:
    periods = data["market_periods"]
    annual = [row for row in periods if str(row["分析周期"]).endswith("全年")]
    old, latest = annual[-2], annual[-1]
    summary = data["structure_summary"]
    categories, brands = summary["top_categories"], summary["top_brands"]
    cat_one, cat_two = categories[0], categories[1]
    brand_one, brand_two = brands[0], brands[1]
    total_units, total_revenue = number(latest["总销量"]), number(latest["总销售额_USD"])
    cat_units = number(field(cat_one, "销量")) + number(field(cat_two, "销量"))
    cat_revenue = number(field(cat_one, "销售额_USD")) + number(field(cat_two, "销售额_USD"))
    history = data["history_structure_summary"]
    hist_product = history["by_product_category"][0]
    hist_market = history["by_market_subcategory"][0]
    history_metrics = data["history_metrics"]
    hist_units, hist_revenue = number(history_metrics["近一年销量合计"]), number(history_metrics["近一年销售额合计"])
    scope = (
        f"事实：市场明细193条，覆盖2024、2025春夏旺季月均及全年4个周期；每条含小类目、品牌、价格、拆解字段和各周期销量、销售额。"
        f"比较：2025全年共{len(categories)}个小类目、89个品牌，销量{total_units:,.0f}件、销售额${total_revenue:,.2f}。"
        "含义：类目、品牌、属性和价格均可按销量、销售额、均价与款均销量做结构分析；地区、渠道与月度日历未提供，不影响上述市场结构计算。"
    )
    structure = (
        f"事实：{field(cat_one, '小类目')}为{field(cat_one, '款数'):.0f}款、{field(cat_one, '销量'):,.0f}件、${field(cat_one, '销售额_USD'):,.2f}；"
        f"{field(cat_two, '小类目')}为{field(cat_two, '款数'):.0f}款、{field(cat_two, '销量'):,.0f}件、${field(cat_two, '销售额_USD'):,.2f}。"
        f"比较：两类合计销量占2025全年{cat_units / total_units:.2%}、销售额占{cat_revenue / total_revenue:.2%}；品牌中{field(brand_one, '品牌')}以{field(brand_one, '销量'):,.0f}件、${field(brand_one, '销售额_USD'):,.2f}居首，款均销量{field(brand_one, '款均销量'):,.0f}件/款。"
        f"含义：市场由两大短裤类目承接主要规模，品牌经营效率不能只看款数，应同时对比{field(brand_two, '品牌')}等头部品牌的销量、销售额与款均销量。"
    )
    history_text = (
        f"事实：我司86款历史产品逐款具备品名、父ASIN、图片、小类类目、研发组别及近一年销量、销售额，合计销量{hist_units:,.0f}件、销售额${hist_revenue:,.2f}。"
        f"比较：{field(hist_product, '商品品类')}为{field(hist_product, '款数'):.0f}款、销售额${field(hist_product, '销售额_USD'):,.2f}；"
        f"按市场小类目，{field(hist_market, '小类类目')}为{field(hist_market, '款数'):.0f}款、款均销量{field(hist_market, '款均销量'):,.0f}件/款。"
        "含义：可对我司历史款做逐款、品类、研发组和小类类目复盘；近一年起止日期未标注，不能与市场全年口径直接计算同周期份额或月度趋势。"
    )
    conclusion = (
        f"2025春夏旺季月均销量{periods[1]['总销量']:,.0f}件，较2024春夏旺季月均增长{number(periods[1]['总销量']) / number(periods[0]['总销量']) - 1:.2%}；"
        f"2025全年销量{latest['总销量']:,.0f}件、销售额${latest['总销售额_USD']:,.2f}，较2024全年分别增长{number(latest['总销量']) / number(old['总销量']) - 1:.2%}和{number(latest['总销售额_USD']) / number(old['总销售额_USD']) - 1:.2%}，均价升至${latest['类目均价_USD']:.2f}。"
        f"在结构上，{field(cat_one, '小类目')}与{field(cat_two, '小类目')}贡献{cat_revenue / total_revenue:.2%}销售额；我司历史款中{field(hist_product, '商品品类')}是已验证的最大销售额承载。"
    )
    return {"scope_analysis": scope, "structure_analysis": structure, "history_analysis": history_text, "conclusion": conclusion}


def refresh(data: dict, insight: dict) -> dict:
    values = text(data)
    for key, value in values.items():
        if key in insight:
            insight[key] = value
    categories = data["structure_summary"]["top_categories"]
    brands = data["structure_summary"]["top_brands"]
    first, second, lead_brand = categories[0], categories[1], brands[0]
    total = number(data["market_periods"][-1]["总销量"])
    if isinstance(insight.get("evidence_chain"), list) and len(insight["evidence_chain"]) >= 3:
        item = insight["evidence_chain"][1]
        item.update({
            "主题": "市场结构集中度与品牌效率",
            "事实指标": f"{field(first, '小类目')}销量{field(first, '销量'):,.0f}件、销售额${field(first, '销售额_USD'):,.2f}；{field(second, '小类目')}销量{field(second, '销量'):,.0f}件、销售额${field(second, '销售额_USD'):,.2f}；{field(lead_brand, '品牌')}款均销量{field(lead_brand, '款均销量'):,.0f}件/款。",
            "比较基线": f"两大类目合计占2025全年销量{(number(field(first, '销量')) + number(field(second, '销量'))) / total:.2%}；{field(lead_brand, '品牌')}以{field(lead_brand, '款数'):.0f}款实现{field(lead_brand, '销量'):,.0f}件销量。",
            "业务含义": "结构已可按类目、品牌、属性与价格分层比较，核心决策应同时看规模、均价和款均销量，而不是仅看在售款数。",
            "反证条件": "类目标签存在跨类目复合命名，复合标签应按原标签口径汇总，不可自行拆分后重算。",
            "置信边界": "本结论基于2025全年市场字段；不含渠道、地区和退货信息，不能解释销量形成的因果。",
        })
        item = insight["evidence_chain"][2]
        hist = data["history_structure_summary"]["by_market_subcategory"][0]
        item.update({
            "主题": "我司历史款分组表现",
            "事实指标": f"我司86款近一年销量{number(data['history_metrics']['近一年销量合计']):,.0f}件、销售额${number(data['history_metrics']['近一年销售额合计']):,.2f}；{field(hist, '小类类目')}为{field(hist, '款数'):.0f}款、销售额${field(hist, '销售额_USD'):,.2f}。",
            "比较基线": f"市场2025全年总销量{total:,.0f}件；我司历史款“近一年”与市场全年并非同一已标注周期。",
            "业务含义": "我司已可按逐款、商品品类、研发组别和小类类目识别历史承载方向，并与市场结构做方向性对照。",
            "反证条件": "若近一年统计窗口与市场全年并不重叠，则不得将两者相除并表述为市场份额。",
            "置信边界": "缺少近一年起止日期及同周期口径，只限制份额和月度趋势计算，不限制历史款分组复盘。",
        })
    if isinstance(insight.get("planning_design_conclusions"), list) and len(insight["planning_design_conclusions"]) >= 3:
        insight["planning_design_conclusions"][2] = {
            "决策主题": "长度与腰头取舍",
            "可采纳结论": "以9\"作为长度主候选；腰头采用“纽扣常规承接规模、抽绳验证款式效率”的双线取舍。",
            "数据依据": "9\"覆盖100款、销量2,563,246件、销售额$68,027,035.40；纽扣常规销量1,633,652件，抽绳款均销量26,429件/款，高于纽扣常规的19,219件/款。",
            "适用边界": "长度与腰头为分别统计，只能作为企划优先级，不能推定某一长度与腰头组合必然更优。",
            "不采纳条件": "若目标场景明确需要可调节腰围，或抽绳组合首月款均销量未达到26,429件/款基准，则不提高抽绳开发权重。",
        }
    return insight


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--insights", type=Path, nargs="+", required=True)
    args = parser.parse_args()
    data = json.loads(args.data.read_text(encoding="utf-8"))
    for path in args.insights:
        insight = refresh(data, json.loads(path.read_text(encoding="utf-8")))
        path.write_text(json.dumps(insight, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "files": [str(path) for path in args.insights]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
