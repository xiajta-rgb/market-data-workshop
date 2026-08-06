<!-- 适用场景：执行亚马逊市场源表标准化、合并、期间计算和透视时读取。 -->
<!-- 前置条件：已确认源表、键、字段映射和统计期间。 -->
<!-- 阻断条件：重复键、隐式合并、期间口径不明或结果无法回溯。 -->
<!-- 输出物：标准化市场数据、透视结果和计算口径。 -->
# Amazon market merge and pivot contract

## Field-led period selection (highest priority)

Never assume a supplied table is “近12月”. Before calculation, inspect every field containing a year and a sales/revenue synonym. Match different source names by **measure + year + month**, not by a fixed column label.

- A complete 01–12 monthly set, or an explicit annual field such as `2025年全年销量` / `FY2025 Units`, is **全年**.
- A non-annual set of observed monthly fields is **旺季月度**; output only its actual month set, such as `旺季(06-07-08)月均销量`. One observed month remains a one-month seasonal observation.
- Calculate YoY only when both years share the same measure and identical month set. Never fill absent months or relabel a seasonal observation as annual.
- Use declared `seasonal` / `full` / `seasonal_full` only for separate historical month-column tables after their real field coverage has been profiled.

## Ask before calculating history

If the request says **近30天** or **近一月**, run `market_profile.py merge --analysis-mode current`. Do not create two-year fields.

Otherwise ask: “请给出旺季的 1–4 个自然月，例如 5,6,7；本次同时输出旺季与全年对比。” Do not infer months from the category name. Historical category analysis uses `seasonal_full` by default; use `seasonal` or `full` only when the user explicitly asks to limit the analysis to one period family.

- `seasonal`: require 1–4 distinct months, in the business order supplied by the user. Select the latest two season-anchor years that contain every selected month in both history sheets. A descending month means cross-year: `11,12,1` for anchor `2025` uses 2025-11, 2025-12, 2026-01. Generate `YYYY年旺季(MM-...)月均销量` and `YYYY年旺季(MM-...)月均销售额($)`.
- `full`: select the latest two years that each contain January–December in both history sheets. Generate `YYYY年01-12月总销量` and `YYYY年01-12月总销售额($)`.
- `seasonal_full`: require both gates above, then generate both field families in the same merged detail. Every pivot must retain: 商品款数、两年旺季月均销量/销售额、两年全年总销量/销售额、旺季销量同比、旺季销售额同比、全年销量同比、全年销售额同比、每个周期的款均销量（销量/商品款数）和加权均价（销售额/销量）。同比基线为 0 留空；任一所需月份缺失时不可把该比较写成完整数据。

## Strict merge fields

Use ASIN only. Reject empty or duplicate ASIN values and never fall back to row position.

Keep exactly: `ASIN`, `详细参数`, `品牌`, `商品标题`, `商品详情页链接`, `商品主图`, `风格场景`, `父ASIN`, `大类目`, `大类BSR`, `小类目`, `小类BSR`, `月销量`, `月销售额($)`, `价格($)`, `评分数`, `评分`, `上架时间`, `卖家所属地`.

The alias library normalizes common Chinese and English labels. Every remaining non-core, non-metric column is treated as a user-maintained attribute, including 面料/Material、设计/Design、版型/Fit、风格/Style、场景/Scene、颜色/Color and 图案/Pattern. Empty, Unnamed, date-month, and calculated metric columns are excluded.

## Pivot and final workbook

Run `pivot --rows auto` only if a user-maintained attribute exists. It automatically selects semantic product attributes (such as material/design/fit/style), but never identifiers, links, seller/advertising/fulfilment fields or operational metadata. Those retained fields need an explicit `--rows` decision. Auto mode produces one pivot per eligible attribute and sums the complete `seasonal_full` field family when present; never silently reduce it to current-month metrics. For a fixed professional view, pass one to three dimensions with `--rows`; use the derived `价格段` dimension only with a declared `--price-band min,max,step`. Each historical pivot includes 商品款数、旺季/全年销量和销售额、对应四项同比、旺季/全年款均销量和加权均价, plus CR3/CR5/CR10/HHI evidence and source hash. Display English abbreviations with Chinese meaning, e.g. `Material（面料）`, `Design（设计点）`, `BSR（类目排名）`, `GMV（销售额）`.

Build one XLSX/XLSM snapshot with `workbook`; it contains the source data and pivot analysis, and is attached once to T2 `产出文件`. Build exactly one editable Feishu online workbook from the same validated merged detail, including a metric overview and native pivots for the agreed business dimensions; save its link in T2 `在线工作簿`. CSV and JSON remain local processing evidence, not batch assets.

The final workbook uses `MDF-Workbook-1.0`: a `总览` navigation sheet, separate source and analysis tabs, typed number formats, frozen field rows, filters, bounded columns, semantic data bars, and a hidden `_视觉规范` reference. It writes an adjacent `.visual-review.json`; visual auto-checks, rendered inspection, and named human approval are required before a `待复核` Feishu plan. See `visual-design-system.md` for the non-negotiable visual rules.
