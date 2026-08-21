"""HTML fragment builders for the canonical market report."""
from __future__ import annotations

import html
import re
from typing import Any, Callable

from core.html_schema import MODULE_TITLES
from core.market_field_registry import field_label
from market_history_common import money, number, numeric_or_none, ratio, revenue_money, text, units
from core.market_pivot_schema import single_period_headers


def esc(value: object) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def final_selection_value_html(value: object) -> str:
    """Render controlled ASIN links embedded in a selection-card value."""
    raw = "" if value is None else str(value)
    pattern = re.compile(r"\[\[link:([^|\]]+)\|([^\]]+)\]\]")
    parts: list[str] = []
    cursor = 0
    for match in pattern.finditer(raw):
        parts.append(esc(raw[cursor:match.start()]))
        label, url = match.group(1).strip(), match.group(2).strip()
        if url.startswith(("https://", "http://")):
            parts.append(f'<a href="{esc(url)}" target="_blank" rel="noopener noreferrer">{esc(label)}</a>')
        else:
            parts.append(esc(match.group(0)))
        cursor = match.end()
    parts.append(esc(raw[cursor:]))
    return "".join(parts)

def bar_kind(header: str) -> str:
    value = header.casefold()
    if "同比" in header or "yoy" in value:
        return "yoy"
    if "销售额" in header or "revenue" in value:
        return "revenue"
    if "销量" in header or "件/" in header or "units" in value:
        return "sales"
    if "均价" in header or "价格" in header or "price" in value:
        return "price"
    if "款数" in header or "记录数" in header or "count" in value:
        return "count"
    return "metric"

def row_label_html(value: object) -> str:
    """Render a row label, allowing a controlled Buybox seller-type capsule."""
    if isinstance(value, dict):
        label = esc(value.get("label"))
        capsule = value.get("capsule")
        return label + (f'<span class="capsule">{esc(capsule)}</span>' if capsule else "")
    return esc(value)

def row_label_text(value: object) -> str:
    """Return the stable text key behind a rendered pivot row label."""
    if isinstance(value, dict):
        return str(value.get("label") or "").strip()
    return str(value or "").strip()

def pivot_rows(
    headers: list[str],
    rows: list[list[object]],
    dimension_count: int = 1,
    hierarchical: bool = False,
    detail_keys: list[str | None] | None = None,
    heatmap: bool = False,
) -> str:
    """Render a compact pivot surface with bars or a normalized heatmap.

    This mirrors the amazon_crawl pivot viewer: sticky headers, a left row
    label, compact numeric cells, and normalized bars behind the values.
    """
    numeric_columns = set(range(dimension_count, len(headers)))
    maxima = {
        index: max((abs(number(row[index])) for row in rows if index < len(row)), default=0.0)
        for index in numeric_columns
    }
    rendered = []
    group_sizes: dict[int, int] = {}
    if hierarchical and dimension_count >= 2:
        cursor = 0
        while cursor < len(rows):
            primary = str(rows[cursor][0])
            end = cursor
            while end < len(rows) and str(rows[end][0]) == primary:
                end += 1
            group_sizes[cursor] = end - cursor
            cursor = end

    for row_index, row in enumerate(rows):
        cells = []
        detail_key = "｜".join(row_label_text(row[index]) for index in range(min(dimension_count, len(row))))
        for index, value in enumerate(row):
            if index not in numeric_columns:
                if hierarchical and index == 0 and row_index not in group_sizes:
                    continue
                if hierarchical and index == 0:
                    cells.append(f'<td class="row-label tree-primary" rowspan="{group_sizes[row_index]}"><span class="tree-branch">{row_label_html(value)}</span></td>')
                elif hierarchical and index == 1:
                    cells.append(f'<td class="row-label tree-secondary"><span class="tree-indent">{row_label_html(value)}</span></td>')
                else:
                    cells.append(f'<td class="row-label">{row_label_html(value)}</td>')
                continue
            if numeric_or_none(value) is None:
                cells.append(f'<td class="cell-text" data-detail-row="{esc(detail_key)}">{esc(value)}</td>')
                continue
            numeric = number(value)
            maximum = maxima.get(index, 0.0)
            width = min(100.0, abs(numeric) / maximum * 100.0) if maximum > 0 else 0.0
            kind = bar_kind(headers[index])
            if heatmap:
                intensity = 0.12 + (min(1.0, abs(numeric) / maximum) * 0.68 if maximum > 0 else 0.0)
                rgb = {
                    "sales": "76,139,201",
                    "revenue": "64,153,128",
                    "price": "214,166,64",
                    "count": "126,104,190",
                    "metric": "89,143,185",
                    "yoy": "71,163,118" if numeric >= 0 else "202,112,112",
                }.get(kind, "89,143,185")
                direction = "positive" if numeric >= 0 else "negative"
                cells.append(
                    f'<td class="bar-cell heat-cell {kind} {direction}" data-detail-row="{esc(detail_key)}" style="background:rgba({rgb},{intensity:.2f})"><span>{esc(value)}</span></td>'
                )
                continue
            if kind == "yoy":
                half_width = min(50.0, width / 2.0)
                left = 50.0 if numeric >= 0 else 50.0 - half_width
                direction = "positive" if numeric >= 0 else "negative"
                cells.append(
                    f'<td class="bar-cell yoy-cell" data-detail-row="{esc(detail_key)}"><div class="bar-track yoy-track"><i class="bar-mid" aria-hidden="true"></i><span class="bar-fill yoy {direction}" data-bar-left="{left:.1f}" data-bar-width="{half_width:.1f}" data-bar-value="{numeric:.6g}"></span>'
                    f'<b>{esc(value)}</b></div></td>'
                )
                continue
            cells.append(
                f'<td class="bar-cell" data-detail-row="{esc(detail_key)}"><div class="bar-track"><span class="bar-fill {kind}" data-bar-width="{width:.1f}" data-bar-value="{numeric:.6g}"></span>'
                f'<b>{esc(value)}</b></div></td>'
            )
        detail_key = detail_keys[row_index] if detail_keys and row_index < len(detail_keys) else None
        row_attr = (
            f' class="detail-row-trigger" data-detail-key="{esc(detail_key)}" tabindex="0"'
            if detail_key else ""
        )
        rendered.append("<tr" + row_attr + ">" + "".join(cells) + "</tr>")
    return "".join(rendered)

