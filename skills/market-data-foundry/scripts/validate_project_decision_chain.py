"""Fail closed when the fixed four-stage planning decision chain is incomplete."""

from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
from pathlib import Path


CLI = Path(r"C:\Users\xmls\AppData\Roaming\npm\node_modules\@larksuite\cli\bin\lark-cli.exe")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--doc", required=True)
    args = parser.parse_args()
    done = subprocess.run(
        [str(CLI), "docs", "+fetch", "--doc", args.doc, "--detail", "simple", "--as", "user", "--format", "json"],
        capture_output=True, text=True, encoding="utf-8",
    )
    if done.returncode:
        print(json.dumps({"ok": False, "errors": [done.stderr.strip() or "读取飞书报告失败"]}, ensure_ascii=False))
        return 1
    content = json.loads(done.stdout)["data"]["document"]["content"]
    text = html.unescape(re.sub(r"<[^>]+>", "", content))
    errors: list[str] = []
    for module in ("市场机会", "商品机会", "我司承接"):
        if module not in text:
            errors.append(f"缺少决策链模块：{module}")
    if "五、调研总结" not in text:
        errors.append("缺少项目商品架构收束章节：五、调研总结")
    for marker in (
        "市场机会优先级", "商品配方", "我司资产",
        "战略主题（D02承接）", "站内类目竞争 / EP-D4", "企业内部复盘事实（06）",
        "L1–L4 目标字段", "EP-P1 市场需求验证", "EP-P3 产品购买驱动力", "EB3 价格带商业验证",
    ):
        if marker not in text:
            errors.append(f"缺少决策链证据：{marker}")
    print(json.dumps({"ok": not errors, "modules": ["市场机会", "商品机会", "我司承接", "项目商品架构"], "errors": errors}, ensure_ascii=False))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
