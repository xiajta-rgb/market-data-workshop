<!-- 适用场景：创建或核对飞书报告、工作簿、Base 等云端交付组件时读取。 -->
<!-- 前置条件：本地交付数据和目标云端资产已确定。 -->
<!-- 阻断条件：组件缺失、链接不匹配、写入结果无法读回。 -->
<!-- 输出物：云端资产映射、写入步骤和读回证据。 -->
# MDF-CloudBrief-1.1

## Delivery architecture

Each complete batch has exactly four linked cloud assets:

| Asset | Native object | Purpose | Prohibited use |
|---|---|---|---|
| 1 | One Feishu Base (T1/T2) | T1 category authority, T2 batch registry, links and bounded metrics | Raw row-level source storage |
| 2 | One T2 `产出文件` attachment | The single XLSX/XLSM containing source data and pivot analysis | A second Sheet URL, a second pivot file, or a Markdown evidence file |
| 3 | One T2 `在线工作簿` | Editable merged detail, metric overview, and native refreshable pivots | A second online workbook, raw data copy outside the standard workbook, or a static pseudo-pivot |
| 4 | One native Feishu Docx | Human-facing decisions, component hierarchy, controlled visual comparison and review prompts | Raw data dump or unverifiable calculations |

The component brief links once to the standard online workbook and once to the live Base. Its source snapshot is the one attachment on the matching T2 record; do not create or link a native Markdown evidence file.

## Required component sequence

1. **Title and provenance** — one document title, a one-line period/site/run descriptor, and one direct standard online-workbook link. Never repeat that workbook link elsewhere in the brief.
2. **Decision signal** — exactly one blue callout stating the most material verified finding and its decision boundary.
3. **KPI card grid** — one 2×2 grid of four actual `<callout>` cards: coverage, main metric, concentration/variance, and scope. Each card has one label, one primary value, and one short scope line; no prose paragraphs.
4. **Decision-role visual** — one SVG/whiteboard comparison, timeline, or flow only when it reveals a relationship that the adjacent table cannot show. Charts require a title, unit, visible labels, a source note, and no decorative gradients.
5. **Evidence tables** — a maximum of two compact tables with light-blue headers, right-aligned numeric columns, and typed units in the header.
6. **Risk / limitation** — zero or one yellow/red callout. Render it only when the real data has a material coverage, hierarchy, period, or source limitation.
7. **Traceability and landing recommendation** — one Base link where needed and no more than three business landing actions that follow directly from the findings. Do not use this section for data repair, backfill, re-run, or extraction instructions.

## Component rules

| Component | XML primitive | Use | Do not use |
|---|---|---|---|
| Decision signal | `<callout background-color="light-blue" border-color="blue">` | One evidence-backed conclusion | Repeating every section or decorative slogans |
| KPI card grid | `<grid>` + `<column>` + nested `<callout>` | Exactly four short cards in two rows; each card is an actual callout component | Text-only pseudo-cards made with `span` background colors, dense prose, competing colors, or more than four metrics |
| Comparison visual | `<whiteboard type="svg">` | One decision-relevant relationship | Unlabeled charts, pie charts with many slices, decorative images |
| Evidence table | `<table>` with colored `<th>` | Comparable records, rankings, or grouped metrics | Narrative text or raw source dumps |
| Risk | `<callout background-color="light-yellow|light-red">` | A material, evidenced limitation | Generic cautions or repeated disclaimers |
| Landing recommendation | `<checkbox>` or a short list | Up to three evidence-backed selection, positioning, pricing, or assortment actions | Data repair, backfill, re-run, extraction instructions, invented owners/dates |
| Source link | `<a type="url-preview">` or `<bookmark>` | One approved source-and-pivot analysis location, shown once near the start | Bare URLs, duplicate links, evidence Markdown |

## Canonical KPI-card XML

Use this exact nesting for every card. Change only the semantic color, label, value and short scope line; never replace the `<callout>` with colored text.

```xml
<grid>
  <column width-ratio="0.5">
    <callout emoji="📊" background-color="light-blue" border-color="blue">
      <p><b>{{指标标签}}</b><br/><span text-color="blue"><b>{{真实值}}</b> {{单位}}</span><br/>{{查询范围}}</p>
    </callout>
  </column>
  <column width-ratio="0.5">
    <callout emoji="📈" background-color="light-green" border-color="green">
      <p><b>{{指标标签}}</b><br/><span text-color="green"><b>{{真实值}}</b> {{单位}}</span><br/>{{查询范围}}</p>
    </callout>
  </column>
</grid>
```

Repeat once for the second row. These are presentation placeholders only: substitute only values read from the current Base query, and include the calculation scope directly beneath the value.

## Semantic tokens

Use only semantic colors: blue for evidence/context, green for completed/verified, yellow for a decision needing attention, red for a material risk, and gray for auxiliary metadata. Keep all other text in the native document color. The four KPI callouts are metric cards, separate from the at-most-two semantic callouts (decision signal and risk). Do not use gradients, rainbow palettes, or emoji decoration beyond component labels.

## Category authority gate

- Read T1 fields and values before every brief. Display only a category with a matching T1 record.
- For every displayed category, take `类目名称`, `类目层级`, and `市场容量（万元）` directly from T1. Label the columns with those exact field names.
- Do not invent `类目等级`. If T1 has no field named `类目等级`, say so plainly and use `类目层级（主表字段）` only as its own field; suggest adding `类目等级` if the business requires a separate grade.
- Render a missing T1 level as `空值（主表字段为空）`, never as a guessed hierarchy label. Omit a source category absent from T1 and include a compact suggestion to add it if it is needed in a later batch.

## Readback gate

Before delivery, fetch the cloud Docx and verify: title present; one decision callout; four nested-callout KPI cards; visual source/unit labels; tables carry header cells and typed units; each listed category is present in T1 with exact `类目名称`/`类目层级`/`市场容量（万元）`; any risk callout is supported by evidence; the approved source-and-pivot link appears exactly once; landing recommendations are business actions rather than data-repair tasks; and no component contains fabricated values or unapproved conclusions. Visual inspection in Feishu remains required before human approval.