def table(
    title: str,
    subtitle: str,
    headers: list[str],
    rows: list[list[object]],
    conclusions: list[tuple[str, str, str]],
    dimension_count: int | None = None,
    hierarchical: bool = False,
    detail_keys: list[str | None] | None = None,
    heatmap: bool = False,
) -> str:
    if not rows:
        return ""
    dimension_count = dimension_count or (2 if hierarchical else 1)
    body = pivot_rows(headers, rows, dimension_count=dimension_count, hierarchical=hierarchical, detail_keys=detail_keys, heatmap=heatmap) or f'<tr><td colspan="{len(headers)}">未提供/不可计算</td></tr>'
    head = "".join(f"<th>{esc(header)}</th>" for header in headers)
    cards = "".join(
        f'<article class="conclusion {esc(kind)}"><h3>{esc(title)}</h3><p>{esc(body)}</p></article>'
        for title, body, kind in conclusions
    )
    schema_class = "pivot-comparative" if len(headers) >= 14 and headers[dimension_count] == field_label("product_count") else "pivot-standard" if len(headers) >= 6 else "pivot-compact"
    if hierarchical:
        schema_class += " pivot-hierarchical"
    if heatmap:
        schema_class += " pivot-heatmap"
    row_dimensions = " / ".join(headers[:dimension_count])
    numeric_headers = headers[dimension_count:]
    # Header text already carries the exact period columns.  Repeating every
    # left/right period in the meta line makes the page noisy; keep the meta
    # as a compact legend and leave detail in the table header itself.
    if any("全年销量" in str(header) for header in headers):
        metric_summary = "款数 / 全年销量 / 旺季销量 / 销量同比 / 全年销售额 / 旺季销售额 / 销售额同比"
    elif len(headers) >= 14 and headers[dimension_count] == field_label("product_count"):
        metric_summary = "款数 / 销量 / 销售额 / 均价 / 款均销量 / 同比"
    elif any("周期" in str(header) or "月" in str(header) for header in headers):
        metric_summary = "款数 / 销量 / 销售额 / 均价 / 款均销量"
    else:
        metric_summary = " / ".join(numeric_headers[:6])
    meta = (
        f'<span class="pivot-badge">热力图</span><span>纵轴：{esc(row_dimensions)}</span><span>横轴：时间 / 周期指标</span><span>指标：{esc(metric_summary)}</span>'
        if heatmap else
        f'<span class="pivot-badge">透视表</span><span>行维度：{esc(row_dimensions)}</span><span>指标：{esc(metric_summary)}</span>'
    )
    return (
        f'<section class="section pivot-card"><div class="section-head"><span>{esc(title)}</span><small>{esc(subtitle)}</small></div>'
        f'<div class="pivot-meta">{meta}</div>'
        f'<div class="section-body"><div class="table-wrap"><table class="pivot-table {schema_class}" data-pivot-title="{esc(title)}"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'
        f'<div class="conclusions">{cards}</div></div></section>'
    )


