"""Insert validated analysis text without changing the fixed report structure."""

from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
import sys
from pathlib import Path


CLI = r"C:\Users\xmls\AppData\Roaming\npm\node_modules\@larksuite\cli\bin\lark-cli.exe"


def call(args: list[str]) -> dict:
    process = subprocess.run([CLI, *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if process.returncode:
        raise RuntimeError(process.stderr or process.stdout)
    payload = json.loads(process.stdout)
    if not payload.get("ok"):
        raise RuntimeError(json.dumps(payload, ensure_ascii=False))
    return payload


def fetch(doc: str) -> str:
    return call(["docs", "+fetch", "--doc", doc, "--detail", "full", "--as", "user", "--format", "json"])["data"]["document"]["content"]


def require_depth(insights: Path) -> None:
    validator = Path(__file__).resolve().parent / "governance" / "validate_insight_depth.py"
    check = subprocess.run([sys.executable, "-X", "utf8", str(validator), "--insights", str(insights)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check.returncode:
        raise RuntimeError("洞察深度门禁未通过：" + (check.stdout or check.stderr))


def decision_table(headers: list[str], rows: list[list[str]]) -> str:
    head = "".join(f"<th background-color=\"rgb(242,243,245)\"><p>{html.escape(value)}</p></th>" for value in headers)
    body = "".join("<tr>" + "".join(f"<td vertical-align=\"top\"><p>{html.escape(value)}</p></td>" for value in row) + "</tr>" for row in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def summary_tables(decisions: list[dict], cards: list[dict] | None = None) -> str:
    """Render product definitions first; retain the two fixed legacy tables for compatibility."""
    product_block = ""
    if cards:
        product_rows: list[list[str]] = []
        for card in cards:
            combo = card.get("交叉组合", {})
            definition = card.get("商品定义", {})
            combo_text = " × ".join(str(combo.get(key, "")) for key in ("小类目", "面料成分", "版型", "内长", "功能设计", "场景", "价格带") if str(combo.get(key, "")).strip())
            product_rows.append([
                str(card.get("机会ID", "")), str(card.get("机会分层", "")), combo_text,
                str(card.get("我司承接", "")), str(definition.get("具体开发什么", "")),
                str(definition.get("目标人群", "")), str(definition.get("穿着场景", "")),
                "；".join(f"{key}：{definition.get(key, '')}" for key in ("版型", "面料", "内长", "功能设计", "建议价格带", "产品角色")),
                str(card.get("适用边界", "")), str(card.get("不采纳条件", "")),
            ])
        product_block = decision_table(["机会ID", "机会分层", "同源交叉组合", "我司承接", "具体开发什么", "目标人群", "穿着场景", "商品配方", "适用边界", "不采纳条件"], product_rows)
    macro_rows: list[list[str]] = []
    micro_rows: list[list[str]] = []
    for index, item in enumerate(decisions, 1):
        topic = str(item["决策主题"])
        conclusion = str(item["可采纳结论"])
        evidence = str(item["数据依据"])
        boundary = str(item["适用边界"])
        rejection = str(item["不采纳条件"])
        price = next(iter(re.findall(r"\d+(?:[–-]\d+)?美元", conclusion + evidence)), "由目标单款价格带复验")
        macro_rows.append([
            topic, evidence,
            "我司历史表现仅作 06 事实维护与复盘，不回写单款原始评分。",
            "以源表可用拆解字段锚定 L1–L4；A–E 创新事实须保留可追溯证据。",
            "洞察、创新、爆款、矩阵四维；完成单款完整证据后再做综合复验，不在类目层赋分。",
            conclusion,
        ])
        micro_rows.append([
            f"P{index}", topic,
            "L1–L4 目标字段由源表拆解与目标单款商品页共同确认。",
            evidence,
            "留存主图、卖点、材质、设计、功能、场景与问答，且不以趋势热度替代需求或购买驱动力。",
            price,
            f"{boundary}；{rejection}。历史表现仅作 06 复盘，评分和赛道须在单款证据完整后复验。",
        ])
    return product_block + (
        decision_table(
            ["战略主题（D02承接）", "洞察（市场力）", "矩阵（历史成功与当前布局）", "创新（创新力）", "最终聚焦字段", "决策输出"],
            macro_rows,
        )
        + decision_table(
            ["优先级", "选品方向", "L1–L4 目标字段", "洞察（市场力）", "创新（创新力）", "爆款兑现输入", "矩阵承接 / 验证边界"],
            micro_rows,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--doc", required=True)
    parser.add_argument("--insights", type=Path, required=True)
    args = parser.parse_args()
    insights = json.loads(args.insights.read_text(encoding="utf-8"))
    require_depth(args.insights)
    modules = [
        ("一、数据范围与口径", "范围与口径分析", insights["scope_analysis"]),
        ("二、决策信号与核心指标", "决策信号解读", insights["signal_analysis"]),
        ("三、市场结构", "市场结构洞察", insights["structure_analysis"]),
        ("四、我司历史产品表现", "我司历史表现解读", insights["history_analysis"]),
    ]
    for heading, title, body in modules:
        document = fetch(args.doc)
        if title in document:
            continue
        hit = re.search(r'<h1 id="([^"]+)"[^>]*>' + re.escape(heading) + r'</h1>', document)
        if not hit:
            raise RuntimeError(f"缺少固定章节：{heading}")
        call(["docs", "+update", "--doc", args.doc, "--command", "block_insert_after", "--block-id", hit.group(1), "--content", f"<h2>{title}</h2><p>{html.escape(body)}</p>", "--as", "user", "--format", "json"])
    document = fetch(args.doc)
    h1 = re.search(r'<h1 id="([^"]+)"[^>]*>五、调研总结</h1>', document)
    if not h1:
        raise RuntimeError("缺少固定章节：五、调研总结")
    section = document[h1.end():]
    next_h1 = re.search(r"<h1\b", section)
    section = section[:next_h1.start()] if next_h1 else section
    if not re.search(r"<table\b", section):
        decisions = insights.get("planning_design_conclusions", [])
        call(["docs", "+update", "--doc", args.doc, "--command", "block_insert_after", "--block-id", h1.group(1), "--content", summary_tables(decisions, insights.get("product_definition_cards")), "--as", "user", "--format", "json"])
    validator = Path(__file__).resolve().parent / "governance" / "validate_research_summary.py"
    check = subprocess.run([sys.executable, "-X", "utf8", str(validator), "--doc", args.doc], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check.returncode:
        raise RuntimeError("调研总结双表与 EA-D01 字段校验未通过：" + (check.stdout or check.stderr))
    print(json.dumps({"ok": True, "doc": args.doc, "modules": len(modules)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
