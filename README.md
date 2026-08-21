# Market Data Foundry

Market Data Foundry 是一个受治理的市场数据分析与产品企划洞察 Skill。它把已整理的竞品/历史产品明细转为可复核的统计事实、同源证据、洞察和报告，不替代企划对最终开款的确认。

当前架构和 Git 发布边界见 [`docs/current-architecture.md`](docs/current-architecture.md)。

## 分析主线

```text
已合并源表
  → 字段与统计期识别
  → 透视指标计算
  → 同源组合证据包
  → AI / 规则洞察
  → HTML Tab 报告
  → 交付审计与回归校验
```

事实层固定维护字段、指标公式、统计期、透视维度、事实 ID 和 HTML 槽位；洞察层只在证据边界内形成规律解释和商品定义，AI 失败或证据校验失败时回退为证据报告，不静默补写确定性结论。

## 当前 HTML 报告

工装短裤报告使用唯一入口：

```powershell
python -X utf8 scripts/build_market_history_html.py `
  --market-delivery outputs/mdf-workwear-shorts-20260819/delivery-data.json `
  --market-source outputs/mdf-workwear-shorts-20260819/工装短裤-market-source.csv `
  --history outputs/mdf-workwear-shorts-20260819/history-products.json `
  --layout-summary outputs/mdf-workwear-shorts-20260819/product-layout-summary.json `
  --history-category-contains 短裤 `
  --title "工装短裤｜元素拆解与近两年月度市场分析" `
  --output outputs/mdf-workwear-shorts-20260819/report/shorts-market-analysis.html `
  --insights outputs/mdf-workwear-shorts-20260819/report/insights.json `
  --insight-policy config/insight-policy.json `
  --asset-mode inline
```

HTML 使用 5 个页内 Tab：项目总览、竞品市场透视、第三方品牌布局、我司历史产品、洞察与商品定义。图片以内嵌 data URI 交付；Tab、明细弹窗和图片预览不改变事实口径。

## 目录速览

| 目录 | 职责 |
|---|---|
| `scripts/build_market_history_html.py` | HTML 报告唯一生成入口 |
| `scripts/market_history_*.py` | 期间、透视、证据、历史映射和机会卡分析 |
| `skills/market-data-foundry/scripts/core/` | 字段、期间、透视、事实、HTML schema 和 renderer |
| `skills/market-data-foundry/scripts/governance/` | 洞察、交付、知识和决策质量校验 |
| `skills/market-data-foundry/scripts/tests/` | 跨层回归测试 |
| `config/` | 洞察策略、模板、关系规则和商业模式注册 |
| `docs/` | 架构、研究框架和知识沉淀 |
| `fixtures/` | 可重复运行的测试样本 |
| `skills/product-element-decomposition/`、`skills/profit-calculator/` | 可选的元素拆解与利润测算能力包 |
| `outputs/` | 本地产物目录，不提交 Git |

## 发布前校验

```powershell
python -X utf8 -m py_compile scripts/market_history_analysis.py scripts/market_history_html_sections.py
python -X utf8 skills/market-data-foundry/scripts/tests/test_regressions.py
python -X utf8 skills/market-data-foundry/scripts/validate_governance.py --root .
python -X utf8 skills/market-data-foundry/scripts/validate_change_surface.py --json
python -X utf8 skills/market-data-foundry/scripts/validate_market_history_html.py `
  --html outputs/mdf-workwear-shorts-20260819/report/shorts-market-analysis.html `
  --market-source outputs/mdf-workwear-shorts-20260819/工装短裤-market-source.csv `
  --market-delivery outputs/mdf-workwear-shorts-20260819/delivery-data.json `
  --history outputs/mdf-workwear-shorts-20260819/history-products.json `
  --layout-summary outputs/mdf-workwear-shorts-20260819/product-layout-summary.json `
  --history-category-contains 短裤 `
  --output-dir outputs/mdf-workwear-shorts-20260819/audit `
  --artifact-name shorts-market-analysis.html `
  --analysis-facts outputs/mdf-workwear-shorts-20260819/report/analysis-facts.json
```

## Git 安全边界

默认不提交：`.env`、API key、`outputs/`、`tmp/`、原始 Excel/CSV、`__pycache__/`、本地云端缓存。当前工作区包含一批旧版删除和新版新增，发布时不要直接使用 `git add .`；应先按架构迁移、运行时、报告和测试分批审查提交。
