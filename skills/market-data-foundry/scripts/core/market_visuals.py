"""Versioned visual system and review gates for Market Data Foundry outputs.

This module deliberately owns presentation only. It must not decide market
definitions, alter evidence values, or make business conclusions.
"""
from __future__ import annotations

# Allow direct execution from a categorized subdirectory.
import sys as _sys
from pathlib import Path as _Path
_SCRIPTS_ROOT = _Path(__file__).resolve().parents[1]
if str(_SCRIPTS_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_SCRIPTS_ROOT))

import json
import re
import zlib
from pathlib import Path
from typing import Any

from core.foundry_core import now, sha256


WORKBOOK_STYLE_VERSION = "MDF-Workbook-1.0"
REPORT_STYLE_VERSION = "MDF-DecisionBrief-1.0"
INK = "0B1F33"
NAVY = "123A5A"
ACCENT = "2A6F97"
MIST = "EAF1F5"
PALE = "F5F8FA"
LINE = "D5DEE5"
MUTED = "5C6B76"
SUCCESS = "216E5B"
WARNING = "9A6700"
BODY_FONT = "Aptos"
EAST_ASIA_FONT = "Microsoft YaHei"


def style_report_xml(xml: str) -> str:
    """Apply the shared report-table treatment to Feishu-compatible XML.

    The full-delivery renderer emits XML directly for cloud insertion, while
    the local DOCX renderer uses the same palette through python-docx. Keeping
    this small transform here prevents the XML path from silently producing
    unstyled tables.
    """
    def header(match: re.Match[str]) -> str:
        attrs = match.group(1) or ""
        if "background-color=" not in attrs:
            attrs += ' background-color="navy"'
        if "text-color=" not in attrs:
            attrs += ' text-color="white"'
        return f"<th{attrs}>"
    return re.sub(r"<th(\s[^>]*)?>", header, xml)


def _text_width(value: Any) -> int:
    return sum(2 if ord(char) > 127 else 1 for char in str(value or ""))


def _header_kind(header: str) -> str:
    value = str(header or "").casefold()
    if any(token in value for token in ("价格段", "price band")):
        return "text"
    if any(token in value for token in ("同比", "yoy", "占比", "share", "%", "cr3", "cr5", "cr10")):
        return "percent"
    if any(token in value for token in ("销售额", "销售金额", "revenue", "gmv", "价格", "成交价", "price")):
        return "currency"
    if any(token in value for token in ("评分数", "评论数", "review count")):
        return "integer"
    if any(token in value for token in ("评分", "rating", "score", "hhi")):
        return "decimal"
    if any(token in value for token in ("日期", "时间", "date", "time", "上架")):
        return "date"
    # BSR may contain multiple rank lines in one source cell; preserve it as
    # source text. Analytical rank metrics use explicit "排名"/"rank" fields.
    if any(token in value for token in ("销量", "款数", "数量", "count", "units", "排名", "rank")):
        return "integer"
    return "text"


def _number_format(header: str) -> str:
    kind = _header_kind(header)
    return {
        "percent": "0.0%",
        "currency": '$#,##0.00;[Red]-$#,##0.00',
        "decimal": "0.0",
        "date": "yyyy-mm-dd",
        "integer": "#,##0",
    }.get(kind, "General")


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _typed_value(header: str, value: Any) -> Any:
    """Keep CSV-derived display rows as real numerics in the final workbook."""
    kind = _header_kind(header)
    if kind not in {"integer", "decimal", "currency", "percent"} or not isinstance(value, str):
        return value
    text = value.strip()
    if not text:
        return ""
    try:
        if kind == "percent":
            numeric = float(text.replace(",", "").replace("%", ""))
            return numeric / 100 if "%" in text else numeric
        numeric = float(text.replace(",", "").replace("$", "").replace("¥", ""))
        return int(numeric) if kind == "integer" and numeric.is_integer() else numeric
    except ValueError:
        return value


