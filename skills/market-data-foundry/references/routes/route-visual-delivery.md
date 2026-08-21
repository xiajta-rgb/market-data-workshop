# 路由：视觉交付

> **适用场景**：生成或修改 XLSX、DOCX、在线工作簿、报告图片、嵌入图片和原生图表/透视对象。
>
> **前置条件**：已完成数据包和内容结构；已确定需要本地文件、在线对象或两者的视觉交付。
>
> **阻断条件**：普通无样式数据范围；图片只是裸链接或占位符；在线对象未读回；静态预览通过但原生对象、表格样式或关键图片缺失。
>
> **输出物**：可读工作簿、原生透视/图表、嵌入图片、中文报告和视觉审计结果。

## 按需读取

- `delivery/visual-design-system.md`：共享颜色、字体、表格和工作簿视觉组件。
- `delivery/full-delivery-quality-loop.md`：多轮质量、稳定性和回归门禁。
- `contracts/analysis-depth-contract.md`：洞察深度、反证和呈现要求。
- `delivery/full-delivery-runbook.md`：图片、工作簿、报告和读回的阶段顺序。
- `delivery/html-delivery-contract.md`：HTML 卡片/嵌入的显示规则、稳定模块顺序、缺失字段清单和运行 manifest。
- `../../assets/registries/case-pool-registry.json`：可复用 HTML 案例的唯一白名单；未登记的测试、临时重跑和旧版页面默认不进入案例池。

文档结论区默认采用“语义卡片”表达：将总体判断、核心问题、关键证据、优先动作拆成独立卡片；每张卡片只承载一个结论，标题保持短句化，避免把多类结论堆在一个长段落或大卡片中。每个面向读者的分析表格下方都要紧接 2–4 条简洁结论，帮助读者直接获得发现、含义和取舍。

## 执行

所有工作簿和文档优先复用 `scripts/core/market_visuals.py` 及共享模板；HTML 卡片必须执行 `scripts/validate_market_history_html.py` 并保存 manifest/checklist。需要作为案例复用时，另行执行 `scripts/governance/validate_case_pool.py`；静态渲染、原生对象读回和最终视觉审计都通过后才进入发布路由。历史测试文件可以保留作证据，但不能自动获得案例资格。
