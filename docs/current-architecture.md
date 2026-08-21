# Market Data Foundry 当前项目架构

> 本文是当前工作区的架构基线，面向后续 Git 发布、协作开发和问题定位。生成报告时以代码和契约为准，本文不替代字段口径或交付校验。

## 1. 项目定位

Market Data Foundry 将用户提供的已整理市场明细转为可复核的市场透视、证据包、洞察和 HTML 报告。系统把“事实计算”和“洞察表达”分开：

```text
源表 / 历史产品
  → 字段与统计期识别
  → 期间、指标、透视计算
  → 同源组合证据与知识关系
  → AI / 规则洞察（失败则证据优先）
  → HTML Tab 报告
  → 交付审计、回归和发布
```

透视字段、指标公式、统计期、证据 ID 和 HTML 槽位属于固定事实层；洞察结论和商品定义属于可演化层，必须受证据边界、事实一致性和缺失输入门禁约束。

## 2. 当前目录职责

| 层 | 目录 / 入口 | 责任 |
|---|---|---|
| 业务入口 | `scripts/build_market_history_html.py` | 工装短裤等市场历史报告的唯一 HTML 生成入口；组装输入、运行分析、准备内嵌图片并写出报告。 |
| 分析编排 | `scripts/market_history_analysis.py` | 当前类目报告的事实装配、竞品/我司模块、第三方品牌布局、洞察卡片和 renderer payload。 |
| 分析子模块 | `scripts/market_history_market.py`、`market_history_owned.py`、`market_history_evidence.py`、`market_history_opportunity.py`、`market_history_common.py`、`market_history_naming.py` | 期间识别、透视聚合、历史产品映射、证据包、机会卡、指标格式化和命名。 |
| HTML 片段 | `scripts/market_history_html_sections.py` | 表格、热力图、结论卡、明细结构和商品定义片段；不负责页面壳层。 |
| 页面壳层 | `skills/market-data-foundry/scripts/core/market_history_html_renderer.py` | 固定 HTML profile、5 个 Tab、槽位顺序、资源内联/打包和页面事件脚本。 |
| 固定契约 | `skills/market-data-foundry/scripts/core/` | 字段注册、属性 schema、期间 schema、透视 schema、HTML schema、事实包和洞察知识结构。 |
| 洞察治理 | `config/insight-policy.json`、`config/insight-template-registry.json`、`config/relationship-rule-registry.json`、`config/business-pattern-registry.json` | AI 洞察的策略、模板、关系规则和商业模式候选；AI 不可用时不能静默生成确定性机会。 |
| Skill 契约 | `skills/market-data-foundry/SKILL.md`、`skills/market-data-foundry/references/` | 工作流、指标口径、证据边界、交付结构和版本记录。 |
| 交付审计 | `skills/market-data-foundry/scripts/validate_*.py`、`scripts/governance/` | HTML、数据、洞察、知识资产、变更面和发布前门禁。 |
| 回归测试 | `skills/market-data-foundry/scripts/tests/` | 期间、图片、透视、Tab、洞察、变更注册和决策质量的自动回归。 |
| 研究沉淀 | `docs/insight-research-framework.md`、`docs/knowledge/`、`memory/`、`expert_interview_*.xml` | 研究访谈、指标解释、经验采纳和知识回流；不直接替代事实契约。 |
| 样本与配置 | `fixtures/`、`config/` | 回归样本、类目配置、洞察策略和规则注册。 |
| 可选能力 Skill | `skills/product-element-decomposition/`、`skills/profit-calculator/` | 产品元素拆解与利润测算扩展；属于可选能力包，不改变 Market Data Foundry 的基础事实层。 |

## 3. HTML 报告阅读架构

当前产品定义 HTML 使用 `MDF-HTML-PRODUCT-DEFINITION-V1`，包含 5 个页内 Tab：

1. **项目总览**：立项背景、分析意义、目标和按拆解维度分组的代表图。
2. **竞品市场透视**：周期、趋势、小类目、属性、品牌、上架年份 × 面料、价格带。
3. **第三方品牌布局**：Buybox 第三方卖家 Top 品牌的布局洞察、经营透视、品牌 × 面料热力图和按上架时间排列的产品卡。
4. **我司历史产品**：历史品类、研发组别、面料、上架布局和历史代表款。
5. **洞察与商品定义**：证据链、推理链、决策信号和多张商品定义卡。

每个事实模块通过 `MDF-MODULE:<module_id>:START/END` 固定槽位输出。Tab 只改变阅读状态，不改变事实包、统计口径和明细弹窗。

## 4. 工装短裤当前生成链

```text
C:\Users\xmls\Desktop\工装短裤 (2) - 副本.xlsx
  → outputs/mdf-workwear-shorts-20260819/工装短裤-market-source.csv
  → delivery-data.json / history-products.json / product-layout-summary.json
  → report/insights.json + report/insight-evidence.json
  → scripts/build_market_history_html.py
  → report/shorts-market-analysis.html
  → audit/*-delivery-manifest.json + run-context.json
```

当前 HTML 报告链接由 `outputs/latest-run.json` 指向；`outputs/` 只作为本地产物目录，不应提交到 Git。

## 5. 质量门禁

发布前至少执行：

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

AI 洞察还需通过 `scripts/governance/validate_insight_depth.py`、`validate_insight_evidence.py` 和 `validate_insight_alignment.py`。任何一项失败时，只能交付证据层，不能把候选事实改写成确定性商品机会。

## 6. Git 发布边界

### 建议纳入首个架构发布

- `README.md` 与 `docs/current-architecture.md`
- `scripts/build_market_history_html.py`、`scripts/market_history_*.py`
- `skills/market-data-foundry/SKILL.md`
- `skills/market-data-foundry/assets/`、`references/`、`scripts/core/`、`scripts/analysis/`、`scripts/delivery/`、`scripts/governance/`、`scripts/tests/`、`scripts/tools/`
- `config/`、`fixtures/`、`docs/knowledge/`、`docs/insight-research-framework.md`
- `.env.example`、`.gitignore`、必要的根目录访谈/范围 XML

### 默认不纳入

- `.env`、任何 API key、原始 Excel/CSV（`fixtures/` 之外）
- `outputs/`、`tmp/`、`__pycache__/`、本地审计产物
- `.lark-doc/`、`.lark-slides/`、本地抓取缓存和临时下载
- 尚未确认是否属于本项目的旧版删除文件或其他工作流资产

当前工作区存在大批旧版文件删除和新版文件新增，不能使用无差别 `git add .`。应先确定这次发布是“完整架构迁移”还是“仅发布工装短裤与 HTML 架构增量”，再按清单分批提交。

## 7. 推荐提交拆分

1. `docs: document current market-data-foundry architecture`
2. `refactor: publish governed market-data skill and analysis runtime`
3. `feat: add workwear shorts html report pipeline`
4. `test: add cross-layer governance and html regression gates`

每个提交完成后分别运行对应校验，再合并到发布分支；不要把临时输出、密钥和未确认的历史删除混入同一提交。