def _style_data_sheet(sheet: Any, headers: list[str], rows: list[dict[str, Any]], *, analysis: bool) -> None:
    from openpyxl.formatting.rule import DataBarRule
    from openpyxl.worksheet.table import Table, TableStyleInfo
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    max_row = len(rows) + 1
    max_col = len(headers)
    header_fill = PatternFill("solid", fgColor=INK if analysis else NAVY)
    thin_line = Side(style="thin", color=LINE)
    bottom_border = Border(bottom=thin_line)
    sheet.sheet_view.showGridLines = False
    sheet.sheet_view.zoomScale = 90
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:{get_column_letter(max_col)}{max_row}"
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.page_setup.orientation = "landscape" if max_col > 7 else "portrait"
    sheet.sheet_properties.tabColor = ACCENT if analysis else NAVY
    sheet.row_dimensions[1].height = 28

    for index, header in enumerate(headers, start=1):
        column = get_column_letter(index)
        kind = _header_kind(header)
        values = [row.get(header, "") for row in rows]
        width = max(_text_width(header) + 4, max((_text_width(value) for value in values), default=0) + 3, 11)
        if kind in {"integer", "decimal", "percent", "currency", "date"}:
            width = min(max(width, 13), 18)
        elif "链接" in header or "url" in header.casefold():
            width = 28
        else:
            width = min(width, 42)
        sheet.column_dimensions[column].width = width
        header_cell = sheet.cell(1, index)
        header_cell.font = Font(name=BODY_FONT, sz=10.5, bold=True, color="FFFFFF")
        header_cell.fill = header_fill
        header_cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        header_cell.border = Border(bottom=Side(style="medium", color=ACCENT))
        for row_index, value in enumerate(values, start=2):
            cell = sheet.cell(row_index, index)
            cell.font = Font(name=BODY_FONT, sz=10, color=INK)
            cell.alignment = Alignment(
                horizontal="right" if _is_number(value) else "left",
                vertical="center",
                wrap_text=_text_width(value) > 32,
            )
            cell.border = bottom_border
            if _is_number(value):
                cell.number_format = _number_format(header)
        if rows and kind in {"integer", "currency"} and analysis:
            sheet.conditional_formatting.add(
                f"{column}2:{column}{max_row}",
                DataBarRule(start_type="min", end_type="max", color=ACCENT, showValue=True),
            )
    for row_index in range(2, max_row + 1):
        sheet.row_dimensions[row_index].height = 22
    # A delivery analysis sheet must read as an analysis surface, not as a
    # raw range.  The table style provides banded rows, filter affordances and
    # a stable Excel table object while the explicit cell styles above keep
    # the visual system deterministic after export/import.
    if headers:
        table_ref = f"A1:{get_column_letter(max_col)}{max(max_row, 2)}"
        table = Table(displayName=f"MDF_{zlib.crc32(sheet.title.encode('utf-8')) % 1000000:06d}", ref=table_ref)
        table.tableStyleInfo = TableStyleInfo(
            name="TableStyleMedium2" if analysis else "TableStyleMedium4",
            showFirstColumn=False,
            showLastColumn=False,
            showRowStripes=True,
            showColumnStripes=False,
        )
        sheet.add_table(table)


