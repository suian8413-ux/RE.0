// RE.0 应用外壳：左侧导航 + 顶部工具栏 + 全局连接状态 + Character 浮层。
// 所有工作站页面统一由此渲染，避免各页复制导航。
// SPA 宿主模式：同一文档内第二次 mountShell 调用降级为路由更新（shellRoute），
// 外壳 DOM / 健康轮询 / NavPill 只初始化一次，跨路由存活。
import { api } from './api_client.js';
import { icon, esc, toast, hydrateIcons, initNumberTicker, prefersReducedMotion } from './ui.js';
import { morphMarkup, hydrateMorphIcons, morphTo } from './morphicon.js';
import { NavPillController } from './liquid_nav.js';
import { mountRailFx } from './rail_fx.js';
import { mountAgentIsland } from './agent_island.js';
import { playEnter, startLeave, resetTransition } from './page_transition.js';
import { navigate as routeNavigate, shouldHandleClick, start as startRouter } from './router.js';

// 一级入口按业务对象组织（7 个），对应 RE0-V5-FRONTEND-PERFORMANCE-ARCHITECTURE-001 目标 IA：
//   智能工作台 / 病例中心 / 影像分析 / Character / 质量与交付 / 资源中心 / 系统设置。
// 三大整合：① Agent 并入 Character（旧 agent.html 由路由别名归并）；② 任务/QC/产物并入质量与交付；
// ③ 知识库并入系统设置。全部旧 URL 仍可直达（router.js ALIASES + 原文档保留）。
// 一级项只用一个静态图标；二级项保留 idle ⇄ active 的 Morphicons 形变契约。
export const NAV_GROUPS = [
  {
    id: 'workspace', label: '智能工作台', href: '/v5/pages/workbench.html',
    icon: 'layout-panel-left', accent: 'mint',
    items: [
      { id: 'overview', label: '工作台总览', href: '/v5/pages/overview.html', icon: 'layout-grid', iconActive: 'layout-dashboard', accent: ['#0b7d69', '#1f6fb8'] },
      { id: 'workbench', label: '智能工作台', href: '/v5/pages/workbench.html', icon: 'layout-panel-left', iconActive: 'layout-panel-top', accent: ['#1f6fb8', '#6a5bc0'] },
    ],
  },
  {
    id: 'cases', label: '病例中心', href: '/v5/pages/cases.html',
    icon: 'folder', accent: 'rose',
    items: [
      { id: 'cases', label: '病例管理', href: '/v5/pages/cases.html', icon: 'folder', iconActive: 'folder-open', accent: ['#a84e71', '#b46a1c'] },
    ],
  },
  {
    id: 'imaging', label: '影像分析', href: '/v5/pages/viewer.html',
    icon: 'box', accent: 'violet',
    items: [
      { id: 'viewer', label: '三维工作站', href: '/v5/pages/viewer.html', icon: 'box', iconActive: 'scan', accent: ['#6a5bc0', '#256fc4'] },
      { id: 'segment', label: '牙齿分割', href: '/v5/pages/segment.html', icon: 'sparkle', iconActive: 'scan-line', accent: ['#b46a1c', '#a84e71'] },
      { id: 'missing', label: '缺牙分析', href: '/v5/pages/missing.html', icon: 'eye', iconActive: 'scan', accent: ['#0b7d69', '#1f6fb8'] },
      { id: 'restoration', label: '修复工作区', href: '/v5/pages/restoration.html', icon: 'pause', iconActive: 'eye-off', accent: ['#b46a1c', '#6a5bc0'] },
    ],
  },
  {
    id: 'character', label: 'Character', href: '/v5/pages/character.html',
    icon: 'smile', accent: 'violet',
    items: [
      { id: 'character', label: '助手工作空间', href: '/v5/pages/character.html', icon: 'smile', iconActive: 'smile-plus', accent: ['#a84e71', '#6a5bc0'] },
    ],
  },
  {
    id: 'delivery', label: '质量与交付', href: '/v5/pages/delivery.html',
    icon: 'list-checks', accent: 'pink',
    items: [
      { id: 'tasks', label: '任务管理', href: '/v5/pages/tasks.html', icon: 'list-checks', iconActive: 'clipboard-check', accent: ['#a84e71', '#6a5bc0'] },
      { id: 'qc', label: '质量控制', href: '/v5/pages/qc.html', icon: 'shield', iconActive: 'shield-check', accent: ['#0b7d69', '#2a8f86'] },
      { id: 'artifacts', label: '文件与产物', href: '/v5/pages/artifacts.html', icon: 'folder-archive', iconActive: 'package-check', accent: ['#b46a1c', '#0b7d69'] },
      { id: 'recovery', label: '异常与恢复', href: '/v5/pages/delivery.html?view=recovery', icon: 'triangle-alert', iconActive: 'life-buoy', accent: ['#b46a1c', '#a84e71'] },
    ],
  },
  {
    id: 'resources', label: '资源中心', href: '/v5/pages/resources.html',
    icon: 'book-open', accent: 'blue',
    items: [
      { id: 'resources', label: '工具能力', href: '/v5/pages/resources.html', icon: 'book-open', iconActive: 'book-marked', accent: ['#256fc4', '#0b7d69'] },
    ],
  },
  {
    id: 'system', label: '系统设置', href: '/v5/pages/settings.html',
    icon: 'settings', accent: 'slate',
    items: [
      { id: 'settings', label: '系统设置', href: '/v5/pages/settings.html', icon: 'settings', iconActive: 'sliders-horizontal', accent: ['#4a5a54', '#6a5bc0'] },
      { id: 'knowledge', label: '知识库', href: '/v5/pages/settings.html?view=knowledge', icon: 'book-open', iconActive: 'book-marked', accent: ['#256fc4', '#0b7d69'] },
    ],
  },
];