def heatmap_matrix(
    title: str,
    subtitle: str,
    row_header: str,
    columns: list[str],
    rows: list[dict[str, Any]],
    conclusions: list[tuple[str, str, str]],
    *,
    column_axis_label: str = "上架年份",
    cell_metric_label: str = "款数 / 销量",
) -> str:
    """Render a true two-dimensional cross table.

    ``rows`` contains one vertical element and a ``cells`` mapping keyed by
    column. Each cell owns its display text, normalized heat factor, and the
    same source-detail key used by the shared modal.
    """
    if not rows or not columns:
        return ""
    head = "".join(f"<th>{esc(column)}</th>" for column in [row_header, *columns])
    body_parts: list[str] = []
    for row in rows:
        cells = [f'<td class="row-label">{esc(row.get("label"))}</td>']
        cell_map = row.get("cells") or {}
        for column in columns:
            cell = cell_map.get(column) or {}
            display = cell.get("display") or "—"
            if cell.get("styles") is None and cell.get("units") is None:
                cells.append('<td class="matrix-cell matrix-empty"><span>—</span></td>')
                continue
            heat = max(0.0, min(1.0, float(cell.get("heat") or 0.0)))
            # Expand the mid-range so adjacent cells remain visibly distinct;
            # the raw values remain visible and auditable in the cell.
            visual_heat = round((heat ** 1.8) * 8) / 8
            lightness = 96 - visual_heat * 48
            saturation = 58 + visual_heat * 22
            background = f"hsl(210 {saturation:.0f}% {lightness:.0f}%)"
            foreground = "#ffffff" if visual_heat >= 0.58 else "#23415e"
            detail_key = esc(cell.get("detail_key") or f'{row.get("label")}｜{column}')
            styles_text = units(cell.get("styles")) + "款"
            units_text = units(cell.get("units")) + "件"
            cells.append(
                f'<td class="bar-cell heat-cell matrix-cell" data-detail-row="{detail_key}" style="background:{background};color:{foreground}"><b>{esc(styles_text)}</b><small> / {esc(units_text)}</small></td>'
            )
        body_parts.append("<tr>" + "".join(cells) + "</tr>")
    cards = "".join(
        f'<article class="conclusion {esc(kind)}"><h3>{esc(title)}</h3><p>{esc(body)}</p></article>'
        for title, body, kind in conclusions
    )
    return (
        f'<section class="section pivot-card matrix-card"><div class="section-head"><span>{esc(title)}</span><small>{esc(subtitle)}</small></div>'
        f'<div class="pivot-meta"><span class="pivot-badge">二维热力图</span><span>纵轴：{esc(row_header)}</span><span>横轴：{esc(column_axis_label)}</span><span>单元格：{esc(cell_metric_label)}</span><span class="heat-legend"><i></i><em>低</em><em>高</em></span></div>'
        f'<div class="section-body"><div class="table-wrap"><table class="pivot-table pivot-heatmap matrix-heatmap" data-pivot-title="{esc(title)}"><thead><tr>{head}</tr></thead><tbody>{"".join(body_parts)}</tbody></table></div><div class="conclusions">{cards}</div></div></section>'
    )

def empty_module(title: str, subtitle: str = "源数据未提供可计算记录") -> str:
    """Keep only an auditable hidden slot when a source dimension is absent."""
    return f'<div class="module-empty" data-mdf-empty="true" data-mdf-empty-title="{esc(title)}" data-mdf-empty-reason="{esc(subtitle)}" hidden></div>'

