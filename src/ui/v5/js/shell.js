// RE.0 应用外壳：左侧导航 + 顶部工具栏 + 全局连接状态 + Character 浮层。
// 所有工作站页面统一由此渲染，避免各页复制导航。
import { api } from './api_client.js';
import { icon, esc, toast, hydrateIcons, initNumberTicker, prefersReducedMotion } from './ui.js';
import { morphMarkup, hydrateMorphIcons, morphTo } from './morphicon.js';
import { LiquidNav } from './liquid_nav.js';
import { playEnter, startLeave, resetTransition } from './page_transition.js';

// 导航图标对：idle ⇄ active。全部来自本地 Lucide 数据，经 Morphicons 真实形态变换。
// accent 决定选中背景与液态桥的渐变；分组色保持临床/智能/质量/系统四类识别。
export const NAV_GROUPS = [
  {
    label: '临床工作',
    accent: 'mint',
    items: [
      { id: 'overview', label: '工作台总览', href: '/v5/pages/overview.html', icon: 'layout-grid', iconActive: 'layout-dashboard', accent: ['#0b7d69', '#1f6fb8'] },
      { id: 'workbench', label: '工作台', href: '/v5/pages/workbench.html', icon: 'layout-panel-left', iconActive: 'layout-panel-top', accent: ['#1f6fb8', '#6a5bc0'] },
      { id: 'cases', label: '病例管理', href: '/v5/pages/cases.html', icon: 'folder', iconActive: 'folder-open', accent: ['#a84e71', '#b46a1c'] },
      { id: 'viewer', label: '三维工作站', href: '/v5/pages/viewer.html', icon: 'box', iconActive: 'scan', accent: ['#6a5bc0', '#256fc4'] },
    ],
  },
  {
    label: '智能协作',
    accent: 'violet',
    items: [
      { id: 'agent', label: 'Agent 工作区', href: '/v5/pages/agent.html', icon: 'bot', iconActive: 'sparkles', accent: ['#6a5bc0', '#a84e71'] },
      { id: 'segment', label: '分割工作区', href: '/v5/pages/segment.html', icon: 'sparkle', iconActive: 'scan-line', accent: ['#b46a1c', '#a84e71'] },
    ],
  },
  {
    label: '质量与交付',
    accent: 'pink',
    items: [
      { id: 'tasks', label: '任务中心', href: '/v5/pages/tasks.html', icon: 'list-checks', iconActive: 'clipboard-check', accent: ['#a84e71', '#6a5bc0'] },
      { id: 'qc', label: 'QC 质控', href: '/v5/pages/qc.html', icon: 'shield', iconActive: 'shield-check', accent: ['#0b7d69', '#2a8f86'] },
      { id: 'artifacts', label: '文件与产物', href: '/v5/pages/artifacts.html', icon: 'folder-archive', iconActive: 'package-check', accent: ['#b46a1c', '#0b7d69'] },
    ],
  },
  {
    label: '系统',
    accent: 'slate',
    items: [
      { id: 'knowledge', label: '知识库', href: '/v5/pages/knowledge.html', icon: 'book-open', iconActive: 'book-marked', accent: ['#256fc4', '#0b7d69'] },
      { id: 'settings', label: '系统设置', href: '/v5/pages/settings.html', icon: 'settings', iconActive: 'sliders-horizontal', accent: ['#4a5a54', '#6a5bc0'] },
      { id: 'character', label: 'Character', href: '/v5/pages/character.html', icon: 'smile', iconActive: 'smile-plus', accent: ['#a84e71', '#6a5bc0'] },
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

// ── Liquid Fusion 导航状态 ──────────────────────────────────
let activeNavId = '';
let navGoTimer = 0;
let navRecoverTimer = 0;
let pressedTimer = 0;
let liquidNav = null;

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

/** 顶部玻璃檐口：只遮住外壳上方 12px 缝隙，不参与液态桥运动。 */
function ensureEave() {
  if (document.querySelector('.fusion-topmask')) return;
  const eave = document.createElement('span');
  eave.className = 'fusion-topmask';
  eave.setAttribute('aria-hidden', 'true');
  document.body.appendChild(eave);
}

/** 把选中项渐变同步到根变量，供选中背景与液态桥共用。 */
function paintNav(item) {
  if (!item) return;
  const a = item.dataset.navA || '#0b7d69';
  const b = item.dataset.navB || '#1f6fb8';
  document.documentElement.style.setProperty('--fusion-a', a);
  document.documentElement.style.setProperty('--fusion-b', b);
}

/**
 * 启动统一导航运动控制器：
 * 选中背景、液态桥与 Morphicons 由同一 setActive 调用驱动；
 * 滚动 / 缩放 / 页面隐藏只做瞬时对齐，不持续渲染。
 */
function initNavMotion(activeId) {
  activeNavId = activeId;
  ensureEave();
  const rail = document.getElementById('rail');
  const main = document.querySelector('.main');
  const nav = rail?.querySelector('.rail-nav');
  const pill = document.getElementById('fusionPill');
  if (!rail || !main || !nav || !pill) return;

  liquidNav = new LiquidNav({ rail, main, nav, pill, reduced: prefersReducedMotion() });
  liquidNav.mount();
  const target = navItemOf(activeId);
  if (target) { paintNav(target); liquidNav.setActive(target, { instant: true }); }

  const refresh = () => liquidNav?.refresh({ instant: true });
  nav.addEventListener('scroll', refresh, { passive: true });
  rail.addEventListener('scroll', refresh, { passive: true });
  window.addEventListener('resize', refresh, { passive: true });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) liquidNav?.pause();
    else refresh();
  });
  window.__re0Liquid = liquidNav;   // 真实浏览器验收钩子：只读观察弹簧与桥路径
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
  if (target) { paintNav(target); liquidNav?.setActive(target, { instant: true }); }
}

