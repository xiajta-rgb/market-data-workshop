# Market Data Foundry

Market Data Foundry 是用于市场类目调研、竞品透视和我司老品布局分析的受治理 Skill。它将用户提供的 Excel/CSV 或产品表现数据整理为可回读的分析证据，并按固定的云端资产结构交付。

它回答的是“数据说明了什么、统计口径是什么、证据是否完整”，不直接替代后续选品系统对“是否纳入规划、立项、下单”的最终判断。

## 适用场景

- 合并竞品基础表、销量表、销售额表或历史月度表，并按 ASIN 校验匹配关系。
- 分析类目规模、销量、销售额、价格带、品牌集中度、属性结构、上架节奏。
- 处理全年数据、指定旺季数据，或仅有实际月份字段的季节性数据。
- 统计我司已布局产品的类目分布、同名款合并后的销量/销售额、最早上架时间与已确认的成功率。
- 将结果交付为一个飞书 Base、一个含源数据与透视的工作簿附件、一个原生 Feishu Docx。

## 交付物与边界

每个市场调研批次只保留三个云端资产：

| 资产 | 用途 | 不允许的替代物 |
|---|---|---|
| 一个 Feishu Base | 类目与批次索引、来源血缘、汇总快照、报告链接 | 把原始逐行明细写入 Base |
| 一个工作簿附件 | 合并明细、原始数据与可刷新的透视分析 | 第二个在线工作簿、第二份透视文件 |
| 一个原生 Feishu Docx | KPI 卡片、结论、证据表、产品布局表与解释边界 | Markdown 证据文档、原始数据堆砌、独立图片墙 |

本仓库中的 README、契约和测试样本是 Skill 使用说明与工程资产，不属于任一市场调研批次的第四项交付物。

## 使用前必须确认

### 1. 数据源与对象

- 每张输入表必须明确工作表；多工作表文件使用 `workbook.xlsx::Sheet Name`。
- 竞品合并只使用 ASIN；空 ASIN、重复 ASIN、无法确认的连接关系会阻断，而不会按行号猜测。
- 我司产品布局默认按完全相同的 `品名` 合并；如业务已有款号或 Style ID，应优先使用业务确认的合并键。
- 类目只使用本次输入源中真实存在的字段和值。源表为空时，标记为未归类，不从类目主表或模型推断补齐。

### 2. 销量与销售额统计期

任何包含销量或销售额的透视前，必须先确认统计期：

| 场景 | 处理方式 |
|---|---|
| 当前快照，如近 30 天/近一月 | 使用源表当期字段；不生成两年同比字段。 |
| 完整年度 | 仅当源字段确为全年或完整 01-12 月时，输出全年总销量/销售额。 |
| 旺季或季节性字段 | 只统计实际存在且业务确认的月份；夏季默认候选为 06-08，冬季默认候选为 11-12-01，无法判断时必须由用户指定。 |
| 仅有部分月份 | 输出该实际月份集合的季节性结果，不补齐为全年。 |
| 同比 | 仅比较相同指标、相同年度结构、完全相同月份集合；基期为 0 时显示未知。 |

“近一年”“旺季”“全年”均不是字段名修饰词，而是要在批次中确认的统计口径。`销售额` 字段本身不能自动改称为“近一年销售额”。

### 3. 分析目的与透视范围

在生成前说明：要研究的类目/范围、比较周期、希望拆解的业务维度、交付对象与用途。Skill 会生成分析计划，列出候选品牌透视、业务维度透视、交叉分析与一级/二级复合透视；用户确认后才能执行合并和透视。

## 标准工作流

```text
输入源表
  → 分析计划与统计期确认
  → 用户审批并锁定源文件哈希
  → 合并/字段标准化
  → 透视与指标派生
  → 可选：我司产品布局分析
  → 工作簿 + Feishu Docx 组件化简报
  → Base 发布预检、人工确认、写入与读回
```

所有计划、审批、合并和透视均绑定源文件哈希。源文件发生变化后，必须重新规划与确认。

## 1. 生成分析计划并确认

先对一张直接分析表，或两张待合并表运行 `analysis-plan`：

