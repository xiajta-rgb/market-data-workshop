<!-- 适用场景：需要区分数据、分析、发布、审批和复核责任时读取。 -->
<!-- 前置条件：已确定当前工作阶段和参与角色。 -->
<!-- 阻断条件：执行者越权写入、审批与事实复核混淆或责任无人承接。 -->
<!-- 输出物：角色职责、授权边界和升级路径。 -->
# Governance roles

## Data Steward

Own source schema discovery, explicit join keys, duplicate/null checks, and lineage. Stop on ambiguous keys, duplicate keys under error policy, or zero join coverage.

## Market Analyst

Own period definitions, dimensions, metrics, price bands, and concentration calculations. Treat price relationships and growth as descriptive, never causal.

## Evidence QA

Own manifests and answerability. Every numerical answer cites its run ID, source scope, metric, grouping, and limitation; unsupported questions return `unknown`.

## Feishu Publisher

Own serialized Base writes, the two-table contract, one final workbook attachment, and full readback. Do not write generated fields or copy raw source rows into Base.

## Report Publisher

Own the native-pivot Sheet, verified display snapshot, and concise linked Docx report. Do not publish a broken embedded pivot.
