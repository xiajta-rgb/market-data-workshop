"""Build the standardized native-DocxXML report for the men's-shorts batch."""
from __future__ import annotations

import argparse
import html
import json
from collections import Counter
from pathlib import Path

import pandas as pd


def scalar(value):
    if isinstance(value, list):
        return ", ".join(str(item) for item in value)
    return "" if value is None else str(value)


def num(value):
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def esc(value):
    return html.escape(scalar(value), quote=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--history", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--workbook-url", required=True)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    market = pd.read_excel(args.source, sheet_name="Sheet1")
    fields = json.loads(args.history.read_text(encoding="utf-8-sig"))["data"]
    names = fields["fields"]
    records = []
    for record_id, values in zip(fields["record_id_list"], fields["data"]):
        row = dict(zip(names, values))
        records.append(
            {
                "record_id": record_id,
                "品名": scalar(row.get("品名")),
                "父ASIN": scalar(row.get("父asin")),
                "图片": scalar(row.get("图片")),
                "近一年销量": num(row.get("销量")),
                "近一年销售额": num(row.get("销售额")),
                "商品品类": scalar(row.get("商品品类")),
                "研发组别": scalar(row.get("研发组别")),
                "产品类别": scalar(row.get("产品类别")),
                "小类类目": scalar(row.get("小类类目")),
            }
        )
    records.sort(key=lambda row: row["近一年销售额"], reverse=True)
    (args.output_dir / "mens-shorts-history-products.json").write_text(
        json.dumps({"products": records}, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    annual_units = pd.to_numeric(market["202501-12总销量"], errors="coerce").fillna(0).sum()
    annual_revenue = pd.to_numeric(market["202501-12总销售额"], errors="coerce").fillna(0).sum()
    seasonal_units = pd.to_numeric(market["202506-08春夏旺季月均销量"], errors="coerce").fillna(0).sum()
    seasonal_revenue = pd.to_numeric(market["202506-08春夏旺季月均销售额"], errors="coerce").fillna(0).sum()
    category = (
        market.assign(_revenue=pd.to_numeric(market["202501-12总销售额"], errors="coerce").fillna(0))
        .groupby("小类目", dropna=False)
        .agg(**{"明细数": ("ASIN", "size"), "2025全年销售额": ("_revenue", "sum")})
        .sort_values("2025全年销售额", ascending=False)
    )
    history_sales = sum(row["近一年销售额"] for row in records)
    history_units = sum(row["近一年销量"] for row in records)
    groups = Counter(row["研发组别"] or "未标注" for row in records)

    category_rows = "".join(
        f"<tr><td>{esc(name)}</td><td>{int(row['明细数'])}</td><td>${row['2025全年销售额']:,.2f}</td></tr>"
        for name, row in category.iterrows()
    )
    history_rows = "".join(
        "<tr>"
        f"<td>{index}</td><td>MDF_HISTORY_IMAGE_{index:03d}</td>"
        f"<td>{esc(row['品名'])}</td><td>{esc(row['父ASIN'])}</td>"
        f"<td>{esc(row['小类类目'])}</td><td>{esc(row['研发组别'])}</td>"
        f"<td>{row['近一年销量']:,.0f}</td><td>${row['近一年销售额']:,.2f}</td>"
        "</tr>"
        for index, row in enumerate(records, 1)
    )
    xml = f"""
<p>本报告基于用户提供的《男士短裤类目销售数据-202505》合并数据源，覆盖 {len(market)} 条市场明细；市场端同时使用近两年全年汇总（2024/01-12、2025/01-12）与春夏旺季月均汇总（2024/06-08、2025/06-08）两套口径。未将旺季月均数据年化，也不把我司历史表现外推为市场规模。</p>
<callout emoji="📌" background-color="light-blue" border-color="blue"><p><b>标准交付口径</b><br/>市场明细：{len(market)} 条；我司历史款：{len(records)} 条，来自“产品表现”多维表；“销量”“销售额”均为近一年累积。</p></callout>
<h1>一、数据范围与核心指标</h1>
<table><thead><tr><th>指标</th><th>结果</th><th>口径</th></tr></thead><tbody>
<tr><td>2025全年销量</td><td>{annual_units:,.0f}</td><td>源表 202501-12总销量 汇总</td></tr>
<tr><td>2025全年销售额</td><td>${annual_revenue:,.2f}</td><td>源表 202501-12总销售额 汇总</td></tr>
<tr><td>2025春夏旺季月均销量</td><td>{seasonal_units:,.0f}</td><td>源表 202506-08春夏旺季月均销量 汇总</td></tr>
<tr><td>2025春夏旺季月均销售额</td><td>${seasonal_revenue:,.2f}</td><td>源表 202506-08春夏旺季月均销售额 汇总</td></tr>
<tr><td>在线工作簿</td><td colspan="2"><a type="url-preview" href="{html.escape(args.workbook_url, quote=True)}">打开合并明细与透视汇总</a></td></tr>
</tbody></table>
<h1>二、市场类目结构</h1>
<p>以下按源表小类目直接汇总，完整的明细、类目透视和“风格场景 × 面料成分”透视均已写入在线工作簿。</p>
<table><thead><tr><th>小类目</th><th>明细数</th><th>2025全年销售额</th></tr></thead><tbody>{category_rows}</tbody></table>
<h1>三、我司历史上架产品表现</h1>
<p>筛选规则：产品表现表中“产品类别”为男裤子，且“小类类目”包含 Shorts。共纳入 {len(records)} 条历史 ASIN 记录；近一年累计销量 {history_units:,.0f}，近一年累计销售额 ${history_sales:,.2f}；研发组别分布：{esc('；'.join(f'{name} {count} 条' for name, count in groups.items()))}。以下为完整列表，图片将按受控速率嵌入同一张连续表。</p>
<table><thead><tr><th>序号</th><th>图片</th><th>品名</th><th>父ASIN</th><th>小类类目</th><th>研发组别</th><th>近一年销量</th><th>近一年销售额</th></tr></thead><tbody>{history_rows}</tbody></table>
<h1>四、分析边界与交付物</h1>
<p>市场端结论仅基于本次已合并的数据源；我司历史款结论仅基于产品表现表近一年累计字段。在线工作簿保留 193 条合并明细、两套口径的类目与风格面料汇总；本报告保留全量历史款清单及嵌入图片，二者会一并关联至研发批次。</p>
""".strip()
    (args.output_dir / "mens-shorts-report.xml").write_text(xml, encoding="utf-8")
    (args.output_dir / "mens-shorts-report-stats.json").write_text(
        json.dumps({"market_records": len(market), "history_records": len(records), "annual_revenue": annual_revenue, "history_sales": history_sales}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
