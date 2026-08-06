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
    check = subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).with_name("validate_insight_depth.py")), "--insights", str(insights)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check.returncode:
        raise RuntimeError("洞察深度门禁未通过：" + (check.stdout or check.stderr))


def decision_table(headers: list[str], rows: list[list[str]]) -> str:
    head = "".join(f"<th background-color=\"rgb(242,243,245)\"><p>{html.escape(value)}</p></th>" for value in headers)
    body = "".join("<tr>" + "".join(f"<td vertical-align=\"top\"><p>{html.escape(value)}</p></td>" for value in row) + "</tr>" for row in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def summary_tables(decisions: list[dict]) -> str:
    """Render the two fixed EA-D01 tables without inventing product scores."""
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
            "EP-D4、EP-P1、EP-P3、EB3；完成单款完整证据后再按 S1–S4 复验，不在类目层赋分。",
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
    return (
        decision_table(
            ["战略主题（D02承接）", "站内类目竞争 / EP-D4", "企业内部复盘事实（06）", "L1–L4 / A–E 创新事实（IP1）", "最终聚焦字段", "决策输出"],
            macro_rows,
        )
        + decision_table(
            ["优先级", "选品方向", "L1–L4 目标字段", "EP-P1 市场需求验证", "EP-P3 产品购买驱动力", "EB3 价格带商业验证", "历史复盘 / 验证边界"],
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
        call(["docs", "+update", "--doc", args.doc, "--command", "block_insert_after", "--block-id", h1.group(1), "--content", summary_tables(insights["planning_design_conclusions"]), "--as", "user", "--format", "json"])
    check = subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).with_name("validate_research_summary.py")), "--doc", args.doc], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check.returncode:
        raise RuntimeError("调研总结双表与 EA-D01 字段校验未通过：" + (check.stdout or check.stderr))
    print(json.dumps({"ok": True, "doc": args.doc, "modules": len(modules)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
