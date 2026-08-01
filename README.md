# Market Data Foundry

一个可分享的市场类目数据工作流：读取外置 Excel/CSV、执行受治理的合并与透视、生成可追溯的取数问答证据包，并将类目分析台账发布到飞书多维表。

核心事实粒度是 **类目 + 研发组别 + 分析批次**。原始明细文件留在云盘；飞书只保存索引、数据血缘与汇总快照。

## 快速使用

```powershell
python -X utf8 skills/market-data-foundry/scripts/market_data.py merge "data/products.xlsx::产品历史" data/sales.csv --key ASIN --output outputs/merged.csv
python -X utf8 skills/market-data-foundry/scripts/market_data.py pivot outputs/merged.csv --rows 品牌,类目 --metrics 销量,销售额 --output-dir outputs/pivot
python -X utf8 skills/market-data-foundry/scripts/market_data.py ask outputs/pivot/analysis_summary.json --question "销量前5的品牌是什么？"
python -X utf8 skills/market-data-foundry/scripts/market_data.py feishu --summary outputs/pivot/analysis_summary.json --category-id CAT-001 --category-name "示例类目" --rd-group "研发一组" --batch-no B001 --year 2026 --workbook-file outputs/market-analysis.xlsx --online-workbook-url "https://example.feishu.cn/sheets/xxx" --report-url "https://example.com/report" --output deployments/publish-plan.json
```

Amazon 历史数据使用专用适配器。旺季模式必须先确定 1–4 个自然月；近30天/近一月模式不产生两年历史字段。

```powershell
python -X utf8 skills/market-data-foundry/scripts/market_profile.py merge --market "data/competitor.xlsx::Last30" --analysis-mode seasonal --peak-months 5,6,7 --history-sales "data/history.xlsx::产品历史月销量" --history-revenue "data/history.xlsx::历史月销售额" --output outputs/merged.xlsx
python -X utf8 skills/market-data-foundry/scripts/market_profile.py pivot "outputs/merged.xlsx::合并明细" --rows auto --output-dir outputs/pivots
python -X utf8 skills/market-data-foundry/scripts/market_profile.py pivot "outputs/merged.xlsx::合并明细" --rows "品牌,Material,Price Band" --price-band 0,200,5 --output-dir outputs/professional-pivot
python -X utf8 skills/market-data-foundry/scripts/market_profile.py report --summary outputs/professional-pivot/analysis_summary.json --output outputs/market-insight.md
python -X utf8 skills/market-data-foundry/scripts/market_profile.py workbook --merged "outputs/merged.xlsx::合并明细" --pivots outputs/pivots/pivot_01.csv --output outputs/final-market-analysis.xlsx
```

跨年旺季按输入顺序锚定：`--peak-months 11,12,1` 的 `2025 年旺季` 为 2025-11、2025-12、2026-01。可用的 1–3 维透视包括品牌、任意人工属性和显式价格段；证据包包含款数、销量、销售额、成交均价、同比、CR 与 HHI，供 `/ask` 只读取数问答。

其中 CR3/CR5/CR10 为前 3/5/10 个品牌的指标份额，HHI 为品牌份额平方和 × 10,000；必须按单一品牌维度计算。完整中文公式、统计对象与解读边界见 `market-metrics-glossary.md`。

在 Codex 对话中使用 `$market-data-foundry`，或直接输入 `/merge`、`/pivot`、`/ask`、`/feishu` 以触发相同工作流。

## 目录

- `skills/market-data-foundry/`：可安装的 Codex Skill。
- `agents/`：四个协作角色的职责与升级边界。
- `memory/`：不含业务数据的长期运行记忆、学习记录格式与不变量。
- `deployments/`：本机飞书部署回执，默认不提交。

## 发布原则

- 不把原始类目明细、个人资料、访问令牌或飞书资源 ID 提交到仓库。
- 只根据实际输入与生成的证据包回答；没有指标或匹配结果时明确返回 unknown。
- 合并键重复、零匹配、字段歧义默认阻断，而不是静默回退到行号匹配。
- 报告以“原生透视工作簿 + 文档内嵌数据条展示快照”交付；嵌入副本若失去透视数据源，必须保留可刷新的工作簿链接并禁止交付 `#REF!`。
