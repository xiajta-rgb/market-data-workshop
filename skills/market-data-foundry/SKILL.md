---
name: market-data-foundry
description: "Run governed Amazon market-category analysis from supplied Excel/CSV data: explicit-key merge, current or declared historical-period calculations, 1-3 dimensional pivots, evidence-bound Q&A, and three-asset Feishu delivery (Base, one source-and-pivot workbook attachment, one componentized Docx). Use for /merge, /pivot, /ask, /feishu, ASIN joins, seasonal/full-year category analysis, batch registry, cloud decision-brief delivery, or retaining an approved operating practice for future matching workflows."
---

# Market Data Foundry

## Route once, then load only the needed contract

| Intent | Command module | Read before running |
|---|---|---|
| Source-table business review and pivot proposal | `scripts/market_data.py analysis-plan`, then `analysis-approve` | `references/analysis-planning.md` |
| General keyed table merge | `scripts/market_data.py merge` | `references/merge-contract.md` |
| Amazon category merge and period derivation | `scripts/market_profile.py merge` | `references/market-workflow-contract.md` |
| General evidence pivot | `scripts/market_data.py pivot` | `references/pivot-contract.md` |
| Amazon attribute pivot or workbook | `scripts/market_profile.py pivot|workbook` | `references/market-workflow-contract.md`, `references/visual-design-system.md`, then `references/market-metrics-glossary.md` for report wording |
| Product layout: category, competitor launch timing, and declared success rate | `scripts/market_profile.py product-layout` | `references/product-layout-analysis.md` |
| Cloud component decision brief | `lark-cli docs +create --as user` | `references/cloud-delivery-components.md`, `references/visual-design-system.md`, and the current source/pivot contract |
| Record visual approval for a delivery artifact | `scripts/market_profile.py review-visual` | `references/visual-design-system.md` |
| Capture, adopt, replace, or retire a user-confirmed operating practice | `scripts/business_practices.py capture|adopt|supersede|retire|context` | `references/user-practice-learning.md` |
| Evidence-bound answer | `scripts/market_data.py ask` | `references/ask-contract.md` |
| Feishu publication plan or live publication | `scripts/market_data.py feishu`, then `publication-preflight` | `references/operating-invariants.md`, `references/governance-roles.md`, `references/feishu-two-table-model.md`, `references/feishu-report-workflow.md`, and `references/publication-gates.md` |

Use `workbook.xlsx::Sheet Name` whenever a workbook has more than one relevant sheet. Never infer a join from row order. Before choosing a period, profile the supplied year-bearing sales/revenue fields: complete annual fields stay annual; observed month sets stay seasonal; only matching year/month sets receive YoY.

## Reuse approved user practices

`analysis-plan` automatically records active `analysis-planning` practices in its user-confirmation payload. For other routes, read `business_practices.py context` for the matching area: use `market-profile` for Amazon merge/pivot/workbook/report, `feishu-publication` for Base delivery, or the specific generic route (`merge`, `pivot`, `ask`, `report`). Apply only `adopted` practices and only when they do not conflict with the current user instruction or a hard evidence/publishing contract.

When the user explicitly identifies an operation as reusable, capture it with evidence. Adopt it only after the user confirms it should become a default. Candidate records are not workflow changes. Read `references/user-practice-learning.md` when capturing, adopting, or resolving a conflict with a prior practice.

## Boundaries

- `market_data.py` is the generic command facade for evidence operations, source-subcategory identification/classification, and the executable Base schema contract. It emits a publication plan; actual Feishu writes remain an explicit, serialized read–write–read workflow.
- `market_profile.py` owns Amazon-specific field normalization, period calculations, semantic attribute selection, pivot snapshots, and the evidence-bound report.
- `market_profile.py product-layout` owns the internal-product layout evidence pack. It merges only exact values of the declared product-name field, uses only categories present in the supplied source, and retains each product image in the product-table image field for cloud Docx insertion.
- Every batch has exactly three cloud assets: one Base (T1/T2), one T2 `产出文件` attachment containing the source and pivot analysis workbook, and one native Feishu Docx component brief. Do not generate a native Markdown evidence file, an additional Feishu Sheet URL, or a separate pivot document.
- `foundry_core.py` owns only deterministic shared utilities. Do not place market policy, Base field definitions, or cloud calls there.
- `approval_contract.py` owns the immutable user-confirmation/hash contract; `artifact_review.py` owns read-only delivery-gate validation. Both are dependency-neutral and may be imported by generic or profile routes.
- Keep raw CSV and JSON outside Base. Base stores the category index, batch metadata, one final XLSX/XLSM attachment, one report-document link, and a bounded metric snapshot.

## Completion gates

1. Before any merge or pivot, inspect the one/two user source tables and produce an analysis plan. Show the inferred销量/销售额统计区间 and wait for the user to confirm it together with approved business-breakdown, cross-analysis, and level-1/level-2 composite pivots; bind that decision to unchanged source hashes with `analysis-approve`. Default summer to 06-08, winter to 11-12-01, and annual to the previous two complete calendar years; when season is unclear, require the user to provide months.
2. Produce a manifest, source hashes, selected period/dimensions, and evidence summary before any report prose or publication plan.
3. In Base, write only storage fields. `编号`, `归属年度`, and `分析批次ID` are generated fields and must be verified by readback, never written. A batch must link every detected source `小类目` to T1 in one multi-value, bidirectional `关联类目` write; never create one T2 record per subcategory.
4. A publishable visual report is one native Feishu Docx created directly in the cloud with `MDF-CloudBrief-1.1`. Use true callout-based KPI cards, decision-ready tables, method/coverage notes, and a direct Base link; never copy raw source worksheets or create a Markdown evidence file.
5. `workbook` and cloud component brief outputs emit a visual-review manifest. Run automated checks, inspect the rendered workbook/document and Feishu presentation, then record a named human approval. An artifact hash change invalidates that approval.
6. Before any write, run the read-only publication preflight, show its exact `approval_hash` and write preview, and wait for user approval. A `待复核` Feishu publication plan requires approved workbook and report review manifests. For every completed batch, read back every T1/T2 forward and reverse link, the single attachment, report link, and `类目分析频次` view. Reuse only T1 categories that exist in the readback; omit any absent category and return a prompt to consider adding it to T1.

7. For product layout, require a user-confirmed period label and exact source metric. Do not call a current field “近一年” unless the source or the user confirms that interval. Only output success rate after the user declares the source success field, its successful values, and whether a merged style succeeds when any or all of its records succeed.

## Resources

- `references/source-module-coverage.md`: migration coverage when extending source behavior.
- `references/market-metrics-glossary.md`: Chinese metric definitions and interpretation limits.
- `references/product-layout-analysis.md`: category, launch-timing, success-rate, image-in-table, and golden-sample contract.
- `references/analysis-planning.md`: one/two-source intake, business-analysis proposal, and confirmation contract.
- `references/visual-design-system.md`: versioned workbook/document visual language and review gate.
- `references/cloud-delivery-components.md`: `MDF-CloudBrief-1.0` cloud component contract, component caps, semantic colors, and required readback checks.
- `references/publication-gates.md`: required user decisions, preflight, approval hash, and readback rules.
- `references/user-practice-learning.md`: minimal candidate-to-adopted business-practice loop.
- `references/knowledge-index.json`: authority, scope, and validation map for every operational reference.
- `scripts/validate_contract.py`: fast structural validation; `scripts/test_delivery_integration.py`: rendered workbook/document validation; `scripts/validate_governance.py`: knowledge and asset registry validation.
