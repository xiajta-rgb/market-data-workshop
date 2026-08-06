"""Create and image-embed a compact market representative-product table."""
from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
import time
from pathlib import Path
from urllib.request import urlretrieve

import pandas as pd

CLI = r"C:\Users\xmls\AppData\Roaming\npm\node_modules\@larksuite\cli\bin\lark-cli.exe"


def call(args: list[str]) -> dict:
    process = subprocess.run([CLI, *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
    if process.returncode:
        raise RuntimeError(process.stderr or process.stdout)
    return json.loads(process.stdout)


def content(doc: str) -> str:
    return call(["docs", "+fetch", "--doc", doc, "--detail", "full", "--as", "user", "--format", "json"])["data"]["document"]["content"]


def select_representatives(frame: pd.DataFrame) -> list[dict]:
    data = frame.copy()
    units = "202501-12总销量" if "202501-12总销量" in data else "2025全年销量"
    revenue = "202501-12总销售额" if "202501-12总销售额" in data else "2025全年销售额"
    for field in (units, revenue):
        data[field] = pd.to_numeric(data[field], errors="coerce").fillna(0)
    data["综合名次"] = (data[units].rank(ascending=False, method="min") + data[revenue].rank(ascending=False, method="min")) / 2
    data = data[data["图片链接"].notna() & data["图片链接"].astype(str).str.startswith("http")]
    chosen: list[pd.Series] = []
    used: set[str] = set()
    for dimension, label in (("品牌", "品牌代表"), ("价格段", "价格段代表")):
        leaders = data.groupby(dimension, dropna=True)[[units, revenue]].sum().assign(综合表现=lambda value: value[units].rank(ascending=False, method="min") + value[revenue].rank(ascending=False, method="min")).sort_values(["综合表现", units])
        tops = data[data[dimension].isin(leaders.head(3).index)].sort_values([dimension, "综合名次", units], ascending=[True, True, False]).groupby(dimension, dropna=True).head(1)
        for _, row in tops.iterrows():
            key = str(row.get("ASIN", ""))
            if key and key not in used:
                used.add(key)
                record = row.to_dict(); record["入选维度"] = f"{label}：{row[dimension]}"; chosen.append(record)
    for _, row in data.sort_values(["综合名次", units]).iterrows():
        if len(chosen) >= 6:
            break
        key = str(row.get("ASIN", ""))
        if key and key not in used:
            used.add(key)
            record = row.to_dict(); record["入选维度"] = "综合表现补充"; chosen.append(record)
    design_fields = ("面料成分", "面料风格", "版型", "腰头设计", "口袋", "风格场景", "内长", "其他核心卖点")
    return [{"ASIN": str(row.get("ASIN", "")), "商品标题": str(row.get("商品标题", "")), "品牌": str(row.get("品牌", "")), "价格段": str(row.get("价格段", "")), "销量": float(row[units]), "销售额": float(row[revenue]), "图片链接": str(row["图片链接"]), "入选维度": row["入选维度"], **{field: str(row.get(field, "未提供/不可计算")) for field in design_fields}} for row in chosen]


def table_xml(rows: list[dict]) -> str:
    body = "".join(
        "<tr>"
        # Keep a real empty paragraph as the move anchor for the image.  The
        # old visible MDF_MARKET_IMAGE_XX token was only an implementation
        # locator and must never reach a reader-facing report.
        f"<td>{index}</td><td><p></p></td>"
        f"<td>{html.escape(row['商品标题'])}</td><td>{html.escape(row['品牌'])}</td><td>{html.escape(row['价格段'])}</td>"
        f"<td>{row['销量']:,.0f} 件</td><td>${row['销售额']:,.2f}</td><td>{html.escape(row['面料成分'])}</td><td>{html.escape(row['面料风格'])}</td><td>{html.escape(row['版型'])}</td><td>{html.escape(row['腰头设计'])}</td><td>{html.escape(row['口袋'])}</td><td>{html.escape(row['风格场景'])}</td><td>{html.escape(row['入选维度'])}</td>"
        "</tr>"
        for index, row in enumerate(rows, 1)
    )
    return "<h2>市场代表款</h2><p>按 2025 全年销量与销售额综合名次，在品牌与价格段两个拆解维度中各选取代表款；同一 ASIN 仅保留一次。商品设计字段直接取自源表，不以标题推断。</p><table><thead><tr><th>序号</th><th>图片</th><th>商品标题</th><th>品牌</th><th>价格段</th><th>2025全年销量</th><th>2025全年销售额</th><th>面料成分</th><th>面料风格</th><th>版型</th><th>腰头设计</th><th>口袋</th><th>风格场景</th><th>入选原因</th></tr></thead><tbody>" + body + "</tbody></table>"


def dimension_xml(frame: pd.DataFrame, representatives: list[dict]) -> str:
    units, revenue = "202501-12总销量", "202501-12总销售额"
    rows = []
    for field in ("面料成分", "面料风格", "版型", "腰头设计", "口袋", "风格场景", "内长", "其他核心卖点"):
        if field not in frame:
            continue
        data = frame[[field, units, revenue]].copy(); data[units] = pd.to_numeric(data[units], errors="coerce").fillna(0); data[revenue] = pd.to_numeric(data[revenue], errors="coerce").fillna(0)
        grouped = data[data[field].notna() & (data[field].astype(str).str.strip() != "")].groupby(field).agg(款数=(field, "size"), 销量=(units, "sum"), 销售额=(revenue, "sum")).sort_values(["销量", "销售额"], ascending=False).head(3)
        grouped_rows = list(grouped.iterrows())
        for index, (value, item) in enumerate(grouped_rows):
            # Adjacent rows belonging to the same source dimension are one
            # visual group, not repeated labels.  rowspan preserves every
            # attribute value and metric while making the hierarchy readable.
            dimension_cell = (
                f'<td rowspan="{len(grouped_rows)}" vertical-align="middle">{html.escape(field)}</td>'
                if index == 0 else ""
            )
            rows.append(f"<tr>{dimension_cell}<td>{html.escape(str(value))}</td><td>{item['款数']:.0f} 款</td><td>{item['销量']:,.0f} 件</td><td>${item['销售额']:,.2f}</td><td>{item['销量'] / item['款数']:,.0f} 件/款</td></tr>")
    return "<h2>源表拆解维度表现</h2><p>以下直接使用源表已拆解字段；每个维度按 2025 全年销量、销售额和款均销量列示前三组合，不将字段相关性解释为因果。</p><table><thead><tr><th>拆解维度</th><th>属性取值</th><th>款数</th><th>2025全年销量</th><th>2025全年销售额</th><th>款均销量</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>"


def image_cells(document: str) -> list[tuple[str, bool]]:
    table = market_table(document)
    if table is None:
        raise RuntimeError("市场代表款表未找到")
    cells = []
    for row in re.findall(r"<tr\b.*?</tr>", table.group(0), re.S)[1:]:
        columns = re.findall(r"<td\b.*?</td>", row, re.S)
        paragraph = re.search(r'<p id="([^"]+)"[^>]*>.*?</p>', columns[1], re.S)
        if not paragraph:
            raise RuntimeError("市场代表款图片单元格不可定位")
        cells.append((paragraph.group(1), "<img" in columns[1]))
    return cells


def market_table(document: str):
    """Return the reader-facing representative table, marker text optional."""
    return next(
        (
            item
            for item in re.finditer(r'<table id="([^"]+)".*?</table>', document, re.S)
            if all(label in item.group(0) for label in ("商品标题", "图片", "入选原因", "面料成分"))
        ),
        None,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--doc", required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, default=Path("outputs/market-representative-images"))
    args = parser.parse_args()
    rows = select_representatives(pd.read_excel(args.source, sheet_name="Sheet1"))
    if len(rows) < 4:
        raise RuntimeError("可嵌入图片的市场代表款不足四个")
    args.output.write_text(json.dumps({"products": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    document = content(args.doc)
    if "源表拆解维度表现" not in document:
        heading = re.search(r'<h1 id="([^"]+)"[^>]*>三、市场结构</h1>', document)
        if not heading:
            raise RuntimeError("市场结构章节未找到")
        frame = pd.read_excel(args.source, sheet_name="Sheet1")
        call(["docs", "+update", "--doc", args.doc, "--command", "block_insert_after", "--block-id", heading.group(1), "--content", dimension_xml(frame, rows) + ("" if market_table(document) else table_xml(rows)), "--as", "user"])
        document = content(args.doc)
    selected_market_table = market_table(document)
    if selected_market_table is None:
        raise RuntimeError("市场代表款表未找到")
    if "面料成分" not in selected_market_table.group(0):
        call(["docs", "+update", "--doc", args.doc, "--command", "block_replace", "--block-id", selected_market_table.group(1), "--content", table_xml(rows), "--as", "user"])
    document = content(args.doc)
    legacy_heading = re.search(r'<h2 id="([^"]+)"[^>]*>代表款设计拆解</h2>', document)
    if legacy_heading:
        call(["docs", "+update", "--doc", args.doc, "--command", "block_delete", "--block-id", legacy_heading.group(1), "--as", "user"])
        document = content(args.doc)
    legacy_table = next((item for item in re.finditer(r'<table id="([^"]+)".*?</table>', document, re.S) if "商品标题" in item.group(0) and "面料成分" in item.group(0) and "入选原因" not in item.group(0)), None)
    if legacy_table:
        call(["docs", "+update", "--doc", args.doc, "--command", "block_delete", "--block-id", legacy_table.group(1), "--as", "user"])
    cells = image_cells(content(args.doc))
    if len(cells) != len(rows):
        raise RuntimeError("市场代表款表行数与候选数不一致")
    args.work_dir.mkdir(parents=True, exist_ok=True)
    for index, (row, (cell_id, exists)) in enumerate(zip(rows, cells), 1):
        if exists:
            continue
        image = args.work_dir / f"market-{index:02d}.jpg"
        urlretrieve(row["图片链接"], image)
        media = call(["docs", "+media-insert", "--doc", args.doc, "--file", str(image.resolve().relative_to(Path.cwd().resolve())), "--width", "72", "--height", "72", "--as", "user"])
        block_id = media["data"]["block_id"]
        call(["docs", "+update", "--doc", args.doc, "--command", "block_move_after", "--block-id", cell_id, "--src-block-ids", block_id, "--as", "user"])
        time.sleep(2)
    final = image_cells(content(args.doc))
    if len(final) != len(rows) or not all(exists for _, exists in final):
        raise RuntimeError("市场代表款图片读回失败")
    print(json.dumps({"ok": True, "representatives": len(rows), "doc": args.doc, "output": str(args.output)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
