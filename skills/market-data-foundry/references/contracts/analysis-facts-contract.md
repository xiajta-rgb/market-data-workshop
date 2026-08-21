<!-- 适用场景：统一市场源读取、事实层生成、HTML/校验/其他产物共享时读取。 -->
<!-- 前置条件：来源路径和统一 delivery-data.json 已确认。 -->
<!-- 阻断条件：事实层源哈希不匹配、不同产物独立重算或缓存使用了旧源。 -->
<!-- 输出物：analysis-facts.json、SHA-256 绑定的源缓存和事实层审计信息。 -->

# 分析事实层契约

所有下游分析和渲染器优先消费同一份 `analysis-facts.json`。事实层不是新的业务口径，而是对统一 `delivery-data.json` 和标准化市场明细的可复用读取视图。

事实层必须记录：

- 市场源路径、SHA-256、行数和字段列表；
- delivery-data、我司历史源和布局源的 SHA-256；
- 周期对、类目/属性结构和同源交叉组合摘要；
- AI 洞察使用的同源组合证据包路径、哈希、事实 ID 数量和策略版本；
- 决策信号模型版本、五类信号层状态、可输出信号和缺失输入；
- 历史范围、事实层哈希和源缓存命中状态。

原始 Excel/CSV 只在事实层建立或缓存失效时解析。HTML、工作簿、飞书报告和校验器不得各自重新实现源读取与周期识别。事实层源哈希不匹配时必须阻断，不能静默继续。每个 HTML 输出目录只允许一个 `analysis-facts.json`；不得再生成按 HTML 文件名派生的第二份 facts 文件。

当前实现：

- `scripts/core/analysis_cache.py`：按源 SHA-256 缓存标准化 DataFrame；
- `scripts/core/analysis_facts.py`：生成 `MDF-ANALYSIS-FACTS-1` 事实层；
- `scripts/build_market_history_html.py`：生成 HTML 时同时写出 `analysis-facts.json`；
- `scripts/market_history_evidence.py`：把升维后的同源组合和源记录引用编成带事实 ID 的 `insight-evidence.json`；
- `skills/market-data-foundry/scripts/governance/validate_insight_evidence.py`：校验 AI 引用的事实 ID、结构化指标与证据包逐值一致；
- `scripts/validate_market_history_html.py`：优先读取同目录事实层并检查源哈希。