const CHAR_WIDGET_HTML = `
<div class="char-widget" id="charWidget" style="display:none">
  <div class="char-widget-card">
    <button class="char-widget-hide" id="cwHide" aria-label="隐藏角色浮层">${icon('close', '', 12)}</button>
    <div class="row"><span>状态</span><b id="gwState">—</b></div>
    <div class="row"><span>当前任务</span><b id="gwTask">—</b></div>
    <div class="row"><span>当前工具</span><b id="gwTool">—</b></div>
    <div class="row"><span>任务状态</span><b id="gwTaskStatus">—</b></div>
    <div class="row"><span>桌宠</span><b id="gwPet">—</b></div>
    <div class="msg" id="gwMsg">正在获取角色状态…</div>
    <a class="goto" href="/v5/pages/character.html">打开 Character 工作台 →</a>
  </div>
  <div class="char-widget-pill" id="cwPill">
    <div class="char-glyph" id="gwGlyphWrap"><span class="glyph-anim" id="gwGlyph">😊</span><span class="dot" id="gwDot" style="background:#8aa39a"></span></div>
    <div class="char-pill-text">
      <span class="char-pill-state" id="gwState2">空闲</span>
      <span class="char-pill-sub" id="gwSub">Agent 状态同步中…</span>
    </div>
  </div>
</div>`;

let healthTimer = 0;

// ── 导航状态（选中胶囊只在导航栏内部运动） ────────────────────
let activeNavId = '';
let navGoTimer = 0;
let navRecoverTimer = 0;
let pressedTimer = 0;
let navPill = null;

function ensureFavicon() {
  if (document.querySelector('link[rel="icon"]')) return;
  const link = document.createElement('link');
  link.rel = 'icon';
  link.type = 'image/svg+xml';
  link.href = '/v5/favicon.svg';
  document.head.appendChild(link);
}

function navItemOf(id) {
  return id ? document.querySelector(`.nav-item[data-nav-id="${id}"]`) : null;
}

