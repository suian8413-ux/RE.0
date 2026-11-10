// RE.0 应用外壳：左侧导航 + 顶部工具栏 + 全局连接状态 + Character 浮层。
// 所有工作站页面统一由此渲染，避免各页复制导航。
import { api } from './api_client.js';
import { icon, esc, toast, hydrateIcons, initNumberTicker, prefersReducedMotion } from './ui.js';

export const NAV_GROUPS = [
  {
    label: '临床工作',
    items: [
      { id: 'overview', label: '工作台总览', href: '/v5/pages/overview.html', icon: 'overview' },
      { id: 'workbench', label: '工作台', href: '/v5/pages/workbench.html', icon: 'grid' },
      { id: 'cases', label: '病例管理', href: '/v5/pages/cases.html', icon: 'cases' },
      { id: 'viewer', label: '三维工作站', href: '/v5/pages/viewer.html', icon: 'cube' },
    ],
  },
  {
    label: '智能协作',
    items: [
      { id: 'agent', label: 'Agent 工作区', href: '/v5/pages/agent.html', icon: 'agent' },
      { id: 'segment', label: '分割工作区', href: '/v5/pages/segment.html', icon: 'spark' },
    ],
  },
  {
    label: '质量与交付',
    items: [
      { id: 'tasks', label: '任务中心', href: '/v5/pages/tasks.html', icon: 'tasks' },
      { id: 'qc', label: 'QC 质控', href: '/v5/pages/qc.html', icon: 'qc' },
      { id: 'artifacts', label: '文件与产物', href: '/v5/pages/artifacts.html', icon: 'artifacts' },
    ],
  },
  {
    label: '系统',
    items: [
      { id: 'knowledge', label: '知识库', href: '/v5/pages/knowledge.html', icon: 'knowledge' },
      { id: 'settings', label: '系统设置', href: '/v5/pages/settings.html', icon: 'settings' },
      { id: 'character', label: 'Character', href: '/v5/pages/character.html', icon: 'character' },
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

function ensureFavicon() {
  if (document.querySelector('link[rel="icon"]')) return;
  const link = document.createElement('link');
  link.rel = 'icon';
  link.type = 'image/svg+xml';
  link.href = '/v5/favicon.svg';
  document.head.appendChild(link);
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

  rail.innerHTML = `
    <a class="rail-brand" href="/v5/pages/overview.html" aria-label="RE.0 工作台总览">
      <span class="brand-mark">R0</span>
      <span class="brand-text"><b>RE.0</b><span>Medical AI Workstation</span></span>
    </a>
    <nav class="rail-nav" aria-label="主导航">
      ${NAV_GROUPS.map(group => `
        <div class="rail-group">
          <div class="rail-label">${esc(group.label)}</div>
          ${group.items.map(item => `
            <a class="nav-item ${item.id === activeId ? 'active' : ''}" href="${item.href}"
               ${item.id === activeId ? 'aria-current="page"' : ''} title="${esc(item.label)}">
              <span class="ni">${icon(item.icon, '', 17)}</span><span class="nx">${esc(item.label)}</span>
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
  initChrome();
  startHealthPolling();
}

// ── 全站动效外壳：页面过渡 / 顶栏滚动态 / 隐藏暂停 / 数字滚动 ──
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

  window.addEventListener('pageshow', () => { delete document.documentElement.dataset.leaving; });
  if (prefersReducedMotion()) return;

  // MPA 导航：短暂收束当前页面再跳转；外链/下载/新标签页/同页参数不拦截
  document.addEventListener('click', e => {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    if (document.documentElement.dataset.leaving === '1') return;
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
    document.documentElement.dataset.leaving = '1';
    setTimeout(() => { location.href = url.href; }, 150);
  });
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