def _add_overview(book: Any, sheets: list[tuple[str, list[dict[str, Any]], list[str]]]) -> None:
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    sheet = book.create_sheet("总览", 0)
    sheet.sheet_view.showGridLines = False
    sheet.sheet_view.zoomScale = 95
    sheet.sheet_properties.tabColor = INK
    sheet.merge_cells("A1:F2")
    title = sheet["A1"]
    title.value = "市场数据分析工作簿"
    title.font = Font(name=BODY_FONT, sz=22, bold=True, color="FFFFFF")
    title.fill = PatternFill("solid", fgColor=INK)
    title.alignment = Alignment(horizontal="left", vertical="center")
    for row in sheet["A1:F2"]:
        for cell in row:
            cell.fill = PatternFill("solid", fgColor=INK)
    sheet["A3"] = "Market Data Foundry"
    sheet["A3"].font = Font(name=BODY_FONT, sz=10, color=MUTED)
    sheet["A3"].alignment = Alignment(vertical="center")
    sheet.merge_cells("A3:F3")
    sheet["A4"] = f"视觉系统 {WORKBOOK_STYLE_VERSION} · 生成时间 {now()}"
    sheet["A4"].font = Font(name=BODY_FONT, sz=9.5, color=MUTED)
    sheet.merge_cells("A4:F4")

    cards = [("数据层", "合并明细", "可追溯的行级证据"), ("分析层", "透视视图", "决策所需的聚合视图"), ("发布状态", "待人工视觉复核", "通过前不得标记为有效")]
    starts = (1, 3, 5)
    for (label, value, note), start in zip(cards, starts):
        sheet.merge_cells(start_row=6, start_column=start, end_row=6, end_column=start + 1)
        sheet.merge_cells(start_row=7, start_column=start, end_row=8, end_column=start + 1)
        top = sheet.cell(6, start)
        top.value = label
        top.font = Font(name=BODY_FONT, sz=9.5, bold=True, color="FFFFFF")
        top.fill = PatternFill("solid", fgColor=NAVY)
        top.alignment = Alignment(horizontal="center", vertical="center")
        detail = sheet.cell(7, start)
        detail.value = f"{value}\n{note}"
        detail.font = Font(name=BODY_FONT, sz=10.5, bold=True, color=INK)
        detail.fill = PatternFill("solid", fgColor=MIST)
        detail.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for row in sheet.iter_rows(min_row=6, max_row=8, min_col=start, max_col=start + 1):
            for cell in row:
                cell.border = Border(bottom=Side(style="thin", color=LINE))
    sheet.row_dimensions[6].height = 22
    sheet.row_dimensions[7].height = 24
    sheet.row_dimensions[8].height = 24

    sheet["A10"] = "工作簿结构"
    sheet["A10"].font = Font(name=BODY_FONT, sz=13, bold=True, color=INK)
    headers = ["层级", "工作表", "用途", "记录数", "阅读方式"]
    for index, header in enumerate(headers, start=1):
        cell = sheet.cell(11, index)
        cell.value = header
        cell.font = Font(name=BODY_FONT, sz=10, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=NAVY)
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for row_index, (name, rows, _headers) in enumerate(sheets, start=12):
        layer = "数据层" if name == "合并明细" else "分析层"
        purpose = "可追溯的合并明细" if name == "合并明细" else "按声明维度聚合的分析结果"
        mode = "核验来源字段和筛选范围" if name == "合并明细" else "先看头部指标，再下钻到分组"
        values = [layer, name, purpose, len(rows), mode]
        for index, value in enumerate(values, start=1):
            cell = sheet.cell(row_index, index)
            cell.value = value
            cell.font = Font(name=BODY_FONT, sz=10, color=INK)
            cell.fill = PatternFill("solid", fgColor="FFFFFF" if row_index % 2 == 0 else PALE)
            cell.alignment = Alignment(horizontal="center" if index in {1, 2, 4} else "left", vertical="center", wrap_text=True)
            cell.border = Border(bottom=Side(style="thin", color=LINE))
        link = sheet.cell(row_index, 2)
        link.hyperlink = f"#'{name}'!A1"
        link.style = "Hyperlink"
        sheet.row_dimensions[row_index].height = 24
    for column, width in {"A": 14, "B": 25, "C": 27, "D": 12, "E": 34, "F": 2}.items():
        sheet.column_dimensions[column].width = width


def _add_style_reference(book: Any) -> None:
    from openpyxl.styles import Alignment, Font, PatternFill

    sheet = book.create_sheet("_视觉规范")
    sheet.sheet_state = "hidden"
    sheet.append(["规则", "值", "作用"])
    rows = [
        ("visual_system", WORKBOOK_STYLE_VERSION, "稳定、可审计的工作簿视觉系统"),
        ("ink", f"#{INK}", "标题与层级"),
        ("accent", f"#{ACCENT}", "数据条和交互重点"),
        ("body_font", BODY_FONT, "正文和表格"),
        ("gridlines", "off", "以结构而非默认网格组织信息"),
        ("review_gate", "human approval required", "发布为有效前的人工审美复核"),
    ]
    for row in rows:
        sheet.append(row)
    for cell in sheet[1]:
        cell.font = Font(name=BODY_FONT, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=INK)
        cell.alignment = Alignment(horizontal="center")
    sheet.column_dimensions["A"].width = 22
    sheet.column_dimensions["B"].width = 28
    sheet.column_dimensions["C"].width = 42


