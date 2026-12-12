/**
 * P7 静态守卫：防伪造实时进度与防伪造 CAD 几何。
 * 运行：node tests/test_p7_guards.mjs
 */
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const read = rel => readFileSync(join(root, rel), 'utf-8');
let pass = 0, fail = 0;
function t(name, fn) {
  try { fn(); pass++; console.log(`[PASS] ${name}`); }
  catch (e) { fail++; console.log(`[FAIL] ${name} — ${e.message}`); }
}

const missing = read('src/ui/v5/js/missing_feature.js');
const chart3d = read('src/ui/v5/js/dental_3d.js');
const panel = read('src/ui/v5/js/dental_3d_panel.js');
const pipeline = read('src/missing/pipeline.py');
const api = read('src/server/missing_api.py');

t('G1 缺牙前端使用真实异步任务端点', () => {
  assert.ok(missing.includes('missingAnalyzeAsync'));
  assert.ok(missing.includes('eventSource('));
  assert.ok(missing.includes('lastEventId'));       // 事件水位去重
  assert.ok(missing.includes('pollTaskSnapshot'));  // 断线降级
});

t('G2 未使用百分比/随机数伪造进度', () => {
  assert.ok(!/\bpercent\b|progress\s*=\s*Math\.random|Math\.random\(\)\s*\*\s*100/i.test(missing));
  assert.ok(!/setInterval\([^)]*progress/i.test(missing));
});

t('G3 算法阶段埋点只在真实边界，且不逐牙播报', () => {
  for (const phase of ['prepare_slots', 'slot_matching', 'arch_curve', 'bone_evidence',
                       'scan_coverage', 'impacted_offset', 'evidence_fusion', 'decision_report']) {
    assert.ok(pipeline.includes(`"${phase}"`) || pipeline.includes(`'${phase}'`), phase);
  }
  assert.ok(pipeline.includes('emit: PhaseEmit | None = None'));
});

t('G4 异步端点真实 task_id + RUNNING 状态', () => {
  assert.ok(api.includes('/api/missing/analyze-async'));
  assert.ok(api.includes('status="RUNNING"'));
  assert.ok(api.includes('_RUNNING_ANALYSES'));
});

t('G5 三维视图只加载真实模型，不生成修复体几何', () => {
  assert.ok(chart3d.includes('/api/v5/samples/'));
  assert.ok(chart3d.includes('OBJLoader') && chart3d.includes('STLLoader'));
  assert.ok(chart3d.includes('geometryGenerated: false'));
  assert.ok(!/trimesh\.boolean|\bCSG\b|booleanUnion|difference\(/i.test(chart3d));
});

t('G6 无空间估计不放置缺牙三维标记', () => {
  assert.ok(chart3d.includes('无空间估计'));
  assert.ok(chart3d.includes('插值位置'));
  assert.ok(/if \(!Array\.isArray\(c\).*continue/s.test(chart3d));
});

t('G7 双视图同步视角且方案预览明确 L1/非 CAD', () => {
  assert.ok(chart3d.includes('syncWith('));
  assert.ok(panel.includes('方案示意预览 · L1'));
  assert.ok(panel.includes('非 CAD 修复体'));
});

console.log(`\n[SUMMARY] ${pass}/${pass + fail} PASS`);
process.exit(fail ? 1 : 0);
