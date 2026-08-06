"""Render the four-stage planning decision chain into an existing Feishu report."""

from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
from pathlib import Path


CLI = Path(r"C:\Users\xmls\AppData\Roaming\npm\node_modules\@larksuite\cli\bin\lark-cli.exe")


def call(*args: str) -> dict:
    done = subprocess.run([str(CLI), *args], check=True, capture_output=True, text=True, encoding="utf-8")
    return json.loads(done.stdout)


def fetch(doc: str) -> str:
    return call("docs", "+fetch", "--doc", doc, "--detail", "full", "--as", "user", "--format", "json")["data"]["document"]["content"]


def plain(xml: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", xml)).strip()


def heading_id(document: str, text: str) -> str:
    for match in re.finditer(r'<h1 id="([^"]+)"[^>]*>(.*?)</h1>', document, re.S):
        if plain(match.group(2)) == text:
            return match.group(1)
    raise RuntimeError(f"未找到一级标题：{text}")


def h2_matches(document: str, text: str) -> list[re.Match[str]]:
    return [m for m in re.finditer(r'<h2 id="([^"]+)"[^>]*>(.*?)</h2>', document, re.S) if plain(m.group(2)) == text]


def build_table(columns: list[str], rows: list[list[str]]) -> str:
    head = "".join(f'<th background-color="light-gray">{html.escape(str(value))}</th>' for value in columns)
    body = "".join(
        "<tr>" + "".join(f'<td vertical-align="top">{html.escape(str(value))}</td>' for value in row) + "</tr>"
        for row in rows
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def render(section: dict, heading: bool = True) -> str:
    prefix = f'<h2>{html.escape(section["title"])}</h2>' if heading else f'<p><b>{html.escape(section["title"])}</b></p>'
    return prefix + f'<p>{html.escape(section["summary"])}</p>' + build_table(section["columns"], section["rows"])


def remove_duplicate_market_heading(doc: str) -> None:
    document = fetch(doc)
    headings = h2_matches(document, "市场代表款")
    if len(headings) < 2:
        return
    first, second = headings[0], headings[1]
    between = document[first.end():second.start()]
    paragraph = re.search(r'<p id="([^"]+)"[^>]*>.*?</p>', between, re.S)
    blocks = [first.group(1)]
    if paragraph:
        blocks.append(paragraph.group(1))
    call("docs", "+update", "--doc", doc, "--command", "block_delete", "--block-id", ",".join(blocks), "--as", "user", "--format", "json")


def insert_after(doc: str, h1_text: str, content: str) -> None:
    document = fetch(doc)
    call(
        "docs", "+update", "--doc", doc, "--command", "block_insert_after",
        "--block-id", heading_id(document, h1_text), "--content", content,
        "--as", "user", "--format", "json",
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--doc", required=True)
    parser.add_argument("--chain", type=Path, required=True)
    args = parser.parse_args()
    chain = json.loads(args.chain.read_text(encoding="utf-8"))
    required = ["market", "product", "company", "project"]
    if any(key not in chain for key in required):
        raise SystemExit("决策链数据必须包含 market、product、company、project 四段")
    current = fetch(args.doc)
    existing = {plain(match.group(1)) for match in re.finditer(r"<h2[^>]*>(.*?)</h2>", current, re.S)}
    for key in ("market", "product", "company"):
        if chain[key]["title"] in existing:
            raise SystemExit(f"文档已存在决策模块：{chain[key]['title']}；请先定向更新，不重复插入")
    if chain["project"]["title"] in plain(current):
        raise SystemExit("文档已存在项目商品架构；请先定向更新，不重复插入")
    remove_duplicate_market_heading(args.doc)
    insert_after(args.doc, "二、决策信号与核心指标", render(chain["market"]))
    insert_after(args.doc, "三、市场结构", render(chain["product"]))
    insert_after(args.doc, "四、我司历史产品表现", render(chain["company"]))
    insert_after(args.doc, "五、调研总结", render(chain["project"], heading=False))
    print(json.dumps({"ok": True, "doc": args.doc, "modules": [chain[key]["title"] for key in required]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
