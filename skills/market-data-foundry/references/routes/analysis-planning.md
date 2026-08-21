<!-- 适用场景：分析前需要生成维度、透视和交叉分析计划时读取。 -->
<!-- 前置条件：已确认类目、期间、来源和用户要回答的业务问题。 -->
<!-- 阻断条件：计划超出源字段、统计期间或证据边界。 -->
<!-- 输出物：待确认的分析计划和可执行透视清单。 -->
# Source-to-analysis planning gate

This is the primary business review. It occurs before pivot generation, reports, workbooks, or Feishu publication. Visual review remains a separate delivery-quality gate.

## Intake rule

- Input must be one detail table that the user has already merged in Excel or another data tool. Keep the `ASIN` column and all required business fields in that table.
- The Skill no longer performs cross-table join or append. If the user provides multiple source files, stop and ask them to merge the sources first, then resubmit the single detail table.
- If the merged table is missing `ASIN`, measurable fields, or a clear worksheet selection, stop at planning and ask the user to correct the input. Never choose a table by row order or manufacture a merge.

## Planning output

Run `analysis-plan` to create a hash-bound proposal containing only source metadata and recommendations:

1. **业务拆解**: single business dimensions such as category, material composition, material style, construction, fit, length, neckline, sleeve, pocket, closure, colour, pattern, brand, style, scene, function, launch lifecycle, or price band. For apparel, read `references/contracts/apparel-dimension-framework.md` and prioritize material, fit, scene/function, and price band.
2. **交叉分析**: approved pairs such as material × design, material × fit, material × price band, material × scene/function, or style × price band. Apparel planning uses same-record attribute pairs for the opportunity card—trousers prioritize `版型 × 内长`, `场景 × 版型`, and `场景 × 内长`; category remains scope and material remains a single product attribute, not a card evidence pair.
3. **一级复合指标**: one business dimension plus base and derived business metrics, for example sales, revenue, product count, and weighted transaction price.
4. **二级复合指标**: a primary business dimension plus a secondary business dimension and the same approved metric set. For product-definition work, the plan must also record which fields can be directly proven in the same records and which remain combination hypotheses.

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

Run `analysis-approve` to bind this decision to the unchanged source hash. `pivot` requires the resulting `analysis-approval.json`; any source change, missing period confirmation, unplanned metric, or unplanned dimension blocks execution.
