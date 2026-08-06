"""Apply corrected, data-backed insight text to an already-published report."""

from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
from pathlib import Path


CLI = Path(r"C:\Users\xmls\AppData\Roaming\npm\node_modules\@larksuite\cli\bin\lark-cli.exe")


def call(*args: str) -> dict:
    result = subprocess.run([str(CLI), *args], check=True, capture_output=True, text=True, encoding="utf-8")
    return json.loads(result.stdout)


def content(doc: str) -> str:
    return call("docs", "+fetch", "--doc", doc, "--detail", "full", "--as", "user", "--format", "json")["data"]["document"]["content"]


def first_paragraph_after(document: str, heading: str) -> str:
    match = re.search(rf'<h2\s+id="[^"]+"[^>]*>{re.escape(heading)}</h2><p id="([^"]+)"[^>]*>', document)
    if not match:
        raise RuntimeError(f"未找到模块标题或正文：{heading}")
    return match.group(1)


def paragraph_id(document: str, contains: str) -> str:
    for match in re.finditer(r'<p id="([^"]+)"[^>]*>(.*?)</p>', document, re.S):
        if contains in re.sub(r"<[^>]+>", "", match.group(2)):
            return match.group(1)
    raise RuntimeError(f"未找到待修正文段：{contains}")


def zero_sales_category_price_cell(document: str) -> str:
    row = re.search(r"<tr\b.*?Men's Shorts.*?</tr>", document, re.S)
    if not row:
        raise RuntimeError("未找到零销量类目行")
    match = re.search(r'<p id="([^"]+)"[^>]*>未提供/不可计算</p>', row.group(0))
    if not match:
        raise RuntimeError("未找到零销量类目的均价单元格")
    return match.group(1)


def replace(doc: str, block_id: str, value: str) -> None:
    call(
        "docs", "+update", "--doc", doc, "--command", "block_replace", "--block-id", block_id,
        "--content", f"<p>{html.escape(value)}</p>", "--as", "user", "--format", "json",
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--doc", required=True)
    parser.add_argument("--insights", type=Path, required=True)
    args = parser.parse_args()
    insight = json.loads(args.insights.read_text(encoding="utf-8"))

    for heading, key in (("范围与口径分析", "scope_analysis"), ("市场结构洞察", "structure_analysis"), ("我司历史表现解读", "history_analysis")):
        current = content(args.doc)
        replace(args.doc, first_paragraph_after(current, heading), insight[key])

    current = content(args.doc)
    replace(args.doc, paragraph_id(current, "近一年期间未标注起止日期"), "我司86款已具备品名、父ASIN、小类类目、商品品类、研发组别及近一年销量、销售额，可进行逐款与分组复盘；但近一年起止日期未标注，不能与市场全年直接计算同周期份额或月度趋势。")
    current = content(args.doc)
    replace(args.doc, paragraph_id(current, "纽扣常规款均销量19,219件/款"), insight["planning_design_conclusions"][2]["数据依据"])
    current = content(args.doc)
    replace(args.doc, zero_sales_category_price_cell(current), "销量为0，均价不适用")
    print(json.dumps({"ok": True, "doc": args.doc}, ensure_ascii=False))


if __name__ == "__main__":
    main()