/** 顶部玻璃檐口：只遮住外壳上方 12px 缝隙，不参与导航运动。 */
function ensureEave() {
  if (document.querySelector('.fusion-topmask')) return;
  const eave = document.createElement('span');
  eave.className = 'fusion-topmask';
  eave.setAttribute('aria-hidden', 'true');
  document.body.appendChild(eave);
}

/** 把选中项渐变同步到根变量，供选中胶囊等装饰共用。 */
function paintNav(item) {
  if (!item) return;
  const a = item.dataset.navA || '#0b7d69';
  const b = item.dataset.navB || '#1f6fb8';
  document.documentElement.style.setProperty('--fusion-a', a);
  document.documentElement.style.setProperty('--fusion-b', b);
}

/**
 * 启动导航运动控制器：
 * 选中胶囊与 Morphicons 由同一 setActive 调用驱动；
 * 滚动 / 缩放 / 页面隐藏只做瞬时对齐，不持续渲染。
 * 导航栏与主内容区之间不建立任何连接图形，两块面板各自独立。
 */
function initNavMotion(activeId) {
  activeNavId = activeId;
  ensureEave();
  const rail = document.getElementById('rail');
  const main = document.querySelector('.main');
  const nav = rail?.querySelector('.rail-nav');
  const pill = document.getElementById('fusionPill');
  if (!rail || !main || !nav || !pill) return;

  navPill = new NavPillController({ rail, main, nav, pill, reduced: prefersReducedMotion() });
  navPill.mount();
  // RE0-BC-INTERACTION-001：玻璃光斑 + 轻磁吸（装饰层，独立生命周期，可 destroy）
  mountRailFx({ rail, nav, reduced: prefersReducedMotion() });
  const target = navItemOf(activeId);
  if (target) { paintNav(target); navPill.setActive(target, { instant: true }); }

  const refresh = () => navPill?.refresh({ instant: true });
  nav.addEventListener('scroll', refresh, { passive: true });
  rail.addEventListener('scroll', refresh, { passive: true });
  window.addEventListener('resize', refresh, { passive: true });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) navPill?.pause();
    else refresh();
  });
  // 历史钩子名保留，供已有验收脚本只读观察选中胶囊位置。
  window.__re0Liquid = navPill;
}

/** 把导航恢复到当前页面应有的选中态（浏览器前进/后退、bfcache 恢复）。 */
function syncNavToPage() {
  if (!activeNavId) return;
  document.querySelectorAll('.nav-item[data-nav-id]').forEach(item => {
    const on = item.dataset.navId === activeNavId;
    item.classList.toggle('active', on);
    if (on) item.setAttribute('aria-current', 'page'); else item.removeAttribute('aria-current');
    const want = on ? item.dataset.activeIcon : item.dataset.idleIcon;
    const slot = item.querySelector('.mico');
    if (slot && want && slot.dataset.mi !== want) morphTo(slot, want);
  });
  const target = navItemOf(activeNavId);
  if (target) { paintNav(target); navPill?.setActive(target, { instant: true }); }
}

/**
 * 点击导航：先完成视觉状态迁移（Morphicons + 滑动选中胶囊），
 * 再把跳转交给浏览器。视觉反馈立即发生，导航只等待一个动画起始窗口。
 */
