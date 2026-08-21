"""Validate the canonical market-data package before any report or Base publication."""
from __future__ import annotations

# Allow direct execution from a categorized subdirectory.
import sys as _sys
from pathlib import Path as _Path
_SCRIPTS_ROOT = _Path(__file__).resolve().parents[1]
if str(_SCRIPTS_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_SCRIPTS_ROOT))
import argparse,json
from pathlib import Path
from core.delivery_data_view import legacy_view

ROOT=Path(__file__).resolve().parents[2]
SPEC=json.loads((ROOT/'assets'/'contracts/full-delivery-data-contract-v1.json').read_text(encoding='utf-8'))
def main():
 p=argparse.ArgumentParser(); p.add_argument('--data',type=Path,required=True); a=p.parse_args()
 d=legacy_view(json.loads(a.data.read_text(encoding='utf-8'))); errors=[]
 if d.get('schema_version')!=SPEC['schema_version']: errors.append('数据契约版本不匹配')
 for key in SPEC['required_top_level_sections']:
  if key not in d: errors.append(f'缺少数据模块:{key}')
 periods=d.get('market_periods',[])
 if not periods: errors.append('缺少市场周期数据')
 labels=[]
 for i,row in enumerate(periods,1):
  labels.append(row.get('分析周期'))
  if row.get('分析周期') in ('月','月度'): errors.append(f'周期{i}使用无语义标签:{row.get("分析周期")}')
  for field in SPEC['required_market_metrics']:
   if row.get(field) is None: errors.append(f'周期{i}缺少{field}')
 if len(labels)!=len(set(labels)): errors.append('市场周期标签重复')
 dims=d.get('structure_dimensions',{})
 for key in SPEC['required_structure_dimensions']:
  if key not in dims: errors.append(f'缺少结构维度:{key}')
 summaries=d.get('structure_summary')
 if not isinstance(summaries,dict): errors.append('结构汇总格式错误')
 else:
  expected={'category':'top_categories','attribute':'top_attributes','brand':'top_brands','price':'price_bands'}
  for dimension,summary_key in expected.items():
   declared=str(dims.get(dimension,''))
   if declared not in ('','未提供/不可计算') and not summaries.get(summary_key): errors.append(f'已提供{dimension}字段但结构汇总为空:{summary_key}')
 history_summary=d.get('history_structure_summary')
 if d.get('history_style_count',0) and not isinstance(history_summary,dict): errors.append('历史款存在但缺少历史结构汇总')
 if not isinstance(d.get('history_metrics'),dict): errors.append('历史指标格式错误')
 print(json.dumps({'ok':not errors,'schema_version':SPEC['schema_version'],'period_count':len(periods),'errors':errors},ensure_ascii=False))
 return 0 if not errors else 1
if __name__=='__main__': raise SystemExit(main())
