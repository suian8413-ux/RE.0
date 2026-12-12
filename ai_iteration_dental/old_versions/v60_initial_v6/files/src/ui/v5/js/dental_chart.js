// -*- coding: utf-8 -*-
// RE.0 V5 · 统一牙列图可视化（P6 缺牙/补牙专项）
//
// 纪律：
//  1. 颜色只由真实数据字段驱动（缺牙 ToothState 七态 / 补牙 RestorationType 八态
//     + NeedStatus 五态）；无数据时显示「未分析 / 未记录」，绝不画成正常；
//  2. 牙形是**牙位示意**，不是 CAD 修复体，也不是临床设计结果；
//  3. 牙面标注只来自医生自由文本 surfaces 中逐字可识别的面位字母；
//     surfaces 为空就不画任何牙面区域；
//  4. 纯函数与 DOM 渲染分离，纯函数可由 Node 直接单测。

// ── 真实状态定义（与 src/missing/states.py、src/restoration/states.py 对齐） ──
export const MISSING_STATES = Object.freeze([
  { key: 'PRESENT', label: '在位', short: '在位', fill: '#e3f6ee', stroke: '#0b8a68', ink: '#084f43' },
  { key: 'MISSING', label: '缺失', short: '缺失', fill: '#fbe9e8', stroke: '#b83730', ink: '#8b211d' },
  { key: 'SUSPECTED_MISSING', label: '疑似缺失', short: '疑似', fill: '#fdf1e2', stroke: '#b46a1c', ink: '#8e5113' },
  { key: 'UNDETERMINED', label: '证据不足 / 待确认', short: '待确认', fill: '#eef3f0', stroke: '#60726a', ink: '#3a4b44' },
  { key: 'OUT_OF_SCAN', label: '视野外', short: '视野外', fill: '#e7f1fc', stroke: '#256fc4', ink: '#1b5a9f' },
  { key: 'IMPACTED_OR_UNERUPTED', label: '阻生 / 未萌出', short: '阻生', fill: '#eeebfa', stroke: '#6a5bc0', ink: '#5046a0' },
  { key: 'UNSUPPORTED', label: '不支持评估', short: '不支持', fill: '#f7faf8', stroke: '#9aa9a2', ink: '#60726a' },
]);

// 非 ToothState：只表示「没有真实数据」，不是医学结论。
export const MISSING_NO_DATA = Object.freeze({
  NONE: { key: 'NONE', label: '未分析（无数据）', short: '未分析', fill: '#ffffff', stroke: '#b3c3bb', ink: '#60726a' },
  OUT_OF_SCOPE: { key: 'OUT_OF_SCOPE', label: '本例未分析该颌', short: '未分析', fill: '#ffffff', stroke: '#d6e0da', ink: '#8b9992' },
});

export const RESTORATION_TYPES = Object.freeze([
  { key: 'NATURAL', label: '原生牙体', short: '原生', fill: '#f7faf8', stroke: '#9aa9a2', ink: '#3a4b44' },
  { key: 'FILLING', label: '充填体（补牙）', short: '充填', fill: '#fdf1e2', stroke: '#b46a1c', ink: '#8e5113' },
  { key: 'CROWN', label: '牙冠', short: '牙冠', fill: '#eceafa', stroke: '#6a5bc0', ink: '#5046a0' },
  { key: 'BRIDGE', label: '桥体', short: '桥体', fill: '#fbeaf1', stroke: '#b55277', ink: '#923e5f' },
  { key: 'IMPLANT', label: '种植体', short: '种植', fill: '#e7f1fc', stroke: '#256fc4', ink: '#1b5a9f' },
  { key: 'INLAY_ONLAY', label: '嵌体 / 高嵌体', short: '嵌体', fill: '#e1f4ee', stroke: '#0d8571', ink: '#0a6a59' },
  { key: 'OTHER', label: '其他修复体', short: '其他', fill: '#eef3f0', stroke: '#60726a', ink: '#3a4b44' },
  { key: 'UNKNOWN', label: '信息不足', short: '未知', fill: '#f7faf8', stroke: '#9aa9a2', ink: '#60726a' },
]);
export const RESTORATION_NO_RECORD = Object.freeze({
  key: 'NO_RECORD', label: '无修复记录（未知，非原生结论）', short: '无记录',
  fill: '#ffffff', stroke: '#b3c3bb', ink: '#60726a',
});

