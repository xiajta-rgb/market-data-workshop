"""The sole report-skeleton renderer for MDF-FULL-DELIVERY-V2."""
from __future__ import annotations

import argparse, html, json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
T=json.loads((ROOT/"assets"/"full-delivery-template-v2.json").read_text(encoding="utf-8"))

def main() -> None:
    p=argparse.ArgumentParser(); p.add_argument("--title",required=True); p.add_argument("--sections",required=True); p.add_argument("--output",required=True,type=Path); p.add_argument("--compatibility-test",action="store_true"); a=p.parse_args()
    if not a.compatibility_test: raise SystemExit("该脚本仅用于兼容性测试；正式交付必须使用 build_full_delivery_v2.py")
    sections=json.loads(Path(a.sections).read_text(encoding="utf-8"))
    if list(sections) != T["report_headings"]: raise SystemExit("sections must exactly match MDF-FULL-DELIVERY-V2 headings")
    card=sections[T["report_headings"][1]].get("cards",[])
    if len(card)!=4: raise SystemExit("核心指标必须提供四张卡")
    cards=[f'<column width-ratio="0.5"><callout emoji="📊" background-color="light-blue" border-color="blue"><p><b>{html.escape(x["label"])}</b><br/>{html.escape(x["value"])}<br/>{html.escape(x["scope"])}</p></callout></column>' for x in card]
    body=[]
    for heading in T["report_headings"]:
        payload=sections[heading]; body.append(f"<h1>{heading}</h1>")
        body.append(payload.get("content","<p>未提供/不可计算</p>"))
        if heading==T["report_headings"][1]: body.append(f"<grid>{''.join(cards[:2])}</grid><grid>{''.join(cards[2:])}</grid>")
    a.output.write_text("<title>"+html.escape(a.title)+"</title>"+"".join(body),encoding="utf-8")
if __name__=="__main__": main()
