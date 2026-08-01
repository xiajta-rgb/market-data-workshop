# Feishu Base: two-table category registry

The fact grain is `category_id + rd_group + batch_no`. Keep stable category dimensions in T1 and authoritative analysis batches in T2. Do not recreate T3.

## T1 类目主表

Primary key: `类目ID`.

Keep: `类目名称`, `类目中文名`, `站点`, `类目层级`, `市场容量（万元）`, `类目链接`, `类目标签`, `状态`, `分析批次`, `创建时间`, `更新时间`.

## T2 类目分析批次表

Primary key: `分析批次ID`, exactly `{category_id}::{rd_group}::{batch_no}`.

Keep: `关联类目`, `研发组`, `归属年度`, `分析周期`, `分析目的`, `状态`, `负责人`, `产出文件`, `在线工作簿`, `报告文档`, `指标快照`, `创建时间`, `更新时间`.

`产出文件` is the one-time XLSX/XLSM snapshot attachment. `在线工作簿` is the editable Feishu Sheets URL for the same analysis. Never attach CSV or JSON artifacts.

## 类目分析频次 view

Keep a grid view on T2 named `类目分析频次`, grouped by `关联类目` then `研发组`, sorted by `更新时间` descending. Its counters support activity navigation; it is not a fact table.

## Safe publication sequence

1. Verify `lark-cli auth status --json --verify`; use `--as user`.
2. List the live T1/T2 fields and inspect select options.
3. Upsert T1 by `类目ID`, then read it back.
4. Upsert T2 by `分析批次ID`, upload one snapshot to `产出文件`, import that workbook to Feishu Sheets, and write its URL to `在线工作簿`.
5. Create native Sheet pivots, then read back the attachment, online URL, pivot totals, and the frequency-view configuration.
