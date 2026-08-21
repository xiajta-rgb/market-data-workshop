<!-- 适用场景：写入或核对 T1/T2 Base 双表模型时读取。 -->
<!-- 前置条件：已确定批次、类目、附件、报告和产品表现关联。 -->
<!-- 阻断条件：批次重复、字段归属错误、关联不完整或读回不一致。 -->
<!-- 输出物：T1/T2 字段映射、写入顺序和关联读回证据。 -->
# Feishu two-table contract

`scripts/market_data.py::FEISHU_SCHEMA` is the executable schema source of truth. This document defines the publication semantics and migration guards; do not create a third fact table.

## T1 类目主表

- `编号`: first/primary column and Base-generated auto number. It is not an external category code.
- `外部类目ID`: the stable source or platform category identifier, used for matching and batch-key derivation.
- Descriptive fields hold names, site, hierarchy, capacity, source URL, tags, lifecycle status, and system audit times.
- T2 links use stable record IDs; never use the rendered number as a join key.

## T2 类目分析批次表

- `编号`: first/primary column and Base-generated auto number.
- `关联类目` is a multi-value, bidirectional link to T1. Before publishing, identify distinct nonblank `小类目` values from the hash-verified source workbook, classify every value through an explicit category map, then write all resolved T1 record IDs to one T2 record. Never split one analysis batch into one T2 record per small category.
- `研发组` + `批次号` are the writable batch identity inputs.
- `分析批次ID`: a read-only formula built as `研发组::批次号`; it is the logical batch grain and idempotency key. Category links are deliberately excluded because the category scope can contain multiple records.
- `完成时间`: editable datetime, defaulted by Base to record creation time for new entries.
- `归属年度`: read-only formula extracted from `完成时间`; never accept a manual year from the natural-language request.
- `分析周期类型` and nonblank `分析周期` are required, explicit storage metadata; they must match the evidence pack and report wording.
- `研发组`: use `男休闲`、`女优先`、`男运动`、`女运动`、`登山组`. Retain `未分组` only while resolving historical records; do not select it for a new batch.
- Retain one `产出文件` attachment (the complete XLSX/XLSM with source data and pivot analysis), one `在线工作簿` URL (editable merged detail and native pivots), one `报告文档` URL, and a bounded `指标快照`. Do not retain a second online workbook, native Markdown evidence file, raw CSV/JSON, or row-level source data in Base.

### Multi-subcategory classification map

The publication planner reads every distinct, nonblank `小类目` from the hash-verified source workbook. When two or more values are found, it requires an explicit category mapping; no display label may be silently converted into an invented external ID.

```json
{
  "categories": [
    {
      "source_name": "Men's Athletic Shorts",
      "external_category_id": "AMZ-US-MENS-ATHLETIC-SHORTS"
    }
  ]
}
```

The map is exact: every detected source value must appear once, and the map may not contain categories absent from this batch. A single-category batch may use the legacy `--category-id` and `--category-name` pair, but the generated plan still uses the same multi-value link protocol.

## Publication and migration sequence

1. Read the live tables, fields, select options, views, and any affected records.
2. Preserve an existing external category code in `外部类目ID` before converting an old manual first column to automatic numbering.
3. Backfill `完成时间` from the immutable creation time for old records, then convert `归属年度` to its formula.
4. Backfill `批次号` before converting any old manual batch ID to automatic numbering; create the formula batch key only after T1 has `外部类目ID`.
5. Generate a hash-bound publication plan, read the live Base, and run `publication-preflight`. Stop on any schema drift, duplicate T1 external ID, or existing T2 batch; write only after the user approves the displayed `approval_hash`. Reuse only T1 categories already present by `外部类目ID`, resolve their record IDs, and write the eligible ID array to the multi-value `关联类目` link. Omit a source category absent from T1 and return a suggestion to add it; never create a category or derive `类目层级`/`市场容量（万元）` during batch publication. Read both forward and reverse links back and verify their counts before attaching the final workbook once, writing the single `在线工作簿` URL, and writing the single `报告文档` URL.
6. Keep a grid view named `类目分析频次`, grouped by `关联类目` then `研发组`, sorted by `更新时间` descending.
7. Read every generated field, the sole attachment, the one online-workbook reference, and the one report-document reference back before declaring the batch complete.
