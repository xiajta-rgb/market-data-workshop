<!-- 适用场景：用户针对已生成的市场数据提出指标问答时读取。 -->
<!-- 前置条件：已有可回溯的分析摘要、指标定义和来源证据。 -->
<!-- 阻断条件：问题缺少指标、期间或来源证据，或回答需要模型臆测。 -->
<!-- 输出物：带证据边界的回答，或明确的 unknown/澄清请求。 -->
# Evidence-bound data Q&A

## Inputs

An answer may read only a generated `analysis_summary.json`, its adjacent `run_manifest.json`, and explicitly declared source links. The evidence pack must include the run ID, timestamp, source hashes, dimensions, metrics, period definition, filters, and result rows.

## Answer format

Return: answer, metric, grouping/sort, scope, evidence run ID, and limitations. When an evidence pack has several pivots, require `--pivot <index|dimension>` before answering a non-primary pivot. When multiple metrics exist, require the question to state the target metric and, for multi-year metrics, the target year; otherwise return `unknown`. If a requested metric, dimension, or filter is absent, return `unknown` with the exact missing requirement.

## Agent integration patterns

1. **Tool-calling agent (recommended):** agent calls `/merge` and `/pivot`, then calls `/ask` over the generated evidence pack. The model never reads raw rows outside the tool response.
2. **Retrieval agent:** index only manifests, summaries, and approved report excerpts; attach the exact run ID to every answer. Do not vector-search raw customer or competitor details without a separate access policy.
3. **Feishu agent:** query T1/T2 for batch discovery and summary, then follow T2's report document and the final XLSX attachment when row-level analysis is needed. The `类目分析频次` view is for navigation, not historical proof.

No LLM endpoint exists in the source project audited for this Skill. Adding a model provider is a separate deployment decision; it must preserve this evidence contract and cannot make write calls from an answer turn.
