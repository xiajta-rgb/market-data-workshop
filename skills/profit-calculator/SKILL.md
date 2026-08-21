---
name: profit-calculator
description: "按 C:/Users/xmls/Desktop/利润测算项目代码 的源代码口径执行商业兑现利润模型测算：常规/极限售价、成本、重量、FBA配送费与后端费、头程、佣金、退货损失、广告比、仓储坏货损失、月销售额和大类排名。用户要求利润测算、售价/成本可行性、亚马逊FBA费用、极限价格、利润率敏感性、批量利润导入或复刻该项目公式时使用；支持单条 JSON、批量 JSON/TSV 和历史记录标签参考区间，必须给出中间项、单位、缺失输入和源项目/扩展口径区别。"
---

# 利润测算模型

使用本 Skill 将用户给出的商品参数转成可审计的常规与极限利润结果。核心实现位于 `scripts/calculate_profit.py`，其公式和边界行为复刻桌面源项目；详细公式、单位和 FBA 特殊档位见 `references/source-parity.md`，完整档位表见 `references/fba-rules.json`，大类排名映射见 `references/rank-sales-data.json`。

## 工作流

1. 识别输入来源、币种、单位、统计期间和业务问题。优先读取用户提供的结构化数据；不要从市场报告臆造成本、重量、广告比或退货率。
2. 校验必填项：常规售价、极限售价（或允许源项目回退为常规售价的 90%）、成本 RMB、重量 kg、常规/极限配送费或可用于自动查档的 `sizeType`。校验常规售价 ≥ 极限售价，并把百分比统一为小数存储。
3. 对配送费缺失的记录按重量、尺寸和两种售价是否跨越 `$10` 自动查 FBA 档位；用户明确手填的配送费/后端费优先保留，并同时报告“源表自动值”和“覆盖值”。
4. 调用 `scripts/calculate_profit.py` 计算 `regular` 与 `extreme` 两个场景。单条记录用 JSON 对象，批量用对象数组或 `{ "records": [...] }`；复杂输入不要重写公式，直接调用脚本。
5. 输出每个场景的中间项：佣金率/佣金、头程 USD/RMB、配送费、后端费、退货损失及占比、全海运毛利率、广告/仓储扣除和预估净利润率；同时输出 FBA 规则索引、管理费提示和由月销量推导的大类排名。
6. 若用户询问“能否商业兑现”，把常规/极限场景并列，指出净利润率是否为负、极限售价下降造成的百分点损失、最大不确定输入和需要补证的数据。只有用户给出目标利润率时才做目标差距或反推；反推结果标为“基于源公式的数学情景”，不得写成已批准售价。
7. 进行数量级检查：美元与人民币不可混算；百分比不得重复乘除 100；配送费必须落在相应 FBA 档位；重量超出档位时标记为“源项目使用同尺寸最后档，需业务确认”。

## 源项目兼容规则

- 以 `src/utils/calculations.js` 为利润公式唯一权威，不把 UI 展示字段自动加入利润公式。本 Skill 将 `packagingCost` 默认展示为 ¥1；源项目公式仍不自动扣包装费。只有用户明确要求扩展口径时，才把包装费计入成本并同时报告两套结果。
- 佣金阶梯为 `<15 → 5%`、`15–<20 → 10%`、`≥20 → 17%`；百分比内部统一使用小数。
- 默认海运头程使用 `12 RMB/kg`、汇率 `7`、折算系数 `0.992`；固定其他损耗 `1 RMB/件`、仓储+坏货损失 `1%`。
- 极限配送费不是简单乘比例：同价位时使用同尺寸前一档，跨越 `$10` 时使用同一重量档的另一价格列，并保留小号首档、小号最高档、大号首档的源代码回退。
- 源项目还有一个展示性预警：极限毛利率低于 `grossMarginThreshold` 时提示风险，缺失阈值按 38%；该阈值不参与净利润率。公式编辑器里的可调参数不改变当前 `calculations.js` 的固定口径。
- 源项目对售价为 0、汇率为 0、缺失数值和显式仓储率 0 有 JavaScript `Number(x) || default` 行为；脚本保留该行为并在报告中标记风险，不要悄悄改成另一套财务规则。
- `reference_ranges(records, tags)` 按标签交集求历史售价、极限售价、成本和毛利率阈值的正值最小/最大；无匹配时返回全零区间。只有用户提供历史记录时才调用。

## 输出契约

返回 JSON 或等价表格，至少包含：

- `regular`：`type=常规测算`、常规售价和费用链路。
- `extreme`：`type=极限测算`、极限售价和费用链路。
- `derived.mainCategoryRank`：按 `monthlySales` 映射的预估大类排名。
- `derived.managementFeeRmb`：仅展示用的重量联动管理费。
- `derived.fba`：规则索引、重量范围、常规/极限配送费与后端费。

脚本按源项目保持率的小数值；最终自然语言/表格呈现时同时给出小数值和人类可读百分比。所有金额注明 USD 或 RMB；缺失或用户覆盖的输入单独列出，不用 0 伪装成已知。

## 资源与验证

- 运行 JSON：`python -X utf8 skills/profit-calculator/scripts/calculate_profit.py --input input.json --pretty`；运行源项目 25 列 TSV：`Get-Content input.tsv -Raw | python -X utf8 skills/profit-calculator/scripts/calculate_profit.py --tsv --pretty`。
- 标准输入也可直接传 JSON；使用 `--output result.json` 保存 UTF-8 结果。
- 先运行 `python -X utf8 -m py_compile skills/profit-calculator/scripts/calculate_profit.py`，再用一个跨 `$10` 且跨 FBA 档位的样例验证常规/极限费用不同。
- 修改源项目公式、FBA 表或排名映射时，同步更新 `references/source-parity.md`、对应 JSON 和脚本，并运行 `python -X utf8 C:/Users/xmls/.codex/skills/.system/skill-creator/scripts/quick_validate.py skills/profit-calculator`。
