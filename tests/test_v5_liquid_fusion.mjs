// RE0-V5-LIQUID-FUSION-002 静态守卫
// 运行：node tests/test_v5_liquid_fusion.mjs
// 目的：把液态融合外壳、玻璃材质、Morphicons 导航联动、13 页接入与
// reduced-motion / 医疗内容清晰度约束固化进回归。
import { readFileSync, existsSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const read = rel => readFileSync(join(root, rel), 'utf-8');
const tokens = read('src/ui/v5/css/tokens.css');
const liquid = read('src/ui/v5/css/liquid.css');
const shell = read('src/ui/v5/js/shell.js');
const icons = read('src/ui/v5/js/icons.js');
const index = read('src/ui/v5/index.html');
const pageFiles = readdirSync(join(root, 'src/ui/v5/pages')).filter(f => f.endsWith('.html'));
const pages = Object.fromEntries(pageFiles.map(f => [f, read(`src/ui/v5/pages/${f}`)]));
// 剥离 CSS 注释后再判定：历史类名只出现在说明性注释里，不构成实际图层。
const liquidRules = liquid.replace(/\/\*[\s\S]*?\*\//g, '');

let passed = 0;
let failed = 0;
function check(name, cond, detail = '') {
  if (cond) { passed++; console.log(`[PASS] ${name}`); }
  else { failed++; console.log(`[FAIL] ${name}${detail ? ' — ' + detail : ''}`); }
}

check('L1 Liquid Fusion token（外壳/玻璃/导航时长）',
  /--shell-inset:\s*12px/.test(tokens) && /--fusion-radius:\s*30px/.test(tokens) &&
  /--glass-blur-strong:\s*blur\(40px\)/.test(tokens) && /--dur-nav:\s*460ms/.test(tokens) &&
  /--ease-liquid:/.test(tokens));
check('L2 选中胶囊存在且未恢复跨区连接图层（SEPARATE-SHELL-004）',
  /\.fusion-pill\s*\{/.test(liquid) &&
  !/\.fusion-neck|\.fusion-weld|\.fusion-seam|fn-orb/.test(liquidRules));
check('L3 可感知玻璃：导航/顶栏/弹窗/Toast/浮层均使用 backdrop-filter',
  /\.rail\s*\{[\s\S]*?backdrop-filter:\s*var\(--glass-blur-strong\)/.test(liquid) &&
  /\.topbar\s*\{[\s\S]*?backdrop-filter:\s*blur\(24px\)/.test(liquid) &&
  /\.modal\s*\{[\s\S]*?backdrop-filter:\s*var\(--glass-blur-strong\)/.test(liquid) &&
  /\.toast\s*\{[\s\S]*?backdrop-filter:\s*blur\(24px\)/.test(liquid));
check('L4 导航与内容为两块独立玻璃卡片（边界清晰、无跨界伪元素）',
  /\.main\s*\{[\s\S]*?margin-left:\s*calc\(var\(--rail-w\)/.test(liquid) &&
  !/\.main::before\s*\{/.test(liquidRules) &&
  /border-radius:\s*30px/.test(liquid));
check('L5 选中胶囊由弹簧控制器经 transform 迁移（rAF 稳定即停帧）',
  /class Spring/.test(read('src/ui/v5/js/liquid_nav.js')) &&
  /setActive\(item,\s*\{ instant/.test(read('src/ui/v5/js/liquid_nav.js')) &&
  /this\.raf = 0/.test(read('src/ui/v5/js/liquid_nav.js')) &&
  /\.fusion-pill\s*\{/.test(liquid));
// V6（2026-12-10）：影像分析下新增「病例全链路」入口，二级导航 11→12。
check('L6 导航 12 项均有 idle/active 图标对与独立强调色',
  (shell.match(/iconActive:/g) || []).length === 12 &&
  (shell.match(/data-nav-a=/g) || []).length === 1 &&
  /morphMarkup\(item\.id === activeId \? item\.iconActive : item\.icon/.test(shell));
check('L7 点击即反馈：Morphicons 形变 + 旧项回退 + SPA 即时导航（无阻塞延迟窗口）',
  /morphTo\(nextSlot,\s*next\.dataset\.activeIcon\)/.test(shell) &&
  /morphTo\(prevSlot,\s*prev\.dataset\.idleIcon\)/.test(shell) &&
  /routeNavigate\(url\.href/.test(shell) &&
  !/setTimeout\(\(\) => \{ location\.href = url\.href/.test(shell));
check('L8 快速连点与浏览器前进/后退状态正确',
  /a\.classList\.contains\('nav-item'\)/.test(shell) &&
  /pageshow/.test(shell) && /syncNavToPage\(\)/.test(shell) &&
  /function syncNavToPage/.test(shell) &&
  /popstate/.test(read('src/ui/v5/js/router.js')));
check('L9 15 个页面全部接入 liquid.css',
  pageFiles.every(f => /\/v5\/css\/liquid\.css/.test(pages[f])) &&
  /\/v5\/css\/liquid\.css/.test(index));
check('L10 入口页 12 个业务入口 + 纯 CSS 玻璃示意 + 不伪造数据',
  (index.match(/class="entry-item /g) || []).length === 12 &&
  /entry-visual/.test(index) && /ev-panel/.test(index) &&
  !/setInterval\(/.test(index));
check('L11 舒展布局：页面/卡片/统计/面板内边距显著增加',
  /\.page\s*\{\s*padding:\s*30px 34px 60px/.test(liquid) &&
  /\.stat\s*\{[\s\S]*?min-height:\s*172px/.test(liquid) &&
  /\.panel-body\s*\{\s*padding:\s*20px/.test(liquid));
check('L12 关键医学内容不被玻璃模糊干扰（图表/视口/统计卡不加 blur）',
  !/\.chart-card[^{]*\{[^}]*backdrop-filter/.test(liquid) &&
  !/\.viewer-stage[^{]*\{[^}]*backdrop-filter/.test(liquid) &&
  !/\.stat[^{]*\{[^}]*backdrop-filter/.test(liquid));
check('L13 语义色：等待确认/QC 通过率按真实状态着色',
  /ovWaitingCard/.test(read('src/ui/v5/pages/overview.html')) &&
  /ovQcCard/.test(read('src/ui/v5/pages/overview.html')) &&
  /setTint\('ovQcCard'/.test(read('src/ui/v5/pages/overview.html')) &&
  /tint-danger/.test(liquid));
check('L14 空状态：QC / 产物无病例时不再永久 loading',
  /暂无可质检病例/.test(read('src/ui/v5/pages/qc.html')) &&
  /暂无病例产物/.test(read('src/ui/v5/pages/artifacts.html')));
check('L15 13 页响应式：900 / 720 / 480 断点与无横向溢出保护',
  /@media \(max-width: 900px\)/.test(liquid) && /@media \(max-width: 720px\)/.test(liquid) &&
  /@media \(max-width: 480px\)/.test(liquid) &&
  /\.rail-version\s*\{\s*display:\s*none/.test(liquid));
check('L16 reduced-motion：关闭位移/模糊过渡但保留即时状态',
  /@media \(prefers-reduced-motion: reduce\)/.test(liquid) &&
  /html\[data-leaving="1"\] \.main\s*\{\s*opacity:\s*1;\s*transform:\s*none;\s*filter:\s*none/.test(liquid) &&
  /\.fusion-pill\s*\{\s*transition:\s*none !important/.test(liquid));
check('L17 页面隐藏时暂停非必要运动（is-hidden 联动 + 导航胶囊暂停）',
  /html\.is-hidden/.test(read('src/ui/v5/css/app.css')) &&
  /visibilitychange/.test(shell) &&
  /pause\(\)/.test(read('src/ui/v5/js/liquid_nav.js')));
check('L18 医疗/Agent 密集页隐藏桌宠悬浮，避免遮挡',
  ['workbench.html', 'viewer.html', 'segment.html', 'character.html', 'overview.html'].every(f => /showWidget:\s*false/.test(pages[f])));
check('L19 未新增第二套动效系统（复用 ease/dur token，无新 rAF 动画循环）',
  /var\(--ease-liquid\)/.test(liquid) && !/requestAnimationFrame\(function loop/.test(liquid));
check('L20 导航图标数据完整（12 组 idle/active 均在本地 Lucide 数据中）',
  ['layout-grid', 'layout-dashboard', 'layout-panel-left', 'layout-panel-top', 'folder', 'folder-open',
    'box', 'scan', 'bot', 'sparkles', 'sparkle', 'scan-line', 'list-checks', 'clipboard-check',
    'shield', 'shield-check', 'folder-archive', 'package-check', 'book-open', 'book-marked',
    'settings', 'sliders-horizontal', 'smile', 'smile-plus'].every(n => icons.includes(`"${n}":`)));

console.log('\n============================================================');
console.log(`passed: ${passed}  failed: ${failed}  total: ${passed + failed}`);
console.log('============================================================');
process.exit(failed ? 1 : 0);