function activateNavTarget(next) {
  if (!next) return false;
  const prev = document.querySelector('.nav-item.active');
  if (prev === next) {
    next.classList.remove('nav-pressed'); void next.offsetWidth; next.classList.add('nav-pressed');
    clearTimeout(pressedTimer);
    pressedTimer = setTimeout(() => next.classList.remove('nav-pressed'), 520);
    return false;
  }

  next.classList.add('active', 'nav-pressed');
  next.setAttribute('aria-current', 'page');
  if (prev) {
    prev.classList.remove('active');
    prev.removeAttribute('aria-current');
    const prevSlot = prev.querySelector('.mico');
    if (prevSlot) morphTo(prevSlot, prev.dataset.idleIcon);   // 旧项形态回退
  }
  const nextSlot = next.querySelector('.mico');
  if (nextSlot) morphTo(nextSlot, next.dataset.activeIcon);   // 新项真实形变
  activeNavId = next.dataset.navId;
  paintNav(next);
  navPill?.setActive(next);   // 选中胶囊同帧迁移

  clearTimeout(pressedTimer);
  pressedTimer = setTimeout(() => next.classList.remove('nav-pressed'), 520);
  return true;
}

// ── 二级导航展开状态 ─────────────────────────────────────────
// 当前所在组锁定展开，保证选中项与选中胶囊始终可见；其余组可手动展开/收起，
// 状态存 sessionStorage，刷新后保持。一级项本身是直达主页面的普通链接。
const NAV_OPEN_KEY = 'v5_nav_open_groups';

function readOpenState() {
  try { return JSON.parse(sessionStorage.getItem(NAV_OPEN_KEY) || '{}') || {}; }
  catch { return {}; }
}

function setGroupOpen(groupId, open) {
  const sub = document.querySelector(`[data-sub-for="${groupId}"]`);
  const btn = document.querySelector(`[data-toggle-group="${groupId}"]`);
  if (sub) { sub.classList.toggle('open', open); sub.hidden = !open; }
  if (btn) btn.setAttribute('aria-expanded', String(open));
}

function initNavGroups(activeId) {
  const saved = readOpenState();
  NAV_GROUPS.forEach(group => {
    const isCurrent = group.items.some(i => i.id === activeId);
    const open = isCurrent || saved[group.id] === true;
    setGroupOpen(group.id, open);
    const btn = document.querySelector(`[data-toggle-group="${group.id}"]`);
    if (!btn) return;
    if (isCurrent) { btn.classList.add('locked'); btn.setAttribute('aria-disabled', 'true'); }
    btn.addEventListener('click', event => {
      event.preventDefault();
      event.stopPropagation();
      // SPA：当前组在路由切换后会变化，锁定状态以点击时实时判定为准。
      const nowCurrent = group.items.some(i => i.id === activeNavId);
      if (nowCurrent) return;
      const sub = document.querySelector(`[data-sub-for="${group.id}"]`);
      const next = !(sub && sub.classList.contains('open'));
      setGroupOpen(group.id, next);
      const state = readOpenState();
      state[group.id] = next;
      try { sessionStorage.setItem(NAV_OPEN_KEY, JSON.stringify(state)); } catch { /* 隐私模式忽略 */ }
      navPill?.refresh({ instant: true });
    });
  });
}

/** 路由切换时的组展开与锁定同步（SPA 宿主模式）。 */
function syncGroupLocks(activeId) {
  const saved = readOpenState();
  NAV_GROUPS.forEach(group => {
    const isCurrent = group.items.some(i => i.id === activeId);
    const open = isCurrent || saved[group.id] === true;
    setGroupOpen(group.id, open);
    const btn = document.querySelector(`[data-toggle-group="${group.id}"]`);
    if (!btn) return;
    btn.classList.toggle('locked', isCurrent);
    btn.setAttribute('aria-expanded', String(open));
    if (isCurrent) btn.setAttribute('aria-disabled', 'true');
    else btn.removeAttribute('aria-disabled');
  });
}

// ── SPA 宿主模式：外壳只挂一次，后续 mountShell 调用降级为路由更新 ──
let shellMounted = false;