```powershell
python -X utf8 skills/market-data-foundry/scripts/market_data.py analysis-plan `
  "data/competitor.xlsx::Market" data/history-sales.csv `
  --key ASIN `
  --output outputs/analysis-plan.json
```

用户根据 `outputs/analysis-plan.json` 确认所需透视项与统计期，再创建审批文件。审批文件最少包含：

```json
{
  "plan_hash": "<analysis-plan 中的 plan_hash>",
  "reviewer": "业务确认人",
  "approval_id": "AP-20260801-01",
  "selected_pivot_ids": ["B1", "L1-1"],
  "period_confirmation": {
    "include_full_year": true,
    "include_seasonal": true,
    "seasonal_months": [6, 7, 8],
    "annual_year_rule": "previous_two_complete_calendar_years"
  }
}
```

然后生成不可变审批记录：

```powershell
python -X utf8 skills/market-data-foundry/scripts/market_data.py analysis-approve `
  --plan outputs/analysis-plan.json `
  --decision outputs/analysis-decision.json `
  --output outputs/analysis-approval.json
```

## 2. 合并数据

### 通用表格合并

适用于两个结构明确的来源表：

```powershell
python -X utf8 skills/market-data-foundry/scripts/market_data.py merge `
  "data/products.xlsx::产品表" data/sales.csv `
  --key ASIN `
  --analysis-approval outputs/analysis-approval.json `
  --output outputs/merged.csv
```

### Amazon 市场数据合并与期间派生

适用于竞品快照与历史月度销量/销售额分表。`seasonal_full` 会在源字段完整时同时保留全年与旺季两套指标；若源表只有年度字段或部分旺季月字段，Skill 会根据真实字段覆盖情况自动采用诚实口径。

```powershell
python -X utf8 skills/market-data-foundry/scripts/market_profile.py merge `
  --market "data/competitor.xlsx::Market" `
  --analysis-mode seasonal_full `
  --peak-months 6,7,8 `
  --history-sales "data/history.xlsx::销量" `
  --history-revenue "data/history.xlsx::销售额" `
  --analysis-approval outputs/analysis-approval.json `
  --output outputs/market-merged.csv
```

跨年旺季按输入顺序锚定。例如 `11,12,1` 的 2025 年旺季为 2025-11、2025-12、2026-01。

## 3. 生成市场透视

### 通用透视

```powershell
python -X utf8 skills/market-data-foundry/scripts/market_data.py pivot `
  outputs/merged.csv `
  --rows "品牌,类目" `
  --metrics "销量,销售额" `
  --analysis-approval outputs/analysis-approval.json `
  --output-dir outputs/pivot
```

### Amazon 属性透视

`--rows auto` 只选择可用的人工业务属性；也可以显式指定 1-3 个维度。价格段必须显式声明区间。

```powershell
python -X utf8 skills/market-data-foundry/scripts/market_profile.py pivot `
  outputs/market-merged.csv `
  --rows "品牌,Material,价格段" `
  --price-band 0,200,5 `
  --analysis-approval outputs/analysis-approval.json `
  --output-dir outputs/market-pivot
```

历史市场透视的固定指标包包括：商品款数、全年/旺季销量与销售额、同比、款均销、加权成交价，以及 CR3/CR5/CR10/HHI。`商品款数`默认是 ASIN 数；如业务需要“款式数”，应使用产品布局模块中的明确合并键，而不能把两种口径混用。

## 4. 我司产品布局、上架时间与成功率

产品布局分析应对我司产品表现数据单独执行自己的计划与审批，以锁定该来源。它输出：

- 类目布局：各源类目的合并后款数、记录数、指定指标总量与占比。
- 竞品/我司上架时间布局：每个同名款的最早上架年份、款数与指定指标。
- 全量已布局款式表：按指定指标降序；图片位于表格的 `图片` 字段。
- 成功率：可选输出，只有在明确成功规则后才计算。

不带成功规则时：

```powershell
python -X utf8 skills/market-data-foundry/scripts/market_profile.py product-layout `
  "data/product-performance.xlsx::产品表现" `
  --product-name-field "品名" `
  --category-field "商品品类" `
  --launch-field "最早上架" `
  --metric-field "近一年销量" `
  --period-label "近一年" `
  --image-field "图片" `
  --analysis-approval outputs/product-layout-approval.json `
  --output-dir outputs/product-layout
```