export const NEED_STATES = Object.freeze([
  { key: 'NONE', label: '暂无需求证据', mark: '' },
  { key: 'SUSPECTED_NEED', label: '疑似缺损（待检查）', mark: '疑', color: '#b46a1c' },
  { key: 'CONFIRMED_NEED', label: '已确认需要补牙', mark: '确', color: '#b83730' },
  { key: 'TREATED', label: '已完成补牙', mark: '治', color: '#0b8a68' },
  { key: 'CANNOT_ASSESS', label: '暂时无法判断', mark: '?', color: '#60726a' },
]);

export const FDI_NAMES = Object.freeze({
  11: '右上中切牙', 12: '右上侧切牙', 13: '右上尖牙', 14: '右上第一前磨牙',
  15: '右上第二前磨牙', 16: '右上第一磨牙', 17: '右上第二磨牙', 18: '右上第三磨牙',
  21: '左上中切牙', 22: '左上侧切牙', 23: '左上尖牙', 24: '左上第一前磨牙',
  25: '左上第二前磨牙', 26: '左上第一磨牙', 27: '左上第二磨牙', 28: '左上第三磨牙',
  31: '左下中切牙', 32: '左下侧切牙', 33: '左下尖牙', 34: '左下第一前磨牙',
  35: '左下第二前磨牙', 36: '左下第一磨牙', 37: '左下第二磨牙', 38: '左下第三磨牙',
  41: '右下中切牙', 42: '右下侧切牙', 43: '右下尖牙', 44: '右下第一前磨牙',
  45: '右下第二前磨牙', 46: '右下第一磨牙', 47: '右下第二磨牙', 48: '右下第三磨牙',
});

// 屏幕左→右：患者右后牙 → 前牙 → 患者左后牙（与 fdi.js 的四象限顺序一致）。
export const FDI_UPPER = Object.freeze([18, 17, 16, 15, 14, 13, 12, 11, 21, 22, 23, 24, 25, 26, 27, 28]);
export const FDI_LOWER = Object.freeze([48, 47, 46, 45, 44, 43, 42, 41, 31, 32, 33, 34, 35, 36, 37, 38]);

export function fdiName(fdi) {
  return FDI_NAMES[Number(fdi)] || '未知牙位';
}

export function fdiArch(fdi) {
  const n = Number(fdi);
  return (n >= 11 && n <= 28) ? 'upper' : (n >= 31 && n <= 48) ? 'lower' : null;
}

function metaFor(mode, key, jawScoped) {
  const list = mode === 'missing' ? MISSING_STATES : RESTORATION_TYPES;
  const found = list.find(x => x.key === key);
  if (found) return { ...found, synthetic: false };
  if (mode === 'missing') {
    return jawScoped ? { ...MISSING_NO_DATA.OUT_OF_SCOPE, synthetic: true }
                     : { ...MISSING_NO_DATA.NONE, synthetic: true };
  }
  return { ...RESTORATION_NO_RECORD, synthetic: true };
}