def module_slot(module_id: str, content: str, subtitle: str = "源数据未提供可计算记录") -> str:
    """Wrap variable table content in an immutable DOM slot marker."""
    title = MODULE_TITLES[module_id]
    rendered = content or empty_module(title, subtitle)
    return (
        f'<!-- MDF-MODULE:{esc(module_id)}:START -->'
        f'<div class="module-slot" data-mdf-module-slot="{esc(module_id)}">{rendered}</div>'
        f'<!-- MDF-MODULE:{esc(module_id)}:END -->'
    )

def decision_table(title: str, subtitle: str, headers: list[str], rows: list[list[object]]) -> str:
    """Render a text-forward decision table for product planning, not a raw pivot."""
    head = "".join(f"<th>{esc(header)}</th>" for header in headers)
    body = "".join(
        "<tr>" + "".join(f'<td class="decision-text">{esc(value)}</td>' for value in row) + "</tr>"
        for row in rows
    ) or f'<tr><td class="decision-text" colspan="{len(headers)}">未提供/不可计算</td></tr>'
    return (
        f'<section class="section decision-card"><div class="section-head"><span>{esc(title)}</span><small>{esc(subtitle)}</small></div>'
        f'<div class="section-body"><div class="table-wrap"><table class="decision-table"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div></div></section>'
    )

def price_conclusions(rows: list[list[object]]) -> list[tuple[str, str, str]]:
    if not rows:
        return []
    top = max(rows, key=lambda row: number(row[3]) if len(row) > 3 else 0.0)
    total_revenue = sum(number(row[3]) for row in rows if len(row) > 3)
    share = number(top[3]) / total_revenue if total_revenue else None
    return [
        ("主力价格带", f"{top[0]}：{field_label('product_count')} {top[1]} 款，{field_label('revenue')} {top[3]}，占价格带合计 {ratio(share)}。", "green"),
        ("价格带效率", f"{top[0]}{field_label('weighted_price')} {top[4]}，{field_label('per_style_units')} {top[5]} 件/款。", "orange"),
    ]

def price_table_with_amazon_filter(
    rows: list[list[object]],
    subtitle: str,
    filtered_rows: list[list[object]],
    filtered_subtitle: str,
) -> str:
    """Render one price-band module with a deterministic Buybox seller-type toggle."""
    if not rows:
        return ""
    headers = single_period_headers("价格带")
    price_title = MODULE_TITLES["competitor_price"]
    all_html = table(price_title, subtitle, headers, rows, price_conclusions(rows))
    filtered_html = table(price_title, filtered_subtitle, headers, filtered_rows, price_conclusions(filtered_rows)) if filtered_rows else (
        f'<section class="section pivot-card"><div class="section-head"><span>{esc(price_title)}</span><small>{esc(filtered_subtitle)} · 仅第三方卖家模式下无可计算价格带</small></div><div class="section-body"><div class="empty-state">未提供/不可计算</div></div></section>'
    )
    return (
        '<div class="price-filter-shell">'
        '<div class="filter-bar"><label><input id="third-party-only" type="checkbox" data-mdf-action="toggle-amazon-price-bands"> 仅显示第三方卖家</label>'
        '<span>默认显示全量竞品；勾选后按 Buybox 卖家类型切换到第三方卖家透视</span></div>'
        f'<div id="price-bands-all">{all_html}</div><div id="price-bands-no-amazon" hidden>{filtered_html}</div></div>'
    )

def card(label: str, value: str, note: str, color: str) -> str:
    return f'<div class="metric"><div class="metric-label">{esc(label)}</div><div class="metric-value {color}">{esc(value)}</div><div class="metric-note">{esc(note)}</div></div>'


def metric_grid(cards: list[str]) -> str:
    return '<div class="grid">' + ''.join(cards) + '</div>'


def owned_dimension_table(title: str, dimension_label: str, grouped: list[dict[str, Any]], source_label: str, period_context: str = "近一年累计") -> str:
    if not grouped:
        return ""
    rows = [[item["value"], units(item["styles"]), units(item["units"]), revenue_money(item["sales"]), units(item["per_style"])] for item in grouped[:12]]
    top = grouped[0]
    total = sum(number(item["sales"]) for item in grouped)
    conclusions = [
        ("主力承接", f"{top['value']}：{units(top['styles'])} 款，销售额 {revenue_money(top['sales'])}，占该维度合计 {ratio(top['sales'] / total if total else None)}。", "green"),
        ("历史效率", f"{top['value']} 款均销量 {units(top['per_style'])} 件/款；字段来源：{source_label}。", "orange"),
    ]
    return table(title, f"统计周期：{period_context} · 默认按{dimension_label}分组；统一指标为款数 / 销量 / 销售额 / 款均销量 · {source_label}", [dimension_label, field_label("product_count"), field_label("units"), field_label("revenue"), field_label("per_style_units")], rows, conclusions)


