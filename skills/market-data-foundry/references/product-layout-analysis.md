# Product layout analysis contract

Use this route for the owned-product section of a market batch. It is an evidence table, not an opportunity score or a recommendation engine.

## Required inputs

- Read the approved product-performance source and declare the exact `品名`, category, launch-date, image, and measure fields.
- Declare the measure period literally. `销售额` alone is not “近一年销售额”; use `近一年` only when the source field or the user confirms it.
- Merge only exact same-name records. Do not normalize, fuzzy-match, or create a product name.
- Use only category values present in the selected source. Leave blank-category records unclassified; never fill from a category master or inferred hierarchy.

## Outputs

1. **类目布局**: category, distinct merged-style count, source-record count, declared measure total and share.
2. **竞品上架时间布局**: earliest launch year of each merged style, style count and declared measure total. Missing launch dates are shown as `未提供上架时间`, not guessed.
3. **成功率**: optional. The business owner must explicitly give a source field, its successful values, and `any` or `all` aggregation for same-name records. Without all three, label the result `未判定` and do not calculate a rate.
4. **全量已布局款式表**: one row per merged product, sorted by the declared measure descending. Keep `图片` as the first table field; during Feishu Docx delivery, resolve the source image and place it inside that table cell. Do not create a standalone image gallery.

## Cloud brief placement

Render the three summaries as decision tables below the KPI cards, then render the complete product table. Show the declared period, metric field, style grain, source link, and success-rule status in the method note. This module produces no extra batch asset: its tables belong in the existing workbook attachment and the single Feishu Docx.

## Golden sample

`fixtures/product-layout-live-sample.csv` is a small, real-field-compatible snapshot derived from the previously used product-performance source schema: `品名`, `图片`, `商品品类`, `最早上架`, `销售额`, `产品等级`, `爆款等级`, `季节`, and `父asin`.

It deliberately includes repeated product names, image URLs, multiple categories, missing category values, and launch dates. It does not assert that any `爆款等级` equals success. Tests must pass a declared success rule when validating success-rate arithmetic.
