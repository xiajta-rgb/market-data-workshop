"""Apply the shared table treatment to existing Feishu report documents."""
from __future__ import annotations

import argparse
import json
import re
import subprocess


def cli_json(args: list[str], *, input_text: str | None = None) -> dict:
    result = subprocess.run(["lark-cli.cmd", *args], input=input_text, text=True, encoding="utf-8", capture_output=True, check=False)
    if result.returncode:
        raise RuntimeError(result.stderr or result.stdout)
    return json.loads(result.stdout)


def style_table(xml: str) -> str:
    def header(match: re.Match[str]) -> str:
        attrs = match.group(1) or ""
        if "background-color=" not in attrs:
            attrs += ' background-color="light-gray"'
        attrs = re.sub(r'vertical-align="[^"]+"', 'vertical-align="middle"', attrs)
        if "vertical-align=" not in attrs:
            attrs += ' vertical-align="middle"'
        return f"<th{attrs}>"

    xml = re.sub(r"<th(\s[^>]*)?>", header, xml)
    xml = re.sub(r'vertical-align="top"', 'vertical-align="middle"', xml)
    return xml


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--doc", action="append", required=True)
    args = parser.parse_args()
    result = []
    for doc in args.doc:
        fetched = cli_json(["docs", "+fetch", "--doc", doc, "--detail", "full", "--format", "json", "--as", "user"])
        content = fetched["data"]["document"]["content"]
        tables = re.findall(r'<table id="([^"]+)"(?: [^>]*)?>.*?</table>', content, flags=re.S)
        changed = 0
        for block_id in tables:
            match = re.search(rf'<table id="{re.escape(block_id)}"(?: [^>]*)?>.*?</table>', content, flags=re.S)
            if not match:
                continue
            styled = style_table(match.group(0))
            if styled == match.group(0):
                continue
            cli_json(["docs", "+update", "--doc", doc, "--command", "block_replace", "--block-id", block_id, "--content", "-", "--as", "user"], input_text=styled)
            changed += 1
        result.append({"doc": doc, "tables_found": len(tables), "tables_styled": changed})
    print(json.dumps({"ok": True, "results": result}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
