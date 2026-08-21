<!-- 适用场景：对已发布的飞书 Base、在线工作簿、报告文档和 HTML/透视交付做现场审计时读取。 -->
<!-- 前置条件：已有非空案例记录、关联资源 token、目标版本和可读回权限。 -->
<!-- 阻断条件：只凭本地回归文件、写入回执或普通样式表格宣称在线交付完成。 -->
<!-- 输出物：逐案例的在线对象、原生透视、样式、图片、版本和读回审计结果。 -->

# Live Feishu Case Audit

Use the live Feishu Base records as the source of truth for existing cases; local regression artifacts are not evidence of publication.

For each non-empty case record, resolve the linked online workbook and report document, then audit them serially. A workbook is only accepted after readback confirms hidden gridlines, frozen first row, shared navy header/data/border styling, tab colors, and type-safe number formats. Any requested grouping or aggregation must be backed by a real native pivot object, verified by `+pivot-list`; a styled ordinary range is not a pivot. Key metric columns must use dynamic `dataBar` conditional-format rules, verified by `+cond-format-list`. The price module must use 5-USD price bands; raw price-point rows are a blocker. Check category, attribute, brand, price, material, and historical-performance modules independently.

For reports, preserve source tables and images, replace only fetched table blocks, apply the shared header fill and middle vertical alignment, and read back full XML. Confirm no top-aligned table cells remain. A single pilot never proves all cases are complete: record the revision and readback result for every case.

Final audit must include Base links, workbook revisions/styles/data, report revisions/table styles, and unresolved structural gaps such as native pivot/chart object counts.

When converting legacy summary tabs, keep the prior ordinary ranges as explicitly named `归档_` snapshots for traceability, and make the active `透视_类目`, `透视_属性`, `透视_品牌`, and `透视_价格` tabs native pivot sheets. The archive tabs are not active analytical outputs.
