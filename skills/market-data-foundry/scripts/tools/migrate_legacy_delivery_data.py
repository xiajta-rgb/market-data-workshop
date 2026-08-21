"""One-time migration of an already published V2 batch into the canonical data package."""
from __future__ import annotations
import argparse,json
from pathlib import Path
def main():
 p=argparse.ArgumentParser(); p.add_argument('--period-metrics',type=Path,required=True); p.add_argument('--history',type=Path,required=True); p.add_argument('--output',type=Path,required=True); p.add_argument('--category',required=True); p.add_argument('--attribute',required=True); p.add_argument('--brand',required=True); p.add_argument('--price',required=True); a=p.parse_args()
 hist=json.loads(a.history.read_text(encoding='utf-8')).get('products',[])
 periods=json.loads(a.period_metrics.read_text(encoding='utf-8'))
 def label(value):
  value=str(value)
  if value.startswith('24') and value.endswith('01-12总'): return '2024全年'
  if value.startswith('25') and value.endswith('01-12总'): return '2025全年'
  if value.startswith('24') and value.endswith('11-01旺季月均'): return '2024旺季月均'
  if value.startswith('25') and value.endswith('11-01旺季月均'): return '2025旺季月均'
  if value == '月': return '旺季月'
  return value
 for row in periods: row['分析周期']=label(row.get('分析周期',''))
 data={'schema_version':'MDF-DATA-CONTRACT-1','market_periods':periods,'history_style_count':len(hist),'structure_dimensions':{'category':a.category,'attribute':a.attribute,'brand':a.brand,'price':a.price},'structure_summary':{'top_categories':[],'top_brands':[]},'history_metrics':{'近一年销量合计':sum(float(x.get('近一年销量') or 0) for x in hist),'近一年销售额合计':sum(float(x.get('近一年销售额') or 0) for x in hist)}}
 a.output.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({'ok':True,'output':str(a.output),'period_count':len(periods)},ensure_ascii=False))
if __name__=='__main__': main()