/**
 * 点击导航：先完成视觉状态迁移（Morphicons + 滑动背景 + 液态桥），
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
  liquidNav?.setActive(next);   // 选中背景与液态桥同帧迁移

  clearTimeout(pressedTimer);
  pressedTimer = setTimeout(() => next.classList.remove('nav-pressed'), 520);
  return true;
}

export function mountShell({ active = '', title = '', sub = '', actions = '', parent = '', crumb = '', showWidget = true } = {}) {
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
      ${NAV_GROUPS.map(group => `
        <div class="rail-group" data-accent="${group.accent}">
          <div class="rail-label">${esc(group.label)}</div>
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
        </div>`).join('')}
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
  initNavMotion(activeId);
  initChrome();
  startHealthPolling();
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
    liquidNav?.refresh({ instant: true });
  });

  // MPA 导航：导航项先完成 Morphicons + 选中背景 + 液态桥迁移，
  // 再用液体圆幕离场；原生链接的 history / 新标签页行为保持不变。
  document.addEventListener('click', e => {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;

    const navA = e.target.closest?.('.nav-item[href]');
    if (navA) {
      e.preventDefault();
      let url;
      try { url = new URL(navA.href, location.href); } catch { return; }
      if (!/^https?:$/.test(url.protocol) || url.origin !== location.origin) return;
      if (url.pathname === location.pathname && url.search === location.search) {
        activateNavTarget(navA);
        return;
      }
      activateNavTarget(navA);
      const delay = startLeave({
        origin: navA,
        to: navA.dataset.navId || null,
        a: navA.dataset.navA,
        b: navA.dataset.navB,
      });
      clearTimeout(navGoTimer);
      navGoTimer = setTimeout(() => { location.href = url.href; }, delay);
      armNavRecovery();
      return;
    }

    if (document.documentElement.dataset.liquidLeaving === '1') return;
    const a = e.target.closest?.('a[href]');
    if (!a || a.target || a.hasAttribute('download')) return;
    const href = a.getAttribute('href') || '';
    if (!href || href.startsWith('#')) return;
    let url;
    try { url = new URL(a.href, location.href); } catch { return; }
    if (!/^https?:$/.test(url.protocol) || url.origin !== location.origin) return;
    if (url.pathname === location.pathname && url.search === location.search) return;
    if (/\.(stl|glb|obj|ply|zip|png|jpe?g|svg|json|pdf|csv)$/i.test(url.pathname)) return;
    e.preventDefault();
    if (!isV5Path(url.pathname)) {
      // 旧版页面没有 boot-transition：保留短暂收束，避免新页首帧空白
      document.documentElement.dataset.leaving = '1';
      setTimeout(() => { location.href = url.href; }, prefersReducedMotion() ? 0 : 150);
      return;
    }
    const delay = startLeave({ origin: a, to: null, a: '#0b7d69', b: '#1f6fb8' });
    clearTimeout(navGoTimer);
    navGoTimer = setTimeout(() => { location.href = url.href; }, delay);
    armNavRecovery();
  });
}

function isV5Path(pathname) {
  return pathname === '/v5' || pathname === '/v5/' || pathname.startsWith('/v5/');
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
