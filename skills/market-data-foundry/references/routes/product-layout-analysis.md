<!-- 适用场景：分析我司产品表现、历史款、上架时间、成功率和图片时读取。 -->
<!-- 前置条件：已从配置的产品表现 Base 获取真实历史产品数据。 -->
<!-- 阻断条件：从竞品表猜测我司历史款，拆分连续历史款表，或丢失图片/指标。 -->
<!-- 输出物：我司产品布局、历史承接、空白机会和图片证据。 -->
# Product layout analysis contract

Use this route for the owned-product section of a market batch. It is an evidence table, not an opportunity score or a recommendation engine. For apparel batches, material is a required historical interpretation dimension whenever the authoritative source provides it.

## Authoritative source and selection

Unless the user explicitly supplies a replacement, the owned-product source is the Feishu Base **研发部下单情况统计表**:

- Source URL: `https://xcnplmqtjyqc.feishu.cn/wiki/IFexwA30piTbkFkjwl9cn77pnKg?table=tbl7np2rRQMeKvCT&view=vew4zkwJWs`
- Resolve the URL before every run. Current resolved IDs are Base `ZMY8brxraaCBfhseuIFccVe0n8g`, table `tbl7np2rRQMeKvCT`, view `vew4zkwJWs`; IDs are locators, not a substitute for live resolution.
- Filter source field `小类类目` by the exact detected market subcategory values. Do not infer ownership from the market workbook's brand, title, pivot, or any cell label.
- Use `品名` as the exact merge key; use `图片`, `商品品类`, `最早上架`, `销售额`, `销量`, `产品等级`, and `爆款等级` as their literal source fields. Preserve any literal `面料`, `面料成分`, `面料风格`, `材质`, or equivalent source field and use it in the historical material breakdown.
- For this authoritative source, `销售额` and `销量` are both **近一年累计**. Render them as `近一年累计销售额` and `近一年累计销量`; do not relabel them as calendar-year or seasonal measures unless the user explicitly supplies a different source or period.
- If a detected market subcategory has no matching product-performance record, output `我司无对应历史记录` for that category. Do not drop it and do not substitute competitor records.

## Docx historical-product list standard

- When the report language is Chinese, use Chinese headings and column labels: `图片`、`品名`、`商品品类`、`最早上架`、`近一年累计销售额`、`近一年累计销量`、`产品等级 / 爆款等级`.
- After the product-layout summary, include every matched historical style in **one continuous table**, sorted by the declared sales metric unless the user specifies another order. Do not publish a sample, Top N, separate batches, or multiple adjacent tables in place of the full list.
- Convert each non-empty `图片` URL into an embedded Docx image in its row's `图片` cell. If a bulk insert times out, create the one full table first and fill its image cells serially; do not change the visible report structure or fall back to URL text.
- Read back the completed Docx and verify: exactly one historical-product list table, every matched style is present once, and the count of embedded images equals the count of non-empty source image URLs. State any source image URL that genuinely cannot be imported.
- Run `scripts/governance/validate_history_product_docx.py --doc <doc-token-or-url> --section-start-block-id <owned-product-h1-id> --expected-styles <merged-style-count> --expected-images <non-empty-source-image-count>` before the batch is marked complete. A failed result blocks publication completion.

## Required inputs

- Resolve and read the authoritative product-performance source above (or the user-declared replacement) and declare the exact `品名`, category, launch-date, image, and measure fields.
- Declare the measure period literally. `销售额` alone is not “近一年销售额”; use `近一年` only when the source field or the user confirms it.
- Merge only exact same-name records. Do not normalize, fuzzy-match, or create a product name.
- Use only category values present in the selected source. Leave blank-category records unclassified; never fill from a category master or inferred hierarchy.

## Outputs

1. **类目布局**: category, distinct merged-style count, source-record count, declared measure total and share.
2. **面料布局（服装项目）**: material field, merged-style count, declared sales and revenue totals, and mapping to the market material strategy.
3. **竞品上架时间布局**: earliest launch year of each merged style, style count and declared measure total. Missing launch dates are shown as `未提供上架时间`, not guessed.
4. **成功率**: optional. The business owner must explicitly give a source field, its successful values, `any` or `all` aggregation for same-name records, and the statistic period. Without all four, label the result `未判定` and do not calculate a rate.
5. **矩阵增强表**: when the source has the declared success rule, render historical success genes, gene-migration candidates, current layout, and an adjacent-product expansion placeholder. The adjacent relationship must be explicitly supplied; do not infer adjacency from similar names.
6. **全量已布局款式表**: one row per merged product, sorted by the declared measure descending. Keep `图片` as the first table field; during Feishu Docx delivery, resolve the source image and place it inside that table cell. Do not create a standalone image gallery.

## Cloud brief placement

Render the three summaries as decision tables below the KPI cards, then render the complete product table. Show the declared period, metric field, style grain, source link, and success-rule status in the method note. This module produces no extra batch asset: its tables belong in the existing workbook attachment and the single Feishu Docx.

## Golden sample

`fixtures/product-layout-live-sample.csv` is a small, real-field-compatible snapshot derived from the previously used product-performance source schema: `品名`, `图片`, `商品品类`, `最早上架`, `销售额`, `产品等级`, `爆款等级`, `季节`, and `父asin`.

It deliberately includes repeated product names, image URLs, multiple categories, missing category values, and launch dates. It does not assert that any `爆款等级` equals success. Tests must pass a declared success rule when validating success-rate arithmetic.