def render_chain_cards(cards: list[tuple[str, str, str]]) -> str:
    return '<div class="conclusions chain-cards">' + ''.join(
        f'<article class="conclusion {kind}"><h3>{esc(title)}</h3><p>{esc(body)}</p></article>' for title, body, kind in cards
    ) + '</div>'


def render_insight_sections(groups: list[dict[str, Any]]) -> str:
    """Render AI evidence, reasoning, and decision signals as labelled cards.

    The previous renderer concatenated nested model fields into one paragraph.
    Keeping each field as a labelled row makes the evidence chain readable and
    prevents dictionaries/lists from looking like accidental raw data dumps.
    """
    rendered_groups: list[str] = []
    for group in groups:
        cards = group.get("cards") or []
        if not cards:
            continue
        kind = esc(group.get("kind") or "insight")
        title = esc(group.get("title") or "洞察分组")
        subtitle = esc(group.get("subtitle") or "")
        rendered_cards: list[str] = []
        for card_item in cards:
            card_kind = esc(card_item.get("kind") or "green")
            card_title = esc(card_item.get("title") or "未命名洞察")
            rows: list[str] = []
            for field in card_item.get("fields") or []:
                if not isinstance(field, (list, tuple)) or len(field) < 2:
                    continue
                label, value = field[0], field[1]
                if value is None or not str(value).strip():
                    continue
                rows.append(
                    '<div class="insight-card-row">'
                    f'<span class="insight-card-label">{esc(label)}</span>'
                    f'<div class="insight-card-value">{esc(value)}</div>'
                    '</div>'
                )
            if not rows:
                continue
            rendered_cards.append(
                f'<article class="insight-card {card_kind}">'
                f'<h3>{card_title}</h3>{"".join(rows)}</article>'
            )
        if not rendered_cards:
            continue
        rendered_groups.append(
            f'<section class="insight-group insight-group-{kind}" data-insight-group="{kind}">'
            f'<div class="insight-group-head"><div><h2>{title}</h2>'
            f'{("<p>" + subtitle + "</p>") if subtitle else ""}</div>'
            f'<span class="insight-group-count">{len(rendered_cards)} 条</span></div>'
            f'<div class="insight-card-grid">{"".join(rendered_cards)}</div></section>'
        )
    return '<div class="insight-sections">' + ''.join(rendered_groups) + '</div>'


def render_final_selection_cards(
    title: str,
    subtitle: str,
    cards: list[dict[str, Any]],
    contract_html: str = "",
    brand_layout_html: str = "",
) -> str:
    """Render the front-stage selection judgement, not its backend reasoning."""
    if not cards:
        return empty_module(title, "当前没有足够的同源组合事实形成选品卡")
    rendered: list[str] = []
    for index, item in enumerate(cards, start=1):
        gate_status = str(item.get("gate_status") or "available")
        fields = []
        for field in item.get("fields") or []:
            if not isinstance(field, (list, tuple)) or len(field) < 2:
                continue
            label, value = field[0], field[1]
            if value is None or not str(value).strip():
                continue
            fields.append(
                '<div class="final-selection-row">'
                f'<span class="final-selection-label">{esc(label)}</span>'
                f'<div class="final-selection-value">{final_selection_value_html(value)}</div>'
                '</div>'
            )
        if not fields:
            continue
        card_index = len(rendered) + 1
        kind = esc(item.get("kind") or ("green", "orange", "purple")[(card_index - 1) % 3])
        source = str(item.get("source") or "")
        gate_label = "事实可用" if gate_status == "available" else "候选信号"
        rendered.append(
            f'<article class="final-selection-card {kind} final-selection-card-{esc(gate_status)}" data-mdf-card-status="{esc(gate_status)}">'
            f'<div class="final-selection-head"><span class="final-selection-index">款{chr(64 + card_index)}</span>'
            f'<h3>{esc(item.get("title") or "待定选品方向")}</h3>'
            f'<span class="final-selection-status">{esc(item.get("status") or "待判断")}</span>'
            f'<span class="final-selection-gate">{gate_label}</span>'
            f'{("<span class=\"final-selection-source\">" + esc(source) + "</span>") if source else ""}</div>'
            f'<div class="final-selection-fields">{"".join(fields)}</div>'
            '</article>'
        )
    if not rendered:
        return empty_module(title, "当前没有足够的同源组合事实形成选品卡")
    return (
        f'<section class="section final-selection-section"><div class="section-head"><span>{esc(title)}</span><small>{esc(subtitle)}</small></div>'
        f'<div class="section-body"><div class="final-selection-grid">{"".join(rendered)}</div>{brand_layout_html}{contract_html}</div></section>'
    )


