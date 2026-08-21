"""Normalize a one-sheet source that already contains annual and seasonal aggregates."""
from __future__ import annotations
import argparse, csv
from pathlib import Path
from openpyxl import load_workbook

KEEP = ["ASIN","详细参数","品牌","商品标题","商品详情页链接","父ASIN","大类目","大类BSR","小类目","小类BSR","价格($)","评分数","评分","上架时间","上架年份","卖家所属地","款数","内长","腰头设计","风格场景","面料成分","面料风格","口袋","版型","其他核心卖点","价格段","图片链接"]
MEASURES = {
    "202406-08春夏旺季月均销量": "2024春夏旺季月均销量",
    "202506-08春夏旺季月均销量": "2025春夏旺季月均销量",
    "202401-12总销量": "2024全年销量",
    "202501-12总销量": "2025全年销量",
    "202406-08春夏旺季月均销售额": "2024春夏旺季月均销售额",
    "202506-08春夏旺季月均销售额": "2025春夏旺季月均销售额",
    "202401-12总销售额": "2024全年销售额",
    "202501-12总销售额": "2025全年销售额",
    "去年旺季月均价": "2024春夏旺季月均价",
    "今年旺季月均价": "2025春夏旺季月均价",
    "去年均价": "2024全年均价",
    "今年均价": "2025全年均价",
}
def main() -> int:
    ap=argparse.ArgumentParser(); ap.add_argument("source"); ap.add_argument("--sheet",required=True); ap.add_argument("--output",required=True); a=ap.parse_args()
    ws=load_workbook(a.source,read_only=True,data_only=True)[a.sheet]
    headers=[cell.value for cell in next(ws.iter_rows(min_row=1,max_row=1))]
    missing=[x for x in ["ASIN","小类目",*MEASURES] if x not in headers]
    if missing: raise ValueError(f"缺少字段: {missing}")
    selected=[x for x in KEEP if x in headers]
    lookup={h:i for i,h in enumerate(headers)}
    out=Path(a.output); out.parent.mkdir(parents=True,exist_ok=True)
    with out.open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,fieldnames=[*selected,*MEASURES.values()]); w.writeheader()
        for row in ws.iter_rows(min_row=2,values_only=True):
            item={h:row[lookup[h]] for h in selected}
            item.update({target:row[lookup[source]] for source,target in MEASURES.items()})
            w.writerow(item)
    print({"ok":True,"rows":ws.max_row-1,"output":str(out),"measures":list(MEASURES.values())})
    return 0
if __name__ == "__main__": raise SystemExit(main())
