<!-- 适用场景：生成、更新或读回飞书原生中文报告时读取。 -->
<!-- 前置条件：统一数据包、报告模板和目标文档已确定。 -->
<!-- 阻断条件：章节结构、字段口径、图片或关键表格不符合固定契约。 -->
<!-- 输出物：报告文档、链接、版本和读回校验结果。 -->
# Feishu report delivery contract

Every valid full batch has exactly four linked cloud assets: one Feishu Base (T1/T2), one T2 `产出文件` attachment, one T2 `在线工作簿`, and one visually reviewed native Feishu Docx component brief. The attachment is the single XLSX/XLSM source-and-pivot snapshot; the online workbook is the editable merged-detail and native-pivot surface; the Docx is the reader-facing presentation layer. Do not create a second online workbook, Markdown evidence file, or additional pivot artifact.

## T2 attachment

1. Keep typed source data, merged data, and pivot analysis in separate tabs of one complete XLSX/XLSM; revenue, units and percentages remain numeric.
2. Verify pivot totals and error states before attaching it. The attachment is the only workbook artifact for this batch.
3. Keep the source, analysis and navigation layers visibly distinct: no default gridline-led sheet, raw `General` numeric display, unlabeled copy or unrelated decorative color.

## Cloud component brief composition

Create one editable online workbook from the validated merged detail. It must contain the raw merged detail, a metric overview, and native pivots for the agreed core dimensions; read back the pivot totals and save its link to T2 `在线工作簿`. Create the `MDF-CloudBrief-1.1` document directly in Feishu. Use the title, scope callout, four callout-based KPI cards, one decision-role visual, Top-N table, concentration component, an explicit interpretation boundary, the online-workbook link, and the Base link. Add a compact information-flow diagram only when it clarifies the path from the standard workbook to decision.

`+workbook-import` 的成功状态只证明文件已导入，不证明飞书在线版存在原生透视或图表。导入后必须检查 `+workbook-info` 的 `pivot_table_count` / `chart_count`；若为 0，按已确认的业务维度创建原生对象，并以读回的透视合计或图表对象作为在线工作簿发布证据。

- State that the source snapshot is attached in the matching T2 `产出文件` field and link the matching standard online workbook once; do not create a second online workbook link.
- Do not paste a raw Excel worksheet, a full source table, CSV, JSON, or an unverified pivot object into Docx.
- Every report states sample scope, period, coverage limit, the T2 attachment location, evidence run ID, and the difference between supplied sample and full market.
- Create the native cloud Docx, inspect its rendered page and the Feishu presentation, then record reviewer, approval ID and notes in the artifact's `.visual-review.json`. A changed artifact hash requires a fresh review.
- For category rankings, query T1 first and display only existing T1 records with exact `类目名称`, `类目层级`, and `市场容量（万元）`. If a requested separate `类目等级` field does not exist, disclose that and suggest adding it; never derive one.
