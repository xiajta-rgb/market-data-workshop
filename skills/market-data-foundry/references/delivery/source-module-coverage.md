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
| `core/fieldMatcher.js` / `yearDetector.js` | 年份和旺季字段语义、全年/同期区别 | `inline_period_profile`、运行清单 |
| `core/dataMerger.js` / `dataAdapter.js` | ASIN 字段与关联完整性作为输入约束 | 用户先在 Excel 等工具中完成合并；Skill 只校验一张已合并明细表，不再执行自动 join/append |
| `report/salesCalculator.js` | 春夏、秋冬、任意 1–4 月旺季；跨年旺季；旺季月均与全年总量 | `seasonal_periods`、`inline_period_profile` |
| `report/pivotTableGenerator.js` / `crossPivotGenerator.js` | 1–3 维透视、商品款数、销量、销售额、成交均价、同比、价格段、排序 | `pivot`、`add_derived_metrics` |
| `analysis/marketMetrics.js` | CR3/5/10、HHI、Top N、价格段、异常值/价格关系的解释边界 | `concentration`、`contracts/market-metrics-glossary.md`、`report` |
| `analysis/pivotAnalyzer.js` / `analysisReportGenerator.js` | 概览、Top N、集中度、结构化洞察、限制说明 | `report` 与飞书组件化简报 |
| `report/fullReportGenerator_v2.js` / `reportAnalyzers.js` | 全面报告的“概览—价格段—维度—组合—异常”结构 | `pivot` 证据包 + `report`；不复制浏览器仪表盘 HTML |
| `core/dataSourceManager.js` / `thirdPartyAdapters.js` | 外部销量/销售额/广告源的字段与粒度声明 | 作为用户预合并输入的字段血缘约束；不携带项目私有 `/api/sales`、`/api/revenue`、`/api/ads` 路由 |
| `operations/export.js` / `vbaCodeGenerator.js` | Excel 交付、数据条可视化、可刷新透视优先 | `workbook`；T2 的单个源数据与透视分析附件为正本 |
| `operations/pivotConfig.js` | 旺季、价格段、行维度、交叉维度由用户配置 | 自然语言请求先确认周期与维度，再由内部规划器显式绑定 |
| 本项目浏览器缓存/云上传 UI | 不作为可移植业务逻辑保留 | 用 `run_manifest.json`、Base T1/T2、单个产出附件与云文档链接替代 |

## 不可丢失的迁移原则

1. 业务算法可迁移，项目私有 URL、DOM、localStorage 和页面状态不可作为独立 Skill 依赖。
2. 项目中的“猜测式便利行为”必须转成显式输入或阻断：工作表、连接键、旺季月份、价格段、透视维度。
3. 期间数据完整性优先于无提示产出：重复月份表头、空/重复 ASIN 必须阻断；用户预合并表中的期间字段必须保留原始列名与来源，期间识别结果写入 `period_profile_report.json`，不再生成独立历史覆盖报告。
4. 报告与 AI 只消费证据包；AI 不重算、不改写原始数据、不把描述性 CR/HHI 或价格关系包装为因果结论。
