# Market Data Foundry

一个可分享的市场类目数据工作流：读取外置 Excel/CSV、执行受治理的合并与透视、生成可追溯的取数问答证据包，并将类目分析台账发布到飞书多维表。

核心事实粒度是 **类目 + 研发组别 + 分析批次**。原始明细文件留在云盘；飞书只保存索引、数据血缘与汇总快照。

## 快速使用

```powershell
python -X utf8 skills/market-data-foundry/scripts/market_data.py merge data/products.csv data/sales.csv --key ASIN --output outputs/merged.csv
python -X utf8 skills/market-data-foundry/scripts/market_data.py pivot outputs/merged.csv --rows 品牌,类目 --metrics 销量,销售额 --output-dir outputs/pivot
python -X utf8 skills/market-data-foundry/scripts/market_data.py ask outputs/pivot/analysis_summary.json --question "销量前5的品牌是什么？"
python -X utf8 skills/market-data-foundry/scripts/market_data.py feishu --summary outputs/pivot/analysis_summary.json --category-id CAT-001 --category-name "示例类目" --rd-group "研发一组" --batch-no B001 --year 2026 --detail-url "https://example.com/detail.xlsx" --output deployments/publish-plan.json
```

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
