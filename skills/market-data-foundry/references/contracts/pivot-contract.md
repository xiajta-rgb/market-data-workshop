<!-- 适用场景：创建市场结构、品牌、属性、价格段或交叉透视时读取。 -->
<!-- 前置条件：用户提供的明细表通过键、期间和字段契约校验。 -->
<!-- 阻断条件：用替代维度静默填充品牌/价格段，或透视粒度与指标不一致。 -->
<!-- 输出物：透视表、汇总指标、分组粒度和可回溯计算结果。 -->
# Pivot and market-analysis contract

## Measures

The core measures are units (`销量`), revenue (`销售额`), style/product count, per-style units (`销量 / 商品款数`), weighted average transaction price (`销售额 / 销量`), YoY (`(current - previous) / previous`), CR3/CR5/CR10, and HHI. Always name the supplied source column and period. A zero denominator yields `unknown`, not 100% growth.

For `seasonal_full` input, every pivot must include both years of: 旺季月均销量、旺季月均销售额、全年总销量、全年总销售额; then compute the corresponding 旺季销量同比、旺季销售额同比、全年销量同比、全年销售额同比, and each period's 款均销量 and 加权均价. Pair YoY only within the same period family—never compare a seasonal value with a full-year value.

## Seasonality

Use a named season with explicit months supplied by the user. Do not default spring/summer or autumn/winter months from a label. Do not compare partial years with full years unless the report labels that choice. Existing source columns already labelled with seasonal or annual calculations are treated as supplied snapshots, not recalculated evidence.

## Dimensions

Allow one to three dimensions. Typical paths are brand, category, style/property, launch year, and price band. Exclude IDs, image URLs, detail URLs, sales fields, and raw price fields from categorical row dimensions unless the user explicitly requests them. Price bands require declared min/max/step.

## Interpretation boundary

CR/HHI measure concentration; price-sales regression/correlation is descriptive only. Do not assert demand drivers, market size beyond coverage, unique buyers, or causal elasticity from a category sample.
