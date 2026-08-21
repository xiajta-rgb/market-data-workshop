<!-- 适用场景：生成本地 HTML 卡片、飞书文档 HTML 嵌入或历史任务 HTML 重跑时读取。 -->
<!-- 前置条件：已有统一 delivery-data.json、原始市场源、我司历史源和 HTML 生成结果。 -->
<!-- 阻断条件：固定槽位缺失、输出结构漂移、图片/链接泄漏、来源无法回溯或清单未生成。 -->
<!-- 输出物：HTML、稳定性 manifest、缺失字段清单、可复用的运行审计记录。 -->

# HTML 交付契约

## 当前唯一 HTML Profile

新生成的 HTML 统一使用 `MDF-HTML-PRODUCT-DEFINITION-V1`（模板版本 `1.2.0`）。页面按“项目总览 / 竞品市场透视 / 第三方品牌布局 / 我司历史产品 / 洞察与商品定义”五个架构层提供页内 Tab 切换；项目总览先呈现立项背景、意义、目标和按拆解维度分组的代表图，第三方品牌布局 Tab 单独呈现 Buybox 第三方卖家中至少 2 款品牌的产品布局，后续 Tab 再进入密集证据。Tab 只改变展示状态，不改变事实包、模块槽位、明细弹窗或统计口径。短裤 `complete-v2` 作为页面层级、透视模块和视觉密度的参考基线；它是历史参考产物，不再作为新的字段契约或生成入口。唯一生产编排入口为根目录 `scripts/build_market_history_html.py`，页面壳层由 `skills/market-data-foundry/scripts/core/market_history_html_renderer.py` 渲染；两者不得再各自维护 HTML 模板。

### 编排与渲染边界

- 根入口 `scripts/build_market_history_html.py` 只负责命令行参数和调用编排；`scripts/market_history_analysis.py` 负责流程协调；市场、历史产品和机会判断分别由 `scripts/market_history_market.py`、`scripts/market_history_owned.py`、`scripts/market_history_opportunity.py` 输出纯数据结果；HTML 片段由 `scripts/market_history_html_sections.py` 负责。
- renderer 只负责固定页面壳层、元数据、一级章节顺序和片段拼接，不读取源文件、不重算指标、不自行推断机会。
- 后续拆分分析模块时，必须通过稳定的分析上下文/片段接口接入 renderer；不得把新的 HTML f-string 或类目专用页面写回根生成器。
- 输出文件名必须使用具体类目 slug：`<category>-market-analysis.html`（例如 `shorts-market-analysis.html`）；只有历史兼容资产允许保留 `market-analysis.html`。生成器收到通用旧名且存在类目范围时，会自动归一为类目名，避免不同类目互相覆盖。

### 跨层变更闭环

HTML 是交付物，不是实现源。任何可见字段、指标口径、时间上下文、透视维度、二维热力图、事实组合、AI 洞察或页面结构变更，都必须先对照 `assets/registries/change-surface-contract.json`，并在同一变更中完成以下闭环：

| 层 | 责任 | 必须同步的实现/契约 |
|---|---|---|
| 语义注册 | 字段、别名、指标公式和版本 | `scripts/core/market_field_registry.py`、`references/contracts/market-field-registry.md` |
| 透视 schema | 行列维度、指标顺序、期间说明和可视化类型 | `scripts/core/market_pivot_schema.py`、`references/contracts/pivot-module-schema.md` |
| 事实生成 | 同源事实 ID、透视结果和组合候选 | `scripts/market_history_analysis.py`、`scripts/market_history_market.py`、`scripts/market_history_evidence.py` |
| 页面生成 | HTML 片段、统一 CSS/JS 和交互绑定 | `scripts/market_history_html_sections.py`、`scripts/core/market_history_html_renderer.py` |
| 洞察与校验 | AI 引用、事实一致性、失败回退和结构门禁 | `generate_module_insights.py`、`validate_insight_evidence.py`、`validate_market_history_html.py` |
| 交付治理 | Skill 路由、配置、回归和 manifest | `SKILL.md`、`validate_governance.py`、`scripts/tests/test_regressions.py`、`generate_market_report_v2.py` |

完成实现后必须从统一入口重新生成报告并运行跨层校验；禁止只在 `outputs/` 中手改 HTML、只改页面脚本而不更新注册表/契约，或只更新文档而不更新生成器和校验器。若任一层缺失，交付状态只能是证据报告，不能标记为完成。

### 资源与打包模式

HTML 构建阶段使用 `assets/html/mdf-product-definition-v1.css` 和
`assets/html/mdf-product-definition-v1.js` 两个共享资源。生成器提供两种发布模式：

- `inline`（默认）：将 CSS/JS 内嵌到单个 HTML，适合离线文件和飞书嵌入；
- `package`：输出 HTML 及相邻 `assets/` 目录，HTML 通过相对路径引用 CSS/JS，适合本地/Web 迭代。

