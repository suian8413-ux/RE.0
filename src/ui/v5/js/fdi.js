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

// 渲染真实牙位图谱（16 列：右上 17-11 | 左上 21-27；下颌同构）
export function archHTML({ detected = [], metricsSummary = null, selected = null, clickable = false } = {}) {
  const states = teethState({ detected, metricsSummary });
  const cell = fdi => {
    if (!fdi) return '<span class="arch-gap"></span>';
    const state = states.get(fdi) || 'missing';
    const cls = `tooth-tile ${state}${fdi === Number(selected) ? ' focused' : ''}${clickable && state !== 'missing' ? ' clickable' : ''}`;
    return `<span class="${cls}" data-fdi="${fdi}" title="${fdiName(fdi)} · ${state}" role="img" aria-label="${fdiName(fdi)}">${fdi}</span>`;
  };
  const row = list => list.map(cell).join('') + '<span class="arch-divider"></span>';
  return `<div class="arch" role="group" aria-label="FDI 牙位图谱">
    ${row(UPPER_RIGHT)}${row(UPPER_LEFT)}
    ${row(LOWER_RIGHT)}${row(LOWER_LEFT)}
  </div>`;
}
