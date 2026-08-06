"""Audit Feishu Docx XML for visually empty paragraphs/headings.

The report publisher can move tables and images after inserting text.  Feishu
retains the original empty anchor paragraphs, which render as excessive blank
lines. By default this reports only top-level blocks; ``--include-table-cells``
also exposes empty paragraphs inside tables for a release audit.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
from pathlib import Path


CLI = Path(r"C:\Users\xmls\AppData\Roaming\npm\node_modules\@larksuite\cli\bin\lark-cli.exe")
BLOCK_RE = re.compile(r"<(p|h[1-6])\b([^>]*)>(.*?)</\1>", re.S)
TABLE_RE = re.compile(r"<table\b[^>]*>.*?</table>", re.S)
TAG_RE = re.compile(r"<[^>]+>")


def visible_text(fragment: str) -> str:
    text = TAG_RE.sub("", fragment)
    text = html.unescape(text).replace("\u200b", "").replace("\xa0", " ")
    return re.sub(r"\s+", "", text)


def inside_table(pos: int, ranges: list[tuple[int, int]]) -> bool:
    return any(start <= pos < end for start, end in ranges)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("doc_token")
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--include-table-cells", action="store_true")
    args = parser.parse_args()

    result = subprocess.run(
        [str(CLI), "docs", "+fetch", "--doc", args.doc_token, "--detail", "full", "--as", "user", "--format", "json"],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    payload = json.loads(result.stdout)
    content = payload["data"]["document"]["content"]
    table_ranges = [(m.start(), m.end()) for m in TABLE_RE.finditer(content)]
    blocks = []
    for index, match in enumerate(BLOCK_RE.finditer(content), start=1):
        tag, attrs, inner = match.groups()
        block_id_match = re.search(r'\bid="([^"]+)"', attrs)
        block_id = block_id_match.group(1) if block_id_match else ""
        if not block_id or (inside_table(match.start(), table_ranges) and not args.include_table_cells) or visible_text(inner):
            continue
        before = visible_text(content[max(0, match.start() - 500):match.start()])[-80:]
        after = visible_text(content[match.end():match.end() + 500])[:80]
        blocks.append({"id": block_id, "tag": tag, "index": index, "before": before, "after": after})
    output = {"doc_token": args.doc_token, "scope": "all_paragraphs" if args.include_table_cells else "top_level_only", "empty_blocks": blocks, "count": len(blocks)}
    print(json.dumps(output, ensure_ascii=False, indent=2))
    if args.json_out:
        args.json_out.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
