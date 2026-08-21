"""Read the live Product Performance Base for exact market subcategories."""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path


CLI = r"C:\Users\xmls\AppData\Roaming\npm\node_modules\@larksuite\cli\bin\lark-cli.exe"
BASE_TOKEN = "ZMY8brxraaCBfhseuIFccVe0n8g"
TABLE_ID = "tbl7np2rRQMeKvCT"
CATEGORY_FIELD = "fld3IZyANY"  # 小类类目
FIELDS = [
    ("fld6F9KXrY", "品名"),
    ("fld9P1DyYg", "父asin"),
    ("fld3IZyANY", "小类类目"),
    ("fldeHMbjuz", "商品品类"),
    ("fld7HUWCwO", "产品类别"),
    ("fld6yiryOD", "最早上架"),
    ("fldetUzyAt", "销量"),
    ("fld3sChjAn", "销售额"),
    ("fld70s6SCl", "评分"),
    ("fld10bDpmx", "评论数"),
    ("fld1Cfhxzk", "大类排名"),
    ("fld1TU0PDz", "小类排名"),
    ("fld2aCd9n2", "近1年退款率"),
    ("fldvWe1HBu", "图片"),
    ("fldli1k357", "产品等级"),
    ("fld4icNibH", "爆款等级"),
    ("fld1C8b95a", "主面料"),
    ("fld7M4twmG", "季节"),
    ("fld14zjyaN", "场景"),
    ("fldFkp7RKI", "研发组别"),
]


def scalar(value: object) -> str | float | int:
    if isinstance(value, list):
        return "、".join(str(scalar(item)) for item in value if scalar(item) != "")
    if isinstance(value, dict):
        return value.get("text") or value.get("name") or value.get("value") or ""
    return "" if value is None else value


def normalize_history_metrics(item: dict[str, object]) -> dict[str, object]:
    """Freeze source-facing precision before any downstream aggregation."""
    for field in ("销量", "近一年销量", "评论数", "大类排名", "小类排名"):
        value = item.get(field)
        try:
            item[field] = int(round(float(value))) if value not in (None, "") else value
        except (TypeError, ValueError):
            pass
    try:
        if item.get("评分") not in (None, ""):
            item["评分"] = round(float(item["评分"]), 1)
    except (TypeError, ValueError):
        pass
    try:
        if item.get("销售额") not in (None, ""):
            item["销售额"] = round(float(item["销售额"]), 2)
            item["近一年销售额"] = item["销售额"]
    except (TypeError, ValueError):
        pass
    return item


def fetch(categories: list[str]) -> tuple[dict, list[dict]]:
    filter_json = json.dumps(
        {"logic": "or", "conditions": [[CATEGORY_FIELD, "==", value] for value in categories]},
        ensure_ascii=False,
    )
    all_rows: list[dict] = []
    offset = 0
    pages = []
    while True:
        command = [
            CLI, "base", "+record-list", "--base-token", BASE_TOKEN,
            "--table-id", TABLE_ID, "--filter-json", filter_json,
            "--offset", str(offset), "--limit", "200", "--format", "json", "--as", "user",
        ]
        for field_id, _ in FIELDS:
            command.extend(["--field-id", field_id])
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=True)
        payload = json.loads(result.stdout)
        if not payload.get("ok"):
            raise RuntimeError(json.dumps(payload, ensure_ascii=False))
        data = payload.get("data", {})
        values = data.get("data", [])
        record_ids = data.get("record_id_list", [])
        for index, row in enumerate(values):
            mapped = dict(zip((field_id for field_id, _ in FIELDS), row))
            item = normalize_history_metrics({name: scalar(mapped.get(field_id)) for field_id, name in FIELDS})
            # Delivery builders use explicit period labels; retain the Base
            # field names above and add honest aliases for the near-one-year
            # cumulative measures.
            item["近一年销量"] = item.get("销量", 0)
            item["近一年销售额"] = item.get("销售额", 0)
            item["record_id"] = record_ids[index] if index < len(record_ids) else ""
            all_rows.append(item)
        pages.append({"offset": offset, "rows": len(values), "has_more": bool(data.get("has_more")), "rev": data.get("rev")})
        if not data.get("has_more"):
            break
        if not values:
            raise RuntimeError("Base 返回 has_more=true 但当前页为空，拒绝继续")
        offset += len(values)
    source = {
        "base_token": BASE_TOKEN,
        "table_id": TABLE_ID,
        "identity": payload.get("identity"),
        "rev": pages[-1].get("rev") if pages else None,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "filter_field": "小类类目",
        "exact_market_categories": categories,
        "field_mapping": [{"field_id": field_id, "field": name} for field_id, name in FIELDS],
        "pages": pages,
        "has_more": False,
    }
    return source, all_rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--category", action="append", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    categories = list(dict.fromkeys(item.strip() for item in args.category if item.strip()))
    source, rows = fetch(categories)
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    payload = {"source": source, "records": rows}
    (output / "base-record-list.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (output / "history-products.json").write_text(json.dumps({"products": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = [name for _, name in FIELDS] + ["近一年销量", "近一年销售额", "record_id"]
    with (output / "product-performance-history.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps({"ok": True, "records": len(rows), "source": source}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
