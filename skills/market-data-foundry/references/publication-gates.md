<!-- 适用场景：执行 Base 发布前预检、写入、更新和发布后读回时读取。 -->
<!-- 前置条件：数据包、目标 Base、字段结构和审批证据已确定。 -->
<!-- 阻断条件：目标不匹配、字段不可写、预检失败或读回不完整。 -->
<!-- 输出物：发布门禁结果、写入记录、发布状态和读回证据。 -->
# Base publication gates

`/feishu` produces a draft publication plan only. It never authorizes a direct Base write. It also requires the hash-bound `analysis-approval.json` created from the user's approved source-analysis plan.

## Required user inputs

Before planning, obtain: the resolved Base URL, an explicit period type and period label, one active R&D group, a stable batch number, the final workbook URL, and the report URL when the batch enters `待复核`.

For multiple detected `小类目`, require the exact category map. Do not infer an external category ID from a display name. The user must also confirm whether one T2 batch is intentionally a multi-category aggregate; if not, stop and create separate batches rather than changing the fact grain implicitly.

When the answer is an aggregate, pass `--scope-approval-file` containing the exact run and IDs, for example:

```json
{
  "decision": "one_t2_multi_category_aggregate",
  "source_run_id": "market-pivot-...",
  "external_category_ids": ["AMZ-US-SHORTS", "AMZ-US-RUNNING-SHORTS"],
  "reviewer": "business-owner",
  "approval_id": "approval-ticket-or-message-id"
}
```

## Preflight and approval

1. Generate the plan with `market_data.py feishu`; it binds the summary and workbook SHA-256 values.
2. Read the live target Base without writing: tables, each field's `name` and `type`, select options, affected T1 records, and any T2 record with the same `分析批次ID`. Save that read-only response as `live-state.json`.
3. Run `market_data.py publication-preflight --plan ... --live-state ...`. It blocks schema drift, duplicate T1 external IDs, conflicting T1 values, an existing T2 batch, mismatched Base target, and changed artifacts.
4. Show the returned `write_preview` and `approval_hash` to the user. Write only after the user explicitly approves that exact hash.
5. Execute serialized writes as the user identity, then perform every listed readback. A mismatch leaves the batch in `待复核` or `失败`; never promote it to `有效` automatically.

### URL field write rule

For T2 `在线工作簿` and `报告文档`, do not pass a plain URL to a Base shortcut. Use the raw record PUT endpoint with the plan's `T2.url_fields` payload (`link` set to the URL and `text` set to an empty string). Read the raw record GET afterward and verify the separate `link`/`text` objects; Feishu may populate the display title from the linked resource. Then list all T2 records and verify the intended `record_id` received the two links.

## Status and artifact rules

- A new plan may be only `草稿`, `处理中`, or `待复核`. `有效` requires a separate human decision after Base, workbook, pivot, and report readback.
- `未分组` is migration-only and is rejected for any new plan.
- `分析周期类型` and nonblank `分析周期` are required storage fields.
- `待复核` requires approved visual-review manifests for both final workbook and report document.
- The workbook and summary must retain the hashes bound into the approved plan through write and readback.
