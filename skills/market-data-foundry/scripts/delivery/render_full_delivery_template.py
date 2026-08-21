"""Compatibility validator for MDF-FULL-DELIVERY-V2.

This script used to emit a second, lightweight HTML skeleton.  It now only
validates the compatibility payload and writes JSON; all new HTML belongs to
the canonical product-definition generator.
"""
from __future__ import annotations

import argparse, json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
T=json.loads((ROOT/"assets"/"templates/full-delivery-template-v2.json").read_text(encoding="utf-8"))

def main() -> None:
    p=argparse.ArgumentParser(); p.add_argument("--title",required=True); p.add_argument("--sections",required=True); p.add_argument("--output",required=True,type=Path); p.add_argument("--compatibility-test",action="store_true"); a=p.parse_args()
    if not a.compatibility_test: raise SystemExit("该脚本仅用于兼容性测试；正式交付必须使用 build_full_delivery_v2.py")
    sections=json.loads(Path(a.sections).read_text(encoding="utf-8"))
    if list(sections) != T["report_headings"]: raise SystemExit("sections must exactly match MDF-FULL-DELIVERY-V2 headings")
    card=sections[T["report_headings"][1]].get("cards",[])
    if len(card)!=4: raise SystemExit("核心指标必须提供四张卡")
    result = {
        "profile": "MDF-FULL-DELIVERY-V2",
        "title": a.title,
        "headings": list(sections),
        "card_count": len(card),
        "html_renderer": "disabled",
        "message": "完整交付兼容测试不再生成第二套 HTML；正式 HTML 统一使用 MDF-HTML-PRODUCT-DEFINITION-V1。",
    }
    a.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
if __name__=="__main__": main()
