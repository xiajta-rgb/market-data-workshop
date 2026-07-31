# Pivot and market-analysis contract

## Measures

The core measures are units (`销量`), revenue (`销售额`), style/product count, weighted average transaction price (`销售额 / 销量`), YoY (`(current - previous) / previous`), CR3/CR5/CR10, and HHI. Always name the supplied source column and period. A zero denominator yields `unknown`, not 100% growth.

## Seasonality

Use a named season with explicit months. Spring/summer defaults to 06–08; autumn/winter defaults to 11–12 plus next January. Do not compare partial years with full years unless the report labels that choice. Existing source columns already labelled with seasonal or annual calculations are treated as supplied snapshots, not recalculated evidence.

## Dimensions

Allow one to three dimensions. Typical paths are brand, category, style/property, launch year, and price band. Exclude IDs, image URLs, detail URLs, sales fields, and raw price fields from categorical row dimensions unless the user explicitly requests them. Price bands require declared min/max/step.

## Interpretation boundary

CR/HHI measure concentration; price-sales regression/correlation is descriptive only. Do not assert demand drivers, market size beyond coverage, unique buyers, or causal elasticity from a category sample.
