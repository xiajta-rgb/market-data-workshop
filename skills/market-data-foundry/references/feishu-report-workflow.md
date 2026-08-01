# Feishu report delivery contract

Every valid batch has exactly three cloud assets: one Feishu Base (T1/T2), one T2 `产出文件` attachment, and one visually reviewed native Feishu Docx component brief. The attachment is the single XLSX/XLSM containing the source data and pivot analysis; the Docx is the reader-facing presentation layer. Do not create a standalone Feishu Sheet, Markdown evidence file, or additional pivot artifact.

## T2 attachment

1. Keep typed source data, merged data, and pivot analysis in separate tabs of one complete XLSX/XLSM; revenue, units and percentages remain numeric.
2. Verify pivot totals and error states before attaching it. The attachment is the only workbook artifact for this batch.
3. Keep the source, analysis and navigation layers visibly distinct: no default gridline-led sheet, raw `General` numeric display, unlabeled copy or unrelated decorative color.

## Cloud component brief composition

Create the `MDF-CloudBrief-1.1` document directly in Feishu. Use the title, scope callout, four callout-based KPI cards, one decision-role visual, Top-N table, concentration component, an explicit interpretation boundary, and the Base link. Add a compact information-flow diagram only when it clarifies the path from the T2 attachment to decision.

- State that the source workbook and pivot analysis are attached in the matching T2 `产出文件` field; do not create a second online workbook link.
- Do not paste a raw Excel worksheet, a full source table, CSV, JSON, or an unverified pivot object into Docx.
- Every report states sample scope, period, coverage limit, the T2 attachment location, evidence run ID, and the difference between supplied sample and full market.
- Create the native cloud Docx, inspect its rendered page and the Feishu presentation, then record reviewer, approval ID and notes in the artifact's `.visual-review.json`. A changed artifact hash requires a fresh review.
- For category rankings, query T1 first and display only existing T1 records with exact `类目名称`, `类目层级`, and `市场容量（万元）`. If a requested separate `类目等级` field does not exist, disclose that and suggest adding it; never derive one.
