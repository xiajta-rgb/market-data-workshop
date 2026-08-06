# 路由：决策训练

> **适用场景**：审查洞察是否形成企划取舍，沉淀判断规则，汇总跨批次候选经验，或复核报告决策链。
>
> **前置条件**：已有 `delivery-data.json`、洞察 JSON、最终报告版本和读回结果；候选经验有明确证据来源。
>
> **阻断条件**：只有排名没有比较和取舍；内部技术语言进入正式报告；单批次候选经验直接改写全局规则；没有人工复核就自动晋升。
>
> **输出物**：`decision-review.json`、跨批次 `decision-lesson-pool.json`、人工复核记录和经过回归验证的规则变更。

## 按需读取

- `decision-intelligence-loop.md`：七步审查、候选经验和跨批次晋升规则。
- `analysis-depth-contract.md`：洞察深度与反证门槛。
- `ea-d01-最终字段口径.md`：决策表字段归属和禁止混用。
- `user-practice-learning.md`：用户确认的操作实践沉淀；它不是模型训练，也不能自行改写政策。

## 执行

```powershell
python -X utf8 scripts/audit_decision_quality.py --data <delivery-data.json> --insights <insights.json> --output <decision-review.json> --strict
python -X utf8 scripts/aggregate_decision_lessons.py --reviews <review-a> <review-b> --output <decision-lesson-pool.json>
```

`candidate_lessons` 永远先留在候选池；跨至少两个独立批次复现并完成人工复核、回归测试和已发布批次读回后，才允许改 Skill、模板、脚本或硬门禁。
