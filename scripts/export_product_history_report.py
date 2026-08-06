"""Export the confirmed Product Performance history and build a native Docx XML report."""
from __future__ import annotations

import argparse
import csv
import html
import json
import subprocess
from collections import Counter
from pathlib import Path


CLI = r"C:\Users\xmls\AppData\Roaming\npm\node_modules\@larksuite\cli\bin\lark-cli.exe"


def scalar(value):
    if isinstance(value, list):
        return ", ".join(str(x) for x in value)
    if isinstance(value, dict):
        return value.get("text") or value.get("name") or json.dumps(value, ensure_ascii=False)
    return "" if value is None else value


def text(value):
    return html.escape(str(scalar(value)), quote=True)


def number(value):
    try:
        return float(scalar(value) or 0)
    except (TypeError, ValueError):
        return 0.0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--without-images", action="store_true")
    parser.add_argument("--style-summary", default="")
    args = parser.parse_args()
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    fields = ["fld6F9KXrY", "fld9P1DyYg", "fldvWe1HBu", "fldetUzyAt", "fld3sChjAn", "fldeHMbjuz", "fldFkp7RKI"]
    filter_json = json.dumps({"logic": "and", "conditions": [["fld7HUWCwO", "==", ["optSqfoph2"]], ["fldeHMbjuz", "intersects", "卫衣"]]}, ensure_ascii=False)
    command = [CLI, "base", "+record-list", "--base-token", "ZMY8brxraaCBfhseuIFccVe0n8g", "--table-id", "tbl7np2rRQMeKvCT", "--filter-json", filter_json, "--limit", "200", "--format", "json", "--as", "user"]
    for field in fields:
        command.extend(["--field-id", field])
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=True)
    payload = json.loads(result.stdout)
    items = payload["data"]["data"]
    if len(items) != 66:
        raise SystemExit(f"expected 66 history records, got {len(items)}")
    rows = []
    for item in items:
        f = dict(zip(fields, item))
        rows.append({
            "品名": scalar(f.get("fld6F9KXrY")), "父ASIN": scalar(f.get("fld9P1DyYg")),
            "图片": scalar(f.get("fldvWe1HBu")), "销量": scalar(f.get("fldetUzyAt")),
            "销售额": scalar(f.get("fld3sChjAn")), "商品品类": scalar(f.get("fldeHMbjuz")),
            "研发组别": scalar(f.get("fldFkp7RKI")),
        })
    with (output / "mens-sweatshirt-product-history.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)
    total_units = sum(number(row["销量"]) for row in rows)
    total_sales = sum(number(row["销售额"]) for row in rows)
    groups = Counter(str(row["研发组别"] or "未标注") for row in rows)
    history_source = rows
    if args.style_summary:
        summary = json.loads(Path(args.style_summary).read_text(encoding="utf-8"))
        history_source = [{"品名": item.get("品名", ""), "图片": item.get("图片", ""), "商品品类": item.get("类目", ""), "研发组别": "产品表现汇总", "销量": item.get("ASIN或记录数", 0), "销售额": item.get("销售额", 0), "父ASIN": "合并款式"} for item in summary["products"]]
    history_rows = []
    for index, row in enumerate(history_source, start=1):
        image = row["图片"]
        # A unique inline marker allows images to be inserted serially into the
        # same continuous table.  This avoids one oversized create request
        # timing out while retaining the final document's image requirement.
        if args.without_images:
            image_cell = f"MDF_HISTORY_IMAGE_{index:03d}" if image else "无图片"
        else:
            image_cell = f'<img href="{html.escape(str(image), quote=True)}" width="72" height="72"/>' if image else ""
        history_rows.append(
            "<tr>"
            f"<td>{index}</td><td>{image_cell}</td><td>{text(row['品名'])}</td><td>{text(row['父ASIN'])}</td>"
            f"<td>{text(row['商品品类'])}</td><td>{text(row['研发组别'])}</td><td>{number(row['销量']):,.0f}</td><td>${number(row['销售额']):,.2f}</td>"
            "</tr>"
        )
    image_note = "图片链接已按文档图片组件嵌入，而非以裸链接展示。" if not args.without_images else "图片将按受控速率逐条嵌入同一张连续表；嵌入完成前不得发布或写入多维表。"
    style_count = len(history_source)
    kpi = f'''<grid><column width-ratio="0.5"><callout emoji="📊" background-color="light-blue" border-color="blue"><p><b>有效市场明细</b><br/><span text-color="blue"><b>79</b> 条</span><br/>两类目、已剔除空 ASIN</p></callout></column><column width-ratio="0.5"><callout emoji="📦" background-color="light-green" border-color="green"><p><b>我司历史款</b><br/><span text-color="green"><b>{style_count}</b> 款</span><br/>66 条 ASIN 合并</p></callout></column></grid><grid><column width-ratio="0.5"><callout emoji="💰" background-color="light-yellow" border-color="yellow"><p><b>市场销售字段</b><br/><span text-color="yellow"><b>不可计算</b></span><br/>源表冬季字段零值/缺失</p></callout></column><column width-ratio="0.5"><callout emoji="🏷️" background-color="light-blue" border-color="blue"><p><b>关联类目</b><br/><span text-color="blue"><b>2</b> 个</span><br/>Men's Fashion Hoodies 系列</p></callout></column></grid>'''
    structure_table = '''<table><thead><tr><th background-color="light-blue">分析模块</th><th background-color="light-blue">结果</th><th background-color="light-blue">口径</th></tr></thead><tbody><tr><td>领口/开合/场景/面料</td><td>已建立原生透视</td><td>79 条有效市场明细</td></tr><tr><td>价格、品牌、上架、市场销售</td><td>不可计算</td><td>本次源表未提供可核验数值快照</td></tr><tr><td>我司历史销售额</td><td>${total_sales:,.2f}</td><td>产品表现表近一年累计</td></tr></tbody></table>'''
    xml = f'''<title>男士卫衣市场分析报告｜2026-08-02</title>
<p>本报告基于用户确认的两类市场明细：Men&apos;s Fashion Hoodies &amp; Sweatshirts（48 条）与 Men&apos;s Fashion Hoodies（33 条）。原始范围 81 条，剔除 2 条 ASIN 为空记录后，保留 79 条可追溯有效明细。</p>
<p><a type="url-preview" href="https://xcnplmqtjyqc.feishu.cn/sheets/An31s8FNihfbH8tviIncdzHQnzf">男士卫衣市场分析在线工作簿</a></p>
<callout emoji="💡" background-color="light-blue" border-color="blue"><p>决策信号：市场端当前可用于判断的是属性结构和款数分布；我司历史端则可用近一年累计销售表现判断既有款式方向。两类证据不得混写为市场规模或因果结论。</p></callout>{kpi}
<h1>市场结构结论</h1>
<p>样本以连帽、套头、日常休闲与棉涤等属性为主要可核验结构，已在在线工作簿中按领口、开合方式、场景风格和面料成分建立原生透视表。价格、品牌、上架和市场销售模块保留为不可计算项，不以零值替代结论。</p>{structure_table}
<whiteboard type="svg"><svg xmlns="http://www.w3.org/2000/svg" width="800" height="160"><text x="30" y="45" font-size="24">证据流：79条市场属性明细 → 原生透视 → 属性方向判断</text><text x="30" y="105" font-size="24">34款我司历史款 → 近一年销售额 → 已有产品表现复盘</text></svg></whiteboard>
<h1>我司历史产品表现</h1>
<p>历史数据源为“产品表现”多维表，筛选条件为产品类别“男上衣”且商品品类包含“卫衣”。共纳入 66 条 ASIN 记录，按品名精确合并为 {style_count} 款；“销量”和“销售额”均为近一年累积口径。合计销量 {total_units:,.0f}，合计销售额 ${total_sales:,.2f}；研发组别分布：{html.escape('；'.join(f'{k} {v} 条' for k,v in groups.items()))}。</p>
<p>以下为完整历史款清单；{image_note}</p>
<table><thead><tr><th>序号</th><th>图片</th><th>品名</th><th>父ASIN</th><th>商品品类</th><th>研发组别</th><th>近一年销量</th><th>近一年销售额</th></tr></thead><tbody>{''.join(history_rows)}</tbody></table>
<h1>类目、品牌与落地动作</h1><p>本批次没有可核验的市场价格、品牌、上架或销售额快照，因此不输出虚假的排名与价格带建议。可执行动作仅限于：以在线透视中的高频属性作为卫衣开发拆解维度；以我司历史销售额靠前款式作为既有方向复盘池；补齐下一批市场销售快照后，再生成价格、品牌和上架竞争结论。</p>
<h1>数据口径与交付物</h1><p>在线工作簿包含总览、合并明细、领口/开合方式/场景风格/面料成分四张原生透视表；商品主图已转换为单元格内图片。该报告与工作簿通过匹配的 Base 批次关联交付。</p>'''
    (output / "mens-sweatshirt-report.xml").write_text(xml, encoding="utf-8")
    (output / "mens-sweatshirt-history-stats.json").write_text(json.dumps({"records": len(rows), "total_units": total_units, "total_sales": total_sales, "groups": groups}, ensure_ascii=False, default=dict), encoding="utf-8")


if __name__ == "__main__":
    main()
