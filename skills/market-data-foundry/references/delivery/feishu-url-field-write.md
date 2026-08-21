<!-- 适用场景：向 Base 的 URL 字段写入在线工作簿、报告或附件链接时读取。 -->
<!-- 前置条件：已确认目标字段为 text/style=url，并取得真实 record_id。 -->
<!-- 阻断条件：字段类型不符、只写纯 URL、未读回 link/text 或只核对当前记录。 -->
<!-- 输出物：URL 字段写入结果、全表记录核对和链接读回证据。 -->
# 飞书多维表 URL 字段写入规则

适用于 T2 批次中的“在线工作簿”“报告文档”等 `text` 字段且 `style.type=url` 的字段。

## 结论

不要用 `lark-cli base +record-batch-update` 或 `+record-upsert` 写 URL 字段。快捷命令把纯 URL 当作显示文本，并自动生成同值的超链接，造成“文本”和“超链接”同时变成 URL。

使用原始记录接口，提交结构化值：

```json
{
  "fields": {
    "在线工作簿": {
      "link": "https://.../sheets/...",
      "text": ""
    },
    "报告文档": {
      "link": "https://.../docx/...",
      "text": ""
    }
  }
}
```

调用：

```powershell
lark-cli api PUT "/open-apis/bitable/v1/apps/<base_token>/tables/<table_id>/records/<record_id>" `
  --data "@payload.json" --as user --json
```

飞书服务端会根据 URL 自动生成标题文本；这不是调用方硬编码的命名。调用方不要传 URL 作为 `text`，不要传 Markdown 链接，不要使用零宽字符或空格伪造空标题。

## 必须的核验流程

1. 用 `+field-get` 确认字段为 `type=text` 且 `style.type=url`。
2. 用原始 `GET` 读取目标记录，确认当前 `link` 与 `text` 的真实结构。
3. 写入时只提交目标 URL 字段，保留其他字段；不要把完整记录猜测后覆盖回去。
4. 读取原始记录确认：`link` 是目标 URL，`text` 由飞书自动生成，不是调用方传入的 URL 或自定义标题。
5. 如果需要清空链接，使用字段值 `null` 并读回确认；批量清空前必须用 `+record-list` 获取全表真实 `record_id_list`，不能只处理当前选中的记录或凭截图猜行号。
6. 批量写回前，先按批次号映射记录 ID；只把链接写回目标批次，其他历史批次保持原状态。

## 失败方式

- 纯 URL 字符串：会得到 `text=URL` 与 `link=URL`。
- `[ ](URL)`、`[](URL)`、零宽字符：CLI/服务端解析结果不稳定，可能把整段或 URL 尾部写入文本。
- 先读一个 record_id 再清空整张表：会漏掉其他批次；必须先列出全表记录并逐条核验。
- 只看 CLI 的 Markdown 展示：`[text](link)` 是展示格式，不等同于底层字段结构；需要用 `lark-cli api GET ...` 检查 `link`/`text` 对象。
