// RE0-V5-FRONTEND-PERFORMANCE-ARCHITECTURE-001 · 全站信息架构 + SPA 守卫
// 前身：RE0-V5-IA-SIMPLIFICATION-001（67a4d8d）。本次按任务书目标 IA 更新期望：
//   Character 唯一助手入口（决策 1.1）· 质量与交付统一入口（决策 1.2）· 系统设置吸收知识库（决策 1.3）。
// 同时新增 SPA 架构守卫（路由/清理/别名/缓存策略）。
// 只做静态源码断言，不依赖后端；浏览器验收另见 VERIFICATION 文档。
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
const router = read('src/ui/v5/js/router.js');
const app = read('src/ui/v5/css/app.css');
const liquid = read('src/ui/v5/css/liquid.css');
const serverApi = read('src/server/v5_agent_api.py');
const viewport = read('src/ui/v5/js/viewport.js');
const pageTransition = read('src/ui/v5/js/page_transition.js');
const pageNames = ['overview', 'workbench', 'cases', 'artifacts', 'viewer', 'segment',
  'tasks', 'qc', 'agent', 'character', 'knowledge', 'settings', 'results', 'result'];
const pages = Object.fromEntries(pageNames.map(n => [n, read(`src/ui/v5/pages/${n}.html`)]));
const delivery = read('src/ui/v5/pages/delivery.html');
const resources = read('src/ui/v5/pages/resources.html');
const characterPageJs = read('src/ui/v5/js/character_page.js');

