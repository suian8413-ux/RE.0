// RE0-DYNAMIC-ISLAND-001 守卫测试：岛组件/适配层/生命周期/边界契约（静态结构断言）
import { readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
let pass = 0, fail = 0;
function check(name, ok) {
  if (ok) { pass++; console.log(`[PASS] ${name}`); }
  else { fail++; console.log(`[FAIL] ${name}`); }
}

const island = readFileSync(join(root, 'src/ui/v5/js/agent_island.js'), 'utf-8');
const icss = readFileSync(join(root, 'src/ui/v5/css/island.css'), 'utf-8');
const shell = readFileSync(join(root, 'src/ui/v5/js/shell.js'), 'utf-8');

// ---- 架构契约 ----
check('DI-1 岛模块存在且单实例守卫', island.length > 0 && /window\.__re0Island/.test(island));
check('DI-2 shell 最小接线（import + mountAgentIsland）',
  shell.includes("from './agent_island.js'") && /mountAgentIsland\(\)/.test(shell));
check('DI-3 复用共享轮询（不得另起 poller）',
  /subscribeCharacter/.test(island) &&
  !/setInterval\(|setTimeout\(poll/.test(island));
check('DI-4 状态适配为纯函数（mapCharacterToIsland）', /export function mapCharacterToIsland/.test(island));

// ---- 状态映射契约（真实词表） ----
check('DI-5 映射覆盖 CharacterState 真实词表',
  /'THINKING'/.test(island) && /'PLANNING'/.test(island) && /'EXECUTING'/.test(island) &&
  /'WAITING_CONFIRMATION'/.test(island) && /'COMPLETED'/.test(island) &&
  /'ERROR'/.test(island) && /'WARNING'/.test(island) && /'OFFLINE'/.test(island));
check('DI-6 phase_hint 规划期区分（G2 语义）', /phase_hint/.test(island) && /planning/.test(island));
check('DI-7 事件流按 event_id 去重', /event_id/.test(island) && /seen/.test(island));

// ---- 安全与真实性契约 ----
check('DI-8 不伪造进度（无百分比/假进度条）',
  !/percent|progressBar|fake.*progress/i.test(island));
check('DI-9 不显示/不记录授权 token',
  !/confirmation_token|grant.*token/i.test(island) || /不显示/.test(island) === false && !/token/.test(island));
check('DI-10 岛不修改后端/无写操作（仅 GET 轮询 + 页面跳转）',
  !/fetch\(|XMLHttpRequest|POST/.test(island));
check('DI-11 不触碰 Character 代码（零 import）', !/character_widget|char_dock/.test(island));

// ---- 生命周期契约 ----
check('DI-12 destroy() 完整回收（解订/监听/定时/节点）',
  /destroy\(\)/.test(island) && /unsub\(\)/.test(island) &&
  /removeEventListener/.test(island) && /root\.remove\(\)/.test(island));
check('DI-13 document.hidden 暂停完成回跳定时', /document\.hidden/.test(island));
check('DI-14 回退开关（localStorage re0.island.off）', /re0\.island\.off/.test(island));

// ---- 样式契约 ----
check('DI-15 三态尺寸形变（紧凑/展开 + 状态边框色）',
  /\.agent-island\[data-st="expand"\]/.test(icss) && /height: 196px/.test(icss) &&
  /\.agent-island\[data-st="confirm"\]/.test(icss));
check('DI-16 reduced-motion 降级', /prefers-reduced-motion: reduce/.test(icss));
check('DI-17 ARIA（role=status + aria-live=polite + 键盘可达）',
  /setAttribute\('role', 'status'\)/.test(island) && /aria-live/.test(island) && /tabindex/.test(island));
check('DI-18 viewer/workbench 页 blur 减免（性能预算）', /data-page="viewer"/.test(icss));
check('DI-19 窄屏独立行降级', /max-width: 760px/.test(icss));
check('DI-20 CSS 单点注入（不改页面 head）', /link\[data-island-css\]/.test(island) || /data-island-css/.test(island));

// ---- 共享轮询契约回归（Phase 6 浏览器联调实证）----
// character_client 共享轮询在每次成功后会以 (null, null) 复调订阅者清障、
// 失败时以 (null, err) 复调；岛 onData 若无守卫会把空载荷映射成 OFFLINE，
// 每次成功更新都被覆盖成「Agent 离线」（dock 正常而岛异常的根因）。
check('DI-21 onData 空载荷/错误双参守卫（清障复调不得覆盖真实状态）',
  /const onData = \(data, err\) =>/.test(island) &&
  /if \(err\) \{/.test(island) &&
  /if \(!data \|\| !data\.snapshot\) return;/.test(island) &&
  !/subscribeCharacter\(onData,\s*\(\) =>/.test(island));

console.log(`\nDynamic Island guard: ${pass} PASS / ${fail} FAIL`);
if (fail > 0) process.exit(1);
