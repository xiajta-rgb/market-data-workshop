# 源项目口径契约

源文件：`C:/Users/xmls/Desktop/利润测算项目代码/src/utils/calculations.js`、`src/utils/fba.js`、`src/utils/constants.js`。
本 Skill 的 `scripts/calculate_profit.py` 是无浏览器依赖的等价实现；若源项目发生变更，先重新比对上述文件，再修改脚本和本契约。

## 输入与单位

| 字段 | 单位/约定 | 备注 |
|---|---|---|
| `price`, `extremePrice` | USD/件 | 常规售价必须 ≥ 极限售价；极限售价缺失时源函数回退为 `price × 0.9` |
| `cost`, `packagingCost` | RMB/件 | 本 Skill 的包装费默认值为 ¥1；包装费保留在输出，但源项目当前毛利公式没有扣除包装费 |
| `weight` | kg/件 | FBA 档位按 `[min, max)` 区间匹配 |
| `regularShippingFee`, `extremeShippingFee` | USD/件 | 可手工覆盖；缺失时按 FBA 表自动带出 |
| `fbaBackendFee`, `extremeFbaBackendFee` | USD/件 | 实际是退货/后端费；可手工覆盖 |
| `adRatio`, `returnRate`, `storageLossRate` | 小数 | `0.15` 表示 15%；输入 `15%` 或 `15` 时脚本会在边界归一化 |
| `monthlySales`, `quantity` | 件 | 月销售额只用于展示：`售价 × 月销量`；不改变单件利润率 |
| `sizeType` | `1` 小号 / `2` 大号 | 未提供时按小号处理 |

## 固定参数

海运/空运/快递费分别为 `12 / 46 / 46.49 RMB/kg`，运输占比为 `1 / 0 / 0`，汇率为 `7 RMB/USD`，折算系数为 `0.992`，其他损耗为 `1 RMB/件`，默认仓储+坏货损失率为 `1%`。

## 公式

1. 佣金率：`price < 15 → 5%`；`15 ≤ price < 20 → 10%`；`price ≥ 20 → 17%`。
2. 佣金：`price × commissionRate`。
3. 头程 USD：`(12×海运占比 + 46×空运占比 + 46.49×快递占比) × weight ÷ 7`。
4. 头程 RMB：`headFee × 7`。
5. 退货损失：
   - `part1 = commission×0.2×returnRate + backendFee×returnRate`
   - `part2 = price×0.992×returnRate`
   - `part3 = (commission×0.992×7×returnRate + (cost+1+headCost)×returnRate) ÷ 7`
   - `returnLoss = part1 + part2 - part3`
6. 退货损失占比（显示为百分数）：`returnLoss ÷ price × 100`。
7. 全海运毛利率：`((price - price×佣金率 - 配送费)×7×0.992 - cost - 1 - headFee×7×0.992) ÷ 7 ÷ price`。
8. 预估净利润率：`grossMargin - adRatio - (returnLossRatio ÷ 100) - storageLossRate`。

`price = 0` 或汇率为 0 时，毛利率按源函数返回 `0`；退货损失占比在售价为 0 时使用安全分母 `1`。源函数对显式 `0` 的仓储率使用默认 `0.01`（JavaScript 的 `Number(x) || 0.01` 行为）。

## FBA 档位与极限场景

FBA 表的完整数据见 `fba-rules.json`。售价 `> $10` 使用高价列，否则使用低价列。常规和极限售价跨越 `$10` 时，两种场景使用同一重量档位但各自价格列；未跨越时，极限场景使用同尺寸前一档。小号第一档、 小号最高档、 大号第一档分别有源代码中的边界回退，脚本必须保留这些回退。

重量超出同尺寸表范围时，源项目使用该尺寸最后一档，不应静默报错；在业务报告中仍要标记为“超出标准档位”。

## 不进入利润公式的源项目字段

`packagingCost`、`quantity`、类目排名、标签和管理费是展示、筛选、参考或首单规划字段。不要把包装费、首单量或管理费擅自加入毛利率，除非用户明确要求扩展模型；扩展必须同时给出“源项目口径”和“扩展口径”。

## UI 警告与默认值

表单另有一个展示性预警：当极限毛利率低于 `grossMarginThreshold` 时提示风险，缺失阈值按 `0.38`（38%）处理；该阈值不参与净利润率公式。公式编辑器里的 `extremeShippingFeeRatio`、`headFeeRate`、`headCostRate` 和自定义佣金率是界面状态，当前 `calculations.js` 的实际计算仍以固定参数和佣金阶梯为准。

`useProfitCalculation` 的即时计算示例默认值为数量 100、售价 20、成本 30、重量 0.2 kg、月销量 500、广告比 10%、退货率 5%、包装费 2 RMB、常规/极限配送费 3/2.5 USD、后端费 1/0.8 USD；历史记录重置路径有另一组演示默认值。它们不是商业政策，不应覆盖用户提供的数据。
