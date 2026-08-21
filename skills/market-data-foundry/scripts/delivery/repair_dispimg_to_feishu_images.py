"""Replace imported Excel DISPIMG formulas with real Feishu in-cell images.

The script reads WPS/Excel cell-image metadata from the source XLSX, maps each
DISPIMG image ID to its embedded media file, and writes that image to the
matching Feishu cell. It never guesses the image order.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile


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
        [executable, *arguments], capture_output=True, text=True,
        shell=executable.lower().endswith(".cmd"), check=False,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())
    payload = json.loads(result.stdout)
    if not payload.get("ok"):
        raise RuntimeError(json.dumps(payload, ensure_ascii=False))
    return payload["data"]


def media_by_dispimg_id(xlsx: Path) -> dict[str, tuple[str, bytes]]:
    ns = {
        "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
        "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
        "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
        "xdr": "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing",
    }
    with ZipFile(xlsx) as archive:
        rel_root = ET.fromstring(archive.read("xl/_rels/cellimages.xml.rels"))
        rels = {
            relation.attrib["Id"]: relation.attrib["Target"]
            for relation in rel_root.findall("rel:Relationship", ns)
        }
        root = ET.fromstring(archive.read("xl/cellimages.xml"))
        mapping: dict[str, tuple[str, bytes]] = {}
        for picture in root.findall(".//xdr:pic", ns):
            properties = picture.find(".//xdr:cNvPr", ns)
            blip = picture.find(".//a:blip", ns)
            if properties is None or blip is None:
                continue
            image_id = properties.attrib.get("name")
            relation_id = blip.attrib.get(f"{{{ns['r']}}}embed")
            target = rels.get(relation_id or "")
            if image_id and target:
                archive_path = f"xl/{target.lstrip('/')}"
                mapping[image_id] = (Path(target).name, archive.read(archive_path))
    return mapping


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--xlsx", required=True, type=Path)
    parser.add_argument("--spreadsheet-token", required=True)
    parser.add_argument("--sheet-id", required=True)
    parser.add_argument("--image-range", required=True, help="e.g. F2:F175")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    mapping = media_by_dispimg_id(args.xlsx)
    data = call([
        "sheets", "+cells-get", "--spreadsheet-token", args.spreadsheet_token,
        "--sheet-id", args.sheet_id, "--range", args.image_range,
        "--include", "formula,value", "--as", "user", "--format", "json",
    ])
    grid = data["ranges"][0]
    rows = grid["row_indices"]
    cells = grid["cells"]
    jobs: list[tuple[str, str]] = []
    unresolved: list[str] = []
    column = grid["col_indices"][0]
    for row, item in zip(rows, cells):
        formula = item[0].get("formula", "")
        match = re.search(r'DISPIMG\("([^" ]+)"', formula)
        if not match:
            continue
        image_id = match.group(1)
        if image_id not in mapping:
            unresolved.append(f"{column}{row}:{image_id}")
        else:
            jobs.append((f"{column}{row}", image_id))
    report = {"mapped": len(jobs), "unresolved": unresolved, "applied": 0}
    if unresolved or not args.apply:
        print(json.dumps(report, ensure_ascii=False))
        return 1 if unresolved else 0

    workspace = Path.cwd()
    with tempfile.TemporaryDirectory(prefix=".mdf-dispimg-", dir=workspace) as temp:
        temp_dir = Path(temp)
        for cell, image_id in jobs:
            name, content = mapping[image_id]
            local = temp_dir / f"{cell}-{name}"
            local.write_bytes(content)
            relative = os.path.relpath(local, workspace)
            call([
                "sheets", "+cells-set-image", "--spreadsheet-token", args.spreadsheet_token,
                "--sheet-id", args.sheet_id, "--range", cell, "--image", relative,
                "--as", "user",
            ])
            report["applied"] += 1
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
