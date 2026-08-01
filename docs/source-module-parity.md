# 市场数据分析模块：Skill 行为对照

基准代码为 `amazon_crawl/frontend/market-analysis`。本表只记录已从代码验证的行为；界面文案和未实现的 Agent 能力不计入。

| 原模块 | 固化到 Skill 的模式 | 生产化调整 |
|---|---|---|
| `core/dataParser.js` | XLSX/CSV/TSV、GBK 兼容、表头清洗、销量/销售额双历史表 | 工作表必须通过 `workbook.xlsx::Sheet` 显式选择；不按前两张 Sheet 顺序猜测角色。 |
| `config/fieldConfig.js` | 固定字段、销量字段与“其余为款式/人工属性”的分类模型 | 19 个核心字段为严格输出契约；其余非空、非指标、非日期月列字段均保留为人工属性。自动透视只取产品语义属性，避免 SKU/链接/运营元数据污染分析。 |
| `core/dataMerger.js` / `dataAdapter.js` | ASIN 左连接、字段冲突处理、产品表为主表 | 禁止第二列/第一列/`ROW_n` 回退；空或重复 ASIN、零匹配为阻断并写匹配报告。 |
| `report/salesCalculator.js` | 旺季月均、全年总量、两年口径、跨年秋冬旺季 | 用户必须指定全年或 1–4 月旺季；`11,12,1` 按首月年份跨年计算；不以当前日期猜测季节。 |
| `report/pivotTableGenerator.js` / `crossPivotGenerator.js` | 单维、双维、三维透视；商品款数、销量、销售额、成交均价、价格段排序 | 透视维度限制 1–3；价格段必须显式 `min,max,step`；零基同比为未知而非 100%。 |
| `analysis/marketMetrics.js` / `pivotAnalyzer.js` | CR3/5/10、HHI、Top N、分布/价格与同比分析的证据边界 | 输出 source hash、run id、口径与限制；横截面价格-销量关系不得被解释为因果。 |
| `analysisReportGenerator.js` / `fullReportGenerator_v2.js` | 结构化透视、指标快照、洞察输入 | AI 只能基于 `analysis_summary.json` 生成文字洞察；不得从问答回合改写原始数据或飞书。 |
| `core/thirdPartyAdapters.js` / `dataSourceManager.js` | 外部销量、销售额、广告数据可作为适配源 | 适配器必须声明权限、站点、日期粒度与 ASIN；不把 HTTP 数据源误称为问答 Agent。 |

## 已验证的命令边界

- `/merge`：当前月模式不计算历史；历史模式写入 `merge_report.json`，其中包含季节锚点、月份、两年、字段和历史 ASIN 覆盖率。
- `/pivot`：自动模式仅跑人工属性；显式模式可跑 `品牌,Material,Price Band` 之类 1–3 维组合，并产生可被 `/ask` 读取的证据包。
- `/ask`：仅回答概览、Top N、集中度；缺少指标或维度时返回 `unknown`。
- `/feishu`：只发布两张 Base 表；每批次只保留一次包含源数据与透视分析的 XLSX/XLSM 附件，以及一篇飞书云文档链接。
