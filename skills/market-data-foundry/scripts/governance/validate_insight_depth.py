"""Reject shallow or non-evidence-bounded insight payloads before insertion."""
from __future__ import annotations
import argparse,json,re
from pathlib import Path
def main():
 p=argparse.ArgumentParser(); p.add_argument('--insights',type=Path,required=True); p.add_argument('--policy',type=Path); a=p.parse_args(); d=json.loads(a.insights.read_text(encoding='utf-8')); errors=[]
 policy={}
 if a.policy and a.policy.is_file(): policy=json.loads(a.policy.read_text(encoding='utf-8'))
 signal_contract=policy.get('decision_signal_contract',{}) or {}
 min_cards=int(policy.get('card_count',{}).get('minimum',1)); max_cards=int(policy.get('card_count',{}).get('maximum',3))
 keys=['scope_analysis','signal_analysis','structure_analysis','history_analysis','conclusion']
 for key in keys:
  text=str(d.get(key,'')).strip()
  if len(text)<80: errors.append(f'{key}过短')
  if not re.search(r'\d',text): errors.append(f'{key}缺少数据事实')
 conclusion=str(d.get('conclusion',''))
 if sum(x in conclusion for x in ['销量','销售额','均价','款均销量'])<3: errors.append('总调研结论未综合核心指标')
 if not any(x in conclusion for x in ['增长','下降','高于','低于','变化']): errors.append('总调研结论缺少比较')
 if signal_contract.get('require_decision_signals'):
  signals=d.get('decision_signals')
  required_signal_keys=set(signal_contract.get('required_signal_fields',[]))
  if not isinstance(signals,list) or not signals: errors.append('缺少决策信号')
  elif any(not isinstance(item,dict) or not required_signal_keys <= set(item) or any((key not in {'facts','fact_ids'} and not str(item.get(key,'')).strip()) for key in required_signal_keys) for item in signals): errors.append('决策信号字段不完整')
 chain=d.get('evidence_chain')
 keys={'主题','事实指标','比较基线','业务含义','反证条件','置信边界'}
 require_refs=bool(a.policy)
 if not isinstance(chain,list) or len(chain)!=3: errors.append('缺少三条结论链')
 elif any(not isinstance(x,dict) or not keys <= set(x) or any(not str(x[k]).strip() for k in keys) or (require_refs and (not isinstance(x.get('证据引用',x.get('evidence_refs')),list) or not x.get('证据引用',x.get('evidence_refs')))) for x in chain): errors.append('结论链字段或证据引用不完整')
 reasoning_contract=policy.get('reasoning_contract',{}) or {}
 if reasoning_contract:
  reasoning=d.get('reasoning_chain')
  required_reasoning=set(reasoning_contract.get('required_fields',[]))
  max_items=int(reasoning_contract.get('max_items',3))
  if not isinstance(reasoning,list) or not reasoning or len(reasoning)>max_items: errors.append(f'推理链数量必须为1-{max_items}条')
  elif any(not isinstance(x,dict) or not required_reasoning <= set(x) or any(not str(x[k]).strip() for k in required_reasoning) or (reasoning_contract.get('require_fact_refs') and not isinstance(x.get('证据引用'),list)) for x in reasoning): errors.append('推理链字段或证据引用不完整')
 cards=d.get('product_definition_cards'); card_keys={'机会ID','交叉组合','机会分层','组合证据','我司承接','商品定义','适用边界','不采纳条件'}
 if cards is not None:
  if not isinstance(cards,list) or not min_cards <= len(cards) <= max_cards: errors.append(f'商品定义卡数量必须为{min_cards}-{max_cards}条')
  elif any(not isinstance(x,dict) or not card_keys <= set(x) or any(not str(x[k]).strip() for k in card_keys) for x in cards): errors.append('商品定义卡字段不完整')
  else:
   definition_keys={'具体开发什么','目标人群','穿着场景','版型','面料','内长','功能设计','建议价格带','产品角色'}
   for index,item in enumerate(cards,1):
    definition=item.get('商品定义') if isinstance(item.get('商品定义'),dict) else {}
    if not definition_keys <= set(definition) or any(not str(definition[k]).strip() for k in definition_keys): errors.append(f'第{index}张商品定义卡缺少商品配方字段')
    evidence=item.get('组合证据')
    if not isinstance(evidence,list) or not evidence or not any(re.search(r'\d',str(row)) for row in evidence): errors.append(f'第{index}张商品定义卡缺少数值组合证据')
    elif any(not isinstance(row,dict) or not str(row.get('事实ID','')).strip() or not str(row.get('事实','')).strip() or not str(row.get('比较基线','')).strip() or (bool(a.policy) and (not isinstance(row.get('指标'),dict) or not row.get('指标'))) for row in evidence): errors.append(f'第{index}张商品定义卡证据引用字段不完整')
 else:
  decisions=d.get('planning_design_conclusions'); decision_keys={'决策主题','可采纳结论','数据依据','适用边界','不采纳条件'}
  if not isinstance(decisions,list) or len(decisions)!=3: errors.append('缺少三条企划设计采纳结论')
  elif any(not isinstance(x,dict) or not decision_keys <= set(x) or any(not str(x[k]).strip() for k in decision_keys) or not re.search(r'\d',str(x.get('数据依据',''))) for x in decisions): errors.append('企划设计采纳结论字段或数据依据不完整')
 print(json.dumps({'ok':not errors,'errors':errors},ensure_ascii=False)); return 0 if not errors else 1
if __name__=='__main__': raise SystemExit(main())
