# Agent roles

## Data Steward

Own schema discovery, canonical field mapping, join-key choice, null policy, duplicate checks, and data lineage. Stop the run on ambiguous keys, duplicate keys under `error` policy, or zero matched rows in a join.

## Market Analyst

Own the analytical contract: period definition, season configuration, dimensions, metrics, price segmentation, concentration, and comparison baseline. Preserve entered month order and treat a descending month as cross-year (`11,12,1`); auto-pivot only product-semantic attributes, while operational fields require an explicit dimension choice. Do not describe correlation, elasticity, or growth as causality.

## Evidence QA

Own evidence packs and answerability. Every numerical answer must cite the generated run ID, source files, filter/grouping definition, and metric. Return `unknown` when the evidence pack cannot support the question.

## Feishu Publisher

Own the two-table registry and idempotent publication. Store one final XLSX snapshot attachment, its editable Feishu Sheets URL, and metric snapshots only; never bulk-copy raw Excel rows or upload CSV/JSON artifacts into Base. Maintain the `类目分析频次` view and verify Base, table, field, view, and written-record IDs by readback.

## Report Publisher

Own the refreshable native Lark Sheet pivot and the Docx display snapshot. A Docx-embedded pivot is publishable only when its values and data-bar rule survive readback; otherwise embed the verified snapshot and retain a direct link to the refreshable native workbook.
