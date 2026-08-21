---
name: market-data-foundry
description: "从用户提供的 Excel/CSV、产品表现数据或飞书数据执行受治理的市场类目分析、四维决策因子解释、交叉组合研判、商品定义与工作簿/报告/Base 全链路交付。用户提出市场分析、竞品透视、机会识别、产品布局、商品定义或飞书交付目标时使用；全程通过自然语言沟通，先规划与确认，再生成和发布。"
---

# Market Data Foundry

## 当前 MVP 定位

本 Skill 当前优先定位为 **AI 驱动的产品机会洞察与选品决策 Skill**，而不是完整新品立项系统。MVP 以 Amazon 站内类目数据为市场证据，并接入我司历史产品模块做承接映射，先稳定跑通：

```text
Amazon 站内明细 → 类目拆解 → 机会识别 → 同源组合 → 多张选品卡 → GTM企划理由
```

MVP 正式卡片不强行接入站外趋势、评论文本语义、供应链成本和利润、线下渠道或设计师主观判断；我司历史品类、面料、场景、研发组别和成功等级可作为承接证据。历史源没有对应记录时，明确显示“我司历史源没有可对应的承接证据”。AI 只解释已计算关系、选择已登记模式并压缩 GTM 理由；不得自行拼接属性、补充未被历史证据支持的企业能力或把 `candidate_only` 写成确定开款。

这是自然语言驱动的统一入口。底层脚本只由 Skill 内部编排器调用，不向用户暴露命令式入口。按需读取当前路由的参考文件，不要一次加载全部资源。

目录约定：`references/routes/` 放自然语言路由，`references/contracts/` 放字段/指标/输出契约，`references/decision/` 放决策与蒸馏经验，`references/delivery/` 放交付与发布规则，`references/governance/` 放治理不变量，`references/versioning/` 放版本清单与追加式变更记录。`scripts/core/` 放共享库、字段/属性/透视 schema 和通用交付组件；`scripts/analysis/` 放分析规划、透视编排和业务实践；`scripts/delivery/` 放交付生成、迁移和修复；`scripts/governance/` 放审计与校验器；`scripts/tools/` 放一次性或独立工具；`scripts/tests/` 放回归/集成测试。`scripts/` 根目录只保留稳定命令入口和兼容入口。`assets/contracts/` 放数据契约，`assets/registries/` 放注册表与跨层变更登记，`assets/templates/` 放产物模板，`assets/targets/` 放发布目标配置，`assets/html/` 放静态 HTML 资源。新增文件必须进入对应子目录并同步更新索引、路径引用和版本记录。

路由表中的相对路径均以本 Skill 根目录为基准；需要加载参考文件时，优先通过 `references/knowledge-index.json` 和 `references/route-coverage.json` 定位，不按旧根目录路径猜测。

## 路由索引

| 用户目标 | 首要参考 | 补充参考 |
|---|---|---|
| 单一类目市场分析、竞品透视、产品布局 | `routes/analysis-modes-and-orchestrator.md`、`routes/analysis-planning.md` | `contracts/market-workflow-contract.md` |
| 用户已合并的一张明细表分析 | `routes/analysis-planning.md` | `contracts/market-workflow-contract.md` |
| 我司产品布局、历史产品清单与成功规则 | `routes/product-layout-analysis.md` | `contracts/product-definition-contract.md` |
| 服装属性、面料、版型、设计点、场景与属性组合 | `routes/route-apparel.md`、`contracts/attribute-pivot-contract.md` | `contracts/material-strategy-analysis.md` |
| 商品链接/标题/图片/五点/A+/评论驱动的产品元素拆解 | `../product-element-decomposition/SKILL.md` | `routes/route-apparel.md`、`contracts/product-definition-contract.md` |
| 商品定义、交叉组合研判和开款方向 | `contracts/product-definition-contract.md`、`contracts/analysis-depth-contract.md` | `routes/route-decision-training.md` |
| 非标品或跨多个亚马逊类目 | `routes/nonstandard-cross-category-module.md` | `routes/analysis-modes-and-orchestrator.md` |
| 工作簿、云文档、HTML 与视觉交付 | `routes/route-visual-delivery.md` | `delivery/visual-design-system.md`、`delivery/html-delivery-contract.md` |
| 飞书多维表、在线工作簿、报告和读回 | `routes/route-feishu-publication.md` | `delivery/publication-gates.md`、`contracts/feishu-two-table-model.md` |
| 已发布资产现场审计、迁移、修复与历史重跑 | `delivery/live-feishu-case-audit.md`、`delivery/full-delivery-contract.md` | `delivery/full-delivery-runbook.md`、`delivery/source-module-coverage.md` |
| 洞察质量、决策训练与业务实践沉淀 | `routes/route-decision-training.md`、`decision/user-practice-learning.md` | `decision/decision-intelligence-loop.md` |
| 决策信号分层、AI辅助边界与商业/历史兑现信号 | `contracts/decision-signal-contract.md` | `contracts/analysis-depth-contract.md`、`contracts/product-definition-contract.md` |
| 四维决策问题、指标价值与研发动作 | `contracts/decision-dimension-value-framework.md` | `contracts/decision-signal-contract.md`、`contracts/market-field-registry.md` |
| 字段、指标、透视结构或历史期间口径 | `contracts/market-field-registry.md`、`contracts/pivot-module-schema.md` | `contracts/market-metrics-glossary.md`、`contracts/market-workflow-contract.md` |