def audit_workbook(book: Any, *, delivery: bool) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    def check(name: str, passed: bool, detail: str) -> None:
        checks.append({"name": name, "passed": passed, "detail": detail})

    if delivery:
        check("overview", "总览" in book.sheetnames, "交付工作簿必须含有可读导航总览")
    check("style_reference", "_视觉规范" in book.sheetnames, "工作簿必须保留版本化样式说明")
    for sheet in book.worksheets:
        if sheet.title in {"总览", "_视觉规范"}:
            continue
        check(f"{sheet.title}:gridlines", sheet.sheet_view.showGridLines is False, "数据页关闭默认网格线")
        check(f"{sheet.title}:freeze", sheet.freeze_panes == "A2", "数据页冻结字段行")
        check(f"{sheet.title}:filter", bool(sheet.auto_filter.ref), "数据页提供字段筛选")
        check(f"{sheet.title}:header_fill", sheet["A1"].fill.fgColor.rgb in {"00" + INK, "00" + NAVY}, "字段行使用系统色")
        check(f"{sheet.title}:header_weight", bool(sheet["A1"].font.bold), "字段行具有明确层级")
        numeric_format_ok = True
        numeric_type_ok = True
        for column in range(1, sheet.max_column + 1):
            header = str(sheet.cell(1, column).value or "")
            cells = [sheet.cell(row, column) for row in range(2, min(sheet.max_row, 25) + 1)]
            populated = [cell.value for cell in cells if cell.value not in (None, "")]
            if _header_kind(header) in {"integer", "decimal", "currency", "percent"} and populated:
                numeric_type_ok = numeric_type_ok and all(_is_number(value) for value in populated)
            if any(_is_number(cell.value) for cell in cells) and _header_kind(header) != "text":
                numeric_format_ok = numeric_format_ok and all(cell.number_format != "General" for cell in cells if _is_number(cell.value))
        check(f"{sheet.title}:typed_numbers", numeric_type_ok, "语义数值字段必须保留为可计算数值")
        check(f"{sheet.title}:number_formats", numeric_format_ok, "数值字段不能依赖 General 格式")
        if sheet.max_column:
            check(f"{sheet.title}:table_style", bool(sheet.tables), "分析页必须使用带斑马纹和筛选器的表格样式")
    failed = [item for item in checks if not item["passed"]]
    return {"style_system": WORKBOOK_STYLE_VERSION, "automatic_status": "passed" if not failed else "failed", "checks": checks, "failures": failed}


def write_market_workbook(path: Path, sheets: list[tuple[str, list[dict[str, Any]], list[str]]], *, delivery: bool = False) -> dict[str, Any]:
    """Create a governed workbook without changing any evidence values."""
    from openpyxl import Workbook

    book = Workbook()
    book.remove(book.active)
    book.properties.creator = "Market Data Foundry"
    book.properties.title = "Market data analysis workbook"
    book.properties.subject = f"Visual system {WORKBOOK_STYLE_VERSION}"
    book.properties.keywords = "market analysis, governed evidence, visual QA"
    for sheet_name, rows, headers in sheets:
        typed_rows = [{header: _typed_value(header, row.get(header, "")) for header in headers} for row in rows]
        sheet = book.create_sheet(sheet_name[:31])
        sheet.append(headers)
        for row in typed_rows:
            sheet.append([row.get(header, "") for header in headers])
        _style_data_sheet(sheet, headers, typed_rows, analysis=sheet_name != "合并明细")
    if delivery:
        _add_overview(book, sheets)
    _add_style_reference(book)
    book.active = 0
    audit = audit_workbook(book, delivery=delivery)
    if audit["automatic_status"] != "passed":
        raise ValueError(f"工作簿视觉自动检查失败：{audit['failures']}")
    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(path)
    return audit


def _review_manifest_path(artifact_path: Path) -> Path:
    return artifact_path.with_name(f"{artifact_path.stem}.visual-review.json")


