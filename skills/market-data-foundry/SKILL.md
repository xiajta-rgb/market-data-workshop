---
name: market-data-foundry
description: "从 Excel/CSV 和产品表现数据执行受治理的亚马逊市场类目分析、跨类目研究、工作簿/报告/Base 全链路交付与证据约束问答。用户说‘跑全链路’‘跑全流程’‘全套分析’‘录入到多维表’‘跑工作流’或要求市场数据分析、竞品透视、产品布局、飞书交付时使用。"
---

# Market Data Foundry

本 Skill 是统一入口。先判断路由，再按需读取对应参考文件；不要一次性读取全部 `references/` 或 `scripts/`。

## 1. 路由

| 用户任务/数据特征 | 必读路由参考 | 典型执行入口 |
|---|---|---|
| 单一亚马逊类目市场分析、竞品透视、我司产品布局 | `references/analysis-modes-and-orchestrator.md`、`references/analysis-planning.md` | `scripts/run_delivery.py`、`scripts/market_profile.py` |
| 服装类目、面料、版型、场景、产品属性或历史款承接 | `references/route-apparel.md` | `scripts/audit_apparel_dimensions.py` |
| Base、T1/T2、在线工作簿、报告文档、URL 字段或发布读回 | `references/route-feishu-publication.md` | `scripts/validate_full_delivery.py`、`scripts/market_data.py feishu` |
| XLSX/DOCX/在线工作簿视觉规范、图片嵌入、静态审计 | `references/route-visual-delivery.md` | `scripts/market_visuals.py` 及对应审计脚本 |
| 洞察质量、企划取舍、判断规则、候选经验沉淀 | `references/route-decision-training.md` | `scripts/audit_decision_quality.py` |
| 商品由视觉/功能/材质/场景定义，跨多个亚马逊类目 | `references/nonstandard-cross-category-module.md` | `scripts/profile_cross_category.py` |
| 来源合并、字段、指标、问答或产品布局的专项问题 | 只读取对应 `references/*-contract.md` 或专项参考 | `scripts/market_data.py`、`scripts/market_profile.py` |

完整交付默认使用 `standard_category`；非标品或跨类目对象使用 `nonstandard_cross_category`。所有路由共享同一个 `run_id`、`delivery-data.json`、证据边界和发布读回。

## 2. 启动顺序

1. 识别数据源、类目/对象、期间、分析模式和交付目标；只有实质信息无法确定时才提问。
2. 运行统一编排器，生成来源清单、哈希、字段映射、期间、模式和 `delivery-data.json`。
3. 只读取当前路由参考及其明确列出的专项契约；执行器只能补充统一数据包，不得另起事实源。
4. 依次完成证据、分析、产物、发布和读回；发布前执行对应路由的阻断校验。
5. 报告、工作簿、附件和 Base 快照必须引用同一个 `run_id`，并报告可验证的读回结果。

标准启动：

```powershell
python -X utf8 scripts/run_delivery.py --mode standard_category --inputs <source...> --output-dir <dir>
python -X utf8 scripts/validate_delivery_data_v2.py --data <dir>/delivery-data.json
```

## 3. 不可违反的 10 条总门禁

1. **统一事实源**：所有产物必须来自同一 `run_id` 和 `delivery-data.json`；禁止各产物独立重算或绕过数据包发布。
2. **来源可追溯**：保留来源、哈希、字段映射、剔除规则、期间口径和证据链；无法回查的内容不得写成事实。
3. **显式键合并**：按明确键和工作表名合并；禁止按行号、标题猜测关联，重复 ASIN 或无法判定的关联必须阻断或标记。
4. **期间诚实**：完整年度、观察月份、旺季和同比只在字段覆盖真实满足时计算；缺失不补零、不静默替换口径。
5. **模式不混用**：标准类目与跨类目对象使用各自样本定义、边界和呈现；不得把总体跨类目样本命名为单一类目。
6. **证据先于洞察**：每条洞察和企划取舍必须同时有数值事实、比较基线和可执行含义；不能用排名、方法描述或模型常识替代证据。
7. **完整交付不缩水**：触发完整交付时，标准附件、在线工作簿、中文报告、Base 批次及读回均为必需项；不得擅自改成简版。
8. **原生对象与视觉可读**：在线工作簿需要读回原生透视/图表对象；XLSX、DOCX、图片和表格必须通过共享视觉组件与对应审计。
9. **发布前 fail-closed**：总校验、路由校验或读回发现 blocker 时停止发布；警告只能在明确非阻断且最终状态可验证时保留。
10. **规则不自动晋升**：单批次只形成 `candidate_lessons`；只有至少两个独立批次复现并人工复核后，才可修改模板、脚本或硬门禁。

## 4. 共享执行器与专项索引

- 编排与数据包：`scripts/run_delivery.py`、`assets/delivery-data-contract-v2.json`、`references/analysis-modes-and-orchestrator.md`。
- 合并、透视、问答：`scripts/market_data.py`、`scripts/market_profile.py`、`references/merge-contract.md`、`references/pivot-contract.md`、`references/ask-contract.md`。
- 指标与字段：`references/market-metrics-glossary.md`、`references/market-workflow-contract.md`、`references/price-brand-pivot-contract.md`、`references/ea-d01-最终字段口径.md`。
- 完整交付：`references/full-delivery-contract.md`、`references/full-delivery-runbook.md`、`scripts/validate_full_delivery.py`。
- 目标 Base：`assets/default-feishu-target.json`；发布前必须解析并核对 `base_token`、`table_id`、`view_id`。
- 回归与 Skill 校验：`scripts/test_regressions.py`、`scripts/validate_contract.py`、`scripts/validate_governance.py`、`C:\Users\xmls\.codex\skills\.system\skill-creator\scripts\quick_validate.py`。

详细规则只在对应路由需要时读取；参考文件顶部的“适用场景 / 前置条件 / 阻断条件 / 输出物”决定是否加载和何时执行。