## 统一执行顺序

1. 识别数据源、分析对象、统计期间、业务目标和交付范围。
2. 用户先在 Excel 等工具中按 ASIN 完成各来源字段合并，提交一张完整明细表；本 Skill 不执行跨表自动合并。
3. 生成业务分析规划，列出业务拆解、交叉分析及一/二级复合指标；等待用户确认。
4. 锁定源文件哈希后，生成统一 `run_id` 和 `delivery-data.json`，再进行透视和决策信号事实包；AI 只解释信号，企划再确认商品定义。
5. 从同一事实包生成工作簿、云文档和多维表计划；发布前执行只读预检。
6. 用户确认写入预览后才发布；完成后逐项读回记录、链接、附件、视图和关键字段。
7. 分析完成后的自然语言追问直接复用同一证据包，不重算、不改变统计口径、不另起模块。

洞察生成门禁：HTML 主流程必须先生成带事实 ID 的同源组合证据包，再尝试 AI 洞察；AI 输出必须逐条引用事实 ID 并通过深度与事实一致性校验。AI 未配置、生成失败或校验失败时，只输出证据报告和候选池，不得静默生成确定性商品机会。透视事实层采用固定契约；洞察与商品定义层只固定战略分析方向、证据边界和必答问题，具体结论表达通过版本化多模板策略逐步沉淀，不直接写死在透视生成器中。HTML 以“项目总览 / 竞品市场透视 / 第三方品牌布局 / 我司历史产品 / 洞察与商品定义”五个页内 Tab 作为阅读层，不改变底层事实和模块槽位。第三方品牌布局 Tab 先输出基于规则的“第三方品牌布局洞察”总结，再呈现第三方品牌经营透视、品牌 × 面料成分交叉热力图和按上架时间排列的产品卡；总结必须引用同一 Buybox 第三方卖家筛选与可比周期，热力图仅作为布局集中度可视化，不直接生成开款结论。

跨层变更门禁：任何字段、指标、期间、透视维度、事实组合、洞察规则或 HTML 结构/样式的修改，都必须按 `assets/registries/change-surface-contract.json` 同步检查字段注册、透视 schema、事实生成器、HTML 片段/页面 renderer、洞察校验、交付校验/回归测试和本 Skill 契约。不要直接修改生成的 HTML；HTML 只能由统一生成入口重新产出。提交前必须运行 `scripts/validate_change_surface.py`、`scripts/validate_governance.py` 和 `scripts/tests/test_regressions.py`，并在不可变 `outputs/<run_id>/` 中重新生成和校验报告。

