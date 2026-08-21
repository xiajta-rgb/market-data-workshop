<!-- 适用场景：生成或审查 XLSX、DOCX、在线工作簿和报告的共享视觉样式时读取。 -->
<!-- 前置条件：已确定输出类型、模板和需要渲染的分析页/表格。 -->
<!-- 阻断条件：自定义第二套颜色/字体/表格样式，或视觉审计与原生对象读回失败。 -->
<!-- 输出物：共享视觉组件、样式约束、渲染检查和审计结果。 -->
# Market Data Foundry visual design system

## 结论区卡片化

适用于中文报告、Docx 交付文档和需要快速分享的分析结果页。参考 AI 自动生成文档中“最终结论”区域的卡片化表达，但只吸收其信息组织方式，不复制具体文案或版式。

### 默认结构

将结论拆成 3–5 张语义卡片，优先使用以下层级：

1. **总体判断**：一句话给出风险、机会或阶段结论。
2. **核心问题 / 机会**：指出最重要的现象及其业务含义。
3. **关键证据**：放入最能支撑结论的指标、比较或事实。
4. **优先动作**：给出下一步验证、优化或取舍。
5. **边界 / 待补证据**：仅在存在不确定性或需要复核时增加。

### 写作与版式约束

- 每张卡片只表达一个结论，不把风险、原因、证据和动作混成一段。
- 卡片标题使用 4–10 字的短句，优先采用“总体判断 / 核心痛点 / 关键证据 / 优先动作”等结论型小标题。
- 卡片正文控制为 1–3 句；指标紧跟结论，不单独堆砌数据。
- 卡片之间保持同一标题层级、字体、圆角/边框逻辑和间距；只用颜色区分语义，不使用彩虹色装饰。
- 证据不足时保留“待补证据”卡片，不把推测写成最终结论。
- 卡片化只改变信息呈现，不改变数据、指标口径、证据归属和业务结论。

### 表格后的结论区

每个面向读者的分析表格下方，默认紧接一个简洁结论区；表格负责展示证据，结论区负责告诉读者“看到了什么、意味着什么、下一步做什么”。

- 结论区使用 2–4 条分点短句，优先卡片化或带浅色底的短列表。
- 每条结论只表达一个事实、一个比较或一个动作，不重复整张表格。
- 推荐顺序：**关键发现 → 业务含义 → 选品/设计取舍 → 待验证条件**；没有对应内容时不强行补齐。
- 结论标题保持 4–10 字，例如“主力价格带”“效率领先”“我司承接”“优先验证”。
- 结论区与上方表格保持同一视觉语言，不能用独立的装饰风格抢过数据表。
- 表格无足够证据时，不生成确定性结论，改为“待补证据”或不显示结论区。

## Purpose and boundary

This is the default visual system for generated delivery workbooks and decision briefs. Its purpose is to make evidence easy to scan, distinguish source data from analysis, and keep every delivery visibly deliberate. It never changes values, period definitions, ranking, concentration calculations, or analytical conclusions.

It is a high-quality baseline, not a claim that an unreviewed machine can substitute for editorial judgement. A delivery is not visually approved until the generated review manifest records both render inspection and a named human approval.

## System architecture

| Layer | Controlled element | Requirement |
|---|---|---|
| Design tokens | `MDF-Workbook-1.0`, `MDF-DecisionBrief-1.0` | Central version, palette, typography, whitespace and component roles; no ad-hoc per-run restyling. |
| Information architecture | Workbook overview, source sheet, analysis sheets, hidden style reference | Source evidence and decision view must be separable in one glance. No default `Sheet1`, anonymous tab, or unlabeled snapshot. |
| Typed rendering | Number formats, alignment, controlled column widths, freezes, filters, data bars | Values remain values; no formatted-number strings or decorative heatmaps. |
| Shared implementation | `scripts/core/market_visuals.py` | The only presentation layer for local XLSX, local DOCX and Feishu-compatible report XML. Generators must call its components; no local palette or table formatter is permitted. |
| Automatic gate | Structural visual audit in the review manifest | Blocks missing overview, style reference, freeze/filter, hierarchy, semantic number formats, table objects, or unstyled XML headers. |
| Render gate | Inspect all relevant sheets/pages at normal reading zoom | Check clipping, wrapping, density, contrast, page breaks and imported Feishu presentation. |
| Human gate | Named reviewer, approval ID and notes | Required before a `待复核` Feishu publication plan is produced. Artifact hashes invalidate an approval after content changes. |