/** 更新面包屑 / 标题 / 导航选中态 / 桌宠可见性（不重建外壳 DOM）。 */
export function setShellRoute({ active = '', title = '', parent = '', crumb = '', showWidget } = {}) {
  document.title = `${title || '工作台'} · RE.0`;
  if (active) document.body.dataset.page = active;
  const crumbEl = document.querySelector('#topbar .crumb');
  const parentLabel = parent || crumb;
  if (crumbEl) {
    crumbEl.innerHTML = `<a href="/v5/pages/overview.html">RE.0</a>${parentLabel ? `<span class="sep">/</span><span>${esc(parentLabel)}</span>` : ''}<span class="sep">/</span><b>${esc(title || '')}</b>`;
  }
  if (active && active !== activeNavId) {
    const prev = document.querySelector('.nav-item.active');
    prev?.classList.remove('active');
    prev?.removeAttribute('aria-current');
    const next = navItemOf(active);
    if (next) {
      next.classList.add('active');
      next.setAttribute('aria-current', 'page');
      const slot = next.querySelector('.mico');
      if (slot && slot.dataset.mi !== next.dataset.activeIcon) morphTo(slot, next.dataset.activeIcon);
      paintNav(next);
      navPill?.setActive(next, { instant: true });
    }
    activeNavId = active;
    syncGroupLocks(active);
  }
  const widget = document.getElementById('charWidget');
  if (widget && typeof showWidget === 'boolean') widget.style.display = showWidget ? '' : 'none';
}

export function mountShell({ active = '', title = '', sub = '', actions = '', parent = '', crumb = '', showWidget = true } = {}) {
  if (shellMounted) { setShellRoute({ active, title, parent, crumb, showWidget }); return; }
  shellMounted = true;
  document.title = `${title || '工作台'} · RE.0`;
  ensureFavicon();
  const rail = document.getElementById('rail');
  const topbar = document.getElementById('topbar');
  if (!rail || !topbar) return;

  // 页面用 crumb 命名层级，导航用 active 对齐。
  const activeId = active;
  const parentLabel = parent || crumb;
  document.body.dataset.page = activeId || 'entry';

  rail.innerHTML = `
    <a class="rail-brand" href="/v5/" aria-label="RE.0 入口页">
      <span class="brand-mark">R0</span>
      <span class="brand-text"><b>RE.0</b><span>Medical AI Workstation</span></span>
    </a>
    <nav class="rail-nav" aria-label="主导航">
      <span class="fusion-pill" id="fusionPill" aria-hidden="true"></span>
      ${NAV_GROUPS.map(group => {
        const open = group.items.some(i => i.id === activeId);
        return `
        <div class="rail-group" data-accent="${group.accent}" data-nav-group="${group.id}">
          <div class="nav-primary-row">
            <a class="nav-primary ${open ? 'current' : ''}" href="${group.href}"
               data-group-id="${group.id}" title="打开${esc(group.label)}主页面"
               aria-label="${esc(group.label)}">
              <span class="ni">${icon(group.icon, '', 17)}</span>
              <span class="nx">${esc(group.label)}</span>
            </a>
            <button class="nav-toggle${open ? ' locked' : ''}" type="button"
                    data-toggle-group="${group.id}" aria-expanded="${open}"
                    aria-label="展开或收起${esc(group.label)}" ${open ? 'aria-disabled="true"' : ''}>
              ${icon('chevron', '', 13)}
            </button>
          </div>
          <div class="nav-sub${open ? ' open' : ''}" data-sub-for="${group.id}" ${open ? '' : 'hidden'}>
            ${group.items.map(item => `
              <a class="nav-item ${item.id === activeId ? 'active' : ''}" href="${item.href}"
                 data-nav-id="${item.id}" data-idle-icon="${item.icon}" data-active-icon="${item.iconActive}"
                 data-nav-a="${item.accent[0]}" data-nav-b="${item.accent[1]}"
                 style="--nav-a:${item.accent[0]};--nav-b:${item.accent[1]}"
                 ${item.id === activeId ? 'aria-current="page"' : ''} title="${esc(item.label)}"
                 aria-label="${esc(item.label)}">
                <span class="ni">${morphMarkup(item.id === activeId ? item.iconActive : item.icon, { size: 18, spring: 'snappy', sw: 1.9 })}</span>
                <span class="nx">${esc(item.label)}</span>
              </a>`).join('')}
          </div>
        </div>`;
      }).join('')}
    </nav>
    <div class="rail-foot">
      <div class="sys-line" id="railSys"><span class="sys-dot unknown"></span><span>检测中…</span></div>
      <div class="rail-version">v5.0 · 单机工作区</div>
    </div>`;

  topbar.innerHTML = `
    <div class="crumb">
      <a href="/v5/pages/overview.html">RE.0</a>
      ${parentLabel ? `<span class="sep">/</span><span>${esc(parentLabel)}</span>` : ''}
      <span class="sep">/</span><b>${esc(title || '')}</b>
    </div>
    <div class="top-actions">
      ${actions}
      <span class="conn-pill" id="connPill"><span class="sys-dot unknown"></span><span>连接中</span></span>
      <button class="top-avatar" title="本机单用户工作区，无账户体系" aria-label="本机工作区">R0</button>
    </div>`;

  if (showWidget && !document.getElementById('charWidget')) {
    const wrap = document.createElement('div');
    wrap.innerHTML = CHAR_WIDGET_HTML;
    document.body.appendChild(wrap.firstElementChild);
    import('./character_widget.js').catch(() => { /* 旁路组件失败不影响主站 */ });
  }
  hydrateIcons(document);
  hydrateMorphIcons(rail);
  initNavGroups(activeId);
  initNavMotion(activeId);
  initChrome();
  startHealthPolling();
  // RE0-DYNAMIC-ISLAND-001：全局灵动岛（消费 /api/v5/character 共享轮询；
  // 回退开关 localStorage['re0.island.off']='1'；样式由模块动态注入）
  mountAgentIsland();
  // SPA 路由启动：以当前文档作为首个路由状态，接管后续站内导航。
  startRouter();
  // 首帧完成后再收缩液体圆幕：此时导航选中项与页面内容均已落位。
  requestAnimationFrame(() => requestAnimationFrame(() => {
    playEnter({ activeItem: navItemOf(activeId) });
  }));
}

