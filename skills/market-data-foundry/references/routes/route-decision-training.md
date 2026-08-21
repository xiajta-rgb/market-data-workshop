# 路由：决策训练

> **适用场景**：审查洞察是否形成企划取舍，沉淀判断规则，汇总跨批次候选经验，或复核报告决策链。
>
> **前置条件**：已有 `delivery-data.json`、洞察 JSON、最终报告版本和读回结果；候选经验有明确证据来源。
>
> **阻断条件**：只有排名没有比较和取舍；内部技术语言进入正式报告；单批次候选经验直接改写全局规则；没有人工复核就自动晋升。
>
> **输出物**：`decision-review.json`、跨批次 `decision-lesson-pool.json`、商品定义质量复核、人工复核记录和经过回归验证的规则变更。

## 按需读取

- `decision/decision-intelligence-loop.md`：七步审查、候选经验和跨批次晋升规则。
- `contracts/analysis-depth-contract.md`：洞察深度与反证门槛。
- `contracts/product-definition-contract.md`：组合证据到商品配方的字段和晋级规则。
- `contracts/decision-signal-contract.md`：四个顶层决策维度、状态值、固定证据字段和 AI/企划边界。
- `contracts/ea-d01-最终字段口径.md`：决策表字段归属和禁止混用。
- `decision/user-practice-learning.md`：用户确认的操作实践沉淀；它不是模型训练，也不能自行改写政策。

## 执行

```powershell
python -X utf8 scripts/governance/audit_decision_quality.py --data <delivery-data.json> --insights <insights.json> --output <decision-review.json> --strict
python -X utf8 scripts/tools/aggregate_decision_lessons.py --reviews <review-a> <review-b> --output <decision-lesson-pool.json>
```

`candidate_lessons` 永远先留在候选池；跨至少两个独立批次复现并完成人工复核、回归测试和已发布批次读回后，才允许改 Skill、模板、脚本或硬门禁。单批次只能沉淀“哪些组合证据有效、哪些商品定义字段缺证据、哪些反证应收缩”的候选经验，不能自动晋升为开发动作或验证门槛。

决策信号同样遵循候选晋升：单批次只记录“洞察（市场力）、创新（创新力）、爆款（市场+创新+兑现力）、矩阵（历史成功与当前布局）”中哪些维度已可计算、哪些只是候选信号、哪些因字段缺失暂不可判断。属性×上架时间、站内外结构和同源组合属于创新力证据；爆款是市场力、创新力与兑现输入的合成判断。不得把一次批次中的“增长、强度或价格匹配”直接写成长期爆款规则。只有跨批次复现且完成企划复核后，信号规则才可进入全局政策或模板硬门禁。
