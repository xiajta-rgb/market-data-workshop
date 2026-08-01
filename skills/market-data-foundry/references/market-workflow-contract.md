# Amazon market merge and pivot contract

## Ask before calculating history

If the request says **近30天** or **近一月**, run `market_profile.py merge --analysis-mode current`. Do not create two-year fields.

Otherwise ask: “按全年分析，还是按旺季分析？旺季请给出 1–4 个自然月，例如 5,6,7。” Do not infer months from the category name.

- `seasonal`: require 1–4 distinct months, in the business order supplied by the user. Select the latest two season-anchor years that contain every selected month in both history sheets. A descending month means cross-year: `11,12,1` for anchor `2025` uses 2025-11, 2025-12, 2026-01. Generate `YYYY年旺季(MM-...)月均销量` and `YYYY年旺季(MM-...)月均销售额($)`.
- `full`: select the latest two years that each contain January–December in both history sheets. Generate `YYYY年01-12月总销量` and `YYYY年01-12月总销售额($)`.

## Strict merge fields

Use ASIN only. Reject empty or duplicate ASIN values and never fall back to row position.

Keep exactly: `ASIN`, `详细参数`, `品牌`, `商品标题`, `商品详情页链接`, `商品主图`, `风格场景`, `父ASIN`, `大类目`, `大类BSR`, `小类目`, `小类BSR`, `月销量`, `月销售额($)`, `价格($)`, `评分数`, `评分`, `上架时间`, `卖家所属地`.

The alias library normalizes common Chinese and English labels. Every remaining non-core, non-metric column is treated as a user-maintained attribute, including 面料/Material、设计/Design、版型/Fit、风格/Style、场景/Scene、颜色/Color and 图案/Pattern. Empty, Unnamed, date-month, and calculated metric columns are excluded.

## Pivot and final workbook

Run `pivot --rows auto` only if a user-maintained attribute exists. It automatically selects semantic product attributes (such as material/design/fit/style), but never identifiers, links, seller/advertising/fulfilment fields or operational metadata. Those retained fields need an explicit `--rows` decision. Auto mode produces one pivot per eligible attribute and sums `月销量` plus `月销售额($)` by default. For a fixed professional view, pass one to three dimensions with `--rows`; use the derived `价格段` dimension only with a declared `--price-band min,max,step`. Each pivot includes 商品款数, valid average transaction price, safe year-over-year (zero baseline stays blank), CR3/CR5/CR10/HHI evidence, and source hash. Display English abbreviations with Chinese meaning, e.g. `Material（面料）`, `Design（设计点）`, `BSR（类目排名）`, `GMV（销售额）`.

Build one XLSX/XLSM snapshot with `workbook`; attach it once to T2, import it into Feishu Sheets, create native pivots there, and store the Sheet URL in T2 `在线工作簿`. CSV and JSON remain local evidence only.
