"""Build the fixed MDF-FULL-DELIVERY-V2 report and workbook payload."""
from __future__ import annotations
import argparse, html, json, re, tempfile
from pathlib import Path
import pandas as pd
from core.market_visuals import style_report_xml, write_market_workbook, write_visual_review_manifest
from core.market_field_registry import field_label
from delivery.compose_delivery_data_v2 import compose
from run_delivery import build_package

SHEETS=["\u6307\u6807\u603b\u89c8","\u5408\u5e76\u660e\u7ec6","\u900f\u89c6_\u7c7b\u76ee","\u900f\u89c6_\u5c5e\u6027","\u900f\u89c6_\u54c1\u724c","\u900f\u89c6_\u4ef7\u683c"]
HEADINGS=["\u4e00\u3001\u6570\u636e\u8303\u56f4\u4e0e\u53e3\u5f84","\u4e8c\u3001\u51b3\u7b56\u4fe1\u53f7\u4e0e\u6838\u5fc3\u6307\u6807","\u4e09\u3001\u5e02\u573a\u7ed3\u6784","\u56db\u3001\u6211\u53f8\u5386\u53f2\u4ea7\u54c1\u8868\u73b0","\u4e94\u3001\u8c03\u7814\u603b\u7ed3","\u516d\u3001\u4ea4\u4ed8\u7269\u4e0e\u8fb9\u754c"]
def esc(v): return html.escape(str(v if v is not None else ''),quote=True)
def num(s): return pd.to_numeric(s,errors='coerce').fillna(0)
def is_units(c): return '\u9500\u91cf' in c and '\u9500\u552e\u989d' not in c
def is_amount(c): return '\u9500\u552e\u989d' in c
def is_price_column(c):
    value = str(c).casefold()
    return any(token in value for token in ('价格($)', '价格_usd', 'price_usd', 'price', '价格')) and '价格段' not in value


def json_safe(value):
    """Keep workbook payloads JSON-serializable without changing source semantics."""
    if value is None:
        return None
    if pd.isna(value) if not isinstance(value, (list, tuple, dict)) else False:
        return None
    if hasattr(value, 'isoformat'):
        return value.isoformat(sep=' ')
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    return value
def period_label(c):
    label=re.sub(r'(\u9500\u91cf|\u9500\u552e\u989d|\u5747\u4ef7|\(\$\)|_USD)','',c).strip('_ ')
    m=re.fullmatch(r'(\d{2})01-12\u603b',label)
    if m: return f'20{m.group(1)}\u5168\u5e74'
    m=re.fullmatch(r'(\d{2})11-01\u65fa\u5b63\u6708\u5747',label)
    if m: return f'20{m.group(1)}\u65fa\u5b63\u6708\u5747'
    if label == '\u6708': return '\u65fa\u5b63\u6708'
    return label or '\u5f53\u524d\u6837\u672c'

