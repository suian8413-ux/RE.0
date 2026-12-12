// RE0-V5-MOTION-003 静态守卫
// 运行：node tests/test_v5_motion.mjs
// 目的：把全站动效系统、Morphicons 交互、reduced-motion 与真实状态约束
// 固化进回归，防止后续改动把动效层整体删除或退化为静态 UI。
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const read = rel => readFileSync(join(root, rel), 'utf-8');
const tokens = read('src/ui/v5/css/tokens.css');
const components = read('src/ui/v5/css/components.css');
const app = read('src/ui/v5/css/app.css');
const ui = read('src/ui/v5/js/ui.js');
const shell = read('src/ui/v5/js/shell.js');
const morph = read('src/ui/v5/js/morphicon.js');
const charts = read('src/ui/v5/js/charts.js');
const agentConsole = read('src/ui/v5/js/agent_console.js');
const characterPage = read('src/ui/v5/js/character_page.js');
const characterWidget = read('src/ui/v5/js/character_widget.js');
const indexPage = read('src/ui/v5/index.html');
const segment = read('src/ui/v5/pages/segment.html');
const refitPages = [
  'src/ui/v5/pages/cases.html',
  'src/ui/v5/pages/settings.html',
  'src/ui/v5/pages/tasks.html',
  'src/ui/v5/pages/artifacts.html',
  'src/ui/v5/pages/qc.html',
  'src/ui/v5/pages/viewer.html',
  'src/ui/v5/pages/workbench.html',
  'src/ui/v5/pages/segment.html',
].map(read);

let passed = 0;
let failed = 0;
function check(name, cond, detail = '') {
  if (cond) { passed++; console.log(`[PASS] ${name}`); }
  else { failed++; console.log(`[FAIL] ${name}${detail ? ' — ' + detail : ''}`); }
}

check('M1 动效 token（时长/缓动）', /--dur-4:\s*420ms/.test(tokens) && /--ease-spring:/.test(tokens));
check('M2 核心关键帧', /@keyframes mRise/.test(components) && /@keyframes mPop/.test(components) && /@keyframes mPulseRing/.test(components));
check('M3 页面进入动画', /\.page > \*\s*\{\s*animation:\s*mRise/.test(app));
check('M4 极光背景与隐藏暂停', /@keyframes ovAurora/.test(app) && /html\.is-hidden \*/.test(components));
check('M5 导航 hover/激活动效', /\.nav-item:hover \.ni \.ico/.test(app) && /@keyframes navFlow/.test(app));
check('M6 按钮悬停/按压/高光', /\.btn:active:not\(:disabled\)/.test(components) && /@keyframes mSheen/.test(components));
check('M7 卡片悬停与统计环响应', /\.stat:hover \.stat-ring/.test(components) && /\.file-card:hover/.test(components));
check('M8 Toast 计时条与 Modal 关闭动画', /@keyframes mToastBar/.test(components) && /modal-mask\.closing/.test(components));
check('M9 运行态徽标呼吸', /\.b-running \.dot\s*\{\s*animation:\s*mBreathe/.test(components));
check('M10 图表线条绘制与 Tooltip 入场', /class="c-line"/.test(charts) && /tip\.classList\.add\('on'\)/.test(charts));
check('M11 数字滚动与 reduced-motion 直出', /export function initNumberTicker/.test(ui) && /if \(prefersReducedMotion\(\) \|\| typeof MutationObserver/.test(ui));
check('M12 页面过渡/滚动顶栏/隐藏暂停', /dataset\.leaving/.test(shell) && /visibilitychange/.test(shell) && /initNumberTicker\(document\)/.test(shell));
check('M13 Agent 思考指示与发送 Morphicons', /ac-thinking/.test(agentConsole) && /morphTo\(sendSlot\(\), 'sparkle'\)/.test(agentConsole) && /\.ac-thinking/.test(app));
check('M14 上传 Morphicons 与拖拽反馈', /morphMarkup\('upload'/.test(segment) && /\.dropzone\.drag \.dz-icon/.test(app));
check('M15 八个刷新入口接入 bindRefreshMorph', refitPages.every(src => /bindRefreshMorph\(/.test(src)));
check('M16 全局 reduced-motion 降级', /@media \(prefers-reduced-motion: reduce\)/.test(components) && /animation-delay:\s*0ms !important/.test(components) && /body\.app-bg::before\s*\{\s*animation:\s*none/.test(app));
check('M17 三维视口扫描层与工具栏按压', /@keyframes vpScan/.test(app) && /\.img-btn:active/.test(app));
check('M18 Character 标签/角色形态动效', /\.cw-panel\.active/.test(app) && /classList\.add\('pop'\)/.test(characterPage) && /classList\.add\('pop'\)/.test(characterWidget));
check('M19 动效绑定真实异步动作', /await run\(event\)/.test(morph) && !/setInterval/.test(morph));
check('M20 入口页进入动画与隐藏暂停', /animation:mPop/.test(indexPage) && /visibilitychange/.test(indexPage));
check('M21 刷新完成态回到 idle', /morphTo\(slot, idle\);\s*\}, 1500\)/.test(morph) && /idle = 'refresh-cw'/.test(morph));

console.log('\n============================================================');
console.log(`passed: ${passed}  failed: ${failed}  total: ${passed + failed}`);
console.log('============================================================');
process.exit(failed ? 1 : 0);