决策信号门禁：每个新批次必须登记四个顶层维度——洞察（市场力）、创新（创新力）、爆款（市场+创新+兑现力）、矩阵（历史成功与当前布局）。执行层允许将创新拆成要素与组合两个信号族，将商业兑现作为爆款输入，但不得把它们误写成新的顶层维度。每个指标事实都必须能够回答“解决什么决策问题、指标价值是什么、比较基线是什么、什么反证会使结论失效”；详细映射读取 `contracts/decision-dimension-value-framework.md`。款均销量是默认单款效率指标；款均销售额不作为当前 HTML 必须补充项。成功字段、成功值、聚合方式和统计周期未显式声明时，不得计算爆款款数/爆款率。兑现力默认只保留预留位置，只有用户明确提出利润测算时才调用 `profit-calculator` 并补充 HTML 内容。缺少完整历史成功字段时，保留 `partial/not_available` 和缺失输入；不得把“值得关注/值得验证”改写成企划已决定的开款方案。系列级切入可由“属性生命周期 + 站内外差异 + 我司空白”形成候选结论，具体商品级配方仍需同源证据或明确标记为组合假设。

本地 HTML 报告运行由根目录兼容入口统一编排，准备阶段使用 `scripts/prepare_long_polo_delivery.py`；每次运行必须生成唯一 `run_id`，并将报告、facts、delivery 副本、manifest 和 `run-context.json` 写入 `outputs/<run_id>/` 对应子目录。

## 不可变门禁

- 不按行号或猜测字段合并；用户需先提交按 ASIN 整理好的单表，重复键、歧义字段、缺失期间和不完整证据默认阻断。
- 不补零、补月份或把部分周期改写为全年；同比必须使用相同指标和相同月份集合。
- 所有产物必须绑定同一 `run_id`、源哈希和事实包；不得独立重算。
- 产品表现 Base 快照必须具备 `rev`、`fetched_at`、分页 `has_more=false` 和可接受的新鲜度；过期或不完整快照默认阻断，不能静默沿用。
- 我司历史字段链路必须保留产品表现源的 `研发组别`：抓取字段映射、历史快照、连续明细表和 HTML 详情使用同一规范字段；允许空值进入缺失审计，但不得在准备阶段静默丢列或用竞品字段代替。
- 运行配置、市场源哈希、Base 快照哈希/版本和产物路径必须写入 `run-context.json`；`outputs/latest-run.json` 仅作导航指针，不能替代不可变运行目录。
- Base 只保存索引、血缘、汇总和正式交付链接，不写入原始逐行明细。
- 发布前必须通过完整性、路由和读回校验；发现 blocker 立即停止。
- 规则和业务实践先保留为候选，经过确认、复现和验证后才可生效。
- 角色、人群、阈值、开发动作和机会分层属于业务政策，必须进入版本化配置；分析脚本不得硬编码这些结论性规则。
- AI 的组合候选只能来自同一源记录升维后的二维/多维组合事实；禁止把不同记录的属性拼接成候选。
- 每个事实、候选信号和商品定义卡都必须能回溯到事实 ID及其源记录引用；校验器必须检查引用存在且数值与候选事实一致。

## 权威资源

- `references/knowledge-index.json`：知识来源、适用范围和验证关系的唯一索引。
- `references/route-coverage.json`：自然语言路由与参考/能力覆盖的唯一登记表；新增能力必须先登记路由。
- `references/contracts/decision-signal-contract.md`：四个顶层决策维度、AI边界、可计算字段和缺失输入的唯一契约。
- `references/contracts/decision-dimension-value-framework.md`：四个顶层维度的决策问题、指标价值、证据边界和研发动作映射；不重复定义指标公式。
- `references/decision/project-entry-insight-loop.md`：从市场款式、元素拆解、属性生命周期、站内外差异和我司空白蒸馏系列切入结论的可复用经验。
- `references/versioning/version-manifest.json`、`references/versioning/change-records.jsonl`：Skill 当前版本、经验来源、变更范围、验证结果和后续补证要求的追加式记录。
- `assets/contracts/delivery-data-contract-v2.json`：统一交付数据包契约。
- `assets/registries/attribute-pivot-registry.json`、`references/contracts/market-field-registry.md`：字段与属性注册表。
- `assets/registries/change-surface-contract.json`：生成器、Skill、renderer、洞察和验证器的跨层变更唯一登记表；新增或修改分析能力时先更新它，再更新对应实现。
- `references/delivery/publication-gates.md`、`references/delivery/full-delivery-contract.md`：发布和完整交付门禁。
- `scripts/validate_contract.py`、`scripts/validate_governance.py`、`scripts/governance/validate_decision_value.py`：结构、治理与四维因子验证；`scripts/tests/test_regressions.py`、`scripts/tests/test_delivery_integration.py`：回归与集成验证；`scripts/tools/`：不参与核心导入链的独立迁移、剖析和测试工具。