两种模式共享同一模块片段和事实层；禁止在模块函数中重复维护 CSS 或内联事件处理器。数据条的静态轨道、中线和颜色由共享 CSS 负责，动态宽度只写入 `data-bar-width` / `data-bar-left` / `data-bar-value`，由共享 JS 在加载时应用，避免将动态展示值固化为 HTML 行内样式。图片仍按当前契约使用内嵌 data URI，源图片 URL 仅作为 `data-source-image-url` 溯源元数据保留。

机会卡固定使用 `product_definition_v1`，表头顺序必须严格保持：

```text
机会层级 → 交叉组合证据 → 组合洞察 → 我司缺口/承接
→ 商品定义（具体开发什么 / 商品配方） → 穿着场景 → 建议价格
→ 证据状态 → 适用边界 → 缺失输入/边界
```

`首批策略`、`开发动作`、`验证门槛` 和旧版 `给谁/场景` 不属于当前商品定义卡；旧版 HTML 可以保留用于历史复盘，但不得作为新模板或新报告复用。

## 显示规则

1. 固定模块槽位必须始终进入 HTML；整块无数据时保留标题和空状态“未提供/不可计算”，不得通过删模块改变页面骨架。槽位内的属性字段和数据行可随源覆盖变化。
2. 某个字段没有可用值时，不用 0 替代；该字段进入 `missing_fields` 清单，并从对应模块的展示列中省略。
3. 缺失字段不阻断其他有证据的模块，但缺失品牌、价格、周期或图片时必须在清单中明确记录。
4. HTML 只展示读者需要的事实、比较和简洁结论；字段缺口、来源哈希、推导方式和阻断原因进入 manifest，不堆在页面上。

## 稳定结构

默认模块顺序固定为：

```text
竞品市场周期 → 竞品小类结构 → 竞品属性透视 → 竞品品牌透视 → 竞品上架年份 × 面料透视 → 竞品价格带透视 → 第三方卖家 Top 品牌产品布局（独立 Tab）
→ 我司历史商品品类 → 我司历史研发组别透视 → 我司历史面料透视
→ 我司老品最早上架布局 → 我司历史代表款 → 商品洞察机会卡
```

其中“竞品属性透视”不是单一面料表：凡 `registries/attribute-pivot-registry.json` 中存在可用值的面料、版型、设计点、场景字段，均按同一表头顺序生成；常用组合由注册表的 `category_combination_preferences` 按品类选择：裤装优先版型×内长、场景×版型、场景×内长；上装默认场景×版型。组合透视必须使用树状二维行维度：第一列为一级属性字段，第二列为二级属性字段，一级属性按分组行合并展示，后续才是统一指标列。长文本只经过注册表规则提取为 `设计点标签`，不直接按整段文本分组。

竞品品牌透视的品牌名称旁显示 `Buybox卖家类型` 胶囊；第三方卖家 Top 品牌产品布局单独进入“第三方品牌布局”Tab，只保留至少 2 款的品牌，按当前可比周期销售额取 Top、品牌内按上架时间排列。该 Tab 先提供“第三方品牌布局洞察”总结，再提供第三方品牌经营透视表、 “品牌 × 面料成分”二维热力图和产品卡；总结必须基于同一第三方卖家筛选、Top 品牌集合和可比周期，回答品牌集中度、增长/单款效率、共同面料和上新节奏，并写明不把单一属性直接当商品配方的边界。热力图单元格展示款数与销量，颜色只用于识别布局集中点，不直接替代商品洞察。竞品价格带透视在本模块内提供“仅显示第三方卖家”按钮，切换前后仍使用同一价格带、款数、销量、销售额、均价、款均销量口径。上架年份×面料透视用于识别不同上架年份的面料布局，不用单一年度第一名推断策略。

竞品市场周期表统一使用年度两段等长 12 个月窗口，并补充每个年度的夏季旺季（6–8 月）和冬季旺季（11 月–次年 1 月）三个月汇总；表头为 `分析周期 / 款数 / 销量 / 销售额 / 均价 / 款均销量 / 旺季月均销量`，旺季月均销量=三个月销量÷3，年度行不重复填列。统计范围提醒只说明窗口和排除规则，不逐月罗列字段；固定跨周期款数可在每行显示，但模块说明必须明确其为固定去重款数；不输出有销量款数、动销率或活动子集均值。

所有单周期透视必须在副标题或 `pivot-meta` 明确“统计周期”；双周期透视在表头写出左右周期；上架年份 × 面料热力图明确横轴为上架年份。缺失时间上下文的指标表不得通过 HTML 交付校验。

我司历史商品品类与最早上架布局统一使用 `款数` 口径：历史商品品类按合并后的历史款统计，最早上架布局按历史款数统计；统一指标顺序为 `款数 / 销量 / 销售额 / 款均销量`。`记录数` 仅用于审计源记录，不进入上述两张汇报透视表；不在汇报 HTML 中使用 `件/记录`。

