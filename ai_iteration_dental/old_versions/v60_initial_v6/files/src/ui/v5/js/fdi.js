// FDI 牙位语义（静态领域知识；与后端 explain_fdi 的覆盖范围一致）。
// 当前 14 类模型覆盖 11–17 / 21–27 / 31–37 / 41–47；18/28/38/48 智齿不分割。

const NAMES = {
  11: '右上中切牙', 12: '右上侧切牙', 13: '右上尖牙',
  14: '右上第一前磨牙', 15: '右上第二前磨牙', 16: '右上第一磨牙', 17: '右上第二磨牙',
  21: '左上中切牙', 22: '左上侧切牙', 23: '左上尖牙',
  24: '左上第一前磨牙', 25: '左上第二前磨牙', 26: '左上第一磨牙', 27: '左上第二磨牙',
  31: '左下中切牙', 32: '左下侧切牙', 33: '左下尖牙',
  34: '左下第一前磨牙', 35: '左下第二前磨牙', 36: '左下第一磨牙', 37: '左下第二磨牙',
  41: '右下中切牙', 42: '右下侧切牙', 43: '右下尖牙',
  44: '右下第一前磨牙', 45: '右下第二前磨牙', 46: '右下第一磨牙', 47: '右下第二磨牙',
  18: '右上智齿', 28: '左上智齿', 38: '左下智齿', 48: '右下智齿',
};

export const UPPER_RIGHT = [17, 16, 15, 14, 13, 12, 11];
export const UPPER_LEFT = [21, 22, 23, 24, 25, 26, 27];
export const LOWER_RIGHT = [47, 46, 45, 44, 43, 42, 41];
export const LOWER_LEFT = [31, 32, 33, 34, 35, 36, 37];
export const UNSUPPORTED = [18, 28, 38, 48];

export function fdiName(fdi) { return NAMES[Number(fdi)] || '未知牙位'; }
export function fdiQuadrant(fdi) { return Math.floor(Number(fdi) / 10); }
export function fdiSupported(fdi) { return !UNSUPPORTED.includes(Number(fdi)); }

export function teethState({ detected = [], metricsSummary = null, qc } = {}) {
  const set = new Set((detected || []).map(Number));
  const islands = new Set((metricsSummary?.teeth_with_islands || []).map(Number));
  const nonManifold = new Set((metricsSummary?.teeth_with_non_manifold || []).map(Number));
  const extraLoops = new Set((metricsSummary?.teeth_with_extra_loops || []).map(Number));
  const map = new Map();
  for (const fdi of [...UPPER_RIGHT, ...UPPER_LEFT, ...LOWER_RIGHT, ...LOWER_LEFT]) {
    let state = 'missing';
    if (set.has(fdi)) {
      if (nonManifold.has(fdi)) state = 'fail';
      else if (islands.has(fdi) || extraLoops.has(fdi)) state = 'warn';
      else state = 'pass';
    }
    map.set(fdi, state);
  }
  return map;
}

// V5 精修：单颌病例只展示该颌 14 颗（右侧 7 + 左侧 7，两行）。
// 全口数据保留 4 行方案，且 CSS 给独立最小宽度，不挤进窄侧栏。
const STATE_LABEL = {
  pass: '已检出·网格正常', warn: '已检出·网格警告',
  fail: '已检出·网格异常', missing: '未检出/缺失',
};

/** 由病例 jaw 字段判定；缺失时按检出 FDI 十位推断（1/2=上颌，3/4=下颌）。 */
export function resolveJaw(jaw, detected = []) {
  const raw = String(jaw ?? '').toLowerCase();
  if (raw.includes('upper') || raw.includes('上颌') || raw === '上') return 'upper';
  if (raw.includes('lower') || raw.includes('下颌') || raw === '下') return 'lower';
  const tens = new Set((detected || []).map(Number).filter(Boolean).map(f => Math.floor(f / 10)));
  if (tens.has(1) || tens.has(2)) return 'upper';
  if (tens.has(3) || tens.has(4)) return 'lower';
  return null;
}

function quadrantRows(jaw) {
  if (jaw === 'upper') return [['右上', UPPER_RIGHT], ['左上', UPPER_LEFT]];
  if (jaw === 'lower') return [['右下', LOWER_RIGHT], ['左下', LOWER_LEFT]];
  return [['右上', UPPER_RIGHT], ['左上', UPPER_LEFT],
          ['右下', LOWER_RIGHT], ['左下', LOWER_LEFT]];
}

export function archHTML({
  detected = [], metricsSummary = null, selected = null, clickable = false, jaw = null,
} = {}) {
  const resolved = resolveJaw(jaw, detected);
  const states = teethState({ detected, metricsSummary });
  const cell = fdi => {
    if (!fdi) return '<span class="arch-gap"></span>';
    const state = states.get(fdi) || 'missing';
    const label = STATE_LABEL[state] || state;
    const cls = `tooth-tile ${state}${fdi === Number(selected) ? ' focused' : ''}`
      + `${clickable && state !== 'missing' ? ' clickable' : ''}`;
    return `<span class="${cls}" data-fdi="${fdi}" data-state="${state}"`
      + ` title="${fdi} ${fdiName(fdi)} · ${label}"`
      + ` role="img" aria-label="${fdi} ${fdiName(fdi)}，${label}">${fdi}</span>`;
  };
  const rows = quadrantRows(resolved).map(([side, list]) =>
    `<span class="arch-side">${side}</span>${list.map(cell).join('')}`).join('');
  const scope = resolved === 'upper' ? '上颌 14 颗' : resolved === 'lower' ? '下颌 14 颗' : '全口 28 颗';
  return `<div class="arch" data-jaw="${resolved || 'full'}" role="group" aria-label="FDI 牙位图谱（${scope}）">${rows}</div>`;
}
