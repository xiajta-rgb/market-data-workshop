"""Remove empty top-level Feishu paragraphs appended after the report ending.

Feishu keeps paragraph anchors when report publishing moves content blocks.  The
anchors are harmless structurally but visible as blank lines.  The cleaner uses
an explicit report-ending anchor and deletes only literal empty/period-only
paragraphs *after* that anchor, in conservative, rate-limited batches.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import time
from pathlib import Path


CLI = Path(r"C:\Users\xmls\AppData\Roaming\npm\node_modules\@larksuite\cli\bin\lark-cli.exe")
PARAGRAPH_RE = re.compile(r'<p\s+id="([^"]+)"[^>]*>(.*?)</p>', re.S)
END_RE = re.compile(r'<p\s+id="[^"]+"[^>]*>.*?同一\s*T2\s*批次。?</p>', re.S)
TAG_RE = re.compile(r"<[^>]+>")


def fetch(doc: str) -> str:
    result = subprocess.run(
        [str(CLI), "docs", "+fetch", "--doc", doc, "--detail", "full", "--as", "user", "--format", "json"],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return json.loads(result.stdout)["data"]["document"]["content"]


def is_deletable(inner: str) -> bool:
    visible = TAG_RE.sub("", inner).replace("\u200b", "").replace("\xa0", " ").strip()
    return not visible or bool(re.fullmatch(r"[.。]+", visible))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("doc_token")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--batch-size", type=int, default=100)
    parser.add_argument("--pause", type=float, default=0.25)
    args = parser.parse_args()

    content = fetch(args.doc_token)
    endings = list(END_RE.finditer(content))
    if len(endings) != 1:
        raise SystemExit(f"expected exactly one report ending anchor, found {len(endings)}")
    tail = content[endings[0].end():]
    matches = list(PARAGRAPH_RE.finditer(tail))
    deletable = [m.group(1) for m in matches if is_deletable(m.group(2))]
    unexpected = [m.group(0)[:160] for m in matches if not is_deletable(m.group(2))]
    report = {
        "tail_paragraphs": len(matches),
        "deletable_blank_paragraphs": len(deletable),
        "unexpected_tail_paragraphs": len(unexpected),
        "unexpected_preview": unexpected[:12],
        "sample_ids": deletable[:5],
    }
    print(json.dumps(report, ensure_ascii=False))
    if unexpected:
        raise SystemExit("tail includes non-empty paragraphs; refusing to delete")
    if not args.apply:
        return

    for start in range(0, len(deletable), args.batch_size):
        batch = deletable[start:start + args.batch_size]
        subprocess.run(
            [str(CLI), "docs", "+update", "--doc", args.doc_token, "--command", "block_delete", "--block-id", ",".join(batch), "--as", "user", "--format", "json"],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        print(f"deleted {min(start + len(batch), len(deletable))}/{len(deletable)}")
        if start + len(batch) < len(deletable):
            time.sleep(args.pause)


if __name__ == "__main__":
    main()
