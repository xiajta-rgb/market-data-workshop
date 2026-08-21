"""Fail closed unless a cloud delivery exactly matches MDF-FULL-DELIVERY-V2."""
from __future__ import annotations

import argparse, json, os, re, shutil, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = json.loads((ROOT / "assets" / "templates/full-delivery-template-v2.json").read_text(encoding="utf-8"))

def cli() -> str:
    return shutil.which("lark-cli.cmd") or shutil.which("lark-cli") or str(Path(os.environ["APPDATA"]) / "npm" / "lark-cli.cmd")

def call(args: list[str]) -> dict:
    command = [cli(), *args]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", shell=command[0].lower().endswith(".cmd"))
    if result.returncode: raise RuntimeError(result.stderr or result.stdout)
    payload = json.loads(result.stdout)
    if not payload.get("ok"): raise RuntimeError(json.dumps(payload, ensure_ascii=False))
    return payload["data"]

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--doc", required=True); parser.add_argument("--spreadsheet-token", required=True)
    args = parser.parse_args(); errors=[]
    try:
        content=call(["docs","+fetch","--doc",args.doc,"--scope","full","--as","user","--format","json"])["document"]["content"]
        headings=[re.sub(r"<[^>]+>", "", x).strip() for x in re.findall(r"<h1[^>]*>(.*?)</h1>",content,re.S)]
        if headings != TEMPLATE["report_headings"]: errors.append(f"报告章节不匹配: {headings}")
        if content.count("<grid") != TEMPLATE["report"]["grids"]: errors.append("KPI 网格数量不固定")
        if content.count("<whiteboard") != TEMPLATE["report"]["whiteboards"]: errors.append("决策图数量不固定")
        if not (5 <= content.count("<callout") <= 6): errors.append("决策信号和四张 KPI 卡不完整或被追加")
        tables=re.findall(r"<table\b.*?</table>",content,re.S)
        history=[x for x in tables if "图片" in x and "近一年销售额" in x]
        if len(history) != TEMPLATE["report"]["continuous_history_table"]: errors.append("历史款图片连续表数量不固定")
        if "MDF_HISTORY_IMAGE_" in content: errors.append("存在未完成图片占位符")
        sheets=call(["sheets","+workbook-info","--spreadsheet-token",args.spreadsheet_token,"--as","user"])["sheets"]
        actual=[x["sheet_name"] for x in sorted(sheets,key=lambda x:x["index"])]
        if actual != TEMPLATE["workbook_sheets"]: errors.append(f"工作簿子表不匹配: {actual}")
    except Exception as exc: errors.append(str(exc))
    print(json.dumps({"ok":not errors,"template_id":TEMPLATE["template_id"],"errors":errors},ensure_ascii=False))
    return 0 if not errors else 1
if __name__ == "__main__": raise SystemExit(main())
