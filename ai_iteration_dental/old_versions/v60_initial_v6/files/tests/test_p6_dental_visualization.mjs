/**
 * P6 缺牙/补牙可视化专项：纯函数回归（Node ESM，无浏览器）。
 * 运行：node tests/test_p6_dental_visualization.mjs
 *
 * 重点不是“有没有图”，而是防伪造：无数据不得显示正常；人工覆盖保留 AI 原值；
 * surfaces 自由文本不得凭空生成牙面；后端枚举与前端图例必须同源。
 */
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import {
  MISSING_STATES, RESTORATION_TYPES, NEED_STATES, FDI_UPPER, FDI_LOWER,
  buildCells, renderArchSVG, renderLegend, renderSingleToothSVG, parseSurfaces,
} from '../src/ui/v5/js/dental_chart.js';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const read = rel => readFileSync(join(root, rel), 'utf-8');
let pass = 0, fail = 0;
function t(name, fn) {
  try { fn(); pass++; console.log(`[PASS] ${name}`); }
  catch (e) { fail++; console.log(`[FAIL] ${name} — ${e.message}`); }
}

t('V1 缺牙七态与后端 ToothState 逐字一致', () => {
  const src = read('src/missing/states.py');
  const values = [...src.matchAll(/^\s{4}([A-Z_]+)\s*=\s*"\1"/gm)].map(m => m[1]);
  const expected = ['PRESENT', 'MISSING', 'SUSPECTED_MISSING', 'UNDETERMINED',
                    'OUT_OF_SCAN', 'IMPACTED_OR_UNERUPTED', 'UNSUPPORTED'];
  assert.deepEqual(values, expected);
  assert.deepEqual(MISSING_STATES.map(s => s.key), expected);
});

t('V2 补牙修复体/需求状态与后端枚举逐字一致', () => {
  const src = read('src/restoration/states.py');
  const types = [...src.matchAll(/^\s{4}([A-Z_]+)\s*=\s*"\1"/gm)].map(m => m[1])
    .filter(v => ['NATURAL', 'FILLING', 'CROWN', 'BRIDGE', 'IMPLANT',
                  'INLAY_ONLAY', 'OTHER', 'UNKNOWN'].includes(v));
  assert.deepEqual(RESTORATION_TYPES.map(s => s.key), types);
  assert.deepEqual(NEED_STATES.map(s => s.key),
    ['NONE', 'SUSPECTED_NEED', 'CONFIRMED_NEED', 'TREATED', 'CANNOT_ASSESS']);
});

t('V3 全口 32 牙位，上下颌 FDI 顺序专业且唯一', () => {
  assert.equal(FDI_UPPER.length, 16);
  assert.equal(FDI_LOWER.length, 16);
  assert.deepEqual(FDI_UPPER.slice(0, 8), [18, 17, 16, 15, 14, 13, 12, 11]);
  assert.deepEqual(FDI_LOWER.slice(0, 8), [48, 47, 46, 45, 44, 43, 42, 41]);
  assert.equal(new Set([...FDI_UPPER, ...FDI_LOWER]).size, 32);
});

t('V4 无数据时不能出现 PRESENT/正常色', () => {
  const cells = buildCells({ mode: 'missing' });
  assert.equal(cells.length, 32);
  assert.ok(cells.every(c => c.state === 'NONE'));
  assert.ok(cells.every(c => c.synthetic));
  const svg = renderArchSVG(cells);
  assert.ok(!svg.includes('data-state="PRESENT"'));
});

t('V5 缺牙真实报告绑定 + 人工覆盖时保留 AI 原值', () => {
  const findings = [{ fdi: 36, state: 'MISSING', confidence: 0.75, evidence: [] }];
  const cells = buildCells({ mode: 'missing', findings, jaw: 'lower' });
  const c36 = cells.find(c => c.fdi === 36);
  assert.equal(c36.state, 'MISSING');
  assert.equal(c36.aiState, 'MISSING');
  const reviewed = buildCells({
    mode: 'missing', findings,
    annotations: { 36: { fdi: 36, state: 'SUSPECTED_MISSING', source: 'human' } },
    jaw: 'lower',
  }).find(c => c.fdi === 36);
  assert.equal(reviewed.state, 'SUSPECTED_MISSING');
  assert.equal(reviewed.human, true);
  assert.equal(reviewed.aiState, 'MISSING');
});

t('V6 非本例颌位显示「未分析」，不冒充缺牙', () => {
  const cells = buildCells({ mode: 'missing', findings: [], jaw: 'lower' });
  assert.equal(cells.find(c => c.fdi === 11).state, 'OUT_OF_SCOPE');
  assert.equal(cells.find(c => c.fdi === 36).state, 'NONE');
});

t('V7 补牙无记录就是 NO_RECORD，不得标成 NATURAL', () => {
  const cells = buildCells({ mode: 'restoration', records: {} });
  assert.ok(cells.every(c => c.state === 'NO_RECORD'));
  const svg = renderArchSVG(cells, { mode: 'restoration' });
  assert.ok(!svg.includes('data-state="NATURAL"'));
});

t('V8 需求角标只来自 NeedStatus 五态', () => {
  const cells = buildCells({ mode: 'restoration', records: {
    36: { fdi: 36, restoration_type: 'FILLING', need_status: 'CONFIRMED_NEED', surfaces: '' },
    37: { fdi: 37, restoration_type: 'NATURAL', need_status: 'NONE', surfaces: '' },
  } });
  assert.equal(cells.find(c => c.fdi === 36).marker, '确');
  assert.equal(cells.find(c => c.fdi === 37).marker, '');
});

t('V9 surfaces 自由文本只逐字识别面位，不误读整词', () => {
  assert.deepEqual(parseSurfaces('MO'), ['M', 'O']);
  assert.deepEqual(parseSurfaces('OD'), ['O', 'D']);
  assert.deepEqual(parseSurfaces('B'), ['B']);
  assert.deepEqual(parseSurfaces('unrecorded'), []);
  assert.deepEqual(parseSurfaces('composite'), []);
  assert.deepEqual(parseSurfaces(''), []);
});

t('V10 无 surfaces 数据不画牙面区域', () => {
  const empty = renderSingleToothSVG({ mode: 'restoration', fdi: 36, state: 'FILLING', surfaces: '' });
  assert.equal((empty.match(/<ellipse/g) || []).length, 0);
  assert.ok(empty.includes('未记录面位'));
  const marked = renderSingleToothSVG({ mode: 'restoration', fdi: 36, state: 'FILLING', surfaces: 'MO' });
  assert.equal((marked.match(/<ellipse/g) || []).length, 2);
});

t('V11 图例覆盖全部真实状态，图内声明非 CAD', () => {
  const leg = renderLegend('missing');
  for (const s of MISSING_STATES) assert.ok(leg.includes(s.label), s.key);
  const svg = renderArchSVG(buildCells({ mode: 'restoration' }));
  assert.ok(svg.includes('非 CAD 模型'));
  assert.ok(svg.includes('非临床设计结果'));
});

console.log(`\n[SUMMARY] ${pass}/${pass + fail} PASS`);
process.exit(fail ? 1 : 0);
