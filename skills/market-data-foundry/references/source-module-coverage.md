<!-- 适用场景：核对原项目市场分析模块已迁移的业务语义和未迁移边界时读取。 -->
<!-- 前置条件：需要评估源模块与独立 Skill 的行为 parity。 -->
<!-- 阻断条件：把项目私有 URL、DOM、localStorage 或页面状态当作独立 Skill 依赖。 -->
<!-- 输出物：模块覆盖清单、可复用语义和迁移风险。 -->
# 本项目市场分析模块吸收清单

源模块：`amazon_crawl/frontend/market-analysis`。本清单定义独立 Skill 必须保持的业务语义；界面状态、浏览器缓存和本项目私有 API 不作为独立运行时依赖。

| 项目模块 | 已吸收的独立能力 | 独立实现位置 |
|---|---|---|
| `core/dataParser.js` | XLSX/CSV/TSV、UTF-8/GBK、工作表选择、历史表表头行识别、销量/销售额分表 | `market_profile.py read_table` |
| `core/dataPipeline.js` | 价格、BSR、评分数、评分、上架时间、月销量、月销售额的稳定清洗 | `normalized_value` |
| `config/fieldConfig.js` | 核心字段、别名、销量字段排除、款式/面料/设计/版型/裤长/工艺/门襟/口袋属性分类 | `CORE_FIELDS`、`ALIASES`、`ATTRIBUTE_TERMS` |
| `core/fieldMatcher.js` / `yearDetector.js` | 年份和旺季字段语义、全年/同期区别 | `period_columns`、`calculated_labels`、运行清单 |
| `core/dataMerger.js` / `dataAdapter.js` | ASIN 连接、主表保留、重复键和匹配覆盖控制 | `merge`；取消项目中的列序与 `ROW_n` 回退 |
| `report/salesCalculator.js` | 春夏、秋冬、任意 1–4 月旺季；跨年旺季；旺季月均与全年总量 | `seasonal_periods`、`period_columns` |
| `report/pivotTableGenerator.js` / `crossPivotGenerator.js` | 1–3 维透视、商品款数、销量、销售额、成交均价、同比、价格段、排序 | `pivot`、`add_derived_metrics` |
| `analysis/marketMetrics.js` | CR3/5/10、HHI、Top N、价格段、异常值/价格关系的解释边界 | `concentration`、`market-metrics-glossary.md`、`report` |
| `analysis/pivotAnalyzer.js` / `analysisReportGenerator.js` | 概览、Top N、集中度、结构化洞察、限制说明 | `report` 与飞书组件化简报 |
| `report/fullReportGenerator_v2.js` / `reportAnalyzers.js` | 全面报告的“概览—价格段—维度—组合—异常”结构 | `pivot` 证据包 + `report`；不复制浏览器仪表盘 HTML |
| `core/dataSourceManager.js` / `thirdPartyAdapters.js` | 外部销量/销售额/广告源的“适配—声明粒度—按 ASIN 合并”模式 | 作为输入表适配约束；不携带项目私有 `/api/sales`、`/api/revenue`、`/api/ads` 路由 |
| `operations/export.js` / `vbaCodeGenerator.js` | Excel 交付、数据条可视化、可刷新透视优先 | `workbook`；T2 的单个源数据与透视分析附件为正本 |
| `operations/pivotConfig.js` | 旺季、价格段、行维度、交叉维度由用户配置 | `/merge` 先问周期，`/pivot --rows`、`--price-band` 显式声明 |
| 本项目浏览器缓存/云上传 UI | 不作为可移植业务逻辑保留 | 用 `run_manifest.json`、Base T1/T2、单个产出附件与云文档链接替代 |

## 不可丢失的迁移原则

1. 业务算法可迁移，项目私有 URL、DOM、localStorage 和页面状态不可作为独立 Skill 依赖。
2. 项目中的“猜测式便利行为”必须转成显式输入或阻断：工作表、连接键、旺季月份、价格段、透视维度。
3. 历史数据完整性优先于无提示产出：重复月份表头、空/重复 ASIN 必须阻断；为保持项目原口径，历史空月按 0 计算，但必须在 `history_coverage` 中披露缺失样本数、样本和该口径。
4. 报告与 AI 只消费证据包；AI 不重算、不改写原始数据、不把描述性 CR/HHI 或价格关系包装为因果结论。
