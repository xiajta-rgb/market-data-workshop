<!-- 适用场景：记录用户确认、可复用且能改善运行结果的业务操作实践时读取。 -->
<!-- 前置条件：实践已有具体证据，并已获得用户明确确认或进入待确认状态。 -->
<!-- 阻断条件：把偏好、未经验证结论或候选经验直接当作全局规则。 -->
<!-- 输出物：candidate/adopted/retired 实践记录和路由上下文。 -->
# User-practice learning

Use this lightweight mechanism to retain a user-confirmed operation that made a run materially better. It is an operational memory overlay, not model training and not permission for the Skill to rewrite data or policy by itself.

## One simple loop

1. Capture a concrete, reusable practice with its evidence after the user identifies it as valuable.
2. Adopt it only after the user explicitly confirms it should become the default for similar work.
3. `analysis-plan` 会自动把 `analysis-planning` 的生效实践带入确认文件；其他匹配路由先读取 active practices，再仅在不冲突时采用。

Use `market-profile` for Amazon period-profile/pivot/workbook/report work, `feishu-publication` for Base delivery, and `workflow` only for a practice that truly applies to every route.

```powershell
python -X utf8 skills/market-data-foundry/scripts/analysis/business_practices.py capture `
  --area market-profile `
  --practice "先以品牌和价格段透视，再选择单一产品属性深挖" `
  --evidence "本次决策会采用该顺序，并确认属性透视更易解释" `
  --source-run-id "market-pivot-..."

python -X utf8 skills/market-data-foundry/scripts/analysis/business_practices.py adopt `
  --practice-id practice-... --reviewer "业务负责人" --approval-id "BP-..."

python -X utf8 skills/market-data-foundry/scripts/analysis/business_practices.py context --area market-profile

# 不再适用时保留审计历史，而不是删除旧记录
python -X utf8 skills/market-data-foundry/scripts/analysis/business_practices.py retire `
  --practice-id practice-... --reviewer "业务负责人" --approval-id "BP-..." --reason "已被新的跨年口径取代"
```

## Guardrails

- Record可执行的操作，不记录笼统偏好、个人信息、访问令牌或未经验证的结论。
- `candidate` 不改变任何后续行为；只有 `adopted` 才会进入对应路由的工作上下文。
- `superseded` 与 `retired` 立即从生效上下文移除；替代记录必须以新的 `adopted` 事件明确落账。
- 用户本次指令、数据/证据契约、发布前预检与人工审批始终优先于历史实践。
- 当实践不再适用，不引用它；需要变更正式字段、公式或发布政策时，仍须修改对应契约并运行回归验证。
