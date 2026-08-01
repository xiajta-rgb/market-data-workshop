# Market Data Foundry visual design system

## Purpose and boundary

This is the default visual system for generated delivery workbooks and decision briefs. Its purpose is to make evidence easy to scan, distinguish source data from analysis, and keep every delivery visibly deliberate. It never changes values, period definitions, ranking, concentration calculations, or analytical conclusions.

It is a high-quality baseline, not a claim that an unreviewed machine can substitute for editorial judgement. A delivery is not visually approved until the generated review manifest records both render inspection and a named human approval.

## System architecture

| Layer | Controlled element | Requirement |
|---|---|---|
| Design tokens | `MDF-Workbook-1.0`, `MDF-DecisionBrief-1.0` | Central version, palette, typography, whitespace and component roles; no ad-hoc per-run restyling. |
| Information architecture | Workbook overview, source sheet, analysis sheets, hidden style reference | Source evidence and decision view must be separable in one glance. No default `Sheet1`, anonymous tab, or unlabeled snapshot. |
| Typed rendering | Number formats, alignment, controlled column widths, freezes, filters, data bars | Values remain values; no formatted-number strings or decorative heatmaps. |
| Automatic gate | Structural visual audit in the review manifest | Blocks missing overview, style reference, freeze/filter, hierarchy, or semantic number formats. |
| Render gate | Inspect all relevant sheets/pages at normal reading zoom | Check clipping, wrapping, density, contrast, page breaks and imported Feishu presentation. |
| Human gate | Named reviewer, approval ID and notes | Required before a `待复核` Feishu publication plan is produced. Artifact hashes invalidate an approval after content changes. |

## Workbook language

- Typography: Aptos body hierarchy with a Chinese-compatible East Asian fallback; body text is 10–10.5 pt, headers 10.5 pt, overview title 22 pt. Do not mix display fonts or apply arbitrary bold.
- Palette: ink `#0B1F33`, navy `#123A5A`, analytical accent `#2A6F97`, mist `#EAF1F5`, quiet surface `#F5F8FA`, divider `#D5DEE5`. Color expresses hierarchy and analytical focus, never decoration or verdict.
- Canvas: gridlines off on delivery sheets; freeze the field row; use filters rather than filter-like text; retain generous but bounded column widths.
- Tables: a single dark field row, light row separators, typed numeric formats, deliberate left/right alignment, and no heavy box around every cell. Data bars appear only on analytical numeric columns, not on identifiers or raw text.
- Navigation: delivery workbooks start with `总览`. It explains source versus analysis layers, exposes direct tab links, carries the visual-system version, and shows the current review state as `待人工视觉复核`.
- Traceability: `_视觉规范` is a hidden, versioned reference sheet. It makes the visual rules auditable without polluting the reader-facing tabs.

## Cloud component brief / Feishu document language

The publishable presentation artifact is one native Feishu Docx created directly in the cloud. The matching T2 `产出文件` attachment is the sole source-and-pivot workbook. Do not create a paired native Markdown file, online Sheet URL or second pivot artifact. The component contract is authoritative in `cloud-delivery-components.md`.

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

```powershell
python -X utf8 skills/market-data-foundry/scripts/market_profile.py review-visual `
  --manifest outputs/final-market-analysis.visual-review.json `
  --reviewer "审阅人" --approval-id "VR-20260801-01" --notes "100% 缩放与飞书导入预览通过"
```

Changing either artifact after approval invalidates the gate. Regenerate, render, and review again; do not copy a prior approval ID to a materially different delivery.
