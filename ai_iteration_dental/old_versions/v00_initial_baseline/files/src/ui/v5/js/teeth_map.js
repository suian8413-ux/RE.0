/**
 * 牙位图谱状态计算（纯函数，无 DOM 依赖，可由 Node 直接单测）。
 *
 * V5 M1 修复要点：旧版 renderTeeth() 无条件把 14 个牙位标成 t-detected
 * （16 格中另有 2 个空格；旧代码的 [18,28,38,48] 分支为死代码），
 * 与真实病例/产物无关，属于「把示意数据伪装成已检出」。
 * 本模块规定：没有真实数据时一律 empty，绝不出现 detected。
 *
 * M4-C 修复：原网格只有上颌 11-27，**下颌病例的 14 颗牙一个都显示不出来**
 * （真实样本多为下颌）。现改为上下颌各 16 格。同时新增 jaw 参数：不属于
 * 本例颌位的牙位标 empty（「本例未分析」），而不是 undetected（「未检出」）
 * ——两者的医学含义完全不同，不能混为一谈。
 *
 * 状态词：
 *   hidden      占位空格（无牙位）
 *   unsupported V4 医学规则：18/28/38/48 智齿不在 14 类支持范围
 *   empty       无病例数据 / 本例未分析该颌 —— 中性空态，不代表检出
 *   detected    仅当后端真实产物清单中确有该 FDI 编号
 *   undetected  该颌已被分析，但该编号未检出
 */

// 上颌 11-18 / 21-28 + 下颌 31-38 / 41-48，各 16 格（8 列 × 2 行）。
// 第三磨牙（18/28/38/48）保留格子并标 unsupported：V4 医学规则不支持智齿，
// 让它们显示成「不支持」比直接不画更诚实——不画会让人以为该牙位不存在。
export const FDI_GRID = [
  11, 12, 13, 14, 15, 16, 17, 18, 21, 22, 23, 24, 25, 26, 27, 28,
  31, 32, 33, 34, 35, 36, 37, 38, 41, 42, 43, 44, 45, 46, 47, 48,
];

export const UNSUPPORTED_FDI = Object.freeze([18, 28, 38, 48]);

/** FDI → 颌位。11-27 上颌，31-47 下颌。 */
export function fdiArch(fdi) {
  return (fdi >= 11 && fdi <= 27) ? 'upper' : 'lower';
}

/**
 * @param {Set<number>|number[]|null} detectedFdi 后端真实产物中的 FDI 编号；null 表示无数据
 * @param {string|null} jaw 本例颌位（lower/upper/unknown）；null 表示未知
 * @returns {Array<{fdi: number|string, state: string, label: string, title: string}>}
 */
export function toothCells(detectedFdi = null, jaw = null) {
  const hasData = detectedFdi !== null && detectedFdi !== undefined;
  const detected = hasData
    ? (detectedFdi instanceof Set ? detectedFdi : new Set(detectedFdi))
    : null;
  const scoped = jaw === 'lower' || jaw === 'upper' ? jaw : null;

  return FDI_GRID.map((fdi) => {
    if (fdi === '') {
      return { fdi: '', state: 'hidden', label: '', title: '' };
    }
    if (UNSUPPORTED_FDI.includes(fdi)) {
      return { fdi, state: 'unsupported', label: String(fdi), title: `FDI ${fdi} · 不在支持范围（智齿）` };
    }
    if (!hasData) {
      return { fdi, state: 'empty', label: String(fdi), title: `FDI ${fdi} · 无病例数据，未检出` };
    }
    if (scoped && fdiArch(fdi) !== scoped) {
      return {
        fdi, state: 'empty', label: String(fdi),
        title: `FDI ${fdi} · 本例为${scoped === 'lower' ? '下' : '上'}颌，该牙位未分析`,
      };
    }
    if (detected.has(fdi)) {
      return { fdi, state: 'detected', label: String(fdi), title: `FDI ${fdi} · 已检出（真实产物）` };
    }
    return { fdi, state: 'undetected', label: String(fdi), title: `FDI ${fdi} · 未检出` };
  });
}

/** 全部合法状态，保证 countByState 返回确定性字典（缺失状态为 0 而非 undefined）。 */
export const TOOTH_STATES = Object.freeze(['hidden', 'unsupported', 'empty', 'detected', 'undetected']);

/** 供验收断言：任何空态调用都不得产生 detected。 */
export function countByState(cells) {
  const acc = Object.fromEntries(TOOTH_STATES.map(s => [s, 0]));
  cells.forEach(c => {
    if (!(c.state in acc)) throw new Error(`未知牙位状态：${c.state}`);
    acc[c.state] += 1;
  });
  return acc;
}