每个有数据的透视模块必须包含：表头、数据行、数据条（适用时）和 2–4 条语义结论卡片。属性/组合透视的结论不能只写“规模变化、结构效率”等通用句式，至少应从当前表识别主力结构、增长/收缩信号、效率信号中的两类，并给出占比、同比基线或相对整体款均效率；小样本变化必须显式标注，效率与整体持平或低于整体时必须如实表达。固定模块不得省略；只有字段级扩展可以不渲染，并写入缺失字段清单。

AI 洞察候选证据池不得重复抄录前序透视表的样本数、销量、销售额和同比列；这些数值保留在前序事实表，候选池只呈现序号、同源组合、基于比较的组合洞察和证据边界。四维决策价值矩阵并入四维决策信号矩阵，不再另起重复表；合并后的每行把综合依据并入“数据综合结论（含综合依据）”，同时给出落地动作和缺失输入/边界。决策信号矩阵不得用“某组合共 N 条”作为综合依据，至少要把市场规模/增长/价格或效率、属性效率、前三同源组合比较、反证组合和我司历史承接事实压缩成“事实—比较—含义—边界”。

商品洞察机会卡按“交叉组合 → 组合洞察 → 我司缺口/承接 → 商品定义”输出；商品定义将“具体开发什么”和已被证据证明的商品配方合并展示。机会卡只展示可读的同源组合名称，不在前端重复显示事实 ID 或证据序号，也不复制候选池的销量、销售额和同比；证据候选模式下不把候选事实伪装成商品定义，未形成经验证商品定义时只显示阻断说明。目标人群、穿着场景和建议价格仅在源表或经校验的 AI 字段实际提供时展示；没有提供时不渲染该列，统一写入缺失输入/边界。组合洞察必须由组合的款数、销量、销售额、款均效率、同比或时间布局事实生成，不得只列数据或使用空洞引导语。我司缺口必须来自当前竞品组合与我司历史品类、研发组别、面料或已知字段的对照，不能用无数据的通用判断替代。缺失的研发组别、面料或属性字段不硬渲染，写入缺失清单供后续补源。

开发动作、首批数量、补单规则和验证门槛属于 `development-extension` 可选模块。默认 HTML 不渲染这些列，也不因缺少这些字段阻断商品定义卡；只有用户明确要求开发计划、首批规划或上市验证时，才追加扩展模块并单独校验。

报告不再设置独立的“立项落点与收尾”或其他重复收束模块。所有洞察收束统一归入“商品洞察机会卡”：它同时承载交叉组合证据、机会分层、我司缺口/承接、商品定义和证据边界。若未启用开发扩展，不输出“首批多少、何时补单、何时停止”等执行承诺。

HTML 样式必须保留统一布局原语：单一 `.table-wrap` 横向滚动上下文、`.bar-track/.bar-fill` 数据条、`.conclusions/.conclusion` 结论卡片、响应式 `@media` 和受限内容宽度；生成器不得为单个模块另起一套表格骨架。

页面必须写入固定 `MDF-MODULE:<module_id>:START/END` 槽位标记；校验器按注册顺序检查每个槽位恰好出现一次。

## 清单最低字段

每次运行必须保存：

- `schema_version`、`run_id`、标题、生成时间；
- 市场源、delivery-data、历史源、布局源和 HTML 的 SHA-256；
- 周期族、可用字段、缺失字段及处理动作；
- 模块 `available / rendered / omitted / blocked` 状态；
- 表格数、结论区数、图片数、可见 URL 泄漏数、结构顺序检查；
- 生成器、Skill 契约和视觉参考的路径。
- 每个表的 `schema_name`；同类表必须使用 `comparative_v1`、`comparative_multi_v1` 或 `single_period_v1`。
- `analysis-facts.json` 的路径、源文件 SHA-256、事实层哈希和缓存命中状态；HTML 生成器与校验器应共享该事实层，校验器只有在事实层缺失时才回退读取原始源。
- `attribute_pivots`：单字段和组合透视的期望字段、已渲染字段、延后文本字段、注册表版本和覆盖门禁。

## 执行门禁

```powershell
python -X utf8 skills/market-data-foundry/scripts/validate_market_history_html.py `
  --html <html> `
  --market-source <xlsx-or-csv> `
  --market-delivery <delivery-data.json> `
  --history <history-products.json> `
  --layout-summary <product_layout_summary.json> `
  --output-dir <audit-dir> `
  --artifact-name <shorts-or-hoodies>
```

`BLOCK` 不得进入发布；`WARN` 必须在交付说明中保留；只有 `PASS` 且 manifest、HTML 与源文件哈希一致时，才具备进入候选复用范围的资格。是否真正进入案例池，还必须通过 `assets/registries/case-pool-registry.json` 的显式登记和 `scripts/governance/validate_case_pool.py` 校验；测试、临时重跑、旧版页面和未验收文档默认排除。