带已确认成功规则时，声明成功字段、哪些源值算成功，以及同名款的聚合方式：

```powershell
python -X utf8 skills/market-data-foundry/scripts/market_profile.py product-layout `
  "data/product-performance.xlsx::产品表现" `
  --category-field "商品品类" `
  --metric-field "旺季月销量" `
  --period-label "2025年夏季(06-08)月均" `
  --success-field "爆款等级" `
  --success-values "爆款三级,爆款四级,爆款五级" `
  --success-aggregation all `
  --analysis-approval outputs/product-layout-approval.json `
  --output-dir outputs/product-layout
```

`any` 表示同名款中任一记录满足即成功，`all` 表示全部记录满足才成功。没有这三个参数时，结果必须显示“未判定”，不从销量、上架时长、产品等级或“爆款”文字自行推断。

## 5. 构建工作簿与云端简报

工作簿是本批次唯一的源数据与透视分析附件：

```powershell
python -X utf8 skills/market-data-foundry/scripts/market_profile.py workbook `
  --merged outputs/market-merged.csv `
  --pivots outputs/market-pivot/pivot_01.csv outputs/market-pivot/pivot_02.csv `
  --analysis-approval outputs/analysis-approval.json `
  --output outputs/final-market-analysis.xlsx
```

Feishu Docx 是读者侧的组件化简报。使用 `references/cloud-delivery-components.md` 中的 `MDF-CloudBrief-1.1` 规则：

1. 一个标题、一个数据入口链接和一个经过验证的核心信号。
2. 四张真实 callout KPI 卡片，不用纯文字伪卡片。
3. 最多两张紧凑证据表；产品布局全量表的第一列为图片。
4. 仅在真实存在限制时展示风险提示；说明统计期、来源、合并粒度和成功规则状态。
5. 文档视觉读回和人工复核通过后，才允许发布。

本地 `report` 命令只用于生成 DOCX 审阅工件；正式批次简报必须是原生 Feishu Docx，不将本地 Markdown 或本地 DOCX 作为额外交付资产。

## 6. 发布到 Feishu Base

先生成发布计划，再读取目标 Base 做预检。预检不写入任何云端数据：

```powershell
python -X utf8 skills/market-data-foundry/scripts/market_data.py feishu `
  --summary outputs/market-pivot/analysis_summary.json `
  --analysis-approval outputs/analysis-approval.json `
  --category-map deployments/category-map.json `
  --rd-group "男休闲" `
  --batch-no "US-SHORTS-20260801-01" `
  --period-type 自定义 `
  --period "2025年夏季(06-08)与全年" `
  --base-url "https://example.feishu.cn/base/xxx" `
  --workbook-file outputs/final-market-analysis.xlsx `
  --report-url "https://example.feishu.cn/docx/xxx" `
  --status 待复核 `
  --output deployments/publish-plan.json

python -X utf8 skills/market-data-foundry/scripts/market_data.py publication-preflight `
  --plan deployments/publish-plan.json `
  --live-state deployments/live-base-readback.json `
  --output deployments/preflight.json
```

发布前必须展示 `approval_hash` 和写入预览，由用户确认。写入后必须读回 T1/T2 关联、唯一工作簿附件、Docx 链接和批次视图。只使用 Base 主表中已存在的类目；缺失类目不补造，提示业务后续添加。

## 7. 证据问答

`ask` 只读取本次 `analysis_summary.json` 中的证据，不重算、不扩写为因果判断：

```powershell
python -X utf8 skills/market-data-foundry/scripts/market_data.py ask `
  outputs/market-pivot/analysis_summary.json `
  --question "销量前5的品牌是什么？"
```

当问题没有对应指标、年份、统计期或来源证据时，Skill 应返回 unknown 或要求澄清。

## 可提供给选品决策流水线的指标

