/**
 * M1 步骤 2 单元测试：牙位图谱空态与真实数据驱动。
 * 运行：node docs/migration/v4_to_v5/m1_evidence/test_teeth_map.mjs
 * 纯 Node ESM，无浏览器、无 DOM、无外部依赖。
 */
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';
import { toothCells, countByState, FDI_GRID, UNSUPPORTED_FDI } from '../../../../src/ui/v5/js/teeth_map.js';

const here = dirname(fileURLToPath(import.meta.url));
const workbench = resolve(here, '../../../../src/ui/v5/pages/workbench.html');
const html = readFileSync(workbench, 'utf8');

let pass = 0;
const failures = [];
function t(name, fn) {
  try { fn(); pass++; console.log(`PASS ${name}`); }
  catch (e) { failures.push(`${name}: ${e.message}`); console.log(`FAIL ${name}: ${e.message}`); }
}

t('T1 空态不产生任何 detected', () => {
  const s = countByState(toothCells(null));
  assert.equal(s.detected, 0, `detected=${s.detected}`);
});
t('T2 空态为 14 个 empty + 2 个 hidden', () => {
  const s = countByState(toothCells(null));
  assert.equal(s.empty, 14);
  assert.equal(s.hidden, 2);
});
t('T3 未传参数（页面默认调用）同样为空态', () => {
  assert.equal(countByState(toothCells()).detected, 0);
});
t('T4 真实数据只把命中的 FDI 标 detected', () => {
  const s = countByState(toothCells([11, 21]));
  assert.equal(s.detected, 2);
  assert.equal(s.undetected, 12);
  assert.equal(s.empty, 0);
});
t('T5 Set 输入等价', () => {
  assert.equal(countByState(toothCells(new Set([11, 21]))).detected, 2);
});
t('T6 空数组表示「有病例但零产物」，不是空态', () => {
  const s = countByState(toothCells([]));
  assert.equal(s.undetected, 14);
  assert.equal(s.empty, 0);
  assert.equal(s.detected, 0);
});
t('T7 医学规则优先：不支持编号不得被标为检出', () => {
  const cells = toothCells([18, 28, 38, 48, 11]);
  // 当前 16 格网格不含智齿位，故 grid 内不应出现任何 detected 的智齿
  assert.equal(cells.filter(c => UNSUPPORTED_FDI.includes(c.fdi) && c.state === 'detected').length, 0);
  assert.equal(cells.find(c => c.fdi === 11).state, 'detected');
});
t('T8 每个格子都有明确 state 与 title（空态可解释）', () => {
  toothCells(null).forEach(c => {
    assert.ok(c.state, 'state 缺失');
    if (c.state !== 'hidden') assert.ok(c.title.includes('未检出') || c.title.includes('无病例'), c.title);
  });
});
t('T9 HTML 中不再存在无条件 t-detected 赋值', () => {
  assert.equal(html.includes("d.className = 'tooth t-detected'"), false);
});
t('T10 HTML 默认调用空态 renderTeeth()', () => {
  assert.match(html, /^renderTeeth\(\);$/m);
});
t('T11 HTML 引入纯函数模块而非内联硬编码', () => {
  assert.match(html, /import \{ toothCells, countByState \} from '\/v5\/js\/teeth_map\.js'/);
});
t('T12 网格结构与 V4 一致的 16 格', () => {
  assert.equal(FDI_GRID.length, 16);
  assert.equal(FDI_GRID.filter(x => x !== '').length, 14);
});

// 事实核查（旧审计文档的一处表述修正）
const legacyUnreachable = FDI_GRID.filter(x => UNSUPPORTED_FDI.includes(x)).length;
console.log(`\nFACT 旧版 16 格网格中智齿位数量 = ${legacyUnreachable}（即旧代码 [18,28,38,48] 分支为死代码，实际 14 格全部 t-detected）`);
console.log(`\nRESULT pass=${pass} fail=${failures.length}`);
if (failures.length) { failures.forEach(f => console.log(`FAILURE ${f}`)); process.exit(1); }
