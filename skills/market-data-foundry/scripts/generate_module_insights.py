"""Generate evidence-bounded Chinese module insights through the configured AI gateway."""
from __future__ import annotations
import argparse,json,os,re,subprocess,sys,time
from pathlib import Path
import requests

def main():
    p=argparse.ArgumentParser(); p.add_argument('--delivery-data',type=Path,required=True); p.add_argument('--output',required=True); a=p.parse_args()
    token=os.environ.get('ANTHROPIC_AUTH_TOKEN'); base=os.environ.get('ANTHROPIC_BASE_URL','').rstrip('/')
    if not token or not base: raise SystemExit('missing configured AI gateway environment')
    summary=json.loads(a.delivery_data.read_text(encoding='utf-8'))
    if summary.get('schema_version')!='MDF-DATA-CONTRACT-1': raise SystemExit('delivery-data.json schema mismatch')
    decision_preamble='''你是服装类目立项数据分析师。飞书报告的目标是形成商品立项结论，不是解释研究方法：每段必须回答“做什么、为什么做、如何配置资源”，并给出具体数据依据。禁止输出未提供、不可计算、无法计算、未标注、数据不足、口径、字段、样本、方法、边界等内部分析语言；这些由内部校验处理。市场结构必须形成主力类目/价格带、SKU组织或功能线取舍；我司历史款必须形成可继承的平台与优先开发方向；反证条件和置信边界必须写成商品开发取舍或验证门槛。'''
    prompt=decision_preamble+'''你是服装类目数据分析师。仅依据下列标准数据包输出严格 JSON，禁止编造字段、禁止因果结论。必须给出 scope_analysis、signal_analysis、structure_analysis、history_analysis、conclusion，且每项 100-180 个中文字符。每项采用“事实—比较—含义”结构，含具体数值和比较基线；signal_analysis 覆盖规模与增长分解，structure_analysis 必须使用 structure_summary 中已提供的类目、品牌、价格或属性明细，比较销量、销售额、均价、款均销量或份额；history_analysis 必须使用 history_structure_summary 中已提供的我司历史款分组，不得把逐款或分组数据误称为未提供。只有字段值实际为空时才可写“未提供/不可计算”；只要结构数组非空，严禁以“仅有计数”“无法计算经营贡献”“结构无明细”代替分析。conclusion 必须同时综合销量、销售额、均价、款均销量中的至少三项，并回答规模、价格带、动销效率、竞争结构、我司位置。只要存在两个及以上周期，conclusion 必须逐字出现两个周期标签，并至少出现“较、同比、增长、下降、高于、低于、变化”之一，明确写出比较方向和数值；不能只写两个数值或“分别为”。另必须输出 evidence_chain：恰好3条对象，每条含主题、事实指标、比较基线、业务含义、反证条件、置信边界；分别覆盖规模增长、市场结构或价格带、我司历史款映射。还必须输出 planning_design_conclusions：恰好3条对象，每条含决策主题、可采纳结论、数据依据、适用边界、不采纳条件；结论是企划/设计师可据此采纳的具体取舍（如优先的价格带、版型或属性组合、应控制的开发风险），不能写空泛的“关注/观察”，数据依据必须带数值和比较。若属性字段未提供，只能在该条说明属性不可直接判断，并根据已有价格带、动销或我司历史数据给出可采纳范围。不得输出 actions、动作清单或以“数据不足”替代已有字段分析；数值为空时才明确说明不可计算。\n数据：'''+json.dumps(summary,ensure_ascii=False)
    required={'scope_analysis','signal_analysis','structure_analysis','history_analysis','conclusion'}
    chain_keys={'主题','事实指标','比较基线','业务含义','反证条件','置信边界'}
    last_error=''
    for attempt in range(3):
        repair = '' if not last_error else ('\n上一版未通过深度门禁，必须逐项修复以下问题后仅输出完整 JSON：'+last_error)
        response = None
        for transport_attempt in range(3):
            try:
                candidate = requests.post(base+'/v1/chat/completions',headers={'Authorization':'Bearer '+token,'content-type':'application/json'},json={'model':'gpt-5.5','temperature':0.2,'max_tokens':1800,'messages':[{'role':'user','content':prompt+repair}]},timeout=90)
            except requests.RequestException as exc:
                last_error = f'AI 网关连接失败：{type(exc).__name__}'
            else:
                if candidate.ok:
                    response = candidate
                    break
                last_error = f'AI 网关暂时失败：HTTP {candidate.status_code}'
                if candidate.status_code < 500:
                    break
            if transport_attempt < 2:
                time.sleep(2 * (transport_attempt + 1))
        if response is None:
            continue
        text=response.json()['choices'][0]['message']['content'].strip()
        text=re.sub(r'^```json\s*|\s*```$','',text)
        try:
            result=json.loads(text)
        except json.JSONDecodeError as exc:
            last_error=f'JSON 解析失败：{exc}'
            continue
        chain=result.get('evidence_chain')
        decisions=result.get('planning_design_conclusions'); decision_keys={'决策主题','可采纳结论','数据依据','适用边界','不采纳条件'}
        if not required <= set(result) or any(not isinstance(result[key],str) or not result[key].strip() for key in required) or not isinstance(chain,list) or len(chain)!=3 or any(not isinstance(x,dict) or not chain_keys <= set(x) for x in chain) or not isinstance(decisions,list) or len(decisions)!=3 or any(not isinstance(x,dict) or not decision_keys <= set(x) for x in decisions):
            last_error='字段不完整：必须有五段正文、三条结论链和三条企划设计采纳结论（均含固定字段）'
            continue
        Path(a.output).write_text(json.dumps(result,ensure_ascii=False),encoding='utf-8')
        quality=subprocess.run([sys.executable,'-X','utf8',str(Path(__file__).with_name('validate_insight_depth.py')),'--insights',str(a.output)],capture_output=True,text=True,encoding='utf-8',errors='replace')
        if not quality.returncode:
            print(json.dumps({'ok':True,'output':a.output,'periods':len(summary['market_periods']),'attempt':attempt+1},ensure_ascii=False))
            return
        last_error=(quality.stdout or quality.stderr).strip()
    Path(a.output).unlink(missing_ok=True)
    raise SystemExit('AI insight depth gate failed after controlled repairs: '+last_error)
if __name__=='__main__': main()
