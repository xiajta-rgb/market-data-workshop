#!/usr/bin/env python3
"""Audit which apparel strategy dimensions are present in a market source."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from market_profile import read_table  # noqa: E402


DIMENSIONS = {
    "category": ("类目", "小类目", "类目路径", "category", "subcategory"),
    "material_composition": ("面料成分", "fabric type", "material composition", "材质"),
    "material_style": ("面料风格", "面料组织", "布底", "图案肌理", "绒感", "绒布种类", "fabric style", "texture"),
    "fit_or_silhouette": ("版型", "廓形", "轮廓", "fit", "silhouette"),
    "length": ("长度", "内长", "衣长", "裤长", "裙长", "length"),
    "neckline_or_collar": ("领型", "领口", "领子", "领", "neck", "collar"),
    "sleeve": ("袖型", "袖长", "袖", "sleeve"),
    "pocket_or_storage": ("口袋", "口袋类型", "腰袋", "pocket"),
    "closure_or_placket": ("闭合方式", "开合方式", "门襟", "闭合", "closure", "placket"),
    "color_or_pattern": ("颜色", "绒颜色", "色彩", "图案", "纹理", "图案肌理", "花型", "color", "pattern"),
    "scene_or_function": ("风格场景", "场景风格", "场景", "适用场景", "适配季节", "功能", "卖点", "五点", "备注", "feature", "occasion", "scene"),
    "season": ("季节", "适配季节", "season"),
    "price_band": ("价格段", "价格($)", "价格", "price band"),
    "brand": ("品牌", "brand"),
    "launch_or_lifecycle": ("上架时间", "上架年份", "上架天数", "launch", "lifecycle"),
    "rating_and_review_velocity": ("评分", "评分数", "月新增评分", "留评率", "rating", "review"),
    "evidence_assets": ("商品主图", "商品详情页链接", "视频介绍", "A+页面", "品牌故事", "问答", "image", "video"),
}


def norm(value: str) -> str:
    return str(value or "").strip().casefold().replace(" ", "").replace("_", "")


def audit(raw: str) -> dict:
    path, rows, headers = read_table(raw)
    normalized = {norm(header): header for header in headers}
    found = {}
    for dimension, aliases in DIMENSIONS.items():
        matches = [normalized[norm(header)] for header in aliases if norm(header) in normalized]
        if matches:
            found[dimension] = list(dict.fromkeys(matches))
    return {
        "source": str(path),
        "row_count": len(rows),
        "header_count": len(headers),
        "found": found,
        "missing": [dimension for dimension in DIMENSIONS if dimension not in found],
        "status": "complete" if not [dimension for dimension in DIMENSIONS if dimension not in found] else "partial",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", action="append", required=True, help="支持 workbook.xlsx::工作表名")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = {"schema_version": "MDF-APPAREL-DIMENSION-AUDIT-1", "sources": [audit(raw) for raw in args.input]}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"ok": True, "output": str(args.output), "sources": len(result["sources"])}, ensure_ascii=False))
        return 0
    except (OSError, ValueError) as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
