"""Validate the full historical-product list in a published Feishu Docx.

Run only after the document has been written and before the batch is marked complete.
The check deliberately inspects the live Docx readback rather than local XML.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


TITLE = "完整历史款式列表（{count}款）"
HEADERS = [
    "图片",
    "品名",
    "商品品类",
    "最早上架",
    "近一年累计销售额",
    "近一年累计销量",
    "产品等级 / 爆款等级",
]


def fetch(doc: str, start_block_id: str) -> str:
    cli = shutil.which("lark-cli") or shutil.which("lark-cli.cmd")
    if not cli:
        candidate = Path(os.environ.get("APPDATA", "")) / "npm" / "lark-cli.cmd"
        if candidate.exists():
            cli = str(candidate)
    if not cli:
        raise RuntimeError("lark-cli is not available on PATH or in APPDATA/npm")
    command = [
        cli,
        "docs",
        "+fetch",
        "--doc",
        doc,
        "--scope",
        "section",
        "--start-block-id",
        start_block_id,
        "--detail",
        "with-ids",
        "--as",
        "user",
    ]
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
        shell=bool(cli and cli.lower().endswith(".cmd")),
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())
    payload = json.loads(result.stdout)
    if not payload.get("ok"):
        raise RuntimeError(json.dumps(payload, ensure_ascii=False))
    return payload["data"]["document"]["content"]


def history_table(fragment: str, expected_title: str) -> str:
    title_match = re.search(
        rf"<h2[^>]*>{re.escape(expected_title)}</h2>", fragment
    )
    if not title_match:
        raise ValueError(f"missing Chinese list title: {expected_title}")
    following = fragment[title_match.end() :]
    next_h1 = following.find("<h1 ")
    scope = following if next_h1 < 0 else following[:next_h1]
    tables = re.findall(r"<table\b[^>]*>.*?</table>", scope, flags=re.DOTALL)
    if len(tables) != 1:
        raise ValueError(f"expected one continuous historical-product table, got {len(tables)}")
    return tables[0]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--doc", required=True)
    parser.add_argument("--section-start-block-id", required=True)
    parser.add_argument("--expected-styles", required=True, type=int)
    parser.add_argument("--expected-images", required=True, type=int)
    args = parser.parse_args()

    try:
        content = fetch(args.doc, args.section_start_block_id)
        table = history_table(content, TITLE.format(count=args.expected_styles))
        errors: list[str] = []
        for header in HEADERS:
            if f">{header}</p>" not in table:
                errors.append(f"missing header: {header}")
        body_match = re.search(r"<tbody>(.*)</tbody>", table, flags=re.DOTALL)
        body = body_match.group(1) if body_match else ""
        row_count = body.count("<tr>")
        image_count = body.count("<img ")
        if row_count != args.expected_styles:
            errors.append(f"style rows={row_count}, expected={args.expected_styles}")
        if image_count != args.expected_images:
            errors.append(f"embedded images={image_count}, expected={args.expected_images}")
        if "????" in table:
            errors.append("garbled placeholder characters found in historical-product table")
        if re.search(r"<p[^>]*>https?://", body):
            errors.append("external URL text found in table; images must be embedded")
    except (RuntimeError, ValueError) as exc:
        errors = [str(exc)]

    report = {
        "ok": not errors,
        "expected_styles": args.expected_styles,
        "expected_images": args.expected_images,
        "errors": errors,
    }
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
