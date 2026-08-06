"""Rate-limited image upload and move into one existing Feishu Docx table."""
from __future__ import annotations

import argparse, json, re, subprocess, sys, time
from pathlib import Path
from urllib.request import urlretrieve

CLI = r"C:\Users\xmls\AppData\Roaming\npm\node_modules\@larksuite\cli\bin\lark-cli.exe"

def call(args: list[str]) -> str:
    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=70)
    out = (p.stdout or "") + (p.stderr or "")
    if p.returncode: raise RuntimeError(out)
    return out

def update(args: list[str]) -> None:
    raw = call(args)
    result = json.JSONDecoder().raw_decode(raw.lstrip())[0]
    if result.get("data", {}).get("result") != "success":
        raise RuntimeError(json.dumps(result, ensure_ascii=False))

def document(doc: str) -> str:
    raw = call([CLI,"docs","+fetch","--as","user","--doc",doc,"--detail","full"])
    return json.loads(raw)["data"]["document"]["content"]

def image_cells(content: str) -> list[tuple[str,bool]]:
    tables = list(re.finditer(r"<table\b.*?</table>", content, flags=re.S))
    history = next(
        (
            table
            for table in tables
            if "\u56fe\u7247" in re.sub(r"<[^>]+>", "", table.group(0))
            and "\u8fd1\u4e00\u5e74\u9500\u552e\u989d" in re.sub(r"<[^>]+>", "", table.group(0))
        ),
        None,
    )
    if history is None: raise RuntimeError("history table not found")
    rows = re.findall(r"<tr\b.*?</tr>", history.group(0), flags=re.S)[1:]
    cells=[]
    for row in rows:
        tds = re.findall(r"<td\b.*?</td>", row, flags=re.S)
        if len(tds) < 2: raise RuntimeError("unexpected history row")
        p = re.search(r'<p id="([^"]+)"[^>]*>.*?</p>', tds[1], flags=re.S)
        if not p: raise RuntimeError("image cell paragraph missing")
        cells.append((p.group(1), "<img" in tds[1]))
    return cells

def main() -> int:
    ap=argparse.ArgumentParser(); ap.add_argument("--doc",required=True); ap.add_argument("--style-summary",required=True,type=Path); ap.add_argument("--work-dir",type=Path,default=Path("outputs/doc-history-images")); ap.add_argument("--sleep-seconds",type=float,default=2.0); ap.add_argument("--batch-size",type=int,default=5); a=ap.parse_args()
    payload=json.loads(a.style_summary.read_text(encoding="utf-8"))
    products=payload["products"] if isinstance(payload, dict) else payload
    content=document(a.doc); cells=image_cells(content)
    if len(cells)!=len(products): raise RuntimeError(f"table rows {len(cells)} != products {len(products)}")
    a.work_dir.mkdir(parents=True,exist_ok=True)
    inserted=0
    for i,(product,(cell_id,already)) in enumerate(zip(products,cells),1):
        if already:
            print(json.dumps({"event":"skip_existing","index":i},ensure_ascii=False),flush=True); continue
        local=a.work_dir/f"style-{i:03d}.jpg"
        image_url = product.get("image_url") or product.get("\u56fe\u7247")
        if not image_url:
            raise RuntimeError(f"missing image url for history row {i}")
        if not local.exists(): urlretrieve(image_url,local)
        # Upload one image at the document root, then move that image block
        # after the *existing* paragraph into this exact table cell.  Do not
        # replace the paragraph first: that invalidates its block id.
        media_raw=call([CLI,"docs","+media-insert","--as","user","--doc",a.doc,"--file",str(local),"--width","72","--height","72"])
        media=json.JSONDecoder().raw_decode(media_raw.lstrip())[0]
        block=media["data"]["block_id"]
        update([CLI,"docs","+update","--as","user","--doc",a.doc,"--command","block_move_after","--block-id",cell_id,"--src-block-ids",block])
        inserted+=1; print(json.dumps({"event":"embedded","index":i,"block_id":block},ensure_ascii=False),flush=True)
        time.sleep(a.sleep_seconds)
        if inserted%a.batch_size==0 or i==len(products):
            observed=sum(1 for _,ok in image_cells(document(a.doc)) if ok)
            print(json.dumps({"event":"readback","expected_new":inserted,"observed_images":observed},ensure_ascii=False),flush=True)
            if observed < inserted: raise RuntimeError("batch readback missing image")
    observed=sum(1 for _,ok in image_cells(document(a.doc)) if ok)
    if observed!=len(products): raise RuntimeError(f"final image count {observed} != {len(products)}")
    print(json.dumps({"ok":True,"images":observed,"doc":a.doc},ensure_ascii=False)); return 0
if __name__=="__main__":
    try: raise SystemExit(main())
    except Exception as e: print(json.dumps({"ok":False,"error":str(e)},ensure_ascii=False),file=sys.stderr); raise SystemExit(1)