def write_visual_review_manifest(artifact_path: Path, audit: dict[str, Any], *, artifact_type: str, delivery: bool) -> Path:
    manifest_path = _review_manifest_path(artifact_path)
    payload = {
        "schema_version": "mdf-visual-review-1.0",
        "artifact_type": artifact_type,
        "artifact_path": str(artifact_path.resolve()),
        "artifact_sha256": sha256(artifact_path),
        "generated_at": now(),
        "style_system": audit.get("style_system", REPORT_STYLE_VERSION if artifact_type == "report_document" else WORKBOOK_STYLE_VERSION),
        "automatic_review": audit,
        "render_review": {
            "status": "pending",
            "required": ["在常用缩放下检查层级、换行、截断、色彩与空白", "逐页或逐工作表检查，不以结构检查代替视觉检查"],
        },
        "human_review": {"status": "pending", "reviewer": "", "approval_id": "", "notes": ""},
        "publication_gate": {
            "status": "blocked" if delivery else "not_applicable",
            "reason": "交付物必须经人工视觉复核后才可标记为有效" if delivery else "中间证据文件不进入发布门槛",
        },
    }
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest_path


def approve_visual_review(manifest_path: Path, reviewer: str, approval_id: str, notes: str = "") -> dict[str, Any]:
    if not reviewer.strip() or not approval_id.strip():
        raise ValueError("人工视觉复核必须记录 reviewer 与 approval_id")
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    if payload.get("automatic_review", {}).get("automatic_status") != "passed":
        raise ValueError("自动视觉检查未通过，不能人工放行")
    artifact = Path(payload.get("artifact_path", ""))
    if not artifact.is_file() or sha256(artifact) != payload.get("artifact_sha256"):
        raise ValueError("待复核产物不存在或已在生成后变更；请重新生成并复核")
    payload["render_review"]["status"] = "reviewed"
    payload["human_review"] = {"status": "approved", "reviewer": reviewer.strip(), "approval_id": approval_id.strip(), "notes": notes.strip(), "approved_at": now()}
    payload["publication_gate"] = {"status": "approved", "reason": "自动检查、渲染检查与人工视觉复核均已完成"}
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def _set_east_asia_font(target: Any) -> None:
    from docx.oxml.ns import qn

    target.font.name = BODY_FONT
    r_fonts = target._element.get_or_add_rPr().rFonts
    r_fonts.set(qn("w:eastAsia"), EAST_ASIA_FONT)


def _shade_cell(cell: Any, color: str) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), color)


def _set_cell_margins(cell: Any, top: int = 90, start: int = 120, bottom: int = 90, end: int = 120) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    tc_pr = cell._tc.get_or_add_tcPr()
    margins = tc_pr.first_child_found_in("w:tcMar")
    if margins is None:
        margins = OxmlElement("w:tcMar")
        tc_pr.append(margins)
    for side, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = margins.find(qn(f"w:{side}"))
        if node is None:
            node = OxmlElement(f"w:{side}")
            margins.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def _set_cell_border(cell: Any, color: str = LINE) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "start", "bottom", "end"):
        node = borders.find(qn(f"w:{edge}"))
        if node is None:
            node = OxmlElement(f"w:{edge}")
            borders.append(node)
        node.set(qn("w:val"), "single")
        node.set(qn("w:sz"), "4")
        node.set(qn("w:color"), color)


def _fixed_table(table: Any, widths: list[float]) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches

    table.autofit = False
    layout = table._tbl.tblPr.first_child_found_in("w:tblLayout")
    if layout is None:
        layout = OxmlElement("w:tblLayout")
        table._tbl.tblPr.append(layout)
    layout.set(qn("w:type"), "fixed")
    for row in table.rows:
        for index, width in enumerate(widths):
            row.cells[index].width = Inches(width)
            _set_cell_margins(row.cells[index])
            _set_cell_border(row.cells[index])


