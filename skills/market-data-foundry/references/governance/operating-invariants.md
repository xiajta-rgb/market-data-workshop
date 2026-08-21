<!-- 适用场景：执行任何市场数据路由，需要检查跨模块不变量时读取。 -->
<!-- 前置条件：已选定模式、数据包和当前阶段。 -->
<!-- 阻断条件：共享事实源、证据边界、写入顺序或读回要求被绕过。 -->
<!-- 输出物：不可变运行约束和失败即停止条件。 -->
# Operating invariants

1. The logical analysis grain is `rd_group + batch_no`. One T2 batch may link to many T1 small categories; `external_category_id` identifies each T1 record and is never part of the T2 batch key.
2. Raw source rows remain outside Base; Base is an index, lineage, link, and metric-snapshot layer.
3. Generated Base fields are read-only in publication payloads and must be read back.
4. Historical market analysis requires an explicit full-year or ordered 1–4-month season decision; current/near-30-day analysis creates no historical derived fields.
5. Auto-pivots use only product-semantic attributes; operational metadata requires an explicit dimension.
6. A report is a presentation layer, never a second calculation source; keep the refreshable workbook link beside every snapshot.
