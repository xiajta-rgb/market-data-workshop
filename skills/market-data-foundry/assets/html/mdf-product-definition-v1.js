"use strict";

function applyMdfBarWidths(root) {
  const scope = root || document;
  scope.querySelectorAll(".bar-fill[data-bar-width]").forEach((bar) => {
    const width = Number.parseFloat(bar.dataset.barWidth);
    if (!Number.isFinite(width)) return;
    bar.style.width = `${Math.max(0, Math.min(100, width))}%`;
    const left = Number.parseFloat(bar.dataset.barLeft);
    if (Number.isFinite(left)) {
      bar.style.left = `${Math.max(0, Math.min(100, left))}%`;
    }
  });
}

function formatMdfTrendValue(value, moneyValue) {
  const numberValue = Number(value);
  if (!Number.isFinite(numberValue)) return "—";
  const prefix = moneyValue ? "$" : "";
  const absolute = Math.abs(numberValue);
  if (absolute >= 1000000) return `${prefix}${(numberValue / 1000000).toFixed(1)}M`;
  if (absolute >= 1000) return `${prefix}${(numberValue / 1000).toFixed(0)}k`;
  return `${prefix}${numberValue.toLocaleString("en-US", {maximumFractionDigits: 0})}`;
}

function initMdfMonthlyTrends() {
  document.querySelectorAll(".monthly-trend-chart-wrap[data-monthly-trend]").forEach((wrap) => {
    if (wrap.dataset.mdfTrendReady === "true") return;
    let data;
    try { data = JSON.parse(wrap.dataset.monthlyTrend || "{}"); } catch (_error) { return; }
    const labels = Array.isArray(data.labels) ? data.labels : [];
    const units = Array.isArray(data.units) ? data.units : [];
    const revenue = Array.isArray(data.revenue) ? data.revenue : [];
    const svg = wrap.querySelector(".monthly-trend-chart");
    const hitarea = wrap.querySelector(".monthly-trend-hitarea");
    const hoverLine = wrap.querySelector(".monthly-trend-hover-line");
    const tooltip = wrap.querySelector(".monthly-trend-tooltip");
    if (!svg || !hitarea || !hoverLine || !tooltip || labels.length < 2) return;
    wrap.dataset.mdfTrendReady = "true";
    const viewBox = svg.viewBox && svg.viewBox.baseVal;
    const left = 58;
    const right = 62;
    const chartWidth = (viewBox && viewBox.width) || 980;
    const plotWidth = chartWidth - left - right;
    const hide = () => { hoverLine.setAttribute("opacity", "0"); tooltip.hidden = true; };
    const show = (event) => {
      const rect = svg.getBoundingClientRect();
      if (!rect.width) return;
      const localX = Math.max(0, Math.min(rect.width, event.clientX - rect.left));
      const index = Math.max(0, Math.min(labels.length - 1, Math.round((localX / rect.width) * (labels.length - 1))));
      const x = left + plotWidth * index / (labels.length - 1);
      hoverLine.setAttribute("x1", String(x));
      hoverLine.setAttribute("x2", String(x));
      hoverLine.setAttribute("opacity", "1");
      tooltip.innerHTML = "";
      const title = document.createElement("strong");
      title.textContent = labels[index] || "";
      tooltip.appendChild(title);
      const unitsLine = document.createElement("span");
      unitsLine.textContent = `销量：${formatMdfTrendValue(units[index], false)} 件`;
      tooltip.appendChild(unitsLine);
      const revenueLine = document.createElement("span");
      revenueLine.textContent = `销售额：${formatMdfTrendValue(revenue[index], true)}`;
      tooltip.appendChild(revenueLine);
      tooltip.hidden = false;
      const tooltipWidth = tooltip.offsetWidth || 160;
      const leftPx = Math.max(6, Math.min(wrap.clientWidth - tooltipWidth - 6, localX + 12));
      tooltip.style.left = `${leftPx}px`;
      tooltip.style.top = "18px";
    };
    hitarea.addEventListener("pointermove", show);
    hitarea.addEventListener("pointerenter", show);
    hitarea.addEventListener("pointerleave", hide);
  });
}