// ── 全站动效外壳：页面过渡 / 导航联动 / 顶栏滚动态 / 隐藏暂停 / 数字滚动 ──
let chromeReady = false;
function initChrome() {
  if (chromeReady) return;
  chromeReady = true;
  initNumberTicker(document);

  const topbar = document.getElementById('topbar');
  const onScroll = () => topbar?.classList.toggle('scrolled', window.scrollY > 4);
  window.addEventListener('scroll', onScroll, { passive: true });
  onScroll();

  const syncHidden = () => document.documentElement.classList.toggle('is-hidden', document.hidden);
  document.addEventListener('visibilitychange', syncHidden);
  syncHidden();

  window.addEventListener('pageshow', event => {
    delete document.documentElement.dataset.leaving;
    clearTimeout(navGoTimer);
    clearTimeout(navRecoverTimer);
    if (event.persisted) resetTransition();   // bfcache 恢复：清掉可能残留的圆幕
    syncNavToPage();
    navPill?.refresh({ instant: true });
  });

  // SPA 导航：视觉反馈（Morphicons + 选中胶囊迁移）立即发生，
  // 内容获取与短圆幕并行；旧 URL / 非业务路径 / 修饰键点击保持浏览器原生行为。
  document.addEventListener('click', e => {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;

    const a = e.target.closest?.('a[href]');
    if (!a || a.target || a.hasAttribute('download')) return;
    const href = a.getAttribute('href') || '';
    if (!href || href.startsWith('#')) return;
    let url;
    try { url = new URL(a.href, location.href); } catch { return; }
    if (!/^https?:$/.test(url.protocol) || url.origin !== location.origin) return;

    // 同页自点击：只做按压反馈，不产生任何导航（保留原 MPA 行为）。
    if (url.pathname === location.pathname && url.search === location.search) {
      if (a.classList.contains('nav-item')) {
        e.preventDefault();
        activateNavTarget(a);
      }
      return;
    }
    if (!shouldHandleClick(a)) return;
    e.preventDefault();
    if (a.classList.contains('nav-item')) {
      activateNavTarget(a);
      startLeave({
        origin: a,
        to: a.dataset.navId || null,
        a: a.dataset.navA,
        b: a.dataset.navB,
      });
    } else {
      startLeave({ origin: a, to: null, a: '#0b7d69', b: '#1f6fb8' });
    }
    armNavRecovery();
    routeNavigate(url.href, { veil: veilApi() });
  });
}

