# 路由：服装分析

> **适用场景**：研究服装类目，或数据包含面料成分、面料风格、版型、腰头、口袋、场景、内长、卖点等商品属性。
>
> **前置条件**：已生成统一 `delivery-data.json`；已确认市场源、我司产品表现源、类目范围和期间。
>
> **阻断条件**：把面料或可用属性降级为泛化描述；用缺失字段替代真实字段；没有字段覆盖审计；服装洞察缺少商品取舍和数值证据。
>
> **输出物**：字段覆盖审计、属性透视、面料战略分析、商品机会、我司历史承接和报告中的可执行企划结论。

## 按需读取

- `apparel-dimension-framework.md`：服装维度和字段归属。
- `material-strategy-analysis.md`：面料战略分析与硬门禁。
- `product-layout-analysis.md`：我司历史产品、上架时间、成功率和图片规则。
- `ea-d01-最终字段口径.md`：最终报告和决策表字段字典。

## 执行

```powershell
python -X utf8 scripts/audit_apparel_dimensions.py --input <source> --output <audit.json>
```

缺失字段只报告覆盖状态，不阻断其他仍有证据的维度；但发布前必须阻断无证据的泛化结论。