def render_product_definition_contract(headers: list[str], rows: list[list[object]]) -> str:
    """Keep the product-definition field contract auditable without duplicating cards."""
    if not rows:
        return ""
    head = "".join(f"<th>{esc(header)}</th>" for header in headers)
    body = "".join(
        "<tr>" + "".join(
            f'<td class="decision-text">{esc(value)}</td>'
            for value in (list(row) + [""] * max(0, len(headers) - len(row)))[:len(headers)]
        ) + "</tr>"
        for row in rows
    )
    return (
        '<div data-mdf-product-definition-contract="true">'
        '<details class="product-definition-contract-details">'
        '<summary>展开商品定义字段契约</summary>'
        f'<div class="table-wrap"><table class="decision-table product-definition-contract"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'
        '</details></div>'
    )


def render_product_definition_cards(
    title: str,
    subtitle: str,
    headers: list[str],
    rows: list[list[object]],
) -> str:
    """Render product definitions as readable cards plus a collapsed contract table."""
    if not rows:
        return empty_module(title, "未形成经验证商品定义；候选事实已在上方证据池展示")
    cards: list[str] = []
    for index, row in enumerate(rows, start=1):
        values = list(row) + [""] * max(0, len(headers) - len(row))
        level = esc(values[0] or "AI洞察")
        status_text = str(values[7] or "") if len(values) > 7 else ""
        if "候选信号" in status_text or "candidate_only" in status_text:
            status = "候选信号"
        elif "部分证明" in status_text or "partial" in status_text:
            status = "部分证明"
        elif "事实可用" in status_text or "available" in status_text:
            status = "事实可用"
        else:
            status = status_text.split("；", 1)[0]
        status = esc(status)
        fields = []
        for field_index, header in enumerate(headers):
            value = values[field_index] if field_index < len(values) else ""
            if value is None or not str(value).strip():
                continue
            fields.append(
                '<div class="product-definition-field">'
                f'<dt>{esc(header)}</dt><dd>{esc(value)}</dd>'
                '</div>'
            )
        cards.append(
            '<article class="product-definition-card">'
            f'<div class="product-definition-card-head"><span class="product-definition-index">机会 {index}</span>'
            f'<h3>{level}</h3>{("<span class=\"product-definition-status\">" + status + "</span>") if status else ""}</div>'
            f'<dl class="product-definition-fields">{"".join(fields)}</dl>'
            '</article>'
        )
    contract = render_product_definition_contract(headers, rows)
    return (
        f'<section class="section product-definition-section"><div class="section-head"><span>{esc(title)}</span><small>{esc(subtitle)}</small></div>'
        f'<div class="section-body"><div class="product-definition-grid">{"".join(cards)}</div>{contract}</div></section>'
    )


