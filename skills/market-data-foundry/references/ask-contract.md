# Evidence-bound data Q&A

## Inputs

An answer may read only a generated `analysis_summary.json`, its adjacent `run_manifest.json`, and explicitly declared source links. The evidence pack must include the run ID, timestamp, source hashes, dimensions, metrics, period definition, filters, and result rows.

## Answer format

Return: answer, metric, grouping/sort, scope, evidence run ID, and limitations. If a requested metric, dimension, or filter is absent, return `unknown` with the exact missing requirement.

## Agent integration patterns

1. **Tool-calling agent (recommended):** agent calls `/merge` and `/pivot`, then calls `/ask` over the generated evidence pack. The model never reads raw rows outside the tool response.
2. **Retrieval agent:** index only manifests, summaries, and approved report excerpts; attach the exact run ID to every answer. Do not vector-search raw customer or competitor details without a separate access policy.
3. **Feishu agent:** query T1/T2/T3 for batch discovery and summary, then follow T2's external detail URL when row-level analysis is needed. T3 is a current snapshot, never historical proof.

No LLM endpoint exists in the source project audited for this Skill. Adding a model provider is a separate deployment decision; it must preserve this evidence contract and cannot make write calls from an answer turn.
