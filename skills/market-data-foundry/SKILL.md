---
name: market-data-foundry
description: "Governed Amazon market-category data operations: clean and merge Excel/CSV tables, calculate two-year seasonal or full-year metrics, generate attribute pivots, answer from evidence, and publish a snapshot plus editable Feishu Sheet to Base. Use for /merge, /pivot, /ask, /feishu, market analysis, ASIN joins, seasonal analysis, or category + R&D group + batch registry."
---

# Market Data Foundry

Act as Data Steward, Market Analyst, Evidence QA, then Feishu Publisher. Read `../../agents/roles.md` and `../../memory/operating-memory.md` before publishing.

## Command routing

| User command | Run | Reference |
|---|---|---|
| Generic `/merge` | `scripts/market_data.py merge` | `references/merge-contract.md` |
| Amazon `/merge` | `scripts/market_profile.py merge` | `references/market-workflow-contract.md` |
| Generic `/pivot` | `scripts/market_data.py pivot` | `references/pivot-contract.md` |
| Market `/pivot` | `scripts/market_profile.py pivot` | `references/market-workflow-contract.md` |
| Market insight report | `scripts/market_profile.py report` | `references/market-metrics-glossary.md` |
| Final snapshot | `scripts/market_profile.py workbook` | `references/market-workflow-contract.md` |
| `/ask` | `scripts/market_data.py ask` | `references/ask-contract.md` |
| `/feishu` | `scripts/market_data.py feishu`, then publish and read back | `references/feishu-two-table-model.md` and `references/feishu-report-workflow.md` |

Use `workbook.xlsx::Sheet Name` for a non-active Excel sheet. Never use row order as an implicit join key.

## Workflow

1. Inspect headers, row counts, ASIN uniqueness, and source sheets.
2. If the request says **近30天** or **近一月**, use `--analysis-mode current` and do not create historical fields.
3. Otherwise ask: “按全年分析，还是按旺季分析？旺季请给出 1–4 个自然月，例如 5,6,7。” Require the answer before reading historical metrics; never infer season months.
4. Use `market_profile.py merge` to retain the strict core field set, normalize configured Chinese/English aliases, retain every non-core/non-metric user-maintained attribute, and create uniform period fields. Preserve entered month order: `11,12,1` is cross-year and anchored to the first entered month.
5. Run `market_profile.py pivot --rows auto` only when user-maintained attributes exist. For a professional category analysis, explicitly request one to three dimensions such as `品牌,Material（面料）` or `Design（设计点）,价格段`, with `--price-band 0,200,5` when needed. It must stop rather than invent a material/design pivot. Concentration always aggregates one competitive entity (品牌 when present), not cross-pivot rows.
6. Run `market_profile.py report` on the evidence pack before AI wording or cloud-document publication. It produces the Chinese overview, Top N, CR/HHI, formulas, and limitations that an AI may summarize but must not alter.
7. Build one XLSX/XLSM snapshot. On Feishu, attach the snapshot once to T2 `产出文件`, import it into Feishu Sheets, create native pivots there, and write the editable URL to `在线工作簿`.
7. Keep CSV/JSON as local evidence artifacts only. Read back Base fields, the attachment, the online workbook URL, native pivots, and the `类目分析频次` view.

## Publication gates

- The only analysis fact grain is `category_id + rd_group + batch_no`.
- Keep Base to T1 and T2; do not create T3.
- Use user identity by default and stop for authorization when needed.
- Do not overwrite an already valid batch without an explicit archive decision.

## Resources

- `references/market-workflow-contract.md`: season question, core field aliases, historical windows, attribute pivots, and final workbook contract.
- `references/market-metrics-glossary.md`: Chinese definitions, formulas, calculation grain, and interpretation boundaries for all market metrics.
- `references/source-module-coverage.md`: source-project-to-Skill behavior map; use it when extending the Skill so project behavior is not silently lost.
- `references/feishu-two-table-model.md`: normalized Base schema and publication sequence.
- `references/feishu-report-workflow.md`: native pivot, data-bar display snapshot, and Docx embedding rules.
