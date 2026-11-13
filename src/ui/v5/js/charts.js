// RE.0 V5 数据图表（全站统一，手写 SVG，零依赖）
// 规范见 docs/frontend_rebuild/ui_design_spec.md §11：
//   - 全部绑定真实后端数据，不伪造；
//   - 每个图表必须带中文标题、单位、图例与通俗解释；
//   - 构成类图表按 CHART_PALETTE 取色，语义图表用状态四色。
// 模式对齐 fdi.js / ui.js：纯函数返回 HTML 字符串，页面 innerHTML 渲染。

import { esc } from './ui.js';

// 构成类图表统一调色板（高彩模式：鲜艳胶囊柱用色，饱和度高于辅助五色）
export const CHART_PALETTE = [
  'var(--chart-violet)', 'var(--chart-orange)', 'var(--chart-magenta)',
  'var(--chart-cyan)', 'var(--chart-teal)',
];

let _uid = 0;

function fmtNum(value) {
  const n = Number(value) || 0;
  return Number.isInteger(n) ? n.toLocaleString('zh-CN')
    : n.toLocaleString('zh-CN', { maximumFractionDigits: 1 });
}

// y 轴上限取 1/2/5×10^n 的“整数好读值”
function niceMax(maxValue) {
  const raw = Math.max(1, Number(maxValue) || 0);
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  for (const m of [1, 2, 5, 10]) {
    if (m * mag >= raw) return m * mag;
  }
  return 10 * mag;
}

export function chartEmpty(message = '暂无可统计的数据') {
  return `<div class="chart-empty">${esc(message)}</div>`;
}

// 图表标准外壳：中文标题 + 单位 / 图身 / 图例 / 通俗解释
export function chartCard({ title, unit = '', body, legend = '', note = '' }) {
  return `<div class="chart-card">
    <div class="chart-head">
      <span class="chart-title">${esc(title)}</span>
      ${unit ? `<span class="chart-unit">单位：${esc(unit)}</span>` : ''}
    </div>
    <div class="chart-body">${body}</div>
    ${legend ? `<div class="chart-legend">${legend}</div>` : ''}
    ${note ? `<div class="chart-note">${note}</div>` : ''}
  </div>`;
}

function legendHTML(items, unit = '') {
  return items.map(it => `<span class="lg">
    <i style="background:${it.color}"></i>${esc(it.label)}
    <b>${fmtNum(it.value)}</b>${unit ? esc(unit) : ''}</span>`).join('');
}

// ── 环形图（构成/占比）────────────────────────────────────────
function donutCore(items, unit, centerLabel) {
  const total = items.reduce((s, it) => s + (Number(it.value) || 0), 0);
  if (total <= 0) return null;
  const R = 44, C = 2 * Math.PI * R;
  let start = 0;
  const segs = items.filter(it => (Number(it.value) || 0) > 0).map(it => {
    const value = Number(it.value) || 0;
    const len = value / total * C;
    const pct = Math.round(value / total * 1000) / 10;
    const seg = `<circle class="c-seg" cx="60" cy="60" r="${R}" fill="none"
      style="stroke:${it.color}" stroke-width="16"
      stroke-dasharray="${len.toFixed(2)} ${(C - len).toFixed(2)}"
      stroke-dashoffset="${(-start).toFixed(2)}"
      data-tip="${esc(it.label)}：<b>${fmtNum(value)}</b>${esc(unit)}（${pct}%）"/>`;
    start += len;
    return seg;
  }).join('');
  const svg = `<svg viewBox="0 0 120 120" role="img" aria-label="${esc(centerLabel)}分布">
    <g transform="rotate(-90 60 60)">
      <circle cx="60" cy="60" r="${R}" fill="none" style="stroke:var(--bg-soft)" stroke-width="16"/>
      ${segs}
    </g>
    <text class="c-val" x="60" y="59">${fmtNum(total)}</text>
    <text class="c-unit" x="60" y="74">${esc(centerLabel)}</text>
  </svg>`;
  const legend = `<div class="chart-legend col">${legendHTML(items, unit)}</div>`;
  return `<div class="chart-donut">${svg}${legend}</div>`;
}