/** 从缺牙报告 + 标注 + 修复记录构造牙位格（纯函数，输入即事实源）。 */
export function buildCells({
  mode = 'missing', findings = [], annotations = {}, records = {},
  jaw = null, selected = null, scope = 'full',
} = {}) {
  const fMap = new Map((findings || []).map(f => [Number(f.fdi), f]));
  const aMap = annotations || {};
  const rMap = records || {};
  const scopedJaw = jaw === 'upper' || jaw === 'lower' ? jaw : null;
  const visible = scope === 'upper' || scope === 'lower' ? scope : null;
  const arches = visible ? [visible] : ['upper', 'lower'];

  return arches.flatMap(arch => {
    const fdis = arch === 'upper' ? FDI_UPPER : FDI_LOWER;
    return fdis.map((fdi, index) => {
      const t = (index - 7.5) / 7.5;
      const x = 500 + t * 436;
      const y = arch === 'upper' ? 92 + 88 * (1 - t * t) : 378 - 88 * (1 - t * t);
      const cell = { fdi, arch, index, x, y, kind: toothKind(fdi),
                     selected: Number(selected) === fdi, human: false,
                     marker: '', markerColor: '', aiState: null, finding: null,
                     record: null, annotation: null, state: '', label: '' };
      const outOfScope = scopedJaw && arch !== scopedJaw;
      if (mode === 'missing') {
        const f = fMap.get(fdi) || null;
        const ann = aMap[String(fdi)] || null;
        cell.finding = f;
        cell.annotation = ann;
        if (ann && ann.source === 'human' && ann.state) {
          cell.state = ann.state;
          cell.human = true;
          cell.aiState = f ? f.state : (ann.supersede ? '历史人工记录' : null);
        } else if (f) {
          cell.state = f.state;
          cell.aiState = f.state;
        } else {
          cell.state = outOfScope ? 'OUT_OF_SCOPE' : 'NONE';
        }
        const meta = metaFor('missing', cell.state, cell.state === 'OUT_OF_SCOPE');
        cell.label = meta.label;
        cell.style = meta;
        cell.synthetic = meta.synthetic;
      } else {
        const rec = rMap[String(fdi)] || null;
        cell.record = rec;
        if (rec) {
          cell.state = rec.restoration_type || 'UNKNOWN';
          const need = NEED_STATES.find(n => n.key === rec.need_status);
          if (need && need.mark) {
            cell.marker = need.mark;
            cell.markerColor = need.color;
          }
        } else {
          cell.state = 'NO_RECORD';
        }
        const meta = metaFor('restoration', cell.state, false);
        cell.label = rec
          ? `${meta.label} · ${NEED_STATES.find(n => n.key === rec.need_status)?.label || rec.need_status}`
          : meta.label;
        cell.style = meta;
        cell.synthetic = meta.synthetic;
      }
      cell.title = `FDI ${fdi} · ${fdiName(fdi)} · ${cell.label}`;
      return cell;
    });
  });
}

export function toothKind(fdi) {
  const n = Number(fdi) % 10;
  if (n === 8) return 'wisdom';
  if (n === 1 || n === 2) return 'incisor';
  if (n === 3) return 'cane';
  if (n === 4 || n === 5) return 'premolar';
  return 'molar';
}

const TOOTH_PATHS = {
  incisor: 'M-15-20 Q-17-24 -11-26 L11-26 Q17-24 15-20 L18 13 Q16 23 0 26 Q-16 23 -18 13Z',
  cane: 'M-16-20 Q-13-27 0-31 Q13-27 16-20 L19 12 Q17 24 0 29 Q-17 24 -19 12Z',
  premolar: 'M-20-19 Q-23-22 -20-26 L-9-26 L-9-20 L9-20 L9-26 L20-26 Q23-22 20-19 L23 13 Q21 25 0 28 Q-21 25 -23 13Z',
  molar: 'M-22-21 Q-25-24 -22-28 L-11-28 L-11-22 L11-22 L11-28 L22-28 Q25-24 22-21 L25 13 Q23 27 0 30 Q-23 27 -25 13Z',
  wisdom: 'M-19-19 Q-22-22 -19-26 L-9-26 L-9-21 L9-21 L9-26 L19-26 Q22-22 19-19 L21 12 Q19 25 0 27 Q-19 25 -21 12Z',
};

function cuspLines(kind) {
  if (kind === 'molar' || kind === 'wisdom') {
    return '<path d="M-11-3 L0 3 L11-3 M-11 11 L0 17 L11 11" fill="none" stroke="currentColor" stroke-width="1.1" opacity=".45"/>';
  }
  if (kind === 'premolar') {
    return '<path d="M-8 2 L0 7 L8 2" fill="none" stroke="currentColor" stroke-width="1.1" opacity=".45"/>';
  }
  return '';
}

