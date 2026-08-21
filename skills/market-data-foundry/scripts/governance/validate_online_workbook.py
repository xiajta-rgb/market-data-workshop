"""Validate the visual and error-state baseline of a published Feishu workbook."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path


CORE_SHEETS = {"指标总览", "合并明细", "透视_类目", "透视_属性", "透视_品牌", "透视_价格"}
HEADER_STYLE = {"background_color": "#1F4E78", "font_color": "#FFFFFF", "font_weight": "bold"}


def cli() -> str:
    value = shutil.which("lark-cli") or shutil.which("lark-cli.cmd")
    if value:
        return value
    candidate = Path(os.environ.get("APPDATA", "")) / "npm" / "lark-cli.cmd"
    if candidate.exists():
        return str(candidate)
    raise RuntimeError("lark-cli is not available")


def call(arguments: list[str]) -> dict:
    executable = cli()
    result = subprocess.run(
        [executable, *arguments],
        capture_output=True,
        text=True,
        shell=executable.lower().endswith(".cmd"),
        check=False,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())
    payload = json.loads(result.stdout)
    if not payload.get("ok"):
        raise RuntimeError(json.dumps(payload, ensure_ascii=False))
    return payload["data"]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--spreadsheet-token", required=True)
    parser.add_argument("--required-sheets", default="", help="comma-separated approved sheet names; replaces legacy defaults")
    parser.add_argument("--enforce-header-style", action="store_true", help="enforce legacy #1F4E78 header styling when a named template requires it")
    args = parser.parse_args()
    errors: list[str] = []
    try:
        info = call(["sheets", "+workbook-info", "--spreadsheet-token", args.spreadsheet_token, "--as", "user"])
        sheets = info["sheets"]
        names = {sheet["sheet_name"] for sheet in sheets}
        required = {item.strip() for item in args.required_sheets.split(",") if item.strip()} or CORE_SHEETS
        missing = sorted(required - names)
        if missing:
            errors.append(f"missing core sheets: {', '.join(missing)}")
        if args.enforce_header_style:
            for sheet in sheets:
                data = call([
                    "sheets", "+cells-get", "--spreadsheet-token", args.spreadsheet_token,
                    "--sheet-id", sheet["sheet_id"], "--range", "A1", "--include", "value,style",
                    "--as", "user", "--format", "json",
                ])
                cell = data["ranges"][0]["cells"][0][0]
                style = cell.get("cell_styles", {})
                for key, expected in HEADER_STYLE.items():
                    if style.get(key) != expected:
                        errors.append(f"{sheet['sheet_name']} A1 missing {key}={expected}")
        for sheet in sheets:
            header = call([
                "sheets", "+cells-get", "--spreadsheet-token", args.spreadsheet_token,
                "--sheet-id", sheet["sheet_id"], "--range", "A1:AZ1", "--include", "value",
                "--as", "user", "--format", "json",
            ])["ranges"][0]
            image_column = next(
                (column for column, cell in zip(header["col_indices"], header["cells"][0])
                 if cell.get("value") == "商品主图"),
                None,
            )
            if not image_column:
                continue
            image_cells = call([
                "sheets", "+cells-get", "--spreadsheet-token", args.spreadsheet_token,
                "--sheet-id", sheet["sheet_id"], "--range", f"{image_column}2:{image_column}{sheet['row_count']}",
                "--include", "value,formula", "--as", "user", "--format", "json",
            ])["ranges"][0]["cells"]
            invalid = sum(
                1 for row in image_cells for cell in row
                if cell.get("value") == "#NAME?" or "DISPIMG(" in cell.get("formula", "")
            )
            if invalid:
                errors.append(f"{sheet['sheet_name']} has {invalid} unresolved DISPIMG/#NAME? cells")
    except RuntimeError as exc:
        errors.append(str(exc))
    report = {"ok": not errors, "errors": errors}
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