def _write_cell(cell: Any, text: Any, *, role: str = "body", align: str = "left") -> None:
    from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    paragraph = cell.paragraphs[0]
    paragraph.clear()
    paragraph.alignment = {"left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER, "right": WD_ALIGN_PARAGRAPH.RIGHT}[align]
    run = paragraph.add_run(str(text))
    run.style = {"body": "MDF Table Body", "label": "MDF Table Label", "header": "MDF Table Header", "kpi": "MDF KPI Value"}[role]
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def _format_metric(metric: str, value: float) -> str:
    kind = _header_kind(metric)
    if kind == "currency":
        return f"${value:,.2f}"
    if kind == "percent":
        return f"{value:.1%}"
    if kind == "decimal":
        return f"{value:,.1f}"
    return f"{value:,.0f}"


def write_market_report_docx(summary: dict[str, Any], path: Path, *, outlier_counter: Any, concentration_labeler: Any) -> dict[str, Any]:
    """Create the local DOCX that is imported into Feishu as the presentation layer."""
    from docx import Document
    from docx.enum.style import WD_STYLE_TYPE
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm, Inches, Pt, RGBColor

    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(1.8)
    section.left_margin = Cm(2.0)
    section.right_margin = Cm(2.0)
    section.header_distance = Cm(0.8)
    section.footer_distance = Cm(0.8)
    normal = doc.styles["Normal"]
    normal.font.name = BODY_FONT
    normal.font.size = Pt(10.5)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.15
    _set_east_asia_font(normal)
    for style_name, size, color, before, after in (("Title", 24, INK, 0, 4), ("Heading 1", 16, INK, 16, 8), ("Heading 2", 12.5, ACCENT, 12, 6)):
        style = doc.styles[style_name]
        _set_east_asia_font(style)
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(color)
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
    subtitle_style = doc.styles.add_style("MDF Subtitle", WD_STYLE_TYPE.PARAGRAPH)
    _set_east_asia_font(subtitle_style)
    subtitle_style.font.size = Pt(9.5)
    subtitle_style.font.color.rgb = RGBColor.from_string(MUTED)
    subtitle_style.paragraph_format.space_after = Pt(14)
    bullet_style = doc.styles.add_style("MDF Bullet", WD_STYLE_TYPE.PARAGRAPH)
    _set_east_asia_font(bullet_style)
    bullet_style.font.size = Pt(10.5)
    bullet_style.paragraph_format.left_indent = Inches(0.2)
    footer_style = doc.styles.add_style("MDF Footer", WD_STYLE_TYPE.PARAGRAPH)
    _set_east_asia_font(footer_style)
    footer_style.font.size = Pt(8.5)
    footer_style.font.color.rgb = RGBColor.from_string(MUTED)
    for name, size, bold, color in (("MDF Table Body", 9.5, False, INK), ("MDF Table Label", 9.5, True, INK), ("MDF Table Header", 9, True, "FFFFFF"), ("MDF KPI Value", 14, True, INK)):
        style = doc.styles.add_style(name, WD_STYLE_TYPE.CHARACTER)
        _set_east_asia_font(style)
        style.font.size = Pt(size)
        style.font.bold = bold
        style.font.color.rgb = RGBColor.from_string(color)
    title = doc.add_paragraph(style="Title")
    title.alignment = WD_ALIGN_PARAGRAPH.LEFT
    title.add_run("市场数据分析洞察")
    subtitle = doc.add_paragraph(f"决策简报 · 证据运行 {summary.get('run_id', 'unknown')} · {REPORT_STYLE_VERSION}", style="MDF Subtitle")

    doc.add_heading("证据与范围", level=1)
    metadata = [
        ("透视维度", " × ".join(summary.get("dimensions", [])) or "未知"),
        ("数据源", summary.get("source", {}).get("path", "未知")),
        ("数据源 SHA-256", summary.get("source", {}).get("sha256", "未知")),
        ("分析口径", summary.get("period", {}).get("note", "字段名即分析口径")),
    ]
    table = doc.add_table(rows=len(metadata), cols=2)
    _fixed_table(table, [1.55, 5.31])
    for row, (label, value) in zip(table.rows, metadata):
        _shade_cell(row.cells[0], MIST)
        _write_cell(row.cells[0], label, role="label", align="center")
        _write_cell(row.cells[1], value)

    metrics = list(summary.get("metrics", []))
    results = list(summary.get("results", []))
    doc.add_heading("市场概览", level=1)
    if metrics:
        kpi = doc.add_table(rows=2, cols=len(metrics))
        _fixed_table(kpi, [6.86 / len(metrics)] * len(metrics))
        for index, metric in enumerate(metrics):
            _shade_cell(kpi.cell(0, index), NAVY)
            _write_cell(kpi.cell(0, index), metric, role="header", align="center")
            _shade_cell(kpi.cell(1, index), PALE)
            _write_cell(kpi.cell(1, index), _format_metric(metric, sum(float(row.get(metric) or 0) for row in results)), role="kpi", align="center")

    doc.add_heading("竞争集中度", level=1)
    concentration = list(summary.get("concentration", []))
    concentration_table = doc.add_table(rows=1, cols=5)
    _fixed_table(concentration_table, [1.55, 1.1, 1.1, 1.1, 2.01])
    for index, label in enumerate(("指标", "CR3", "CR5", "CR10", "HHI / 结论")):
        _shade_cell(concentration_table.cell(0, index), NAVY)
        _write_cell(concentration_table.cell(0, index), label, role="header", align="center")
    for item in concentration:
        cells = concentration_table.add_row().cells
        if item.get("status") == "unknown":
            values = [item.get("metric", "未知"), "—", "—", "—", item.get("reason", "无可用总量")]
        else:
            label = concentration_labeler(item["CR3"], item["HHI"])
            values = [item.get("metric", ""), f"{item['CR3']:.1f}%", f"{item['CR5']:.1f}%", f"{item['CR10']:.1f}%", f"{item['HHI']:.0f} · {label}"]
        for index, value in enumerate(values):
            _shade_cell(cells[index], "FFFFFF" if len(concentration_table.rows) % 2 == 0 else PALE)
            _write_cell(cells[index], value, align="center" if index < 4 else "left")

    doc.add_heading("关键分组", level=1)
    dimensions = list(summary.get("dimensions", []))
    for metric in metrics:
        doc.add_heading(f"按 {metric} 的 Top 5", level=2)
        top_table = doc.add_table(rows=1, cols=3)
        _fixed_table(top_table, [0.6, 4.5, 1.76])
        for index, label in enumerate(("#", "分组", metric)):
            _shade_cell(top_table.cell(0, index), NAVY)
            _write_cell(top_table.cell(0, index), label, role="header", align="center")
        for rank, row in enumerate(sorted(results, key=lambda item: float(item.get(metric) or 0), reverse=True)[:5], start=1):
            cells = top_table.add_row().cells
            label = " / ".join(str(row.get(dimension, "未设置")) for dimension in dimensions)
            values = [rank, label, _format_metric(metric, float(row.get(metric) or 0))]
            for index, value in enumerate(values):
                _shade_cell(cells[index], "FFFFFF" if rank % 2 else PALE)
                _write_cell(cells[index], value, align="center" if index != 1 else "left")

    doc.add_heading("人工复核提示", level=1)
    for metric in metrics:
        paragraph = doc.add_paragraph(style="Normal")
        paragraph.style = doc.styles["Normal"]
        paragraph.add_run(f"{metric}：检测到 {outlier_counter(results, metric)} 个超过 2σ 的分组；仅供复核，不直接推定数据错误或商业原因。")
    doc.add_heading("解读边界", level=1)
    for item in summary.get("limitations", []):
        doc.add_paragraph(f"• {item}", style="MDF Bullet")

    footer = section.footer.paragraphs[0]
    footer.style = doc.styles["MDF Footer"]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    footer.add_run("Market Data Foundry · 以 T2 产出文件附件为准 · 发布前需人工视觉复核")
    doc.core_properties.title = "市场数据分析洞察"
    doc.core_properties.subject = f"Decision brief · {REPORT_STYLE_VERSION}"
    doc.core_properties.author = "Market Data Foundry"
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    check_doc = Document(path)
    checks = [
        {"name": "title", "passed": bool(check_doc.paragraphs and check_doc.paragraphs[0].text.strip()), "detail": "报告必须有清晰标题"},
        {"name": "heading_hierarchy", "passed": sum(1 for item in check_doc.paragraphs if item.style.name.startswith("Heading")) >= 4, "detail": "报告必须具备可扫描的层级"},
        {"name": "decision_tables", "passed": len(check_doc.tables) >= 3, "detail": "KPI、集中度和关键分组必须使用真实表格"},
        {"name": "a4_layout", "passed": abs(int(section.page_width) - int(Cm(21))) <= 500 and abs(int(section.page_height) - int(Cm(29.7))) <= 500, "detail": "报告采用 A4 决策简报版式"},
    ]
    failed = [item for item in checks if not item["passed"]]
    if failed:
        raise ValueError(f"报告视觉自动检查失败：{failed}")
    return {"style_system": REPORT_STYLE_VERSION, "automatic_status": "passed", "checks": checks, "failures": []}