/** 转场圆幕与路由的接合：离场不阻塞内容获取，进场在内容就位后收缩。 */
function veilApi() {
  return {
    async leave() {
      // startLeave 已在点击处理器里启动；这里只等待圆幕预算（LEAVE_MS），
      // 与 fetch 并行执行（router 内 Promise.all）。
      if (prefersReducedMotion()) return;
      await new Promise(r => setTimeout(r, 120));
    },
    enter() {
      requestAnimationFrame(() => playEnter({ activeItem: navItemOf(activeNavId) }));
    },
  };
}

/** 导航被浏览器取消 / 被 beforeunload 拦截时，兜底恢复页面与导航状态。 */
function armNavRecovery() {
  clearTimeout(navRecoverTimer);
  navRecoverTimer = setTimeout(() => {
    if (!document.documentElement.classList.contains('re0-nav-leaving')) return;
    resetTransition();
    syncNavToPage();
  }, 2600);
}

export function startHealthPolling() {
  const tick = async () => {
    const railLine = document.getElementById('railSys');
    const pill = document.getElementById('connPill');
    try {
      const d = await api.health();
      const coreOk = d.layers?.agent_core?.status === 'ok';
      const model = d.layers?.model_loaded?.status;
      const label = coreOk ? (model === 'ok' ? '系统正常' : '服务在线') : '部分降级';
      const cls = coreOk ? '' : 'warn';
      if (railLine) railLine.innerHTML = `<span class="sys-dot ${cls}"></span><span>${label} · ${d.layers?.tools_registered?.count ?? '—'} 工具</span>`;
      if (pill) pill.innerHTML = `<span class="sys-dot ${cls}"></span><span>${label}</span>`;
    } catch {
      if (railLine) railLine.innerHTML = `<span class="sys-dot unknown"></span><span>服务不可达</span>`;
      if (pill) pill.innerHTML = `<span class="sys-dot unknown"></span><span>离线</span>`;
    }
  };
  tick();
  clearInterval(healthTimer);
  healthTimer = setInterval(tick, 30000);
}

export function pageHeaderSlot({ actions = '' } = {}) {
  return `<div class="page-head" id="pageHead"><div class="page-head-main"></div><div class="actions">${actions}</div></div>`;
}

export function setPageHead({ title, sub = '', actions = '' }) {
  const head = document.getElementById('pageHead');
  if (!head) return;
  head.querySelector('.page-head-main').innerHTML = `<h1>${esc(title)}</h1>${sub ? `<div class="sub">${esc(sub)}</div>` : ''}`;
  const slot = head.querySelector('.actions');
  if (actions) slot.innerHTML = actions;
}

// 轻量防重复点击
export function guard(btn, fn) {
  if (!btn) return;
  btn.addEventListener('click', async () => {
    if (btn.dataset.busy === '1') return;
    btn.dataset.busy = '1';
    const html = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner"></span><span>处理中…</span>`;
    try { await fn(); }
    catch (e) { toast(e?.message || '操作失败', 'error'); }
    finally {
      btn.dataset.busy = '0';
      btn.disabled = false;
      btn.innerHTML = html;
    }
  });
}
