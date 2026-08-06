"""Fail closed unless Chapter 5 follows the EA-D01 decision-field contract."""

from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
from pathlib import Path


CLI = Path(r"C:\Users\xmls\AppData\Roaming\npm\node_modules\@larksuite\cli\bin\lark-cli.exe")
TABLE_RE = re.compile(r"<table\b[^>]*>.*?</table>", re.S)
PARAGRAPH_RE = re.compile(r"<p\b[^>]*>(.*?)</p>", re.S)
TAG_RE = re.compile(r"<[^>]+>")


def text_of(xml: str) -> str:
    return re.sub(r"\s+", "", html.unescape(TAG_RE.sub("", xml))).replace("\u200b", "")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--doc", required=True)
    args = parser.parse_args()
    done = subprocess.run(
        [str(CLI), "docs", "+fetch", "--doc", args.doc, "--detail", "full", "--as", "user", "--format", "json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if done.returncode:
        print(json.dumps({"ok": False, "errors": [done.stderr.strip() or "读取飞书报告失败"]}, ensure_ascii=False))
        return 1
    content = json.loads(done.stdout)["data"]["document"]["content"]
    heading = re.search(r"<h1\b[^>]*>\s*五、调研总结\s*</h1>", content, re.S)
    errors: list[str] = []
    if not heading:
        errors.append("缺少一级标题：五、调研总结")
        print(json.dumps({"ok": False, "errors": errors}, ensure_ascii=False))
        return 1
    next_heading = re.search(r"<h1\b[^>]*>", content[heading.end():])
    section_end = heading.end() + next_heading.start() if next_heading else len(content)
    section = content[heading.end():section_end]
    tables = list(TABLE_RE.finditer(section))
    if len(tables) != 2:
        errors.append(f"调研总结必须且只能保留两张决策表，实际为 {len(tables)} 张")
    residual = TABLE_RE.sub("", section)
    if text_of(residual) or re.search(r"<(?:p|h[1-6])\b", residual):
        errors.append("调研总结表格外存在冗余正文、标题或空段落")

    # EA-D01 owns facts, evidence and scoring vocabulary. D02 owns the
    # strategic/resource decision; therefore it is named as an output, never
    # presented as a score or an evidence source.
    macro_headers = [
        "战略主题（D02承接）", "站内类目竞争 / EP-D4", "企业内部复盘事实（06）",
        "L1–L4 / A–E 创新事实（IP1）", "最终聚焦字段", "决策输出",
    ]
    micro_headers = [
        "优先级", "选品方向", "L1–L4 目标字段", "EP-P1 市场需求验证",
        "EP-P3 产品购买驱动力", "EB3 价格带商业验证", "历史复盘 / 验证边界",
    ]
    all_text = [text_of(table.group(0)) for table in tables]
    for group_name, headers in (("宏观市场战略表", macro_headers), ("微观选品建议表", micro_headers)):
        if not any(all(text_of(header) in table_text for header in headers) for table_text in all_text):
            errors.append(f"缺少完整的{group_name}（EA-D01 字段口径）")
    blank_cells = sum(1 for table in tables for value in PARAGRAPH_RE.findall(table.group(0)) if not text_of(value))
    if blank_cells:
        errors.append(f"调研总结存在 {blank_cells} 个空白段落单元")
    artifacts = [text_of(value) for table in tables for value in PARAGRAPH_RE.findall(table.group(0)) if text_of(value) in {"+", ".."}]
    if artifacts:
        errors.append("调研总结存在技术残留标记")
    result = {"ok": not errors, "table_count": len(tables), "blank_cell_paragraphs": blank_cells, "errors": errors}
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
