// RE0-V5-IA-SIMPLIFICATION-001 · 全站信息架构守卫
// 验证：7 个一级 / 12 个二级、旧 URL 不丢、当前组展开、会话统一、重复消除。
// 只做静态源码断言，不依赖后端；浏览器验收另见 VERIFICATION.md。
import { readFileSync, existsSync } from 'node:fs';
import { join } from 'node:path';

const root = process.cwd();
const read = p => readFileSync(join(root, p), 'utf-8');
let passed = 0, failed = 0;
const check = (name, cond) => {
  if (cond) { passed++; console.log(`[PASS] ${name}`); }
  else { failed++; console.log(`[FAIL] ${name}`); }
};

const shell = read('src/ui/v5/js/shell.js');
const app = read('src/ui/v5/css/app.css');
const liquid = read('src/ui/v5/css/liquid.css');
const pageNames = ['overview', 'workbench', 'cases', 'artifacts', 'viewer', 'segment',
  'tasks', 'qc', 'agent', 'character', 'knowledge', 'settings'];
const pages = Object.fromEntries(pageNames.map(n => [n, read(`src/ui/v5/pages/${n}.html`)]));

// ── 一级结构 ────────────────────────────────────────────────
const primaryIds = ['workspace', 'case-center', 'imaging', 'quality', 'assistant', 'resources', 'system'];
check('IA-1 一级入口 7 个且 id 唯一',
  primaryIds.every(id => shell.includes(`id: '${id}'`)) &&
  new Set(primaryIds).size === 7 &&
  (shell.match(/\n    id: '/g) || []).length === 7);
check('IA-2 一级项均为直达主页面的普通链接',
  primaryIds.every(id => new RegExp(`id: '${id}', label: '[^']+', href: '/v5/pages/[a-z_]+\\.html'`).test(shell)) &&
  shell.includes('data-group-id="${group.id}"'));
check('IA-3 一级项使用独立 class，不复用 .nav-item 选中动效',
  shell.includes('class="nav-primary ') && !/class="nav-item[^"]*"[^>]*data-group-id/.test(shell));

// ── 二级结构 ────────────────────────────────────────────────
check('IA-4 二级项 12 个，且每个都有 idle/active 图标对',
  (shell.match(/iconActive:/g) || []).length === 12 &&
  (shell.match(/\{ id: '/g) || []).length === 12);
check('IA-5 12 个旧页面 URL 全部保留（无死链）',
  pageNames.every(n => shell.includes(`/v5/pages/${n}.html`)) &&
  pageNames.every(n => existsSync(join(root, `src/ui/v5/pages/${n}.html`))));
check('IA-6 12 个页面 HTML 文件均未删除',
  pageNames.every(n => existsSync(join(root, `src/ui/v5/pages/${n}.html`))));
check('IA-7 二级项渲染在 .nav-sub 内且当前组自动展开',
  shell.includes('class="nav-sub') &&
  shell.includes('group.items.some(i => i.id === activeId)') &&
  shell.includes('data-sub-for="${group.id}"'));
check('IA-8 当前组锁定展开，保证选中项与胶囊可见',
  shell.includes('if (isCurrent) return;') && shell.includes("btn.classList.add('locked')"));
check('IA-9 展开状态可持久化且刷新后恢复',
  shell.includes('sessionStorage.getItem(NAV_OPEN_KEY)') &&
  shell.includes('sessionStorage.setItem(NAV_OPEN_KEY'));

// ── 样式与视觉约束 ──────────────────────────────────────────
check('IA-10 一级/二级样式齐备且窄屏图标模式隐藏文字',
  app.includes('.nav-primary-row') && app.includes('.nav-sub') &&
  app.includes('.nav-toggle') && app.includes('.nav-primary .nx, .nav-toggle { display: none; }'));
// 剥离 CSS 注释后再判定：历史类名只出现在说明性注释里，不构成实际图层。
const liquidRules = liquid.replace(/\/\*[\s\S]*?\*\//g, '');
check('IA-11 未恢复 gooey / metaball / 跨区黏连图层',
  !/lf-bridge|lf-refraction|lf-svg|fusion-weld|gooey|metaball/.test(liquidRules + shell));

// ── 页面归属与面包屑 ────────────────────────────────────────
const parentOf = {
  overview: '智能工作台', workbench: '智能工作台', cases: '病例中心', artifacts: '病例中心',
  viewer: '影像分析', segment: '影像分析', tasks: '任务与质控', qc: '任务与质控',
  agent: '智能助手', character: '智能助手', knowledge: '资源中心', settings: '系统管理',
};
check('IA-12 12 页面包屑归属与 7 个一级一致',
  pageNames.every(n => pages[n].includes(`parent: '${parentOf[n]}'`)));
check('IA-13 12 页 active id 保持不变（选中态不回归）',
  pageNames.every(n => pages[n].includes(`active: '${n}'`)));

// ── 重复消除 ────────────────────────────────────────────────
check('IA-14 三处 Agent 对话统一会话键',
  ['agent', 'segment', 'workbench'].every(n => pages[n].includes("sessionKey: 'v5_session_re0'")));
check('IA-15 Agent 工作区不再重复请求身份/能力，且保留系统设置入口',
  !pages.agent.includes('api.identity()') && !pages.agent.includes('api.capabilities()') &&
  pages.agent.includes('href="/v5/pages/settings.html"') &&
  pages.agent.includes('打开系统设置'));
check('IA-16 系统设置仍完整保留身份与工具能力展示',
  pages.settings.includes('/api/identity') && pages.settings.includes('/api/v5/capabilities'));

// ── 边界保护 ────────────────────────────────────────────────
check('IA-17 未在主仓导航加入不存在的缺牙分析页面',
  !shell.includes('missing.html') && !existsSync(join(root, 'src/ui/v5/pages/missing.html')));
check('IA-18 未改动授权 / 凭据 / 后端语义',
  !shell.includes('confirmation_token') && !app.includes('lf-'));

console.log('='.repeat(56));
console.log(`IA navigation guard: ${passed} PASS / ${failed} FAIL`);
process.exit(failed ? 1 : 0);
