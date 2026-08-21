# 路由：飞书发布

> **适用场景**：写入或更新 Base、T1/T2、在线工作簿、报告文档、URL 字段，或需要发布前预检和发布后读回。
>
> **前置条件**：已完成统一数据包和审批/预检所需证据；已解析 `assets/targets/default-feishu-target.json` 并核对目标。
>
> **阻断条件**：目标 token/table/view 不匹配；写入字段类型不符；校验失败；只收到写入回执而没有真实记录、链接和关键字段读回。
>
> **输出物**：标准附件、在线工作簿、原生中文报告、Base 批次，以及逐项 verified/published/readback 证据。

## 按需读取

- `delivery/full-delivery-contract.md`、`delivery/full-delivery-runbook.md`：完整交付顺序和必需资产。
- `delivery/feishu-report-workflow.md`、`contracts/feishu-two-table-model.md`：报告与 T1/T2 结构。
- `delivery/feishu-url-field-write.md`：URL 字段原始接口写入和读回。
- `delivery/publication-gates.md`：发布前预检、阻断和读回规则。
- `delivery/cloud-delivery-components.md`：云端工作簿、报告和 Base 组件。

## 执行

发布前运行 `scripts/validate_full_delivery.py`；它必须同时通过 `MDF-DELIVERY-DATA-2` 统一数据包校验、产物校验和线上目标读回。只有 `ok: true` 且目标、记录、链接和关键字段完成读回，才报告发布成功。
