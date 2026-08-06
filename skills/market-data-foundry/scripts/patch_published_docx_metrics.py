"""Safely replace only metric grids/market table and remove an empty whiteboard."""
from __future__ import annotations
import argparse,json,re,subprocess
from pathlib import Path

CLI=r"C:\Users\xmls\AppData\Roaming\npm\node_modules\@larksuite\cli\bin\lark-cli.exe"
def call(args):
    p=subprocess.run([CLI,*args],capture_output=True,text=True,encoding='utf-8',errors='replace')
    if p.returncode: raise RuntimeError(p.stderr or p.stdout)
    x=json.loads(p.stdout)
    if not x.get('ok') or x.get('data',{}).get('result','success') not in ('success','partial_success'): raise RuntimeError(json.dumps(x,ensure_ascii=False))
    return x
def content(doc): return call(['docs','+fetch','--doc',doc,'--detail','full','--as','user','--format','json'])['data']['document']['content']
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--doc',required=True); ap.add_argument('--report-xml',type=Path,required=True); a=ap.parse_args()
    desired=a.report_xml.read_text(encoding='utf-8'); current=content(a.doc)
    grids=re.findall(r'<grid>.*?</grid>',desired,re.S)
    ids=re.findall(r'<grid id="([^"]+)"',current)
    if len(grids)!=2 or len(ids)!=2: raise RuntimeError('expected exactly two metric grids')
    for old,new in zip(ids,grids): call(['docs','+update','--doc',a.doc,'--command','block_replace','--block-id',old,'--content',new,'--as','user'])
    current=content(a.doc)
    board=re.search(r'<whiteboard id="([^"]+)"[^>]*></whiteboard>',current)
    if board: call(['docs','+update','--doc',a.doc,'--command','block_delete','--block-id',board.group(1),'--as','user'])
    current=content(a.doc)
    market=re.search(r'<h1 id="[^"]+">\u4e09\u3001\u5e02\u573a\u7ed3\u6784</h1>.*?<table id="([^"]+)".*?</table>',current,re.S)
    wanted=re.search(r'<h1>\u4e09\u3001\u5e02\u573a\u7ed3\u6784</h1>(.*?)<h1>\u56db\u3001',desired,re.S)
    if not market or not wanted: raise RuntimeError('market structure block not found')
    call(['docs','+update','--doc',a.doc,'--command','block_replace','--block-id',market.group(1),'--content',wanted.group(1),'--as','user'])
    final=content(a.doc)
    if '<whiteboard' in final or final.count('<grid')!=2 or '市场周期对比' not in final or '类目均价' not in final or '款均销量' not in final: raise RuntimeError('post-update contract failed')
    print(json.dumps({'ok':True,'doc':a.doc},ensure_ascii=False))
if __name__=='__main__': main()
