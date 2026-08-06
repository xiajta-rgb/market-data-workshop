"""Repair two reader-facing market-report table presentation defects.

The source-dimension table retains all rows but merges adjacent duplicate
dimension labels with ``rowspan``.  The market-representative table removes the
old technical image-anchor text while preserving the embedded image blocks.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path


CLI = Path(r"C:\Users\xmls\AppData\Roaming\npm\node_modules\@larksuite\cli\bin\lark-cli.exe")
TABLE_RE = re.compile(r'<table id="([^"]+)".*?</table>', re.S)
MARKER_RE = re.compile(r'<p id="([^"]+)"[^>]*>MDF_MARKET_IMAGE_\d+</p>')


def call(*args: str) -> dict:
    result = subprocess.run(
        [str(CLI), *args], check=True, capture_output=True, text=True, encoding="utf-8"
    )
    return json.loads(result.stdout)


def content(doc: str) -> str:
    return call("docs", "+fetch", "--doc", doc, "--detail", "full", "--as", "user", "--format", "json")["data"]["document"]["content"]


def source_dimension_table(document: str) -> tuple[str, str]:
    for match in TABLE_RE.finditer(document):
        table = match.group(0)
        if "拆解维度" in table and "属性取值" in table and "款均销量" in table:
            return match.group(1), table
    raise RuntimeError("未找到源表拆解维度表现表")


def merge_dimension_cells(table_xml: str) -> str:
    """Merge only adjacent first-column labels; never aggregate/drop a row."""
    root = ET.fromstring(table_xml)
    tbody = root.find("tbody")
    if tbody is None:
        raise RuntimeError("源表拆解维度表现表缺少 tbody")
    rows = list(tbody.findall("tr"))
    index = 0
    merged_groups = 0
    while index < len(rows):
        cells = list(rows[index].findall("td"))
        if not cells:
            index += 1
            continue
        label = "".join(cells[0].itertext()).strip()
        end = index + 1
        while end < len(rows):
            next_cells = list(rows[end].findall("td"))
            if not next_cells or "".join(next_cells[0].itertext()).strip() != label:
                break
            end += 1
        if end - index > 1:
            cells[0].set("rowspan", str(end - index))
            cells[0].set("vertical-align", "middle")
            for row in rows[index + 1:end]:
                row.remove(list(row.findall("td"))[0])
            merged_groups += 1
        index = end
    if not merged_groups:
        raise RuntimeError("未找到可合并的相邻拆解维度标签")
    for element in root.iter():
        element.attrib.pop("id", None)
    return ET.tostring(root, encoding="unicode", short_empty_elements=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--doc", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    before = content(args.doc)
    source_table_id, source_table = source_dimension_table(before)
    replacement = merge_dimension_cells(source_table)
    marker_ids = MARKER_RE.findall(before)
    report = {
        "source_table": source_table_id,
        "merge_groups": replacement.count('rowspan="'),
        "market_image_marker_blocks": len(marker_ids),
        "market_images": len(re.findall(r'<img\b[^>]*name="market-\d+\.jpg"', before)),
    }
    if not args.apply:
        print(json.dumps(report, ensure_ascii=False))
        return

    call("docs", "+update", "--doc", args.doc, "--command", "block_replace", "--block-id", source_table_id, "--content", replacement, "--as", "user", "--format", "json")
    if marker_ids:
        call("docs", "+update", "--doc", args.doc, "--command", "block_delete", "--block-id", ",".join(marker_ids), "--as", "user", "--format", "json")
    after = content(args.doc)
    _, after_source = source_dimension_table(after)
    remaining_markers = MARKER_RE.findall(after)
    market_images = len(re.findall(r'<img\b[^>]*name="market-\d+\.jpg"', after))
    if remaining_markers:
        raise RuntimeError(f"市场图片技术标记未清除：{len(remaining_markers)}")
    if after_source.count('rowspan="') != report["merge_groups"]:
        raise RuntimeError("拆解维度合并读回失败")
    if market_images != report["market_images"]:
        raise RuntimeError("市场代表款图片数量发生变化")
    report.update({"ok": True, "market_images_after": market_images})
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