function escAttr(value) {
  return String(value ?? '').replace(/&/g, '&amp;').replace(/"/g, '&quot;')
    .replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

/** 纯字符串 SVG（不依赖 DOM，便于快照/测试/复用）。 */
export function renderArchSVG(cells, { mode = 'missing', title = 'FDI 牙位图谱' } = {}) {
  const toothGroups = cells.map(c => {
    const { style } = c;
    const flip = c.arch === 'lower' ? ' scale(1,-1)' : '';
    const sel = c.selected
      ? `<path class="d-sel" d="${TOOTH_PATHS[c.kind]}" transform="translate(${c.x} ${c.y})${flip}" fill="none" stroke="#0d8571" stroke-width="3.4" stroke-linejoin="round"/>`
      : '';
    const mark = c.marker
      ? `<g transform="translate(${c.x - 20} ${c.y - 22})"><circle r="9" fill="${c.markerColor}" stroke="#fff" stroke-width="1.6"/><text y="1" text-anchor="middle" dominant-baseline="central" font-size="10" font-weight="800" fill="#fff">${escAttr(c.marker)}</text></g>`
      : '';
    const human = c.human
      ? `<g transform="translate(${c.x + 20} ${c.y - 22})"><circle r="9" fill="#0d8571" stroke="#fff" stroke-width="1.6"/><text y="1" text-anchor="middle" dominant-baseline="central" font-size="9.5" font-weight="800" fill="#fff">人</text></g>`
      : '';
    return `<g class="d-tooth${c.selected ? ' is-selected' : ''}${c.synthetic ? ' is-synthetic' : ''}" data-fdi="${c.fdi}" data-state="${escAttr(c.state)}" tabindex="0" role="button" aria-label="${escAttr(c.title)}">`
      + `<title>${escAttr(c.title)}</title>${sel}`
      + `<g transform="translate(${c.x} ${c.y})${flip}" style="color:${style.ink}"><path class="d-shape" d="${TOOTH_PATHS[c.kind]}" fill="${style.fill}" stroke="${style.stroke}" stroke-width="1.5" stroke-linejoin="round"${c.synthetic ? ' stroke-dasharray="4 3"' : ''}/>${cuspLines(c.kind)}</g>`
      + `<text class="d-fdi" x="${c.x}" y="${c.y + 2}" text-anchor="middle" dominant-baseline="central" font-size="13" font-weight="800" fill="${style.ink}" pointer-events="none">${c.fdi}</text>`
      + `<text class="d-state" x="${c.x}" y="${c.y + 43}" text-anchor="middle" font-size="10.5" fill="${style.ink}" pointer-events="none">${escAttr(style.short)}</text>`
      + mark + human + `</g>`;
  }).join('');

  return `<svg class="dental-arch" viewBox="0 0 1000 470" role="group" aria-label="${escAttr(title)}" xmlns="http://www.w3.org/2000/svg">`
    + `<rect x="0" y="0" width="1000" height="470" rx="18" fill="#ffffff"/>`
    + `<text x="16" y="26" font-size="12" font-weight="700" fill="#60726a">上颌 · 患者右 → 左</text>`
    + `<text x="984" y="26" text-anchor="end" font-size="12" font-weight="700" fill="#60726a">FDI 牙位编号</text>`
    + `<path d="M8 232 H992" stroke="#dde6e1" stroke-width="1.2" stroke-dasharray="6 5"/>`
    + `<text x="500" y="226" text-anchor="middle" font-size="11" fill="#8b9992">中线</text>`
    + `<text x="16" y="262" font-size="12" font-weight="700" fill="#60726a">下颌 · 患者右 → 左</text>`
    + `<path d="M500 40 V440" stroke="#eef3f0" stroke-width="1" stroke-dasharray="3 6"/>`
    + toothGroups
    + `<text x="16" y="458" font-size="10.5" fill="#8b9992">牙位状态示意 · 非 CAD 模型 / 非临床设计结果</text>`
    + `</svg>`;
}

export function renderLegend(mode = 'missing') {
  const entries = mode === 'missing'
    ? [...MISSING_STATES, MISSING_NO_DATA.NONE]
    : [...RESTORATION_TYPES, RESTORATION_NO_RECORD];
  const cells = entries.map(s =>
    `<span class="d-legend-item"><i style="background:${s.fill};border-color:${s.stroke}"></i>${escAttr(s.label)}</span>`).join('');
  const need = mode === 'restoration'
    ? `<span class="d-legend-sep"></span>` + NEED_STATES.filter(n => n.mark).map(n =>
      `<span class="d-legend-item"><i class="d-legend-dot" style="background:${n.color}">${n.mark}</i>${escAttr(n.label)}</span>`).join('')
    : `<span class="d-legend-item"><i class="d-legend-dot" style="background:#0d8571">人</i>人工复核（覆盖 AI 展示，AI 原值仍保留）</span>`;
  return `<div class="d-legend">${cells}${need}</div>`;
}

/**
 * DOM 挂载：事件委托只绑定一次，update() 只替换 svg，保证刷新/切换后交互仍在。
 */
export function mountArch(container, {
  mode = 'missing', cells = [], title = 'FDI 牙位图谱', onSelect = () => {},
  getCells = null,
} = {}) {
  if (!container) return { update() {}, destroy() {} };
  let current = cells;
  let tooltip = null;
  container.classList.add('dental-chart');
  if (!tooltip) {
    tooltip = document.createElement('div');
    tooltip.className = 'd-chart-tip';
    tooltip.hidden = true;
    container.appendChild(tooltip);
  }
  const paint = () => {
    const old = container.querySelector('svg.dental-arch');
    const svg = document.createElement('div');
    svg.innerHTML = renderArchSVG(current, { mode, title });
    const node = svg.firstElementChild;
    if (old) old.replaceWith(node);
    else container.insertBefore(node, tooltip);
  };
  paint();

  const findCell = (fdi) => current.find(c => c.fdi === Number(fdi));
  const showTip = (fdi, ev) => {
    const c = findCell(fdi);
    if (!c) return;
    const extra = mode === 'missing'
      ? `${c.aiState ? `AI：${c.aiState}` : 'AI：无'} · ${c.human ? '人工已复核' : '未复核'}`
      : (c.record ? `需求：${c.record.need_status} · 版本记录` : '无修复记录');
    tooltip.innerHTML = `<b>FDI ${c.fdi}</b> ${escAttr(fdiName(c.fdi))}<br>${escAttr(c.label)}<br><span>${escAttr(extra)}</span>`;
    tooltip.hidden = false;
    const box = container.getBoundingClientRect();
    tooltip.style.left = `${Math.min(Math.max(ev.clientX - box.left + 14, 8), box.width - 220)}px`;
    tooltip.style.top = `${Math.min(Math.max(ev.clientY - box.top + 12, 8), box.height - 80)}px`;
  };
  const hideTip = () => { if (tooltip) tooltip.hidden = true; };

  const onClick = (ev) => {
    const g = ev.target.closest('.d-tooth');
    if (!g) return;
    onSelect(Number(g.dataset.fdi), findCell(g.dataset.fdi));
  };
  const onKey = (ev) => {
    if (ev.key !== 'Enter' && ev.key !== ' ') return;
    const g = ev.target.closest('.d-tooth');
    if (!g) return;
    ev.preventDefault();
    onSelect(Number(g.dataset.fdi), findCell(g.dataset.fdi));
  };
  const onMove = (ev) => {
    const g = ev.target.closest('.d-tooth');
    if (g) showTip(g.dataset.fdi, ev); else hideTip();
  };
  container.addEventListener('click', onClick);
  container.addEventListener('keydown', onKey);
  container.addEventListener('mousemove', onMove);
  container.addEventListener('mouseleave', hideTip);

  return {
    update(next) {
      current = next || (getCells ? getCells() : current);
      paint();
    },
    destroy() {
      container.removeEventListener('click', onClick);
      container.removeEventListener('keydown', onKey);
      container.removeEventListener('mousemove', onMove);
      container.removeEventListener('mouseleave', hideTip);
      hideTip();
    },
  };
}

// ── 牙面文本解析（只认可逐字识别的面位字母，不做几何推断） ──────────────
const SURFACE_SET = new Set(['M', 'O', 'D', 'I', 'B', 'L', 'F', 'P']);
const SURFACE_ZH = { M: '近中', O: '咬合', D: '远中', I: '切缘', B: '颊侧', L: '舌侧', F: '唇/面侧', P: '腭侧' };

export function parseSurfaces(text) {
  const raw = String(text || '').toUpperCase();
  const tokens = raw.split(/[^A-Z]+/).filter(Boolean);
  const out = [];
  for (const token of tokens) {
    // 只接受 1..6 个面位字母组成的串（MO / OD / MOD / B...）；
    // composite / unrecorded 等自由文本整词被忽略，不会误标 O。
    if (token.length > 6 || !/^[MODIBLFP]+$/.test(token)) continue;
    for (const ch of token) if (!out.includes(ch)) out.push(ch);
  }
  return out;
}

/** 单牙结构示意：缺牙为状态牙形；补牙为牙位/牙面示意（非 CAD）。 */
export function renderSingleToothSVG({
  mode = 'missing', fdi = 0, state = '', label = '', surfaces = '', human = false,
  aiState = null,
} = {}) {
  const meta = mode === 'missing'
    ? metaFor('missing', state, state === 'OUT_OF_SCOPE')
    : RESTORATION_TYPES.find(x => x.key === state) || RESTORATION_NO_RECORD;
  const kind = toothKind(fdi);
  const parsed = mode === 'restoration' ? parseSurfaces(surfaces) : [];
  const marks = {
    O: { cx: 0, cy: -34, rx: 30, ry: 15, label: 'O' },
    I: { cx: 0, cy: -34, rx: 30, ry: 15, label: 'I' },
    M: { cx: -46, cy: 8, rx: 15, ry: 34, label: 'M' },
    D: { cx: 46, cy: 8, rx: 15, ry: 34, label: 'D' },
    B: { cx: 0, cy: 82, rx: 34, ry: 15, label: 'B' },
    L: { cx: 0, cy: 104, rx: 34, ry: 13, label: 'L' },
    P: { cx: 0, cy: 104, rx: 34, ry: 13, label: 'P' },
    F: { cx: 0, cy: 82, rx: 34, ry: 15, label: 'F' },
  };
  const surfaceShapes = parsed.map(s => {
    const m = marks[s];
    if (!m) return '';
    return `<ellipse cx="${m.cx}" cy="${m.cy}" rx="${m.rx}" ry="${m.ry}" fill="#b46a1c" fill-opacity=".16" stroke="#b46a1c" stroke-width="1.5" stroke-dasharray="4 3"/>`
      + `<text x="${m.cx}" y="${m.cy + 4}" text-anchor="middle" font-size="13" font-weight="800" fill="#8e5113">${m.label}</text>`;
  }).join('');
  const surfaceList = parsed.length
    ? parsed.map(s => `${s}（${SURFACE_ZH[s]}）`).join('、')
    : '未记录面位——不标注牙面区域';
  const detailLine = mode === 'missing'
    ? `AI 原始判断：${aiState || '无'} · 人工复核：${human ? state : '未复核'}`
    : `面位记录（医生自由文本）：${String(surfaces || '（空）')}`;

  return `<svg class="single-tooth" viewBox="-150 -130 300 300" role="img" aria-label="FDI ${fdi} ${escAttr(fdiName(fdi))} ${escAttr(label)}" xmlns="http://www.w3.org/2000/svg">`
    + `<rect x="-150" y="-130" width="300" height="300" rx="16" fill="#ffffff"/>`
    + `<text x="-136" y="-108" font-size="12" font-weight="700" fill="#60726a">FDI ${fdi} · ${escAttr(fdiName(fdi))}</text>`
    + (mode === 'restoration'
      ? `<path d="M-22-70 L-15-30 L-13 72 Q0 90 13 72 L15-30 L22-70 Q0-82 -22-70Z" fill="${meta.fill}" stroke="${meta.stroke}" stroke-width="2"/>`
        + `<path d="M-22-70 Q0-82 22-70 L25-55 Q0-66 -25-55Z" fill="${meta.fill}" stroke="${meta.stroke}" stroke-width="1.6"/>`
        + `<path d="M-13 72 Q0 90 13 72" fill="none" stroke="${meta.stroke}" stroke-width="1.4"/>`
        + surfaceShapes
      : `<g style="color:${meta.ink}"><path d="${TOOTH_PATHS[kind]}" transform="scale(1.9)" fill="${meta.fill}" stroke="${meta.stroke}" stroke-width="1.8" stroke-linejoin="round"${meta.synthetic || meta.key === 'NONE' ? ' stroke-dasharray="5 4"' : ''}/>${cuspLines(kind).replace('stroke-width="1.1"', 'stroke-width="0.9"')}</g>`
        + (human ? `<circle cx="46" cy="-48" r="13" fill="#0d8571"/><text x="46" y="-44" text-anchor="middle" font-size="12" font-weight="800" fill="#fff">人</text>` : ''))
    + `<text x="0" y="-96" text-anchor="middle" font-size="16" font-weight="800" fill="${meta.ink}">${escAttr(meta.short || meta.label)}</text>`
    + `<text x="0" y="134" text-anchor="middle" font-size="12" fill="#3a4b44">${escAttr(detailLine)}</text>`
    + `<text x="0" y="152" text-anchor="middle" font-size="10.5" fill="#8b9992">${mode === 'restoration' ? escAttr(surfaceList) : '牙位示意图 · 非三维影像'}</text>`
    + `</svg>`;
}
