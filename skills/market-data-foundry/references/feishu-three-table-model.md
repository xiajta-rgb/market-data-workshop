# Feishu Base: three-table category registry

## Principle

The relationship is T1 `类目主表` 1-to-many T2 `类目分析批次表`, and T1/T2 1-to-many T3 `类目年度汇总视图`. T2 has the authoritative analysis history. T3 is a refreshed latest-valid materialized view for BI; no raw detail rows are copied into Base.

## T1 类目主表

Primary field: `类目唯一ID`.

Fields: `类目名称`, `一级类目`, `二级类目`, `三级类目`, `站点`, `类目基础属性`, `类目状态`, `备注`, `创建时间`, `更新时间`.

## T2 类目分析批次表

Primary field: `批次唯一ID`, generated exactly as `{category_id}::{rd_group}::{batch_no}`.

Fields: `关联类目` (link T1), `研发组别`, `批次编号`, `分析年份`, `分析期间类型`, `分析期间`, `分析目的`, `分析状态`, `负责人`, `明细数据链接`, `复盘报告链接`, `明细文件指纹`, `明细行数`, `指标定义版本`, `汇总指标快照`, `销量`, `销售额`, `商品款数`, `活跃品牌数`, `平均成交价`, `同比`, `CR3`, `HHI`, `开始时间`, `完成时间`, `创建时间`, `更新时间`.

T2 may reference T1 only through `关联类目`; the generated primary key is the idempotency key, not a second category dimension.

## T3 类目年度汇总视图

Primary field: `年度汇总唯一ID`, generated as `{category_id}::{rd_group}::{analysis_year}`.

Fields: `关联类目` (link T1), `最新有效批次` (link T2), `研发组别`, `分析年份`, `有效批次编号`, `明细数据链接`, `销量`, `销售额`, `商品款数`, `活跃品牌数`, `平均成交价`, `同比`, `CR3`, `HHI`, `刷新时间`, `刷新依据`.

## Safe publish sequence

1. Verify `lark-cli auth status --json --verify` and use `--as user`.
2. Create/resolve the Base; list tables and fields. Keep returned IDs in a local ignored deployment receipt.
3. Upsert T1 by `类目唯一ID`; read it back.
4. Upsert T2 by `批次唯一ID`, including external Drive URL, fingerprint, validation status, and snapshot; read it back.
5. Select the newest valid T2 for each category/group/year, upsert T3 by `年度汇总唯一ID`, and read it back.
6. Never write formula/lookup/system fields as ordinary values. Use batches of at most 200 and serialize writes to one table.
