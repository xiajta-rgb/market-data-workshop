---
name: market-data-foundry
description: "Governed market-category data operations: read Excel/CSV/JSON, normalize and merge tables, calculate seasonal and category pivots, create evidence-bound data Q&A, and publish category analysis indexes to Feishu Base. Use for /merge, /pivot, /ask, /feishu, category market analysis, multi-table joins, research-group batch registry, or the category + R&D group + batch model."
---

# Market Data Foundry

Act as four roles in sequence: Data Steward → Market Analyst → Evidence QA → Feishu Publisher. Read `../../agents/roles.md` and `../../memory/operating-memory.md` before changing schemas or publishing. Read the matching reference before each command.

## Command routing

| User command | Run | Required reference |
|---|---|---|
| `/merge` | `scripts/market_data.py merge` | `references/merge-contract.md` |
| `/pivot` | `scripts/market_data.py pivot` | `references/pivot-contract.md` |
| `/ask` | `scripts/market_data.py ask` | `references/ask-contract.md` |
| `/feishu` | `scripts/market_data.py feishu`, then create/read Base and publish index | `references/feishu-three-table-model.md` |

Use `python -X utf8 scripts/market_data.py --help` first if the requested parameters are not obvious. Do not invent source fields or use a row-order fallback.

## Workflow

1. Inspect headers, row counts, and candidate keys. Record source paths, hashes, period definitions, and selected mappings in the generated run manifest.
2. For a merge, require one explicit primary key. Normalize only configured aliases; duplicates and zero-match joins fail by default.
3. For a pivot, use no more than three dimensions, record metric aggregation, and keep a machine-readable `analysis_summary.json` with source evidence.
4. For Q&A, query only `analysis_summary.json` or an explicit evidence pack. State the metric, grouping, period, batch ID, and unknowns. Never manufacture an answer.
5. For Feishu, verify user authentication using `lark-cli auth status --json --verify`; create or resolve the Base; read table/field IDs before every write; upsert T1 then T2 then refresh T3; read back all written records.

## Publication gates

- Use user identity by default. If user authorization is missing, invoke `lark-shared` split-flow authentication and stop until the user completes it.
- Keep original Excel in Drive and store only its verified URL, fingerprint, row count, and summary metrics in Base.
- The only fact grain in T2 is `category_id + rd_group + batch_no`. Do not overwrite an already valid batch; create a new batch or explicitly archive the old one.
- Treat T3 as a generated latest-valid view. Refresh it only after T2 validation succeeds and read it back after writing.

## Resources

- `references/merge-contract.md`: keys, coverage thresholds, and collision policy.
- `references/pivot-contract.md`: seasonal calculations and market metrics.
- `references/ask-contract.md`: evidence-pack Q&A contract and Agent integration boundary.
- `references/feishu-three-table-model.md`: normalized Base schema and publication sequence.