选品决策流水线的当前参考框架见：[决策流水线指标体系](https://xcnplmqtjyqc.feishu.cn/docx/J5yBdcNAfoaa5sxqWFacEJAknud)。该文档会持续更新；每次准备新增字段或评分映射前，都应先读取最新版本。

### 本 Skill 可直接计算或保留为证据的内容

| 决策层所需内容 | Market Data Foundry 的角色 | 口径边界 |
|---|---|---|
| 类目市场容量、销量、销售额、同比 | 市场透视与期间计算 | 仅代表输入样本覆盖，不宣称全市场。 |
| 价格带、加权成交价、竞品价格关系 | 价格透视 | 加权成交价是销售额÷销量，不是标价平均值。 |
| 品牌集中度、头部占比 | CR3/CR5/CR10、HHI | 只按单一竞争主体维度计算。 |
| BSR、评分、评论数、上架时间 | 源字段保留与可选维度 | 仅在源表提供时使用。 |
| 我司类目开款数、布局销量、最早上架时间 | 产品布局 | 必须声明“款”的合并粒度。 |
| 老品成功率、旺季爆款款数 | 已确认成功规则后的产品布局 | 规则、分母、未判定款数必须展示。 |
| L1-L4 产品属性 | 源字段保留、属性透视、交接字段 | Skill 不自动为产品打 L1-L4 标签。 |
| A/B/C/D/E 创新事实 | 作为用户维护属性随证据交接 | Skill 不推断创新等级或原创性。 |

### 下游选品系统负责的内容

以下内容属于后续决策流水线，Market Data Foundry 只能提供经验证的输入证据，不能自动评分或给出 `allow / hold / reject`：

- 创新潜力、爆款率、爆款深度、商业成熟度四维评分及权重。
- S1-S4 战略矩阵归属、矩阵数量配置、规划/立项/下单判断。
- 专利/版权/独家协议、供应链成熟度、毛利模型、退货率、搜索热度、Google Trends、社媒话题量、相似度等需要独立来源或专门模块的证据。
- 站外资讯形成的选品假设。资讯只可提出待验证问题，不能替代销量、竞争或老品表现证据。

建议的交接物是“决策证据卡”：批次 ID、统计期、来源链接/哈希、市场指标、产品布局指标、成功规则版本、缺失字段和解释边界。下游模块基于该卡片和自身规则完成最终决策。

## 用户实践沉淀

当用户明确指出某个操作应成为后续默认做法时，先记录为候选实践，再由业务负责人采用：

```powershell
python -X utf8 skills/market-data-foundry/scripts/business_practices.py capture `
  --area market-profile `
  --practice "<可执行且可验证的业务操作>" `
  --source-run-id "market-pivot-..."

python -X utf8 skills/market-data-foundry/scripts/business_practices.py adopt `
  --practice-id "practice-..." `
  --reviewer "业务负责人" `
  --approval-id "BP-..."
```

候选实践不会自动修改字段、公式、发布规则或结论。当前用户指令、数据证据契约、发布预检和人工审批始终优先于历史实践。

## 目录与验证

- `skills/market-data-foundry/`：可安装的 Codex Skill。
- `skills/market-data-foundry/references/`：数据、期间、透视、产品布局、云端组件和发布契约。
- `fixtures/`：回归与黄金样本；不用于真实批次发布。
- `assets/generated-market-data-foundry/manifest.json`：视觉资产与交付用途索引。
- `memory/learning-ledger.jsonl`：追加式用户实践账本。

每次修改 Skill 后至少运行：

```powershell
python -X utf8 skills/market-data-foundry/scripts/test_regressions.py
python -X utf8 skills/market-data-foundry/scripts/validate_contract.py skills/market-data-foundry
python -X utf8 skills/market-data-foundry/scripts/validate_governance.py skills/market-data-foundry
python -X utf8 C:\Users\xmls\.codex\skills\.system\skill-creator\scripts\quick_validate.py skills/market-data-foundry
```

## 不可违反的原则

- 不提交原始类目明细、个人资料、访问令牌或飞书资源 ID。
- 不伪造类目、统计期、同比、成功率、市场容量或因果结论。
- 不在源字段不完整时静默补零、补月份或改写为全年。
- 不在未确认成功规则时用“爆款等级”“产品等级”或销量文字代替成功率。
- 不把市场 Skill 的分析证据冒充为最终选品、立项或下单决策。
