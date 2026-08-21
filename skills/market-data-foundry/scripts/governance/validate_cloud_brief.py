"""Fail closed when a cloud decision brief is structurally incomplete."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
from pathlib import Path


def cli() -> str:
    return shutil.which("lark-cli.cmd") or shutil.which("lark-cli") or str(Path(os.environ.get("APPDATA", "")) / "npm" / "lark-cli.cmd")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--doc", required=True)
    parser.add_argument("--require-history-images", type=int, default=0)
    parser.add_argument("--require-deep-insights", action="store_true")
    args = parser.parse_args()
    result = subprocess.run([cli(), "docs", "+fetch", "--doc", args.doc, "--scope", "full", "--as", "user", "--format", "json"], capture_output=True, text=True, shell=cli().lower().endswith(".cmd"), check=False)
    errors: list[str] = []
    if result.returncode:
        errors.append(result.stderr.strip() or result.stdout.strip())
        print(json.dumps({"ok": False, "errors": errors}, ensure_ascii=False))
        return 1
    content = json.loads(result.stdout).get("data", {}).get("document", {}).get("content", "")
    headings = re.findall(r"<h1[^>]*>(.*?)</h1>", content, re.S)
    heading_text = " ".join(re.sub(r"<[^>]+>", "", item) for item in headings)
    for required in ("一、数据范围与口径", "二、决策信号与核心指标", "三、市场结构", "四、我司历史产品表现", "五、调研总结", "六、交付物与边界"):
        if required not in heading_text:
            errors.append(f"缺少固定报告章节：{required}")
    if content.count("<callout") < 5 or content.count("<grid") < 2 or content.count("<h2") < 4:
        errors.append("缺少决策信号卡片")
    if "<whiteboard" in content:
        errors.append("包含未说明内容的画板")
    if "图片待嵌入" in content or "#NAME?" in content or "MDF_MARKET_IMAGE_" in content:
        errors.append("包含未完成占位内容或图片技术标记")
    tables = re.findall(r"<table\b.*?</table>", content, re.S)
    history_tables = [table for table in tables if "图片" in table and "近一年销售额" in table]
    market_tables = [table for table in tables if "入选原因" in table and "2025全年销量" in table]
    history_table = history_tables[-1] if history_tables else ""
    market_table = market_tables[-1] if market_tables else ""
    image_count = history_table.count("<img")
    market_image_count = market_table.count("<img")
    total_images = content.count("<img")
    if args.require_history_images and not history_table:
        errors.append("缺少连续历史款图片表")
    if image_count < args.require_history_images:
        errors.append(f"历史款图片数 {image_count} 少于要求 {args.require_history_images}")
    if market_table and (market_image_count < 4 or market_image_count != len(re.findall(r"<tr\b", market_table)) - 1):
        errors.append("市场代表款图片不完整")
    if args.require_history_images and total_images != image_count + market_image_count:
        errors.append("图片出现在历史款与市场代表款之外")
    trailing_empty = re.search(r"(?P<tail>(?:<p\b[^>]*>(?:\s|[.。|]|<br\s*/?>)*</p>)+)\s*$", content, re.S)
    if trailing_empty:
        errors.append("存在文末空白段落锚点")
    print(json.dumps({"ok": not errors, "errors": errors, "images": image_count, "market_images": market_image_count, "total_images": total_images, "tables": len(tables)}, ensure_ascii=False))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
