<!-- 适用场景：审查洞察决策质量、生成候选经验或进行跨批次规则晋升时读取。 -->
<!-- 前置条件：已有 delivery-data.json、洞察、报告版本和读回证据。 -->
<!-- 阻断条件：没有数值/比较/取舍，或单批次经验试图自动改写规则。 -->
<!-- 输出物：decision-review.json、候选经验池和人工晋升依据。 -->
# 决策思维训练闭环

每个完整批次必须形成一个 `decision-review.json`。该文件是内部训练记录，不写入飞书立项报告，也不替代正式交付。

## 固定七步

1. **证据基线**：冻结 `delivery-data.json`、洞察 JSON、最终报告版本和读回结果；所有复盘只引用这组不可变证据。
2. **四段链审查**：依次审查市场机会、组合机会、我司承接、商品定义是否形成连续的“外部机会→同源组合→我司能力→具体商品配方”。
3. **洞察深度审查**：每段检查是否同时具备数值事实、比较基线、企划取舍；只展示排名或方法说明均为失败。
4. **反例审查**：主动寻找与主结论相反的价格带、属性、历史平台或款式效率信号，将其变成收缩方向或商品定义的不采纳条件。
5. **决策可执行性审查**：逐条检查交叉组合、目标人群、场景、版型、面料、内长、功能设计、价格带和数据依据是否能够让企划、设计、商品直接使用。开发动作和验证门槛仅在启用扩展时审查。
6. **候选经验沉淀**：把失败模式、有效表达和新的判断条件写为“候选经验”；单一类目或单批数据不得自动改动全局模板。
7. **跨批次晋升**：同类候选经验在至少两个独立批次复现，且数据证据与业务逻辑均通过复核后，才提升为模板、脚本或硬门禁。

## 运行方式

```powershell
python -X utf8 scripts/governance/audit_decision_quality.py `
  --data <delivery-data.json> --insights <insights.json> `
  --output <decision-review.json> --strict
```

输出中的 `blockers` 必须在发布前解决。`candidate_lessons` 只进入候选池；不得将它直接写回固定模板。每次模板、计算、洞察或发布逻辑更新后，必须运行 `scripts/tests/test_regressions.py`，并对至少一个已发布批次执行完整交付读回校验。

## 跨批次候选经验池

当两个或以上批次已完成审查后，运行：

```powershell
python -X utf8 scripts/tools/aggregate_decision_lessons.py `
  --reviews <批次A/decision-review.json> <批次B/decision-review.json> `
  --output <decision-lesson-pool.json>
```

只有 `status=可人工晋升` 的候选经验可进入人工复核；工具的 `auto_promote` 永远为 `false`。复核通过后才修改 Skill、模板或校验脚本，并再次完成回归测试与已发布报告读回。
