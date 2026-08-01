# 现有市场数据分析模块审计

审计对象：`amazon_crawl/frontend/market-analysis` 与 `backend/api`。结论基于代码读取，不把界面文案当作能力证明。

## 1. 表格读取与字段识别

| 现有实现 | 已实现行为 | 可复用到新 Skill | 风险与修正 |
|---|---|---|---|
| `modules/core/dataParser.js` | 用 SheetJS 读取 ArrayBuffer；依次尝试 GBK codepage、base64、默认解析；检测乱码后回退后端接口。 | 文件适配器、空表/乱码保护、原始表头保留。 | 产品/款式文件默认只读第一个工作表；`parseProductFile()` 传入的 `keepFields` 在 `_parseProductFrontend()` 中未实际过滤。新体系要求显式指定工作表和字段映射。 |
| `parseSalesRevenueFile()` | 依据前两个 Sheet 名中的“销量/sales”“销售/revenue/收入”猜测销量和销售额；未命中则按顺序分配。 | 双表模板识别可作为低置信度建议。 | 同名关键字“销售”容易先命中销量规则；顺序回退不应成为生产口径。新 `/merge` 需要显式键、列和匹配报告。 |
| `parseFieldsFile()` | 清理 `Unnamed`、空字段；简约版分离月销量/销售额；把已计算字段抽离成销量/销售额快照。 | 表头清洗、计算字段抽取、年份探测。 | 规则依赖中文列名和正则，抽取失败会静默把旧格式当普通字段。新系统把映射、版本和输出指纹写入 manifest。 |
| `fieldConfig.js`、`fieldMatcher.js`、`yearDetector.js` | 识别品牌、价格、类目、日期、销售字段；根据表头年份推测同比年。 | 作为默认别名词典和“需要确认”的提示。 | 模式命中不是数据契约；`上架年份` 别名包含“年费”，可能误分。新系统不把猜测字段直接作为计算输入。 |

## 2. 合并、清洗与计算

| 现有实现 | 已实现行为 | 审计结论 |
|---|---|---|
| `DataAdapter.mergeTableData()` | 按 `ASIN` 做左连接，二表同名列改成 `(2)`；用 Map 保存二表行。 | Map 会让重复 ASIN 变成最后一行覆盖，且缺少匹配率、未匹配样本和重复报告。 |
| `DataMerger.findAsinColumn()` | 找不到 ASIN 时退回第二列或第一列；`createDataMap()` 对空 ASIN 生成 `ROW_n`。 | 方便 UI 演示，但不适合可审计合并：行号并非关系键。 |
| `DataPipeline` | `map → clean → merge → validate`，对价格、排名、评分、日期清洗；发现重复 ASIN 只写 warning。 | 管道顺序是可复用思想；生产策略应将重复键、零匹配、错误字段提升为阻断。 |
| `thirdPartyAdapters.js` / `DataSourceManager` | 从 `/api/sales`、`/api/revenue`、`/api/ads` 拉取后转成二维表并自动按 ASIN 合并。 | 是第三方数据适配层，不是智能 Agent；需配置数据源权限、日期粒度与血缘。 |

新 `/merge` 保留左连接与字段冲突保留，同时改变三个关键默认值：显式 key、重复/空 key 失败、零匹配失败，并生成 `merge_report.json` 与 `run_manifest.json`。

## 3. 专业市场类目透视与指标

| 现有实现 | 已实现行为 | 保留/调整 |
|---|---|---|
| `salesCalculator.js` | 支持春夏 06–08 与秋冬 11–12+次年01；自动识别日期表头，计算旺季月均及完整年/同期年总量。 | 季节定义与“完整年 vs 同期”是有效业务概念；新 Skill 要求把月份、跨年规则和比较口径写入 manifest。 |
| `pivotTableGenerator.js` | 单字段、价格段、二/三字段交叉透视；汇总款数、销量、销售额、均价、同比，并保留产品和图片数组。 | 透视维度和指标集合可复用。三字段价格段固定为 0–100/步长5，需改为命令参数；全零旧值下把增长写成100%也必须改为 `unknown`。 |
| `crossPivotGenerator.js` | 以字段值组合分组，按销量或年总销量排序。 | 新 `/pivot` 限制为 1–3 维，输出 CSV + JSON evidence pack；原模块的 UI 图片列表不作为分析事实。 |
| `pivotAnalyzer.js` / `marketMetrics.js` | 计算分布、偏度、Top N、CR3/5/10、HHI、价格弹性、异常点。 | CR/HHI 可作为描述性指标。横截面“价格弹性”并不能证明因果，不应直接转成进入或定价结论。 |

## 4. Agent 取数问答：当前状态与目标架构

现有市场分析目录及后端路由没有 LLM、Agent、聊天、问答或自然语言查询 API。可见接口仅包括本地数据记录、`/api/sales`、`/api/revenue`、`/api/ads`、Excel 解析与竞品研究记录。因此“已连接 Agent 问答”是**未实现**，不能以现有 UI 的 `prompt()` 或 HTTP 数据源代替。

新仓库把它拆成独立的 Evidence QA Agent：

1. `/merge` 生成连接证据与匹配覆盖率；
2. `/pivot` 生成含来源 hash、维度、指标、排序和集中度的 `analysis_summary.json`；
3. `/ask` 只在该证据包内回答概览、Top N、集中度；无法支持的问题返回 `unknown`；
4. 若再接 LLM，LLM 只能调用这些只读工具，不可从问答回合写入 Feishu 或修改原始明细。

## 5. 对应的可分享 Agent/Skill 划分

| 可复用单元 | 新职责 | 触发命令 |
|---|---|---|
| Data Steward | 数据源读取、字段映射、键选择、合并和血缘 | `/merge` |
| Market Analyst | 旺季/同比口径、类目透视、集中度与价格段 | `/pivot` |
| Evidence QA | 证据包、受限取数问答、未知状态 | `/ask` |
| Feishu Publisher | T1/T2 台账、唯一 XLSX 附件、频次视图与读回 | `/feishu` |

四者统一打包为 `$market-data-foundry`，共享同一不变量：分析最小单元是 `category_id + rd_group + batch_no`。
