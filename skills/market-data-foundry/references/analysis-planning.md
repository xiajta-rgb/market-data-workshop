# Source-to-analysis planning gate

This is the primary business review. It occurs before merge, pivot generation, reports, workbooks, or Feishu publication. Visual review remains a separate delivery-quality gate.

## Intake rule

- One source table: inspect it as the direct analysis source; do not manufacture a merge.
- Two source tables: inspect both headers, keys, row counts, metric columns, and likely roles. Usually one is `基础信息表` and the other is `销售销量表`; join only through an explicit key such as `ASIN`.
- If roles or join keys are ambiguous, stop at planning and ask the user. Never choose a table by row order or force a positional merge.

## Planning output

Run `analysis-plan` to create a hash-bound proposal containing only source metadata and recommendations:

1. **业务拆解**: single business dimensions such as category, brand, material, design, fit, style, scene, colour, or price band.
2. **交叉分析**: approved pairs such as category × brand, material × design, or style × price band.
3. **一级复合指标**: one business dimension plus base and derived business metrics, for example sales, revenue, product count, and weighted transaction price.
4. **二级复合指标**: a primary business dimension plus a secondary business dimension and the same approved metric set.

Recommendations are candidates, not generated pivots and not business facts.

## User confirmation contract

The plan must first show the inferred sales/revenue period proposal. Summer products default to `06,07,08`; winter products default to `11,12,01`; full-year comparison defaults to the previous two complete calendar years. If the product season is missing or mixed, ask the user for seasonal months rather than guessing.

The user selects useful recommendation IDs **and confirms the calculation period** in a decision JSON:

```json
{
  "plan_hash": "<analysis-plan hash>",
  "reviewer": "business-owner",
  "approval_id": "message-id-or-ticket",
  "selected_pivot_ids": ["B1", "X1", "L1-1", "L2-1"],
  "period_confirmation": {
    "include_full_year": true,
    "include_seasonal": true,
    "seasonal_months": [6, 7, 8],
    "annual_year_rule": "previous_two_complete_calendar_years"
  },
  "notes": "focus on material/design and category hierarchy"
}
```

Run `analysis-approve` to bind this decision to the unchanged source hashes. `merge` and `pivot` require the resulting `analysis-approval.json`; any source change, missing period confirmation, unplanned metric, or unplanned dimension blocks execution.
