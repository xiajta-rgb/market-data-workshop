# 现有市场数据分析模块审计

审计对象：`amazon_crawl/frontend/market-analysis` 与 `backend/api`。结论基于代码读取，不把界面文案当作能力证明。

## 1. 表格读取与字段识别

| 现有实现 | 已实现行为 | 可复用到新 Skill | 风险与修正 |
|---|---|---|---|
| `modules/core/dataParser.js` | 用 SheetJS 读取 ArrayBuffer；依次尝试 GBK codepage、base64、默认解析；检测乱码后回退后端接口。 | 文件适配器、空表/乱码保护、原始表头保留。 | 产品/款式文件默认只读第一个工作表；`parseProductFile()` 传入的 `keepFields` 在 `_parseProductFrontend()` 中未实际过滤。新体系要求显式指定工作表和字段映射。 |
| `parseSalesRevenueFile()` | 历史实现依据前两个 Sheet 名中的“销量/sales”“销售/revenue/收入”猜测销量和销售额。 | 双表模板识别仅作为历史参考。 | 当前 Skill 要求用户先将字段整理进一张明细表，不再提供 `/merge` 自动合并入口。 |
| `parseFieldsFile()` | 清理 `Unnamed`、空字段；简约版分离月销量/销售额；把已计算字段抽离成销量/销售额快照。 | 表头清洗、计算字段抽取、年份探测。 | 规则依赖中文列名和正则，抽取失败会静默把旧格式当普通字段。新系统把映射、版本和输出指纹写入 manifest。 |
| `fieldConfig.js`、`fieldMatcher.js`、`yearDetector.js` | 识别品牌、价格、类目、日期、销售字段；根据表头年份推测同比年。 | 作为默认别名词典和“需要确认”的提示。 | 模式命中不是数据契约；`上架年份` 别名包含“年费”，可能误分。新系统不把猜测字段直接作为计算输入。 |

## 2. 合并、清洗与计算

| 现有实现 | 已实现行为 | 审计结论 |
|---|---|---|
| `DataAdapter.mergeTableData()` | 历史实现按 `ASIN` 做左连接。 | 当前 Skill 不再执行自动合并；用户需先在 Excel 等工具中完成单表合并，Skill 只校验最终明细。 |
| `DataMerger.findAsinColumn()` | 历史实现曾在找不到 ASIN 时退回列序或 `ROW_n`。 | 该自动合并路径已移除；分析入口要求明确的 `ASIN` 字段，不做列序或行号回退。 |
| `DataPipeline` | 历史管道曾执行 `map → clean → merge → validate`。 | 当前流程改为“用户预合并 → 字段/指标校验 → 分析规划”，不在 Skill 内二次 join。 |
| `thirdPartyAdapters.js` / `DataSourceManager` | 历史实现会把外部源拉取后自动按 ASIN 合并。 | 当前不执行自动合并；外部源须由用户先整理进最终单表，并保留权限、日期粒度与血缘说明。 |

自动 `/merge` 路径已移除。当前分析入口只接受一张用户已合并的明细表；`ASIN` 缺失、指标缺失或工作表选择不明确时直接阻断。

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

1. `analysis-plan` 校验用户已合并的单表并生成来源证据；
2. `/pivot` 生成含来源 hash、维度、指标、排序和集中度的 `analysis_summary.json`；
3. `/ask` 只在该证据包内回答概览、Top N、集中度；无法支持的问题返回 `unknown`；
4. 若再接 LLM，LLM 只能调用这些只读工具，不可从问答回合写入 Feishu 或修改原始明细。

## 5. 对应的可分享 Agent/Skill 划分

| 可复用单元 | 新职责 | 触发命令 |
|---|---|---|
| Data Steward | 单表读取、字段映射、ASIN 完整性和血缘校验 | `analysis-plan` |
| Market Analyst | 旺季/同比口径、类目透视、集中度与价格段 | `/pivot` |
| Evidence QA | 证据包、受限取数问答、未知状态 | `/ask` |
| Feishu Publisher | T1/T2 台账、唯一 XLSX 附件、频次视图与读回 | `/feishu` |

四者统一打包为 `$market-data-foundry`，共享同一不变量：分析最小单元是 `category_id + rd_group + batch_no`。