## Workbook language

- Typography: Aptos body hierarchy with a Chinese-compatible East Asian fallback; body text is 10–10.5 pt, headers 10.5 pt, overview title 22 pt. Do not mix display fonts or apply arbitrary bold.
- Palette: ink `#0B1F33`, navy `#123A5A`, analytical accent `#2A6F97`, mist `#EAF1F5`, quiet surface `#F5F8FA`, divider `#D5DEE5`. Color expresses hierarchy and analytical focus, never decoration or verdict.
- Canvas: gridlines off on delivery sheets; freeze the field row; use filters rather than filter-like text; retain generous but bounded column widths.
- Tables: a single dark field row, light row separators, typed numeric formats, deliberate left/right alignment, and no heavy box around every cell. Data bars appear only on analytical numeric columns, not on identifiers or raw text.
- Navigation: delivery workbooks start with `总览`. It explains source versus analysis layers, exposes direct tab links, carries the visual-system version, and shows the current review state as `待人工视觉复核`.
- Traceability: `_视觉规范` is a hidden, versioned reference sheet. It makes the visual rules auditable without polluting the reader-facing tabs.
- Reuse: `write_market_workbook`, `write_market_report_docx` and `style_report_xml` are shared primitives. The full-delivery renderer must pass its XML through `style_report_xml`; the final XLSX must pass through `write_market_workbook`; standalone DOCX must pass through `write_market_report_docx`.

## Cloud component brief / Feishu document language

The publishable presentation artifact is one native Feishu Docx created directly in the cloud. The matching T2 `产出文件` attachment is the sole source-and-pivot workbook. Do not create a paired native Markdown file, online Sheet URL or second pivot artifact. The component contract is authoritative in `delivery/cloud-delivery-components.md`.

1. Use `MDF-CloudBrief-1.1`: one title, a restrained scope callout, a compact grid containing four genuine callout KPI cards, one decision-role visual, decision-ready tables, a risk callout only when evidence warrants it, and explicit interpretation boundaries.
2. Use the docx component system rather than local page styling: grid for metric cards, callout for semantic notices, whiteboard SVG only when it clarifies a relationship, and styled table headers for comparable values.
3. Tables are for repeated comparable values only. Keep prose as prose; do not disguise paragraphs as table cells.
4. State the sample scope, period, run ID, source/hash, and limitations. Identify the matching T2 attachment as the source-and-pivot workbook.
5. Preserve the Base link and the T2 attachment location. A static value snapshot is never a substitute for the attached source-and-pivot workbook.

## Rejection criteria

Reject or revise a delivery that contains any of the following:

- default blank sheets, default gridline-led layout, raw `General` display for meaningful numerics, unbounded columns, clipped text, accidental `#REF!`, or unreadable wrapping;
- high-saturation rainbow styling, cosmetic charts with no decision role, data bars on identifiers, dense all-cell borders, or more than one accent language;
- a generic title, undocumented data scope, unlabeled static pivot copy, stale workbook link, or source evidence presented as a market-wide fact;
- a report or workbook that has only automatic checks. Structural checks are necessary but cannot certify taste, legibility, or the actual Feishu rendering.

## Approval contract

`workbook` and `report` produce adjacent `<artifact>.visual-review.json` manifests. `review-visual` records an approval only when the artifact hash still matches its automatic audit. A Feishu plan in `待复核` requires both approved manifests:

For a local multi-artifact audit, run:

```powershell
python -X utf8 scripts/governance/audit_visual_delivery.py --xlsx <file.xlsx> --docx <file.docx> --report-xml <report.xml> --strict
```

```powershell
python -X utf8 skills/market-data-foundry/scripts/market_profile.py review-visual `
  --manifest outputs/final-market-analysis.visual-review.json `
  --reviewer "审阅人" --approval-id "VR-20260801-01" --notes "100% 缩放与飞书导入预览通过"
```

Changing either artifact after approval invalidates the gate. Regenerate, render, and review again; do not copy a prior approval ID to a materially different delivery.