function activateMdfTab(id, moveFocus) {
  const tabs = [...document.querySelectorAll("[data-mdf-tab]")];
  const panels = [...document.querySelectorAll("[data-mdf-tab-panel]")];
  const target = tabs.find((tab) => tab.dataset.mdfTab === id) || tabs[0];
  if (!target) return;
  const activeId = target.dataset.mdfTab;
  tabs.forEach((tab) => {
    const active = tab === target;
    tab.classList.toggle("is-active", active);
    tab.setAttribute("aria-selected", active ? "true" : "false");
    tab.tabIndex = active ? 0 : -1;
  });
  panels.forEach((panel) => {
    const active = panel.dataset.mdfTabPanel === activeId;
    panel.hidden = !active;
    panel.classList.toggle("is-active", active);
  });
  if (moveFocus) target.focus();
  applyMdfBarWidths(document.querySelector(`[data-mdf-tab-panel='${CSS.escape(activeId)}']`) || document);
}

function initMdfTabs() {
  const first = document.querySelector("[data-mdf-tab]");
  if (!first) return;
  document.addEventListener("click", (event) => {
    const tab = event.target.closest && event.target.closest("[data-mdf-tab]");
    if (tab) activateMdfTab(tab.dataset.mdfTab, false);
  });
  document.addEventListener("keydown", (event) => {
    const tab = event.target.closest && event.target.closest("[data-mdf-tab]");
    if (!tab || !["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
    const tabs = [...document.querySelectorAll("[data-mdf-tab]")];
    const index = tabs.indexOf(tab);
    const next = event.key === "Home" ? 0 : event.key === "End" ? tabs.length - 1 : (index + (event.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
    event.preventDefault();
    activateMdfTab(tabs[next].dataset.mdfTab, true);
  });
  activateMdfTab(first.dataset.mdfTab, false);
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", () => { applyMdfBarWidths(); initMdfTabs(); initMdfMonthlyTrends(); }, {once: true});
} else {
  applyMdfBarWidths();
  initMdfTabs();
  initMdfMonthlyTrends();
}

function toggleAmazonPriceBands(input) {
  const enabled = Boolean(input && input.checked);
  const allBands = document.getElementById("price-bands-all");
  const noAmazonBands = document.getElementById("price-bands-no-amazon");
  if (!allBands || !noAmazonBands) return;
  allBands.hidden = enabled;
  noAmazonBands.hidden = !enabled;
}

document.addEventListener("change", (event) => {
  const input = event.target;
  if (input instanceof HTMLInputElement && input.dataset.mdfAction === "toggle-amazon-price-bands") {
    toggleAmazonPriceBands(input);
  }
  if (input instanceof HTMLSelectElement && input.dataset.mdfAction === "filter-owned-rd-group") {
    const value = input.value || "";
    const rows = [...document.querySelectorAll("table.product-pivot tbody tr[data-rd-group]")];
    let visible = 0;
    rows.forEach((row) => {
      const show = !value || row.dataset.rdGroup === value;
      row.hidden = !show;
      if (show) visible += 1;
    });
    const counter = document.getElementById("owned-layout-filter-count");
    if (counter) counter.textContent = `显示 ${visible} 款`;
  }
});

function mdfEscape(value) {
  return String(value == null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function mdfProductHref(fields) {
  const source = [fields["商品详情页链接"], fields["商品链接"], fields["详情页链接"]]
    .map((value) => String(value == null ? "" : value).trim())
    .find((value) => /^https?:\/\//i.test(value));
  if (source) return source;
  const asin = String(fields.ASIN || fields.asin || "").trim();
  return /^[A-Z0-9]{10}$/i.test(asin) ? `https://www.amazon.com/dp/${encodeURIComponent(asin)}` : "";
}

function mdfDetailCell(item, field) {
  const fields = item.fields || {};
  const raw = fields[field];
  const value = raw == null || raw === "" ? "未提供/不可计算" : raw;
  if ((field === "ASIN" || field === "asin" || field === "父ASIN") && raw) {
    const href = mdfProductHref(fields);
    if (href) return `<td><a class="asin-link" href="${mdfEscape(href)}" target="_blank" rel="noopener noreferrer">${mdfEscape(value)}</a></td>`;
  }
  if (["商品详情页链接", "商品链接", "详情页链接"].includes(field) && /^https?:\/\//i.test(String(raw || ""))) {
    return `<td><a class="asin-link" href="${mdfEscape(raw)}" target="_blank" rel="noopener noreferrer">打开商品详情</a></td>`;
  }
  return `<td>${mdfEscape(value)}</td>`;
}

function mdfDetailStore() {
  const node = document.getElementById("mdf-detail-store");
  if (!node) return {};
  try {
    return JSON.parse(node.textContent || "{}");
  } catch (_error) {
    return {};
  }
}

const mdfModalFocusStack = [];

function mdfModalFocusable(root) {
  return [...root.querySelectorAll("button, a[href], input, select, textarea, [tabindex]:not([tabindex='-1'])")]
    .filter((element) => !element.disabled && element.getAttribute("aria-hidden") !== "true" && element.offsetParent !== null);
}

function mdfTrapModalFocus(event) {
  if (event.key !== "Tab") return;
  const root = event.currentTarget;
  const focusable = mdfModalFocusable(root);
  if (!focusable.length) {
    event.preventDefault();
    return;
  }
  const first = focusable[0];
  const last = focusable[focusable.length - 1];
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
}

function activateMdfModal(root, focusTarget) {
  const active = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  mdfModalFocusStack.push(active);
  document.body.classList.add("mdf-modal-open");
  root.addEventListener("keydown", mdfTrapModalFocus);
  const target = focusTarget || root.querySelector("button, a[href], [tabindex]");
  if (target) {
    target.setAttribute("tabindex", "0");
    requestAnimationFrame(() => target.focus());
  }
}

function deactivateMdfModal(root) {
  root.removeEventListener("keydown", mdfTrapModalFocus);
  const previous = mdfModalFocusStack.pop();
  if (!mdfModalFocusStack.length) document.body.classList.remove("mdf-modal-open");
  if (previous && previous.isConnected && typeof previous.focus === "function") {
    requestAnimationFrame(() => previous.focus());
  }
}

function closeMdfDetail() {
  const modal = document.getElementById("mdf-detail-modal");
  if (modal) {
    deactivateMdfModal(modal);
    modal.remove();
  }
}

function closeMdfImagePreview() {
  const preview = document.getElementById("mdf-image-preview");
  if (preview) {
    deactivateMdfModal(preview);
    preview.remove();
  }
}

function openMdfImagePreview(src, alt) {
  const href = String(src || "").trim();
  if (!href) return;
  closeMdfImagePreview();
  const backdrop = document.createElement("div");
  backdrop.id = "mdf-image-preview";
  backdrop.className = "mdf-image-preview-backdrop";
  backdrop.innerHTML = `<section class="mdf-image-preview" role="dialog" aria-modal="true" aria-label="图片预览"><button type="button" class="mdf-image-preview-close" aria-label="关闭">×</button><div class="mdf-image-preview-viewport" tabindex="0"><img src="${mdfEscape(href)}" alt="${mdfEscape(alt || "商品主图")}"></div><div class="mdf-image-preview-tools" role="toolbar" aria-label="图片缩放"><button type="button" data-mdf-image-zoom="out" aria-label="缩小">−</button><button type="button" data-mdf-image-zoom="reset" aria-label="重置缩放">100%</button><button type="button" data-mdf-image-zoom="in" aria-label="放大">＋</button><span>滚轮缩放 · 拖动查看</span></div></section>`;
  document.body.appendChild(backdrop);
  backdrop.querySelector(".mdf-image-preview-close").addEventListener("click", closeMdfImagePreview);
  backdrop.addEventListener("click", (event) => {
    if (event.target === backdrop) closeMdfImagePreview();
  });
  const viewport = backdrop.querySelector(".mdf-image-preview-viewport");
  const image = viewport.querySelector("img");
  let scale = 1;
  let offsetX = 0;
  let offsetY = 0;
  let dragging = false;
  let startX = 0;
  let startY = 0;
  const applyTransform = () => {
    image.style.transform = `translate(${offsetX}px, ${offsetY}px) scale(${scale})`;
    image.style.cursor = scale > 1 ? (dragging ? "grabbing" : "grab") : "zoom-in";
    const reset = backdrop.querySelector("[data-mdf-image-zoom='reset']");
    if (reset) reset.textContent = `${Math.round(scale * 100)}%`;
  };
  const zoomTo = (nextScale) => {
    scale = Math.max(0.5, Math.min(4, nextScale));
    if (scale === 1) {
      offsetX = 0;
      offsetY = 0;
    }
    applyTransform();
  };
  viewport.addEventListener("wheel", (event) => {
    event.preventDefault();
    event.stopPropagation();
    zoomTo(scale * (event.deltaY < 0 ? 1.15 : 0.87));
  }, {passive: false});
  viewport.addEventListener("pointerdown", (event) => {
    if (scale <= 1) return;
    dragging = true;
    startX = event.clientX - offsetX;
    startY = event.clientY - offsetY;
    viewport.setPointerCapture(event.pointerId);
    applyTransform();
  });
  viewport.addEventListener("pointermove", (event) => {
    if (!dragging) return;
    offsetX = event.clientX - startX;
    offsetY = event.clientY - startY;
    applyTransform();
  });
  const stopDragging = (event) => {
    if (!dragging) return;
    dragging = false;
    if (event && viewport.hasPointerCapture(event.pointerId)) viewport.releasePointerCapture(event.pointerId);
    applyTransform();
  };
  viewport.addEventListener("pointerup", stopDragging);
  viewport.addEventListener("pointercancel", stopDragging);
  backdrop.querySelector("[data-mdf-image-zoom='out']").addEventListener("click", () => zoomTo(scale * 0.8));
  backdrop.querySelector("[data-mdf-image-zoom='in']").addEventListener("click", () => zoomTo(scale * 1.25));
  backdrop.querySelector("[data-mdf-image-zoom='reset']").addEventListener("click", () => zoomTo(1));
  applyTransform();
  const closeOnEscape = (event) => {
    if (event.key === "Escape") {
      closeMdfImagePreview();
      document.removeEventListener("keydown", closeOnEscape);
    }
  };
  document.addEventListener("keydown", closeOnEscape);
  activateMdfModal(backdrop, backdrop.querySelector(".mdf-image-preview-close"));
}

function renderMdfDetail(entry) {
  if (!entry || !Array.isArray(entry.items)) return;
  closeMdfDetail();
  const items = entry.items;
  const keys = [];
  items.forEach((item) => Object.keys(item.fields || {}).forEach((field) => {
    if (!keys.includes(field)) keys.push(field);
  }));
  const preferred = ["ASIN", "父ASIN", "商品标题", "品名", "品牌", "小类目", "类目", "面料成分", "面料配比", "内长", "版型", "门襟", "腰头设计", "口袋", "侧袋", "后袋", "面料肌理", "备注", "价格带", "价格($)", "销量", "销售额", "均价", "评分", "评分数", "评论数", "上架年份", "上架时间", "最早上架", "研发组别", "主面料", "面料", "Buybox卖家类型", "商品详情页链接", "商品主图", "图片", "图片链接"];
  const columns = [...preferred.filter((field) => keys.includes(field)), ...keys.filter((field) => !preferred.includes(field))];
  const hasImageColumn = items.some((item) => item && item.image);
  const header = `<th>序号</th>${hasImageColumn ? "<th>主图</th>" : ""}${columns.map((field) => `<th>${mdfEscape(field)}</th>`).join("")}`;
  const rows = items.map((item, index) => {
    // Keep the image cell present for every row once the header has an image
    // column; otherwise a missing image shifts ASIN into the image column.
    const image = hasImageColumn
      ? (item && item.image
        ? `<td class="mdf-detail-image-cell"><a class="image-link" href="${mdfEscape(item.source_image_url || item.image)}" data-mdf-image-link="true"><img class="mdf-detail-image" src="${mdfEscape(item.image)}" alt="${mdfEscape(item.label || "商品主图")}" data-source-image-url="${mdfEscape(item.source_image_url || "")}"></a></td>`
        : `<td class="mdf-detail-image-cell"><span class="no-image">未提供</span></td>`)
      : "";
    return `<tr><td>${index + 1}</td>${image}${columns.map((field) => mdfDetailCell(item, field)).join("")}</tr>`;
  }).join("");
  const backdrop = document.createElement("div");
  backdrop.id = "mdf-detail-modal";
  backdrop.className = "mdf-modal-backdrop";
  backdrop.innerHTML = `<section class="mdf-modal" role="dialog" aria-modal="true" aria-labelledby="mdf-detail-title"><div class="mdf-modal-head"><div><h2 id="mdf-detail-title">${mdfEscape(entry.title || "透视明细")}</h2><p>${mdfEscape(entry.kind || "源记录")} · ${items.length} 条</p></div><button type="button" class="mdf-modal-close" aria-label="关闭">×</button></div><div class="mdf-modal-body"><div class="table-wrap"><table class="mdf-detail-table"><thead><tr>${header}</tr></thead><tbody>${rows || `<tr><td colspan="${Math.max(columns.length + (hasImageColumn ? 1 : 0) + 1, 1)}">未提供/不可计算</td></tr>`}</tbody></table></div></div></section>`;
  document.body.appendChild(backdrop);
  backdrop.querySelector(".mdf-modal-close").addEventListener("click", closeMdfDetail);
  backdrop.addEventListener("click", (event) => {
    if (event.target === backdrop) closeMdfDetail();
  });
  const closeOnEscape = (event) => {
    if (event.key === "Escape") {
      closeMdfDetail();
      document.removeEventListener("keydown", closeOnEscape);
    }
  };
  document.addEventListener("keydown", closeOnEscape);
  activateMdfModal(backdrop, backdrop.querySelector(".mdf-modal-close"));
}

function normalizeMdfDetail(value) {
  return String(value == null ? "" : value).trim().toLowerCase().replace(/\s+/g, " ");
}

function fieldMatches(record, field, value) {
  const expected = normalizeMdfDetail(value);
  if (!expected) return false;
  const fields = record.fields || {};
  const actual = normalizeMdfDetail(fields[field]);
  if (actual === expected) return true;
  if (field === "上架年份" && actual.startsWith(expected)) return true;
  const tokens = actual.split(/[；;,|]/).map(normalizeMdfDetail).filter(Boolean);
  return tokens.includes(expected);
}

function findMdfCellRecords(cell) {
  const table = cell.closest("table");
  const title = table ? (table.dataset.pivotTitle || "") : "";
  const key = cell.dataset.detailRow || "";
  const parts = key.split("｜").map(normalizeMdfDetail).filter(Boolean);
  const store = mdfDetailStore();
  const records = store.__records__ && Array.isArray(store.__records__.items) ? store.__records__.items : [];
  if (!records.length) return {title: title || "透视明细", kind: "源记录", items: []};
  const matched = records.filter((record) => {
    const fields = record.fields || {};
    if (title.includes("市场周期")) return record.kind === "竞品";
    if (title.includes("上架年份") && title.includes("面料")) {
      // The matrix is rendered with material on the row axis and launch year
      // on the column axis, so its detail key is material｜year.
      return fieldMatches(record, "面料成分", parts[0]) && fieldMatches(record, "上架年份", parts[1]);
    }
    if (title.includes("组合透视")) {
      const dimensions = title.split("｜").slice(-1)[0].split("×").map((value) => value.trim()).filter(Boolean);
      if (dimensions.length >= 2) {
        return fieldMatches(record, dimensions[0], parts[0]) && fieldMatches(record, dimensions[1], parts[1]);
      }
    }
    if (title.includes("品牌透视")) return fieldMatches(record, "品牌", parts[0]);
    if (title.includes("价格带透视")) return fieldMatches(record, "价格带", parts[0]);
    if (title.includes("属性透视｜")) return fieldMatches(record, title.split("｜").slice(-1)[0], parts[0]);
    if (title.includes("小类结构")) return fieldMatches(record, "小类目", parts[0]);
    if (title.includes("历史商品品类")) return record.kind === "我司老品" && fieldMatches(record, "类目", parts[0]);
    if (title.includes("历史面料透视")) return record.kind === "我司老品" && (fieldMatches(record, "面料", parts[0]) || fieldMatches(record, "主面料", parts[0]));
    if (title.includes("最早上架布局")) return record.kind === "我司老品" && fieldMatches(record, "上架年份", parts[0]);
    if (title.includes("历史布局")) return record.kind === "我司老品" && fieldMatches(record, "品名", parts[0]);
    return parts.length ? parts.every((part) => (record.tokens || []).some((token) => normalizeMdfDetail(token) === part)) : false;
  });
  return {title: `${key} · 明细`, kind: title || "源记录", items: matched};
}

function openMdfDetail(key) {
  renderMdfDetail(mdfDetailStore()[key]);
}

document.addEventListener("click", (event) => {
  const imageLink = event.target.closest && event.target.closest("a[data-mdf-image-link='true']");
  if (imageLink) {
    event.preventDefault();
    const image = imageLink.querySelector("img");
    openMdfImagePreview(imageLink.getAttribute("href") || image?.getAttribute("src"), image?.getAttribute("alt"));
    return;
  }
  const row = event.target.closest && event.target.closest("tr[data-detail-key]");
  if (row) {
    openMdfDetail(row.dataset.detailKey);
    return;
  }
  const cell = event.target.closest && event.target.closest("td.bar-cell[data-detail-row]");
  if (cell && cell.dataset.noDetail !== "true") {
    renderMdfDetail(findMdfCellRecords(cell));
    return;
  }
});

document.addEventListener("keydown", (event) => {
  const row = event.target.closest && event.target.closest("tr[data-detail-key]");
  if (row && (event.key === "Enter" || event.key === " ")) {
    event.preventDefault();
    openMdfDetail(row.dataset.detailKey);
  }
});