经验版本门禁：任何从立项文件、用户复盘或批次结果蒸馏出的新规则，必须新增一条 `references/versioning/change-records.jsonl` 记录，包含来源文件、证据定位、变更范围、状态、验证结果和是否改动源文件。历史记录只追加不覆盖；单批次经验只能进入 `active-candidate-policy`，跨批次复现并完成人工复核后才可升级为硬门禁或默认模板。

### HTML 生成器模块边界

- `scripts/build_market_history_html.py`：仅负责命令行参数和入口编排。
- `scripts/market_history_analysis.py`：负责分析流程协调和 renderer 输入组装。
- `scripts/market_history_market.py`、`scripts/market_history_owned.py`：分别输出竞品市场和我司历史的纯数据结果；机会判断由 `scripts/market_history_evidence.py` 生成事实候选，由 AI 编排器基于配置完成，`market_history_opportunity.py` 仅保留兼容门面，不承载硬编码业务规则。
- `scripts/market_history_html_sections.py`：负责 HTML 片段、表格、指标卡和固定模块包装。
- `scripts/core/market_history_html_renderer.py`：负责唯一 HTML 页面壳层、CSS/JS 资源和四段固定章节顺序；数据条动态几何使用 `data-bar-*`，由共享 JS 应用，禁止在片段中重复写行内样式。
- `scripts/market_history_naming.py`：负责按具体类目生成稳定 HTML 文件名；facts 仍统一写入同目录唯一的 `analysis-facts.json`。

新增分析维度必须进入对应纯数据模块，不得在根入口新增 HTML 模板或在 renderer 中重算业务指标。

HTML 透视交互约定：可见指标统一使用“款数”（“样本款数”只允许作为输入别名）；周期表必须显示“款数”列，不再使用“有销量款数/有销量款式数/动销率”等并行口径；跨周期固定款数可重复显示，但模块说明必须注明其为固定去重款数。可见均值统一使用“均价”和“款均销量”：均价=销售额÷销量，款均销量=销量÷款数；不得写“有销量款均价/有销量款均销量”。所有可下钻透视行必须通过共享 renderer 的 `data-detail-key` 绑定同一事实包详情弹窗，竞品款明细按 ASIN（无 ASIN 时按父 ASIN）去重后再展示，确保弹窗条数与透视款数口径一致。

时间口径约定：所有单周期透视（小类目、价格带、我司历史品类/研发组别/面料、历史代表款）必须在副标题或透视元信息中标注“统计周期”；双周期/多周期透视必须在指标表头中写出具体的对比周期和当前周期；上架年份二维热力图必须明确横轴为上架年份。任何没有时间范围的销量、销售额、均价或款均销量表均视为口径不完整，校验器应阻断交付。

只有真正的二维交叉表使用热力图：横轴放时间/上架年份，纵轴放面料等元素，单元格显示款数与销量并以二者驱动色阶；同比、属性、品牌等普通透视表继续使用数据条，不得把所有透视表泛化成热力图。页面装饰统一采用中性边框和少量顶部强调线，避免每个卡片重复使用左侧彩色条。

详细字段、指标、视觉和云端规则只在对应路由触发时读取；不要在 SKILL.md 中复制这些契约内容。

### 核心流程模块边界

- `scripts/analysis/analysis_planning.py`：只负责源表识别、业务拆解规划、期间确认和分析授权绑定。
- `scripts/analysis/pivot_analysis.py`：只负责已确认维度/指标的基础透视、派生价格和透视摘要。
- `scripts/core/workbook_delivery.py`：只负责用户已提供的完整明细与透视结果的工作簿组装和视觉复核清单。
- `scripts/core/report_delivery.py`：只负责已确认摘要到 DOCX 报告的生成和视觉复核清单。
- `scripts/core/product_layout.py`：只负责我司产品布局、类目/上架时间与显式成功规则分析。
- `scripts/core/delivery_audit.py`：只负责已生成交付资产的哈希、渲染、人审和发布门禁审计。
- `scripts/delivery/migration_repair.py`：只负责历史迁移/修复的来源哈希、目标哈希和操作凭证。
- `market_data.py`、`market_profile.py`：保留兼容入口；新流程模块不得反向导入这两个门面，避免循环依赖。
