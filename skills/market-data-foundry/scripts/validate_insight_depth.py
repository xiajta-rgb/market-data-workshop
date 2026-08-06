"""Reject shallow or non-evidence-bounded insight payloads before insertion."""
from __future__ import annotations
import argparse,json,re
from pathlib import Path
def main():
 p=argparse.ArgumentParser(); p.add_argument('--insights',type=Path,required=True); a=p.parse_args(); d=json.loads(a.insights.read_text(encoding='utf-8')); errors=[]
 keys=['scope_analysis','signal_analysis','structure_analysis','history_analysis','conclusion']
 for key in keys:
  text=str(d.get(key,'')).strip()
  if len(text)<80: errors.append(f'{key}过短')
  if not re.search(r'\d',text): errors.append(f'{key}缺少数据事实')
 conclusion=str(d.get('conclusion',''))
 if sum(x in conclusion for x in ['销量','销售额','均价','款均销量'])<3: errors.append('总调研结论未综合核心指标')
 if not any(x in conclusion for x in ['增长','下降','高于','低于','变化']): errors.append('总调研结论缺少比较')
 chain=d.get('evidence_chain')
 keys={'主题','事实指标','比较基线','业务含义','反证条件','置信边界'}
 if not isinstance(chain,list) or len(chain)!=3: errors.append('缺少三条结论链')
 elif any(not isinstance(x,dict) or not keys <= set(x) or any(not str(x[k]).strip() for k in keys) for x in chain): errors.append('结论链字段不完整')
 decisions=d.get('planning_design_conclusions'); decision_keys={'决策主题','可采纳结论','数据依据','适用边界','不采纳条件'}
 if not isinstance(decisions,list) or len(decisions)!=3: errors.append('缺少三条企划设计采纳结论')
 elif any(not isinstance(x,dict) or not decision_keys <= set(x) or any(not str(x[k]).strip() for k in decision_keys) or not re.search(r'\d',str(x.get('数据依据',''))) for x in decisions): errors.append('企划设计采纳结论字段或数据依据不完整')
 print(json.dumps({'ok':not errors,'errors':errors},ensure_ascii=False)); return 0 if not errors else 1
if __name__=='__main__': raise SystemExit(main())