def make_price_bands(values, step=5.0):
    """Build a deterministic $5 price-band dimension from numeric prices."""
    numeric = pd.to_numeric(values, errors='coerce')
    if numeric.notna().sum() == 0:
        return pd.Series(['未提供/不可计算'] * len(values), index=values.index), None
    minimum = float(numeric.min())
    maximum = float(numeric.max())
    start = (minimum // step) * step
    end = ((maximum // step) + 1) * step
    def label(value):
        if pd.isna(value):
            return '未提供/不可计算'
        bucket = start + int((float(value) - start) // step) * step
        return f'${bucket:g}-${bucket + step:g}'
    return numeric.map(label), {'step': step, 'min': start, 'max': end, 'unit': 'USD'}
def main():
    p=argparse.ArgumentParser(); p.add_argument('--source',required=True); p.add_argument('--history',required=True); p.add_argument('--history-category-contains',default='',help='只纳入我司历史源中商品品类/类目包含该词的记录'); p.add_argument('--title',required=True); p.add_argument('--output-dir',required=True); p.add_argument('--workbook-url',default=''); p.add_argument('--run-id',default='',help='由上层运行编排器统一分配的 run_id'); a=p.parse_args()
    out=Path(a.output_dir); out.mkdir(parents=True,exist_ok=True); src=Path(a.source)
    if src.suffix.lower() == '.json':
        payload = json.loads(src.read_text(encoding='utf-8'))
        if not isinstance(payload, list) or not all(isinstance(item, dict) for item in payload):
            raise ValueError('JSON 市场源必须是对象数组')
        df = pd.DataFrame(payload)
    else:
        df=pd.read_csv(src,encoding='utf-8-sig') if src.suffix.lower()=='.csv' else pd.read_excel(src)
    df=df.map(lambda v: '' if isinstance(v,str) and v.strip().upper().startswith('=DISPIMG(') else v)
    raw_hist=json.loads(Path(a.history).read_text(encoding='utf-8'))['products']
    history_scope_term=str(a.history_category_contains or '').strip()
    hist=[item for item in raw_hist if not history_scope_term or history_scope_term in str(item.get('商品品类') or item.get('类目') or item.get('小类类目') or '')]
    cols=list(df.columns)
    cat=next((c for c in cols if c in ['\u5c0f\u7c7b\u76ee','\u5c0f\u7c7b\u7c7b\u76ee','\u6240\u5c5e\u7c7b\u76ee','\u7c7b\u76ee']),cols[0])
    brand=next((c for c in cols if c=='\u54c1\u724c'),'')
    material=next((c for c in cols if c in ['\u9762\u6599\u6210\u5206','\u9762\u6599\u98ce\u683c','\u9762\u6599\u7ec4\u7ec7','\u6750\u8d28','\u9762\u6599','Fabric type','Material']), '')
    attr=material or next((c for c in cols if c in ['\u98ce\u683c\u573a\u666f','\u573a\u666f\u98ce\u683c','\u9886\u53e3','\u9886\u578b']),cat)
    price_raw=next((c for c in cols if is_price_column(c) and pd.to_numeric(df[c],errors='coerce').notna().sum()),'')
    price=next((c for c in cols if '\u4ef7\u683c\u6bb5' in c),'')
    df['_MDF_PRICE_BAND'], price_band_contract = make_price_bands(df[price_raw], 5.0) if price_raw else (pd.Series(['未提供/不可计算'] * len(df), index=df.index), None)
    unit_cols=[c for c in cols if is_units(c)]; amount_cols=[c for c in cols if is_amount(c)]
    # Keep all observed sales periods. Each amount period is paired by its normalized name.
    periods=[]
    for ac in amount_cols:
        al=period_label(ac); uc=next((c for c in unit_cols if period_label(c)==al),None)
        if uc: periods.append((al,uc,ac))
    if not periods and unit_cols and amount_cols: periods=[('\u5f53\u524d\u6837\u672c',unit_cols[-1],amount_cols[-1])]
    def total(col):
        if not col: return None
        values=pd.to_numeric(df[col],errors='coerce')
        return None if values.notna().sum()==0 else float(values.fillna(0).sum())
    metric_rows=[]
    for label,uc,ac in periods:
        u,amt=total(uc),total(ac); metric_rows.append([label,u,amt,(amt/u if u not in (None,0) and amt is not None else None),len(df)])
    valid_metrics=[x for x in metric_rows if x[1] is not None and x[2] is not None]
    latest=valid_metrics[-1] if valid_metrics else ['\u672a\u63d0\u4f9b/\u4e0d\u53ef\u8ba1\u7b97',None,None,None,len(df)]
    def grouped(key):
        d=pd.DataFrame({key:df[key].fillna('\u672a\u63d0\u4f9b/\u4e0d\u53ef\u8ba1\u7b97')})
        if valid_metrics:
            _,uc,ac=periods[-1]; d['\u9500\u91cf']=num(df[uc]); d['\u9500\u552e\u989d_USD']=num(df[ac])
        else:
            g=d.groupby(key,dropna=False).agg(**{'\u6b3e\u6570':(key,'size')}).reset_index()
            g['\u9500\u91cf']='\u672a\u63d0\u4f9b/\u4e0d\u53ef\u8ba1\u7b97'; g['\u9500\u552e\u989d_USD']='\u672a\u63d0\u4f9b/\u4e0d\u53ef\u8ba1\u7b97'; g['\u7c7b\u76ee\u5747\u4ef7_USD']='\u672a\u63d0\u4f9b/\u4e0d\u53ef\u8ba1\u7b97'; g['\u6b3e\u5747\u9500\u91cf']='\u672a\u63d0\u4f9b/\u4e0d\u53ef\u8ba1\u7b97'
            return g
        g=d.groupby(key,dropna=False).agg(**{'\u6b3e\u6570':(key,'size'),'\u9500\u91cf':('\u9500\u91cf','sum'),'\u9500\u552e\u989d_USD':('\u9500\u552e\u989d_USD','sum')}).reset_index()
        g['\u7c7b\u76ee\u5747\u4ef7_USD']=g['\u9500\u552e\u989d_USD']/g['\u9500\u91cf'].replace(0,float('nan'))
        g['\u6b3e\u5747\u9500\u91cf']=g['\u9500\u91cf']/g['\u6b3e\u6570'].replace(0,float('nan'))
        return g.fillna('\u672a\u63d0\u4f9b/\u4e0d\u53ef\u8ba1\u7b97').sort_values('\u9500\u552e\u989d_USD',ascending=False)
    category,attribute=grouped(cat),grouped(attr)
    brands=grouped(brand) if brand else pd.DataFrame([{'品牌':'未提供/不可计算','款数':len(df),'销量':latest[1],'销售额_USD':latest[2],'类目均价_USD':latest[3],'款均销量':latest[1]/len(df) if latest[1] is not None and len(df) else None}])
    prices=grouped('_MDF_PRICE_BAND')
    prices=prices.rename(columns={'_MDF_PRICE_BAND':'价格段'})
    dimension_candidates = [
        material, '面料成分', '面料风格', '材质', '版型', '廓形', '长度', '内长',
        '领型', '领口', '袖型', '袖长', '口袋', '闭合方式', '门襟', '颜色', '图案',
        '风格场景', '场景风格', '功能', '卖点', '季节', '价格段',
    ]
    dimension_fields = []
    for field in dimension_candidates:
        if field and field in cols and field not in dimension_fields:
            dimension_fields.append(field)
    if attr not in dimension_fields and attr in cols:
        dimension_fields.insert(0, attr)
    dimension_frames = []
    for field in dimension_fields:
        frame = grouped(field).rename(columns={field: '属性值'})
        frame.insert(0, '拆解维度', field)
        dimension_frames.append(frame)
    attribute_sheet = pd.concat(dimension_frames, ignore_index=True) if dimension_frames else attribute
    overview=pd.DataFrame([['\u6a21\u677f\u7248\u672c','MDF-FULL-DELIVERY-V2'],['\u5e02\u573a\u660e\u7ec6\u6570',len(df)],['\u6211\u53f8\u5386\u53f2\u8bb0\u5f55\u6570',len(hist)],['\u6700\u65b0\u53ef\u7528\u5468\u671f',latest[0]],['\u6700\u65b0\u5468\u671f\u603b\u9500\u91cf',latest[1]],['\u6700\u65b0\u5468\u671f\u603b\u9500\u552e\u989d_USD',latest[2]],['\u6700\u65b0\u5468\u671f\u7c7b\u76ee\u5747\u4ef7_USD',latest[3] if latest[3] is not None else '\u672a\u63d0\u4f9b/\u4e0d\u53ef\u8ba1\u7b97'],['\u5468\u671f\u8bf4\u660e','\u4fdd\u7559\u6e90\u8868\u5168\u90e8\u53ef\u7528\u5e74\u5ea6/\u65fa\u5b63\u5468\u671f\uff0c\u4e0d\u4ee5\u8fd1\u4e00\u5e74\u66ff\u4ee3\u5386\u53f2\u5468\u671f']],columns=['\u9879\u76ee','\u6570\u503c'])
    period_df=pd.DataFrame(metric_rows,columns=['\u5206\u6790\u5468\u671f','\u603b\u9500\u91cf','\u603b\u9500\u552e\u989d_USD','\u7c7b\u76ee\u5747\u4ef7_USD','\u6b3e\u6570'])
    detail=df.drop(columns=['_MDF_PRICE_BAND'], errors='ignore').copy()
    def sheet(name,d):
        d=d.fillna(''); return {'name':name,'columns':list(d.columns),'data':[[json_safe(value) for value in row] for row in d.astype(object).values.tolist()],'dtypes':{c:('float64' if pd.api.types.is_numeric_dtype(d[c]) else 'object') for c in d.columns}}
    payload={'sheets':[sheet(SHEETS[0],overview),sheet(SHEETS[1],detail),sheet(SHEETS[2],category),sheet(SHEETS[3],attribute_sheet),sheet(SHEETS[4],brands),sheet(SHEETS[5],prices)]}
    (out/'workbook-payload.json').write_text(json.dumps(payload,ensure_ascii=False),encoding='utf-8')
    workbook_path=out/((re.sub(r'[^0-9A-Za-z\u4e00-\u9fff_-]+','_',a.title).strip('_') or 'market_delivery') + '_V2.xlsx')
    workbook_sheets=[
        (SHEETS[0], overview.to_dict(orient='records'), list(overview.columns)),
        (SHEETS[1], detail.to_dict(orient='records'), list(detail.columns)),
        (SHEETS[2], category.to_dict(orient='records'), list(category.columns)),
        (SHEETS[3], attribute_sheet.to_dict(orient='records'), list(attribute_sheet.columns)),
        (SHEETS[4], brands.to_dict(orient='records'), list(brands.columns)),
        (SHEETS[5], prices.to_dict(orient='records'), list(prices.columns)),
    ]
    workbook_audit=write_market_workbook(workbook_path, workbook_sheets, delivery=True)
    write_visual_review_manifest(workbook_path, workbook_audit, artifact_type='delivery_workbook', delivery=True)
    cards=[('\u5e02\u573a\u9500\u91cf',f'{latest[1]:,.0f} \u4ef6' if latest[1] is not None else '\u672a\u63d0\u4f9b/\u4e0d\u53ef\u8ba1\u7b97',latest[0]),('\u5e02\u573a\u9500\u552e\u989d',f'${latest[2]:,.2f}' if latest[2] is not None else '\u672a\u63d0\u4f9b/\u4e0d\u53ef\u8ba1\u7b97',latest[0]),('\u7c7b\u76ee\u5747\u4ef7',f'${latest[3]:,.2f}' if latest[3] is not None else '\u672a\u63d0\u4f9b/\u4e0d\u53ef\u8ba1\u7b97',latest[0]),('\u6b3e\u5747\u9500\u91cf',f'{latest[1]/len(df):,.0f} \u4ef6/\u6b3e' if latest[1] is not None else '\u672a\u63d0\u4f9b/\u4e0d\u53ef\u8ba1\u7b97',latest[0])]
    colors=['red','orange','purple','green']
    card_xml=[]
    for (label,value,period),color in zip(cards,colors): card_xml.append(f'<column width-ratio="0.5"><callout emoji="📊" background-color="light-{color}" border-color="{color}"><p><b>{label}</b></p><h2><span text-color="{color}"><b>{value}</b></span></h2><p>{esc(period)}</p></callout></column>')
    period_rows=''.join(f'<tr><td>{esc(x[0])}</td><td>{(format(x[1],",.0f")+" 件") if x[1] is not None else "未提供/不可计算"}</td><td>{("$"+format(x[2],",.2f")) if x[2] is not None else "未提供/不可计算"}</td><td>{("$"+format(x[3],",.2f")) if x[3] is not None else "未提供/不可计算"}</td><td>{x[4]:,.0f} 款</td><td>{(format(x[1]/x[4],",.0f")+" 件/款") if x[1] is not None else "未提供/不可计算"}</td></tr>' for x in metric_rows) or '<tr><td colspan="6">未提供/不可计算</td></tr>'
    def amount_text(v): return ('$'+format(v,',.2f')) if isinstance(v,(int,float)) else str(v)
    def units_text(v): return (format(v,',.0f')+' 件') if isinstance(v,(int,float)) else str(v)
    def per_style_text(v): return (format(v,',.0f')+' 件/款') if isinstance(v,(int,float)) else str(v)
    structure_rows=''.join(f'<tr><td>{esc(r.iloc[0])}</td><td>{r["款数"]:,.0f} 款</td><td>{units_text(r["销量"])}</td><td>{amount_text(r["销售额_USD"])}</td><td>{amount_text(r["类目均价_USD"])}</td><td>{per_style_text(r["款均销量"])}</td></tr>' for _,r in category.iterrows())
    dimension_structure_rows=''.join(f'<tr><td>{esc(r["拆解维度"])}</td><td>{esc(r["属性值"])}</td><td>{r["款数"]:,.0f} 款</td><td>{units_text(r["销量"])}</td><td>{amount_text(r["销售额_USD"])}</td><td>{amount_text(r["类目均价_USD"])}</td><td>{per_style_text(r["款均销量"])}</td></tr>' for _,r in attribute_sheet.iterrows())
    def history_metric(value, currency=False):
        if value is None or value == '': return '未提供/不可计算'
        try: return ('$' if currency else '') + format(float(value), ',.2f' if currency else ',.0f')
        except (TypeError, ValueError): return '未提供/不可计算'
    hist_material=next((candidate for candidate in ['面料成分','面料风格','面料组织','材质','面料','Fabric type','Material'] if any(candidate in x for x in hist)), '')
    history_material_header=f'<th>{esc(hist_material or "面料")}</th>'
    hrows=''.join(f'<tr><td>{i}</td><td>MDF_HISTORY_IMAGE_{i:03d}</td><td>{esc(x.get("品名"))}</td><td>{esc(x.get("父ASIN"))}</td><td>{esc(x.get("小类类目") or x.get("商品品类"))}</td><td>{esc(x.get("研发组别"))}</td><td>{esc(x.get(hist_material) if hist_material else "")}</td><td>{history_metric(x.get("近一年销量"))}</td><td>{history_metric(x.get("近一年销售额"),True)}</td></tr>' for i,x in enumerate(hist,1))
    xml=f'<p>模板版本：MDF-FULL-DELIVERY-V2。市场周期按源表实际字段完整保留；{field_label("units")}、{field_label("revenue")}、{field_label("weighted_price")} 与 {field_label("per_style_units")} 不混同。</p><h1>{HEADINGS[0]}</h1><p>市场明细 {len(df)} 条；我司历史记录 {len(hist)} 条。源表中存在的年度、旺季或滚动周期均纳入下方周期对比。</p><h1>{HEADINGS[1]}</h1><callout emoji="💡" background-color="light-blue" border-color="blue"><p>决策信号仅使用已提供的市场字段；指标均标注单位和对应周期。</p></callout><grid>{"".join(card_xml[:2])}</grid><grid>{"".join(card_xml[2:])}</grid><h1>{HEADINGS[2]}</h1><h2>市场周期对比</h2><table><thead><tr><th>分析周期</th><th>{field_label("units")}</th><th>{field_label("revenue")}</th><th>{field_label("weighted_price")}</th><th>{field_label("product_count")}</th><th>{field_label("per_style_units")}</th></tr></thead><tbody>{period_rows}</tbody></table><h2>按{esc(cat)}的市场结构（最新可用周期）</h2><table><thead><tr><th>{esc(cat)}</th><th>{field_label("product_count")}</th><th>{field_label("units")}</th><th>{field_label("revenue")}</th><th>{field_label("weighted_price")}</th><th>{field_label("per_style_units")}</th></tr></thead><tbody>{structure_rows}</tbody></table><h2>面料战略分析（服装项目）</h2><table><thead><tr><th>{esc(attr)}</th><th>{field_label("product_count")}</th><th>{field_label("units")}</th><th>{field_label("revenue")}</th><th>{field_label("weighted_price")}</th><th>{field_label("per_style_units")}</th></tr></thead><tbody>{''.join(f'<tr><td>{esc(r.iloc[0])}</td><td>{r["款数"]:,.0f} 款</td><td>{units_text(r["销量"])}</td><td>{amount_text(r["销售额_USD"])}</td><td>{amount_text(r["类目均价_USD"])}</td><td>{per_style_text(r["款均销量"])}</td></tr>' for _,r in attribute.iterrows())}</tbody></table><h1>{HEADINGS[3]}</h1><p>来源：产品表现多维表；{field_label("units")}、{field_label("revenue")} 均为近一年累计。历史表现解读必须同时回看面料承接。</p><table><thead><tr><th>序号</th><th>图片</th><th>品名</th><th>父ASIN</th><th>小类类目</th><th>研发组别</th>{history_material_header}<th>近一年{field_label("units")}</th><th>近一年{field_label("revenue")}</th></tr></thead><tbody>{hrows}</tbody></table><h1>{HEADINGS[4]}</h1><p>1. 以最新可用周期的{field_label("units")}、{field_label("revenue")}、{field_label("weighted_price")}和{field_label("per_style_units")}共同筛选方向；2. 服装项目先判断主力面料与高效率面料，再与版型、结构和场景组合；3. 我司历史承接同时回看面料表现，形成承接、空白和收缩方向；4. 缺失维度不输出因果性结论。</p><h1>{HEADINGS[5]}</h1><p>在线工作簿：<a type="url-preview" href="{esc(a.workbook_url)}">查看固定六子表工作簿</a>；附件、报告与类目关联统一写入同一 T2 批次。</p>'
    dimension_table_xml = f'<h2>多维商品结构分析</h2><table><thead><tr><th>拆解维度</th><th>属性值</th><th>{field_label("product_count")}</th><th>{field_label("units")}</th><th>{field_label("revenue")}</th><th>{field_label("weighted_price")}</th><th>{field_label("per_style_units")}</th></tr></thead><tbody>{dimension_structure_rows or "<tr><td colspan=\"7\">未提供/不可计算</td></tr>"}</tbody></table>'
    brand_structure_rows=''.join(f'<tr><td>{esc(r.get("品牌"))}</td><td>{r["款数"]:,.0f} 款</td><td>{units_text(r["销量"])}</td><td>{amount_text(r["销售额_USD"])}</td><td>{amount_text(r["类目均价_USD"])}</td><td>{per_style_text(r["款均销量"])}</td></tr>' for _,r in brands.head(20).iterrows())
    price_structure_rows=''.join(f'<tr><td>{esc(r.get("价格段"))}</td><td>{r["款数"]:,.0f} 款</td><td>{units_text(r["销量"])}</td><td>{amount_text(r["销售额_USD"])}</td><td>{amount_text(r["类目均价_USD"])}</td><td>{per_style_text(r["款均销量"])}</td></tr>' for _,r in prices.head(20).iterrows())
    brand_price_xml = (
        f'<h2>品牌竞争透视</h2><p>品牌按独立字段聚合；品牌字段缺失时保留“未提供/不可计算”，不得用类目替代。以下指标基于最新可用周期。</p>'
        f'<table><thead><tr><th>品牌</th><th>{field_label("product_count")}</th><th>{field_label("units")}</th><th>{field_label("revenue")}</th><th>{field_label("weighted_price")}</th><th>{field_label("per_style_units")}</th></tr></thead><tbody>{brand_structure_rows or "<tr><td colspan=\"6\">未提供/不可计算</td></tr>"}</tbody></table>'
        f'<h2>价格段竞争透视（5美元步长）</h2><p>价格段由数值价格按5美元固定步长生成，区间采用左闭右开标签；缺失价格不进入任何数值区间。</p>'
        f'<table><thead><tr><th>价格段</th><th>{field_label("product_count")}</th><th>{field_label("units")}</th><th>{field_label("revenue")}</th><th>{field_label("weighted_price")}</th><th>{field_label("per_style_units")}</th></tr></thead><tbody>{price_structure_rows or "<tr><td colspan=\"6\">未提供/不可计算</td></tr>"}</tbody></table>'
    )
    xml = xml.replace(f'<h1>{HEADINGS[3]}</h1>', brand_price_xml + f'<h1>{HEADINGS[3]}</h1>', 1)
    xml = xml.replace(f'<h1>{HEADINGS[3]}</h1>', dimension_table_xml + f'<h1>{HEADINGS[3]}</h1>', 1)
    def comparison_block(title, rows):
        if len(rows) < 2: return ''
        arow,brow=rows[-2],rows[-1]
        def pct(new,old): return '未提供/不可计算' if new is None or old in (None,0) else f'{(new/old-1):+.2%}'
        body=''.join(f'<tr><td>{esc(x[0])}</td><td>{x[1]:,.0f} 件</td><td>${x[2]:,.2f}</td><td>${x[3]:,.2f}</td><td>{x[4]:,.0f} 款</td><td>{x[1]/x[4]:,.0f} 件/款</td></tr>' for x in (arow,brow))
        body+=f'<tr><td><b>同比变化</b></td><td><b>{pct(brow[1],arow[1])}</b></td><td><b>{pct(brow[2],arow[2])}</b></td><td><b>{pct(brow[3],arow[3])}</b></td><td><b>{pct(brow[4],arow[4])}</b></td><td><b>{pct(brow[1]/brow[4],arow[1]/arow[4])}</b></td></tr>'
        return f'<h2>{title}</h2><table><thead><tr><th>分析周期</th><th>{field_label("units")}</th><th>{field_label("revenue")}</th><th>{field_label("weighted_price")}</th><th>{field_label("product_count")}</th><th>{field_label("per_style_units")}</th></tr></thead><tbody>{body}</tbody></table>'
    annual=[x for x in metric_rows if re.fullmatch(r'20\d{2}全年',str(x[0]))]
    peak=[x for x in metric_rows if re.fullmatch(r'20\d{2}旺季月均',str(x[0]))]
    comparisons=comparison_block('近两年全年市场对比',annual)+comparison_block('近两年旺季月均对比',peak)
    def decision_num(value, kind='units'):
        if isinstance(value,(int,float)):
            if kind=='amount': return '$'+format(value,',.2f')
            if kind=='price': return '$'+format(value,',.2f')
            if kind=='per_style': return format(value,',.0f')+' 件/款'
            return format(value,',.0f')+' 件'
        return str(value)
    def decision_table(headers, rows):
        th=''.join(f'<th background-color="light-gray">{esc(x)}</th>' for x in headers)
        tr=''.join('<tr>'+''.join(f'<td vertical-align="top">{esc(x)}</td>' for x in row)+'</tr>' for row in rows)
        return f'<table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>'
    category_rows=list(category.head(2).to_dict(orient='records'))
    price_rows=list(prices.head(2).to_dict(orient='records'))
    market_decisions=[]
    for i,row in enumerate(category_rows,1):
        market_decisions.append([f'A{i}',str(row.get(cat,'')),f'{row.get("款数",0):,.0f} 款；{decision_num(row.get("销量"))}；{decision_num(row.get("销售额_USD"),"amount")}',f'均价{decision_num(row.get("类目均价_USD"),"price")}；款均销量{decision_num(row.get("款均销量"),"per_style")}', '作为项目主线，优先配置核心版型与主推色'])
    for i,row in enumerate(price_rows,1):
        market_decisions.append([f'B{i}',str(row.get('价格段','')),f'{row.get("款数",0):,.0f} 款；{decision_num(row.get("销量"))}；{decision_num(row.get("销售额_USD"),"amount")}',f'均价{decision_num(row.get("类目均价_USD"),"price")}；款均销量{decision_num(row.get("款均销量"),"per_style")}', '作为价格带角色配置，按核心款与补位款分层开发'])
    market_chain='<h2>市场机会</h2><p>将市场结构收敛为类目主线与价格带角色，资源优先投向规模、均价和款均销量同步成立的方向。</p>'+decision_table(['市场机会优先级','机会方向','市场规模','效率信号','立项取舍'],market_decisions)
    product_rows=[]
    for row in list(attribute.head(4).to_dict(orient='records')):
        value=str(row.get(attr,''))
        product_rows.append([f'{attr}：{value}',f'{row.get("款数",0):,.0f} 款；{decision_num(row.get("销量"))}；{decision_num(row.get("销售额_USD"),"amount")}',f'均价{decision_num(row.get("类目均价_USD"),"price")}；款均销量{decision_num(row.get("款均销量"),"per_style")}',f'将“{value}”作为商品拆解优先项，与版型、腰头、口袋、内长等源表字段组合成可开发款'])
    product_chain='<h2>商品机会</h2><p>商品机会以源表可解析的设计字段为准，先锁定高规模或高效率属性，再在代表款与后续开发中组合验证。</p>'+decision_table(['商品配方','属性市场表现','效率证据','企划取舍'],product_rows)
    hist_frame=pd.DataFrame(hist)
    hist_cat='商品品类' if '商品品类' in hist_frame.columns else ('小类类目' if '小类类目' in hist_frame.columns else '')
    company_rows=[]
    if hist_cat:
        hist_group=hist_material or hist_cat
        hgroup=hist_frame.groupby(hist_group,dropna=False).agg(款数=(hist_group,'size'),销量=('近一年销量','sum'),销售额=('近一年销售额','sum')).reset_index().sort_values('销售额',ascending=False).head(5)
        target=str(category_rows[0].get(cat,'')) if category_rows else '核心市场主线'
        for _,row in hgroup.iterrows():
            company_rows.append([f'{hist_group}：{row[hist_group]}',f'{int(row["款数"]):,} 款；{decision_num(row["销量"])}；{decision_num(row["销售额"],"amount")}',target,f'以 {hist_group} 的历史表现承接、转译或收缩项目主线；同时回看版型与研发资产'])
    company_chain='<h2>我司承接</h2><p>以产品表现表已验证的历史商品平台为开发底座，将成熟的版型与研发资产优先转译到市场主线。</p>'+decision_table(['我司资产','历史经营表现','对应市场机会','项目承接方式'],company_rows)
    project_rows=[]
    for i,row in enumerate(category_rows,1):
        price_label=str(price_rows[min(i-1,len(price_rows)-1)].get('价格段','')) if price_rows else '核心价格带'
        project_rows.append(['规模主线' if i==1 else '功能溢价线',str(row.get(cat,'')),price_label,'以市场领先属性组合定义核心款','优先配置核心版型、主推色和库存深度',f'{decision_num(row.get("销售额_USD"),"amount")}；{decision_num(row.get("款均销量"),"per_style")}'])
    project_chain='<p><b>项目商品架构</b></p><p>项目按规模主线、功能溢价线与验证款分层组织，以明确的商品角色代替宽SKU铺货。</p>'+decision_table(['架构层级','商品方向','价格定位','核心商品定义','资源配置原则','数据依据'],project_rows)
    # Chapter 5 is table-only and always has two decision layers. External
    # trends enter the macro evidence cell only when they were truly fetched.
    # D01 owns fields/evidence; D02 owns the final strategy and resource use.
    # Category aggregates and history facts must never be rendered as a SKU score.
    macro_chain = decision_table(
        ['战略主题（D02承接）', '洞察（市场力）', '矩阵（历史成功与当前布局）', '创新（创新力）', '最终聚焦字段', '决策输出'],
        [[
            row[0], f'{row[1]}：{row[5]}',
            '产品表现表仅提供历史复盘事实，不回写单款原始评分。',
            '以源表拆解字段锚定 L1–L4；A–E 创新事实须逐款保留可追溯证据。',
            '洞察、创新、爆款、矩阵四维；完成单款证据后再做综合复验，不在类目层赋分。',
            f'D02 以{row[1]}承接项目商品方向；{row[4]}',
        ] for row in project_rows],
    )
    micro_chain = decision_table(
        ['优先级', '选品方向', 'L1–L4 目标字段', '洞察（市场力）', '创新（创新力）', '爆款兑现输入', '矩阵承接 / 验证边界'],
        [[
            f'P{index}', row[1], row[3], row[5],
            '以商品页的主图、卖点、材质、设计、功能、场景和问答留存购买驱动力证据。',
            row[2],
            '我司历史表现仅作 06 复盘；单款证据完整后再进入 D01 评分与赛道复验。',
        ] for index, row in enumerate(project_rows)],
    )
    project_chain = macro_chain + micro_chain
    xml=xml.replace(f'<h1>{HEADINGS[1]}</h1>',f'<h1>{HEADINGS[1]}</h1>{market_chain}{comparisons}',1)
    xml=xml.replace(f'<h1>{HEADINGS[2]}</h1>',f'<h1>{HEADINGS[2]}</h1>{product_chain}',1)
    xml=xml.replace(f'<h1>{HEADINGS[3]}</h1>',f'<h1>{HEADINGS[3]}</h1>{company_chain}',1)
    xml=xml.replace(f'<h1>{HEADINGS[4]}</h1>',f'<h1>{HEADINGS[4]}</h1>{project_chain}',1)
    xml = style_report_xml(xml)
    (out/'report.xml').write_text(xml,encoding='utf-8'); (out/'history-products.json').write_text(json.dumps({'products':hist},ensure_ascii=False),encoding='utf-8')
    (out/'period-metrics.json').write_text(period_df.to_json(orient='records',force_ascii=False),encoding='utf-8')
    def history_group(field):
        if field not in hist_frame: return []
        grouped_hist=hist_frame.assign(**{field:hist_frame[field].fillna('未标注')}).groupby(field,dropna=False).agg(款数=(field,'size'),销量=('近一年销量','sum'),销售额_USD=('近一年销售额','sum')).reset_index()
        grouped_hist['类目均价_USD']=grouped_hist['销售额_USD']/grouped_hist['销量'].replace(0,float('nan'))
        grouped_hist['款均销量']=grouped_hist['销量']/grouped_hist['款数'].replace(0,float('nan'))
        return json.loads(grouped_hist.sort_values(['销售额_USD','销量'],ascending=False).head(12).to_json(orient='records',force_ascii=False))
    data_contract={'schema_version':'MDF-DATA-CONTRACT-1','source_row_count':len(df),'history_record_count':len(hist),'market_periods':period_df.to_dict(orient='records'),'history_style_count':len(hist),'structure_dimensions':{'category':cat,'attribute':attr,'brand':brand or '未提供/不可计算','price':price_raw or '未提供/不可计算'},'structure_summary':{'top_categories':json.loads(category.head(12).to_json(orient='records',force_ascii=False)),'top_attributes':json.loads(attribute.head(12).to_json(orient='records',force_ascii=False)),'top_brands':json.loads(brands.head(20).to_json(orient='records',force_ascii=False)),'price_bands':json.loads(prices.head(20).to_json(orient='records',force_ascii=False))},'history_structure_summary':{'by_product_category':history_group('商品品类'),'by_rnd_group':history_group('研发组别'),'by_market_subcategory':history_group('小类类目')},'history_metrics':{'近一年销量合计':sum(float(x.get('近一年销量') or 0) for x in hist)},'pivot_contract':{'brand':{'required':True,'source_field':brand or '未提供/不可计算','fallback':'禁止用类目替代品牌'},'price':{'required':True,'source_field':price_raw or '未提供/不可计算','step_usd':5.0,'bands':price_band_contract or '未提供/不可计算'}}}
    data_contract['structure_dimensions']['material']=material or attr
    data_contract['structure_summary']['materials']=json.loads(attribute.head(12).to_json(orient='records',force_ascii=False))
    data_contract['structure_summary']['dimensions']={field: json.loads(frame.drop(columns=['拆解维度']).to_json(orient='records',force_ascii=False)) for field, frame in zip(dimension_fields, dimension_frames)}
    if hist_material:
        data_contract['history_structure_summary']['by_material']=history_group(hist_material)
    legacy_path = out/'legacy-delivery-data.json'
    legacy_path.write_text(json.dumps(data_contract,ensure_ascii=False,indent=2),encoding='utf-8')
    with tempfile.TemporaryDirectory(prefix='mdf-package-seed-') as seed_dir:
        seed = build_package('standard_category', [str(src), str(Path(a.history))], Path(seed_dir), 'ASIN', a.run_id or None)
        final_path = out/'delivery-data.json'
        compose(legacy_path, Path(seed['output']), final_path)
    package = json.loads(final_path.read_text(encoding='utf-8'))
    for index, role in enumerate(('market_source', 'owned_history_source')):
        if index < len(package.get('sources', [])):
            package['sources'][index]['role'] = role
    package['metrics']['lineage'].update({'structure_dimensions': data_contract['structure_dimensions'], 'material_field': material or attr})
    package['artifacts'].update({'local_workbook': str(workbook_path), 'report_xml': str(out/'report.xml'), 'history_products': str(out/'history-products.json')})
    package['run']['status'] = 'populated'
    final_path.write_text(json.dumps(package,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'ok':True,'rows':len(df),'history':len(hist),'periods':len(metric_rows),'sheets':SHEETS,'workbook':str(workbook_path),'delivery_data':str(final_path),'legacy_compatibility':str(legacy_path),'workbook_visual_status':workbook_audit['automatic_status']},ensure_ascii=False))
if __name__=='__main__': main()
