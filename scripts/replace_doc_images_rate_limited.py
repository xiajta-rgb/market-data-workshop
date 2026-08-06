"""Insert report-table images into a Feishu document at a bounded rate.

The document is created first with unique inline markers.  Each marker is then
replaced serially by one remote-image component, preserving a single continuous
history table while avoiding a large, timeout-prone create payload.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path


CLI = Path(r"C:\Users\xmls\AppData\Roaming\npm\node_modules\@larksuite\cli\bin\lark-cli.exe")


def run(command: list[str]) -> str:
    completed = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    output = (completed.stdout or "") + (completed.stderr or "")
    if completed.returncode:
        raise RuntimeError(output.strip() or f"lark-cli exited {completed.returncode}")
    return output


def fetch(doc: str) -> str:
    return run([str(CLI), "docs", "+fetch", "--doc", doc, "--scope", "full"])


def update(doc: str, marker: str, image: str) -> str:
    component = f'<img href="{image}" width="72" height="72"/>'
    return run([
        str(CLI), "docs", "+update", "--doc", doc, "--command", "str_replace",
        "--pattern", marker, "--content", component,
    ])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--doc", required=True)
    parser.add_argument("--style-summary", required=True, type=Path)
    parser.add_argument("--sleep-seconds", type=float, default=2.0)
    parser.add_argument("--batch-size", type=int, default=5)
    parser.add_argument("--max-retries", type=int, default=3)
    args = parser.parse_args()

    source = json.loads(args.style_summary.read_text(encoding="utf-8"))
    rows = source["products"]
    content = fetch(args.doc)
    total = len(rows)
    baseline = sum(1 for n in range(1, total + 1) if f"MDF_HISTORY_IMAGE_{n:03d}" not in content)
    completed = baseline
    added_this_run = 0
    for index, row in enumerate(rows, start=1):
        marker = f"MDF_HISTORY_IMAGE_{index:03d}"
        image = str(row.get("图片") or "").strip()
        if not image:
            continue
        if marker not in content:
            print(json.dumps({"event": "skip_existing", "index": index, "completed": completed}, ensure_ascii=False))
            continue
        for attempt in range(1, args.max_retries + 1):
            try:
                update(args.doc, marker, image)
                completed += 1
                added_this_run += 1
                print(json.dumps({"event": "inserted", "index": index, "completed": completed}, ensure_ascii=False), flush=True)
                break
            except RuntimeError as exc:
                if attempt == args.max_retries:
                    raise RuntimeError(f"image {index} failed after {attempt} attempts: {exc}") from exc
                delay = args.sleep_seconds * attempt
                print(json.dumps({"event": "retry", "index": index, "attempt": attempt, "delay_seconds": delay}, ensure_ascii=False), flush=True)
                time.sleep(delay)
        time.sleep(args.sleep_seconds)
        if added_this_run and (added_this_run % args.batch_size == 0 or index == total):
            expected = baseline + added_this_run
            for read_attempt in range(1, 4):
                content = fetch(args.doc)
                remaining = sum(1 for n in range(1, total + 1) if f"MDF_HISTORY_IMAGE_{n:03d}" in content)
                observed = total - remaining
                print(json.dumps({"event": "readback", "attempt": read_attempt, "expected_inserted": expected, "observed_inserted": observed, "remaining": remaining}, ensure_ascii=False), flush=True)
                if observed >= expected:
                    break
                time.sleep(args.sleep_seconds)
            if observed < expected:
                raise RuntimeError("readback image count is below successful update count after retry")
    content = fetch(args.doc)
    remaining = [f"MDF_HISTORY_IMAGE_{n:03d}" for n in range(1, total + 1) if f"MDF_HISTORY_IMAGE_{n:03d}" in content]
    if remaining:
        raise RuntimeError(f"unreplaced image markers: {', '.join(remaining)}")
    print(json.dumps({"ok": True, "images": total, "doc": args.doc}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(1)
