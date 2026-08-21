<!-- 适用场景：启动分析、判断标准类目与跨类目模式或检查统一编排阶段时读取。 -->
<!-- 前置条件：已识别研究对象、来源和分析范围。 -->
<!-- 阻断条件：模式无法判定、样本边界不清或执行器绕过统一数据包。 -->
<!-- 输出物：模式选择、阶段状态、run_id 和 delivery-data.json 结构。 -->
# 两个一级分析模式与统一编排器

## 架构定位

`market-data-foundry` 只有一个总 Skill，但内部正式定义两个一级分析模式。两个模式共用数据读取、字段标准化、用户预合并明细校验、周期计算、指标口径、产出物引用、飞书发布和读回规则；模式差异只体现在样本定义、结构分析、工作簿扩展和报告呈现。

| 模式 ID | 中文名称 | 适用场景 | 默认产出策略 |
| --- | --- | --- | --- |
| `standard_category` | 标准类目分析 | 研究对象与单一亚马逊类目基本一致 | 固定 V2 工作簿、六章报告、商品定义优先决策链 |
| `nonstandard_cross_category` | 非标品跨类目分析 | 商品由视觉、功能、材质、场景定义，或一个对象分布于多个亚马逊类目 | 总体样本 + 严格子样本双口径、跨类目结构和商品定义边界 |

## 统一交付数据包

所有下游产出物只能消费同一份 `delivery-data.json`，不得由报告、工作簿或 Base 各自重新计算。服装项目的统一包必须在 `metrics.structures` 中保留面料维度，在 `evidence` 或历史结构中保留我司面料映射。统一包的顶层结构为：

```text
delivery-data.json
├── schema_version
├── run                 # run_id、模式、时间、编排器版本
├── mode                # 两个一级模式之一
├── sources             # 文件、工作表、角色、哈希、字段映射
├── populations         # overall / strict / excluded 及纳入规则
├── periods             # 年度、月度、旺季、同比基线
├── metrics             # 总量、结构、价格、款均、同比
├── evidence             # ASIN 覆盖、单表字段来源、限制
├── artifacts            # XLSX、在线工作簿、Docx、Base 资产引用
└── publication          # 目标、预检、审批、写入和读回状态
```

## 模式路由规则

1. 能够由单一、稳定的平台类目定义研究对象时，选择 `standard_category`。
2. 商品由属性/场景/功能定义，或源数据中存在多个有效类目路径时，选择 `nonstandard_cross_category`。
3. 无法判断时不得静默选择单一类目；编排器应输出 `requires_mode_confirmation`，并保留源类目分布。
4. 非标品模式默认生成 `overall` 与 `strict` 两个 population；严格样本必须是总体样本的可验证子集。

## 统一编排器

统一入口：

```powershell
python -X utf8 scripts/run_delivery.py --mode standard_category --inputs <source...> --output-dir <dir>
python -X utf8 scripts/run_delivery.py --mode nonstandard_cross_category --inputs <source...> --output-dir <dir>
```

编排器负责：

1. 校验模式、来源和目标；
2. 生成统一 `delivery-data.json` 骨架；
3. 记录来源哈希、角色、工作表选择器和执行阶段；
4. 将标准模式路由到固定 V2 流程；
5. 将非标品模式路由到跨类目 profile、双口径工作簿和专项报告流程；
6. 要求所有产出物回写同一个 `run_id`；
7. 在 Base 写入前后调用统一发布门禁和读回流程。

当前阶段的编排器先提供安全的 `plan` 与数据包初始化能力；`scripts/delivery/compose_delivery_data_v2.py` 仅作为旧数据包的兼容适配器，适配后的 `MDF-DELIVERY-DATA-2` 才是下游唯一输入。`run_delivery.py` 生成的 `planned` 骨架不得直接进入产物或发布；必须由模式执行器填充后再通过严格 V2 校验。各模式的期间处理、透视、模板渲染和飞书 CLI 仍作为受治理执行器接入，不允许绕过统一数据包直接发布。

## 不变量

- 标准模式和非标品模式不能互相改写样本口径。
- 报告、工作簿和 Base 指标必须来自同一个 `run_id`。
- 用户已整理明细表的 ASIN 覆盖和字段来源必须进入 `evidence`。
- 缺失指标保留字段位置，不用零值伪造。
- 非标品总体指标不得被命名为单一亚马逊类目指标。
- Base URL 字段必须使用 `{link, text: ""}` 对象并回读。
