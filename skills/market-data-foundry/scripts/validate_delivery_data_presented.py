"""Fail closed unless canonical market periods and final decision fields are visible."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
from pathlib import Path


def cli() -> str:
    return shutil.which("lark-cli.cmd") or shutil.which("lark-cli") or str(Path(os.environ["APPDATA"]) / "npm" / "lark-cli.cmd")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--doc", required=True)
    parser.add_argument("--data", type=Path, required=True)
    args = parser.parse_args()
    raw = subprocess.run([cli(), "docs", "+fetch", "--doc", args.doc, "--scope", "full", "--as", "user", "--format", "json"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    errors: list[str] = []
    if raw.returncode:
        errors.append(raw.stderr.strip() or raw.stdout.strip())
    else:
        content = json.loads(raw.stdout)["data"]["document"]["content"]
        periods = json.loads(args.data.read_text(encoding="utf-8"))["market_periods"]
        for row in periods:
            label = str(row["分析周期"])
            if label not in content:
                errors.append(f"报告缺少周期标签：{label}")
            for key, formatter in (("总销量", lambda value: f"{value:,.0f}"), ("总销售额_USD", lambda value: f"${value:,.2f}"), ("类目均价_USD", lambda value: f"${value:,.2f}")):
                value = row.get(key)
                if value is not None and formatter(float(value)) not in content:
                    errors.append(f"{label} 缺少 {key}")
        years = [str(item["分析周期"]) for item in periods if re.fullmatch(r"20\d{2}全年", str(item["分析周期"]))]
        peaks = [str(item["分析周期"]) for item in periods if re.fullmatch(r"20\d{2}旺季月均", str(item["分析周期"]))]
        if len(years) >= 2 and "近两年全年市场对比" not in content:
            errors.append("存在两年全年数据但缺少年度对比表")
        if len(peaks) >= 2 and "近两年旺季月均对比" not in content:
            errors.append("存在两年旺季数据但缺少旺季对比表")
        for required in (
            "五、调研总结", "战略主题（D02承接）", "站内类目竞争 / EP-D4",
            "企业内部复盘事实（06）", "L1–L4 / A–E 创新事实（IP1）",
            "最终聚焦字段", "选品方向", "L1–L4 目标字段",
            "EP-P1 市场需求验证", "EP-P3 产品购买驱动力",
            "EB3 价格带商业验证", "历史复盘 / 验证边界",
        ):
            if required not in content:
                errors.append(f"缺少最终调研总结字段：{required}")
    print(json.dumps({"ok": not errors, "errors": errors}, ensure_ascii=False))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
