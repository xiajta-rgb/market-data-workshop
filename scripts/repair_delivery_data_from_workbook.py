"""Restore canonical structural summaries from a fixed delivery workbook.

Older migrated delivery-data packages kept the period metrics but discarded
the already-available category, attribute, brand and price pivots.  That made
the insight model falsely describe supplied market data as uncomputable.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd


SHEET_NAMES = {
    "category": "透视_类目",
    "attribute": "透视_属性",
    "brand": "透视_品牌",
    "price": "透视_价格",
}


def records(sheet: dict, limit: int) -> list[dict]:
    frame = pd.DataFrame(sheet["data"], columns=sheet["columns"])
    return json.loads(frame.head(limit).to_json(orient="records", force_ascii=False))


def grouped_history(history: list[dict], field: str, limit: int) -> list[dict]:
    frame = pd.DataFrame(history)
    if field not in frame.columns:
        return []
    grouped = (
        frame.assign(**{field: frame[field].fillna("未标注")})
        .groupby(field, dropna=False)
        .agg(款数=(field, "size"), 销量=("近一年销量", "sum"), 销售额_USD=("近一年销售额", "sum"))
        .reset_index()
    )
    grouped["类目均价_USD"] = grouped["销售额_USD"] / grouped["销量"].replace(0, float("nan"))
    grouped["款均销量"] = grouped["销量"] / grouped["款数"].replace(0, float("nan"))
    grouped = grouped.sort_values(["销售额_USD", "销量"], ascending=False)
    return json.loads(grouped.head(limit).to_json(orient="records", force_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--workbook-payload", type=Path, required=True)
    parser.add_argument("--history", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    data = json.loads(args.data.read_text(encoding="utf-8"))
    payload = json.loads(args.workbook_payload.read_text(encoding="utf-8"))
    history = json.loads(args.history.read_text(encoding="utf-8"))["products"]
    sheets = {sheet["name"]: sheet for sheet in payload["sheets"]}
    missing = [name for name in SHEET_NAMES.values() if name not in sheets]
    if missing:
        raise SystemExit(f"缺少标准透视表：{','.join(missing)}")

    data["structure_summary"] = {
        "top_categories": records(sheets[SHEET_NAMES["category"]], 12),
        "top_attributes": records(sheets[SHEET_NAMES["attribute"]], 12),
        "top_brands": records(sheets[SHEET_NAMES["brand"]], 20),
        "price_bands": records(sheets[SHEET_NAMES["price"]], 20),
    }
    data["history_structure_summary"] = {
        "by_product_category": grouped_history(history, "商品品类", 12),
        "by_rnd_group": grouped_history(history, "研发组别", 12),
        "by_market_subcategory": grouped_history(history, "小类类目", 12),
    }
    report = {
        "category_rows": len(data["structure_summary"]["top_categories"]),
        "attribute_rows": len(data["structure_summary"]["top_attributes"]),
        "brand_rows": len(data["structure_summary"]["top_brands"]),
        "price_rows": len(data["structure_summary"]["price_bands"]),
        "history_category_rows": len(data["history_structure_summary"]["by_product_category"]),
        "history_rnd_rows": len(data["history_structure_summary"]["by_rnd_group"]),
    }
    if not args.apply:
        print(json.dumps(report, ensure_ascii=False))
        return
    args.data.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, **report}, ensure_ascii=False))


if __name__ == "__main__":
    main()
