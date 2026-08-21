"""Fail closed unless canonical market periods and final decision fields are visible."""

from __future__ import annotations

# Allow direct execution from a categorized subdirectory.
import sys as _sys
from pathlib import Path as _Path
_SCRIPTS_ROOT = _Path(__file__).resolve().parents[1]
if str(_SCRIPTS_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_SCRIPTS_ROOT))

import argparse
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from core.delivery_data_view import legacy_view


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
        periods = legacy_view(json.loads(args.data.read_text(encoding="utf-8")))["market_periods"]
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
            "五、调研总结", "战略主题（D02承接）", "洞察（市场力）",
            "矩阵（历史成功与当前布局）", "创新（创新力）",
            "最终聚焦字段", "选品方向", "L1–L4 目标字段",
            "洞察（市场力）", "创新（创新力）",
            "爆款兑现输入", "矩阵承接 / 验证边界",
        ):
            if required not in content:
                errors.append(f"缺少最终调研总结字段：{required}")
    print(json.dumps({"ok": not errors, "errors": errors}, ensure_ascii=False))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