def render_owned_products_module(
    product_headers: list[str],
    product_rows: list[str],
    product_conclusions: list[tuple[str, str, str]],
    product_count: int,
    rd_groups: list[str] | None = None,
) -> str:
    head = ''.join(f'<th>{esc(header)}</th>' for header in product_headers)
    body = ''.join(product_rows) or f'<tr data-rd-group=""><td colspan="{len(product_headers)}">未提供/不可计算</td></tr>'
    rd_groups = rd_groups or []
    options = ''.join(f'<option value="{esc(group)}">{esc(group)}</option>' for group in rd_groups)
    filter_html = (
        '<div class="owned-layout-filter">'
        '<label for="owned-rd-group-filter">研发组别</label>'
        '<select id="owned-rd-group-filter" data-mdf-action="filter-owned-rd-group">'
        '<option value="">全部</option>' + options + '</select>'
        f'<span id="owned-layout-filter-count">显示 {product_count} 款</span>'
        '</div>'
    )
    conclusions = ''.join(
        f'<article class="conclusion {kind}"><h3>{esc(title)}</h3><p>{esc(body)}</p></article>'
        for title, body, kind in product_conclusions
    )
    return '<!-- MDF-MODULE:owned_products:START --><div class="module-slot" data-mdf-module-slot="owned_products"><section class="section pivot-card"><div class="section-head"><span>' + esc(MODULE_TITLES["owned_products"]) + '</span><small>统计周期：近一年累计 · 图片直接展示 · 全量 ' + str(product_count) + ' 款</small></div><div class="pivot-meta"><span class="pivot-badge">透视表</span><span>统计周期：近一年累计</span><span>行维度：品名</span><span>排序：历史销售额降序</span><span>指标：' + ' / '.join(product_headers[6:]) + '</span><span>研发组别、面料来自我司历史源；评分、退款率均来自产品表现表；排名取合并记录最优</span></div><div class="section-body">' + filter_html + '<div class="table-wrap"><table class="pivot-table product-pivot" data-pivot-title="' + esc(MODULE_TITLES["owned_products"]) + '"><thead><tr>' + head + '</tr></thead><tbody>' + body + '</tbody></table></div><div class="conclusions">' + conclusions + '</div></div></section></div><!-- MDF-MODULE:owned_products:END -->'


def render_owned_product_rows(
    products: list[dict[str, Any]],
    available_metrics: list[tuple[str, str, Callable[[dict[str, Any]], str]]],
    metric_maxima: dict[str, float],
    image_fn: Callable[[dict[str, Any]], str],
    source_image_fn: Callable[[dict[str, Any]], str],
) -> list[str]:
    """Render owned-product detail rows without leaking markup into analysis code."""
    source_keys = {
        "units": "销量", "revenue": "销售额", "rating": "评分", "review_count": "评论数",
        "large_rank": "大类排名", "small_rank": "小类排名", "return_rate": "退款率",
    }
    rows: list[str] = []
    for item in products:
        image = image_fn(item)
        source_url = source_image_fn(item) or text(item.get("图片源URL"), "")
        source_attr = f' data-source-image-url="{esc(source_url)}"' if source_url else ""
        image_target = source_url or image
        image_cell = (
            f'<a class="image-link" href="{esc(image_target)}" data-mdf-image-link="true">'
            f'<img class="thumb" src="{esc(image)}"{source_attr} alt="{esc(item.get("品名"))}" loading="lazy"></a>'
            if image else '<span class="no-image">未提供</span>'
        )
        cells = [
            f'<td class="image-col">{image_cell}</td>',
            f'<td class="row-label">{esc(text(item.get("品名")))}</td>',
            f'<td>{esc(text(item.get("类目")))}</td>',
            f'<td>{esc(text(item.get("研发组别")))}</td>',
            f'<td>{esc(text(item.get("主面料")))}</td>',
            f'<td>{esc(text(item.get("最早上架")))}</td>',
        ]
        for _, key, formatter in available_metrics:
            raw_value = numeric_or_none(item.get(source_keys[key]))
            if raw_value is None:
                cells.append(f'<td class="bar-cell" data-detail-row="" data-no-detail="true"><div class="bar-track"><b>未提供/不可计算</b></div></td>')
                continue
            maximum = metric_maxima[key]
            if key == "return_rate":
                width = min(100.0, abs(raw_value) * 100.0)
            elif key in {"large_rank", "small_rank"}:
                width = min(100.0, raw_value / maximum * 100.0) if maximum else 0.0
            else:
                width = min(100.0, abs(raw_value) / maximum * 100.0) if maximum else 0.0
            kind = "revenue" if key == "revenue" else "sales" if key == "units" else "price" if key == "return_rate" else "count" if key in {"review_count", "large_rank", "small_rank"} else "metric"
            cells.append(f'<td class="bar-cell" data-detail-row="" data-no-detail="true"><div class="bar-track"><span class="bar-fill {kind}" data-bar-width="{width:.1f}" data-bar-value="{raw_value:.6g}"></span><b>{esc(formatter(item))}</b></div></td>')
        rd_group = text(item.get("研发组别"))
        # This table is a complete product list; it is intentionally display-only.
        rows.append(f'<tr data-rd-group="{esc(rd_group)}">' + "".join(cells) + "</tr>")
    return rows
