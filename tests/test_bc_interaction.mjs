// RE0-BC-INTERACTION-IMPLEMENTATION-001 守卫测试
// 断言 B（玻璃光斑/统一状态）与 C（轻磁吸/生命周期）的实现契约。
// 只做静态结构断言（不启动浏览器）；行为级验收由真实浏览器测试覆盖。
import { readFileSync, existsSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
let pass = 0, fail = 0;
function check(name, ok) {
  if (ok) { pass++; console.log(`[PASS] ${name}`); }
  else { fail++; console.log(`[FAIL] ${name}`); }
}

const railFx = existsSync(join(root, 'src/ui/v5/js/rail_fx.js'))
  ? readFileSync(join(root, 'src/ui/v5/js/rail_fx.js'), 'utf-8') : '';
const shell = readFileSync(join(root, 'src/ui/v5/js/shell.js'), 'utf-8');
const liquid = readFileSync(join(root, 'src/ui/v5/css/liquid.css'), 'utf-8');
const tokens = readFileSync(join(root, 'src/ui/v5/css/tokens.css'), 'utf-8');

// ---- 模块存在与接线 ----
check('BC-1 rail_fx.js 模块存在', railFx.length > 0);
check('BC-2 shell.js 接线 mountRailFx（import + 调用）',
  shell.includes("from './rail_fx.js'") && shell.includes('mountRailFx({ rail, nav'));

// ---- 生命周期契约（C：动画生命周期管理） ----
check('BC-3 单 RAF 循环（磁吸状态机一个 raf 句柄）',
  /let raf = 0/.test(railFx) && /requestAnimationFrame\(springTick\)/.test(railFx) &&
  !/setInterval/.test(railFx));
check('BC-4 document.hidden 暂停（visibilitychange 取消 RAF + 光斑熄灭）',
  /document\.hidden/.test(railFx) && /visibilitychange/.test(railFx) &&
  /cancelAnimationFrame/.test(railFx));
check('BC-5 prefers-reduced-motion 守卫（挂载即跳过）',
  /reduced/.test(railFx) && /if \(!rail \|\| !nav \|\| reduced\) return null/.test(railFx));
check('BC-6 pointer:fine 守卫（触屏禁用磁吸）',
  /\(pointer: fine\)/.test(railFx) && /matches/.test(railFx));
check('BC-7 destroy() 完整回收（监听器/RAF/状态/光斑节点）',
  /destroy\(\)/.test(railFx) && /removeEventListener/.test(railFx) &&
  /states\.clear\(\)/.test(railFx) && /glare\.remove\(\)/.test(railFx));

// ---- 磁吸参数契约（C：轻量约束 ≤3px） ----
check('BC-8 磁吸上限 3px + 增益 0.15（轻量）',
  /MAG_MAX = 3/.test(railFx) && /MAG_GAIN = 0\.15/.test(railFx));
check('BC-9 弹簧参数与 NavPill 同语言（320/26 snappy）',
  /STIFFNESS = 320/.test(railFx) && /DAMPING = 26/.test(railFx));

// ---- B：光斑与状态样式 ----
check('BC-10 rail-glare 光斑层（--mx/--my 驱动 + 指针穿透）',
  /\.rail-glare/.test(liquid) && /--mx/.test(liquid) && /pointer-events: none/.test(liquid));
check('BC-11 磁吸位移通道 --mag-x/--mag-y（CSS 变量承载，JS 逐帧）',
  /--mag-x/.test(liquid) && /--mag-y/.test(liquid));
check('BC-12 磁吸进行中移除 transform 过渡（防 CSS/JS 打架）',
  /\.nav-item\.magnet-on \{ transition-property: background, color, box-shadow; \}/.test(liquid));
check('BC-13 :focus-visible 统一键盘焦点环',
  /:focus-visible/.test(liquid) && /rgba\(122, 220, 180, \.55\)/.test(liquid));
check('BC-14 面板玻璃描边 hover 高光', /\.panel:hover \{ border-color/.test(liquid));
check('BC-15 弹性悬停统一（卡片族 hover 走 --ease-spring）',
  /\.stat:hover[\s\S]*?--ease-spring/.test(liquid));

// ---- 降级契约 ----
check('BC-16 reduced-motion CSS 兜底（光斑隐藏 + 位移归零）',
  /@media \(prefers-reduced-motion: reduce\) \{[\s\S]*\.rail-glare \{ display: none !important; \}[\s\S]*\.nav-item \{ transform: none !important; \}/.test(liquid));
check('BC-17 现有 motion token 未被破坏（--dur-1~5 / --ease-spring 仍在）',
  tokens.includes('--dur-1') && tokens.includes('--dur-5') &&
  tokens.includes('--ease-spring') && tokens.includes('--ease-liquid'));

// ---- 边界：不得越界（BC-18 随 RE0-DYNAMIC-ISLAND-001 授权更新：灵动岛走
//      正式独立模块 agent_island.js，rail_fx 仍保持纯装饰不含任何岛逻辑） ----
check('BC-18 灵动岛走正式独立模块（rail_fx 内无岛逻辑，shell 经 agent_island.js 接线）',
  existsSync(join(root, 'src/ui/v5/js/agent_island.js')) &&
  !/dynamic-island|agent_island/i.test(railFx));
check('BC-19 rail_fx 不触碰 Agent/业务 API（无 fetch/api 调用）',
  !/fetch\(|api_client|XMLHttpRequest/.test(railFx));

console.log(`\nBC interaction guard: ${pass} PASS / ${fail} FAIL`);
if (fail > 0) process.exit(1);