// 嵌入面板的裸环形图（无卡片外壳，供身份卡等窄面板使用）
export function donutFigure({ unit = '', items, centerLabel = '合计' }) {
  const core = donutCore(items || [], unit, centerLabel);
  return core || `<div class="chart-empty">暂无可统计的数据</div>`;
}

export function donutChart({ title, unit = '', items, centerLabel = '合计', note = '' }) {
  const total = items.reduce((s, it) => s + (Number(it.value) || 0), 0);
  if (total <= 0) return chartCard({ title, unit, body: chartEmpty(), note });
  return chartCard({
    title, unit, note,
    body: donutCore(items, unit, centerLabel),
  });
}

// ── 趋势图（折线 + 面积，1~2 个系列）──────────────────────────
export function trendChart({ title, unit = '', labels, series, note = '', height = 176 }) {
  const n = labels.length;
  const values = series.flatMap(s => s.values);
  if (!n || !values.some(v => (Number(v) || 0) > 0)) {
    return chartCard({ title, unit, body: chartEmpty(), note });
  }
  const W = 520, L = 36, Rp = 10, T = 14, B = 24;
  const pw = W - L - Rp, ph = height - T - B;
  const max = niceMax(Math.max(...values.map(v => Number(v) || 0)));
  const x = i => n > 1 ? L + i * (pw / (n - 1)) : L + pw / 2;
  const y = v => T + (1 - (Number(v) || 0) / max) * ph;

  let defs = '', grid = '', body2 = '', hits = '', xAxis = '';
  for (let gi = 0; gi <= 2; gi++) {
    const gv = max * gi / 2, gy = y(gv);
    grid += `<line x1="${L}" y1="${gy.toFixed(1)}" x2="${W - Rp}" y2="${gy.toFixed(1)}"
      style="stroke:var(--line)" stroke-width="1"/>
      <text class="c-label" x="${L - 6}" y="${(gy + 3).toFixed(1)}" text-anchor="end">${fmtNum(gv)}</text>`;
  }
  const labelStep = Math.max(1, Math.ceil(n / 6));
  labels.forEach((label, i) => {
    if (i % labelStep === 0 || i === n - 1) {
      xAxis += `<text class="c-label" x="${x(i).toFixed(1)}" y="${height - 6}">${esc(String(label).slice(-5))}</text>`;
    }
  });
  series.forEach((s, si) => {
    const color = s.color || CHART_PALETTE[si % CHART_PALETTE.length];
    const pts = s.values.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`);
    if (si === 0 && n > 1) {
      const gid = `cg${++_uid}`;
      defs += `<linearGradient id="${gid}" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" style="stop-color:${color};stop-opacity:.2"/>
        <stop offset="1" style="stop-color:${color};stop-opacity:0"/>
      </linearGradient>`;
      body2 += `<path d="M${pts.join(' L')} L${x(n - 1).toFixed(1)},${y(0).toFixed(1)} L${x(0).toFixed(1)},${y(0).toFixed(1)} Z"
        fill="url(#${gid})" stroke="none"/>`;
    }
    body2 += `<polyline class="c-line" points="${pts.join(' ')}" fill="none"
      style="stroke:${color};animation-delay:${si * 90}ms"
      stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>`;
    s.values.forEach((v, i) => {
      body2 += `<circle class="c-dot" cx="${x(i).toFixed(1)}" cy="${y(v).toFixed(1)}" r="2.6"
        style="fill:${color}"/>`;
      hits += `<rect class="c-hit" x="${(x(i) - pw / (2 * Math.max(1, n - 1))).toFixed(1)}" y="${T}"
        width="${(pw / Math.max(1, n - 1)).toFixed(1)}" height="${ph}"
        data-tip="${esc(labels[i])}：<b>${fmtNum(v)}</b>${esc(unit)}${s.name ? '（' + esc(s.name) + '）' : ''}"/>`;
    });
  });
  const svg = `<svg viewBox="0 0 ${W} ${height}" role="img" aria-label="${esc(title)}">
    <defs>${defs}</defs>${grid}${body2}${hits}${xAxis}</svg>`;
  return chartCard({
    title, unit, note,
    body: svg,
    legend: legendHTML(series.map(s => ({ label: s.name, value: s.values.reduce((a, b) => a + (Number(b) || 0), 0), color: s.color || CHART_PALETTE[0] })), unit),
  });
}

// ── 柱状图（分布/趋势；高彩胶囊圆棒）─────────────────────────
// 两种用法：items=[{label,value,color?}] 单系列；或 labels+series=[{name,color,values}] 分组多系列。
export function barChart({ title, unit = '', items, labels, series, note = '', height = 190, color }) {
  let groups = labels, sers = series;
  if (!sers && items) {
    groups = items.map(it => it.label);
    sers = [{ name: '', color: color || CHART_PALETTE[0], values: items.map(it => it.value) }];
  }
  groups = groups || [];
  sers = sers || [];
  const total = sers.reduce((s, ser) => s + ser.values.reduce((a, b) => a + (Number(b) || 0), 0), 0);
  if (!groups.length || total <= 0) return chartCard({ title, unit, body: chartEmpty(), note });
  const W = 520, L = 34, Rp = 8, T = 18, B = 24;
  const pw = W - L - Rp, ph = height - T - B;
  const max = niceMax(Math.max(...sers.flatMap(s => s.values.map(v => Number(v) || 0))));
  const band = pw / groups.length;
  const k = sers.length;
  const barW = Math.max(7, Math.min(k > 1 ? 15 : 26, (band * 0.62) / k));
  const gap = k > 1 ? Math.min(8, barW * 0.5) : 0;
  const showValues = k === 1 && groups.length <= 10;
  let grid = '', bars = '', xAxis = '';
  for (let gi = 0; gi <= 2; gi++) {
    const gv = max * gi / 2, gy = T + (1 - gv / max) * ph;
    grid += `<line x1="${L}" y1="${gy.toFixed(1)}" x2="${W - Rp}" y2="${gy.toFixed(1)}"
      style="stroke:var(--line)" stroke-width="1"/>
      <text class="c-label" x="${L - 6}" y="${(gy + 3).toFixed(1)}" text-anchor="end">${fmtNum(gv)}</text>`;
  }
  groups.forEach((label, i) => {
    const cx = L + band * i + band / 2;
    sers.forEach((s, si) => {
      const value = Number(s.values[i]) || 0;
      if (value <= 0) return; // 零值不画柱，保持低数据密度的干净观感
      const bh = value / max * ph;
      const c = s.color || CHART_PALETTE[si % CHART_PALETTE.length];
      const bx = cx - ((k - 1) * (barW + gap)) / 2 + si * (barW + gap) - barW / 2;
      bars += `<rect class="c-bar" x="${bx.toFixed(1)}" y="${(T + ph - bh).toFixed(1)}"
        width="${barW.toFixed(1)}" height="${Math.max(bh, barW * 0.6).toFixed(1)}" rx="${(barW / 2).toFixed(1)}"
        style="fill:${c}"
        data-tip="${esc(String(label))}${s.name ? ' · ' + esc(s.name) : ''}：<b>${fmtNum(value)}</b>${esc(unit)}"/>`;
      if (showValues && value > 0) {
        bars += `<text class="c-val2" x="${cx.toFixed(1)}" y="${(T + ph - bh - 5).toFixed(1)}">${fmtNum(value)}</text>`;
      }
    });
    const labelStep = groups.length > 12 ? 2 : 1;
    if (i % labelStep === 0) {
      xAxis += `<text class="c-label" x="${cx.toFixed(1)}" y="${height - 6}">${esc(String(label))}</text>`;
    }
  });
  const svg = `<svg viewBox="0 0 ${W} ${height}" role="img" aria-label="${esc(title)}">
    ${grid}${bars}${xAxis}</svg>`;
  return chartCard({
    title, unit, body: svg, note,
    legend: k > 1 ? legendHTML(sers.map(s => ({
      label: s.name, value: s.values.reduce((a, b) => a + (Number(b) || 0), 0),
      color: s.color || CHART_PALETTE[0],
    })), unit) : '',
  });
}

// ── 横向条形图（类别不多、标签较长的分布；HTML 实现，中文标签更清晰）──
export function hbarChart({ title, unit = '', items, note = '', color }) {
  const total = items.reduce((s, it) => s + (Number(it.value) || 0), 0);
  if (total <= 0) return chartCard({ title, unit, body: chartEmpty(), note });
  const max = Math.max(...items.map(it => Number(it.value) || 0));
  const rows = items.map((it, i) => {
    const value = Number(it.value) || 0;
    const pct = total ? Math.round(value / total * 100) : 0;
    const width = max > 0 ? Math.max(2, Math.round(value / max * 100)) : 0;
    const c = it.color || color || CHART_PALETTE[i % CHART_PALETTE.length];
    return `<div class="hbar-row" data-tip="${esc(it.label)}：<b>${fmtNum(value)}</b>${esc(unit)}（${pct}%）">
      <span class="hbar-label" title="${esc(it.label)}">${esc(it.label)}</span>
      <span class="hbar-track"><span class="hbar-fill" style="width:${width}%;background:${c}"></span></span>
      <span class="hbar-val"><b>${fmtNum(value)}</b>${esc(unit)}</span>
    </div>`;
  }).join('');
  return chartCard({
    title, unit, note,
    body: `<div class="hbars">${rows}</div>`,
  });
}

// ── 迷你趋势（工作台统计条专用，无坐标轴）─────────────────────
export function sparkline({ values, color = 'var(--aux-mint)', width = 132, height = 40 }) {
  const n = values.length;
  if (!n) return '';
  const max = Math.max(1, ...values.map(v => Number(v) || 0));
  const x = i => 3 + (n > 1 ? i * (width - 6) / (n - 1) : (width - 6) / 2);
  const y = v => 3 + (1 - (Number(v) || 0) / max) * (height - 8);
  const pts = values.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`);
  const gid = `sg${++_uid}`;
  const lastX = x(n - 1).toFixed(1), lastY = y(values[n - 1] || 0).toFixed(1);
  return `<svg viewBox="0 0 ${width} ${height}" aria-hidden="true">
    <defs><linearGradient id="${gid}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" style="stop-color:${color};stop-opacity:.25"/>
      <stop offset="1" style="stop-color:${color};stop-opacity:0"/>
    </linearGradient></defs>
    <path d="M${pts.join(' L')} L${lastX},${height - 2} L${x(0).toFixed(1)},${height - 2} Z"
      fill="url(#${gid})" stroke="none"/>
    <polyline class="c-line" points="${pts.join(' ')}" fill="none" style="stroke:${color}"
      stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/>
    <circle cx="${lastX}" cy="${lastY}" r="2.4" style="fill:${color}"/>
  </svg>`;
}

// ── 悬停提示（事件委托，单例）─────────────────────────────────
let _tipBound = false;
export function mountCharts(root) {
  if (_tipBound || !root) return;
  _tipBound = true;
  let tip = document.querySelector('.chart-tip');
  if (!tip) {
    tip = document.createElement('div');
    tip.className = 'chart-tip';
    tip.hidden = true;
    document.body.appendChild(tip);
  }
  let lastHit = null;
  root.addEventListener('mousemove', e => {
    const target = e.target instanceof Element ? e.target.closest('[data-tip]') : null;
    if (!target) { tip.hidden = true; lastHit = null; return; }
    if (target !== lastHit) {
      lastHit = target;
      tip.innerHTML = target.getAttribute('data-tip') || '';
      tip.hidden = false;
      // 换到新的数据点才重播入场动画，避免每次 mousemove 强制重排
      tip.classList.remove('on');
      void tip.offsetWidth;
      tip.classList.add('on');
    }
    const pad = 12;
    let px = e.clientX + pad, py = e.clientY + pad;
    const rect = tip.getBoundingClientRect();
    if (px + rect.width > window.innerWidth - 8) px = e.clientX - rect.width - pad;
    if (py + rect.height > window.innerHeight - 8) py = e.clientY - rect.height - pad;
    tip.style.left = `${px}px`;
    tip.style.top = `${py}px`;
  });
  root.addEventListener('mouseleave', () => { tip.hidden = true; lastHit = null; });
  root.addEventListener('scroll', () => { tip.hidden = true; }, true);
}