// ── 一级结构（目标 IA：结果包主入口，旧病例与交付整组已从导航收敛）────────
const primaryIds = ['results', 'workspace', 'imaging', 'character', 'resources', 'system'];
check('IA-1 一级入口 6 个且 id 唯一（结果包主入口；病例与交付整组已移除）',
  primaryIds.every(id => shell.includes(`id: '${id}'`)) &&
  new Set(primaryIds).size === 6 &&
  (shell.match(/\n    id: '/g) || []).length === 6);
check('IA-2 一级项均为直达主页面的普通链接',
  primaryIds.every(id => new RegExp(`id: '${id}', label: '[^']+', href: '/v5/pages/[a-z_]+\\.html`).test(shell)) &&
  shell.includes('data-group-id="${group.id}"'));
check('IA-3 一级项使用独立 class，不复用 .nav-item 选中动效',
  shell.includes('class="nav-primary ') && !/class="nav-item[^"]*"[^>]*data-group-id/.test(shell));

// ── 二级结构 ────────────────────────────────────────────────
// V6（2026-12-10）：影像分析下新增「病例全链路」入口（全链路能力唯一 UI 入口），
// 二级项有意从 11 增至 12；其余 IA 约束不变。
check('IA-4 二级项 12 个，且每个都有 idle/active 图标对',
  (shell.match(/iconActive:/g) || []).length === 12 &&
  (shell.match(/\{ id: '/g) || []).length === 12);
// cases/tasks/qc/artifacts 已从导航收敛进结果包，但文件与旧 URL 全部保留兼容
const navKept = ['overview', 'workbench', 'viewer', 'segment', 'character'];
check('IA-5 12 个旧页面文件全部保留（旧 URL 无死链；部分已收敛出导航）',
  pageNames.every(n => existsSync(join(root, `src/ui/v5/pages/${n}.html`))) &&
  navKept.every(n => shell.includes(`/v5/pages/${n}.html`)) &&
  router.includes(`'/v5/pages/agent.html'`) &&
  pages.settings.includes(`/v5/pages/knowledge.html`) &&
  existsSync(join(root, 'src/ui/v5/pages/results.html')) &&
  existsSync(join(root, 'src/ui/v5/pages/result.html')));
check('IA-6 12 个页面 HTML 文件均未删除，新增工作空间页齐备',
  pageNames.every(n => existsSync(join(root, `src/ui/v5/pages/${n}.html`))) &&
  existsSync(join(root, 'src/ui/v5/pages/delivery.html')) &&
  existsSync(join(root, 'src/ui/v5/pages/resources.html')));
check('IA-7 二级项渲染在 .nav-sub 内且当前组自动展开',
  shell.includes('class="nav-sub') &&
  shell.includes('group.items.some(i => i.id === activeId)') &&
  shell.includes('data-sub-for="${group.id}"'));
check('IA-8 当前组锁定展开（路由切换后实时同步锁定态）',
  shell.includes("btn.classList.toggle('locked', isCurrent)") &&
  shell.includes('const nowCurrent = group.items.some(i => i.id === activeNavId)'));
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

// ── 页面归属与面包屑（新一级组）──────────────────────────────
const parentOf = {
  overview: '智能工作台', workbench: '智能工作台', cases: '病例中心',
  viewer: '影像分析', segment: '影像分析', character: 'Character',
  tasks: '质量与交付', qc: '质量与交付', artifacts: '质量与交付',
  knowledge: '系统设置',
};
check('IA-12 页面面包屑归属与新 7 个一级一致',
  Object.entries(parentOf).every(([n, p]) => pages[n].includes(`parent: '${p}'`)));
check('IA-13 页面 active id 保持稳定（选中态不回归）',
  ['overview', 'workbench', 'cases', 'viewer', 'segment', 'character', 'tasks', 'qc', 'artifacts', 'knowledge', 'settings']
    .every(n => pages[n].includes(`active: '${n}'`)));

// ── 产品决策 1.1：Character 唯一助手入口 ────────────────────
check('IA-14 导航不存在独立 Agent 一级/二级入口',
  !shell.includes("label: 'Agent 工作区'") && !shell.includes("label: '智能助手'"));
check('IA-15 Agent 会话键统一（character/segment/workbench 共用 v5_session_re0）',
  characterPageJs.includes("sessionKey: 'v5_session_re0'") &&
  pages.segment.includes("sessionKey: 'v5_session_re0'") &&
  pages.workbench.includes("sessionKey: 'v5_session_re0'"));
check('IA-16 Character 工作空间承载 Agent 能力（对话工作台 + 控制台 + 历史）',
  pages.character.includes('data-tab="chat"') && pages.character.includes('id="agentConsole"') &&
  pages.character.includes('id="historyList"') && characterPageJs.includes('createAgentConsole'));
check('IA-17 旧 agent.html 为兼容跳转（不建第二套对话界面）',
  pages.agent.includes('location.replace') && pages.agent.includes('character.html') &&
  !pages.agent.includes('createAgentConsole'));
check('IA-18 路由别名归并旧 Agent URL（SPA 内不整页跳转）',
  router.includes("'/v5/pages/agent.html'") && router.includes("to: '/v5/pages/character.html'"));

// ── 产品决策 1.2/1.3：质量与交付 + 系统设置吸收知识库 ────────
check('IA-19 delivery 工作空间承载任务/质控/产物/异常恢复四视图',
  ['tasks', 'qc', 'artifacts', 'recovery'].every(v => delivery.includes(`data-view="${v}"`)) &&
  delivery.includes('embedPageContent'));
check('IA-20 结果包详情承载质控/文件/历史追溯能力（旧「质量与交付」导航整组已收敛）',
  /分析报告与质量检查/.test(pages.result) && /原始文件与单牙模型/.test(pages.result) &&
  /历史追溯/.test(pages.result) && pages.result.includes('api.taskList') &&
  !shell.includes("label: '质量控制'"));
check('IA-21 系统设置四区且知识库完整嵌入（检索能力不缩减）',
  pages.settings.includes('data-view="status"') && pages.settings.includes('data-view="general"') &&
  pages.settings.includes('data-view="model"') && pages.settings.includes('data-view="knowledge"') &&
  pages.settings.includes("embedPageContent('/v5/pages/knowledge.html'"));
check('IA-22 知识库检索仍走 Agent 管道且设置页保留身份/健康展示',
  pages.knowledge.includes('api.chat') && pages.settings.includes('/api/identity') &&
  pages.settings.includes('/api/v5/health'));
check('IA-23 资源中心承载工具能力与 MCP（自设置迁入，不重复实现）',
  resources.includes('/api/v5/capabilities') && resources.includes('/api/mcp/status') &&
  !pages.settings.includes('loadCapabilities') && !pages.settings.includes('loadMcp'));

// ── SPA 架构守卫 ────────────────────────────────────────────
check('SPA-1 路由器提供导航/拦截/启动/嵌入四类入口',
  router.includes('export async function navigate') && router.includes('export function shouldHandleClick') &&
  router.includes('export function start') && router.includes('export async function embedPageContent'));
check('SPA-2 shell 接管站内点击并启动路由（不再 location.href 整页跳转）',
  shell.includes("from './router.js'") && shell.includes('routeNavigate(url.href') &&
  !/setTimeout\(\(\) => \{ location\.href = url\.href/.test(shell));
check('SPA-3 离场清理协议贯通（router 执行 + 重资源页面注册）',
  read('src/ui/v5/js/ui.js').includes('export function registerCleanup') &&
  router.includes('__re0PageCleanups') &&
  pages.viewer.includes('registerCleanup') && pages.workbench.includes('registerCleanup') &&
  pages.tasks.includes('registerCleanup') && pages.segment.includes('registerCleanup') &&
  characterPageJs.includes('registerCleanup'));
check('SPA-4 三维视口 Three.js 惰性加载（非 3D 路径零成本）',
  viewport.includes("import('three')") && !viewport.includes("import * as THREE from 'three'"));
check('SPA-5 转场预算压缩且与内容获取并行（120/240ms）',
  pageTransition.includes('LEAVE_MS = 120') && pageTransition.includes('ENTER_MS = 240'));
check('SPA-6 静态资源缓存策略落位（vendor 强缓存 / 文档 no-store）',
  serverApi.includes('max-age=604800') && serverApi.includes('no-store'));
check('SPA-7 内容缓存上限与深链回退（异常时整页降级）',
  router.includes('CONTENT_CACHE_MAX') && router.includes('location.href = path'));
check('SPA-8 异常与恢复预设失败筛选（依赖任务页真实筛选器）',
  delivery.includes(`[data-status="failed"]`) && pages.tasks.includes('data-status="failed"'));

// ── 边界保护 ────────────────────────────────────────────────
// IA-24（融合更新）：缺牙分析页面由 central 线交付（真实七态渲染），
// 已并入 SPA 导航（影像分析组）。守卫语义反转：导航项必须指向真实存在的页面。
check('IA-24 缺牙分析页面存在且导航项与之匹配',
  existsSync(join(root, 'src/ui/v5/pages/missing.html')) &&
  existsSync(join(root, 'src/ui/v5/pages/restoration.html')) &&
  shell.includes("/v5/pages/missing.html") &&
  shell.includes("/v5/pages/restoration.html"));
check('IA-25 未改动授权 / 凭据 / 后端语义',
  !shell.includes('confirmation_token') && !app.includes('lf-') &&
  !router.includes('confirmation_token'));

console.log('='.repeat(56));
console.log(`IA navigation guard: ${passed} PASS / ${failed} FAIL`);
process.exit(failed ? 1 : 0);
