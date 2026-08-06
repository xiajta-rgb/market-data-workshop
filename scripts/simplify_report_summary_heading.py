"""Remove redundant second-level headings beneath the fixed 调研总结 section."""
from __future__ import annotations
import argparse, json, re, subprocess

CLI = r"C:\Users\xmls\AppData\Roaming\npm\node_modules\@larksuite\cli\bin\lark-cli.exe"

def call(args: list[str]) -> dict:
    run = subprocess.run([CLI, *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if run.returncode:
        raise RuntimeError(run.stderr or run.stdout)
    return json.loads(run.stdout)

def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--doc", required=True); args = parser.parse_args()
    for title in ("总调研结论", "关键结论链"):
        content = call(["docs", "+fetch", "--doc", args.doc, "--detail", "full", "--as", "user", "--format", "json"])["data"]["document"]["content"]
        match = re.search(r'<h2 id="([^"]+)"[^>]*>' + re.escape(title) + r'</h2>', content)
        if match:
            call(["docs", "+update", "--doc", args.doc, "--command", "block_delete", "--block-id", match.group(1), "--as", "user"])
    final = call(["docs", "+fetch", "--doc", args.doc, "--detail", "full", "--as", "user", "--format", "json"])["data"]["document"]["content"]
    if any(f">{title}</h2>" in final for title in ("总调研结论", "关键结论链")):
        raise RuntimeError("冗余标题仍存在")
    if "五、调研总结" not in final or "事实指标" not in final:
        raise RuntimeError("调研总结内容缺失")
    print(json.dumps({"ok": True, "doc": args.doc}, ensure_ascii=False))

if __name__ == "__main__": main()
