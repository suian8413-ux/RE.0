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
import { mountAssistant } from './assistant/assistant_runtime.js';
import { mountGpuPanel } from './gpu_panel.js';
import { playEnter, startLeave, resetTransition, currentVeilScale, LEAVE_MS } from './page_transition.js';
import { navigate as routeNavigate, shouldHandleClick, start as startRouter } from './router.js';

// 一级入口按业务对象组织（6 个）：结果包（主入口）/ 智能工作台 /
// 影像分析 / Character / 资源中心 / 系统设置。
// 结果包 = 每份病例的完整分析成果（列表→详情两层）；旧 cases/tasks/qc/artifacts/
// delivery 页面文件与 URL 全部保留为兼容，但导航入口已收敛到结果包主入口。
// 一级项只用一个静态图标；二级项保留 idle ⇄ active 的 Morphicons 形变契约。
export const NAV_GROUPS = [
  {
    id: 'results', label: '结果包', href: '/v5/pages/results.html',
    icon: 'package-check', accent: 'mint',
    items: [
      { id: 'results', label: '结果包', href: '/v5/pages/results.html', icon: 'package-check', iconActive: 'box', accent: ['#0b7d69', '#1f6fb8'] },
    ],
  },
  {
    id: 'workspace', label: '智能工作台', href: '/v5/pages/workbench.html',
    icon: 'layout-panel-left', accent: 'mint',
    items: [
      { id: 'overview', label: '工作台总览', href: '/v5/pages/overview.html', icon: 'layout-grid', iconActive: 'layout-dashboard', accent: ['#0b7d69', '#1f6fb8'] },
      { id: 'workbench', label: '智能工作台', href: '/v5/pages/workbench.html', icon: 'layout-panel-left', iconActive: 'layout-panel-top', accent: ['#1f6fb8', '#6a5bc0'] },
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
      { id: 'pipeline', label: '病例全链路', href: '/v5/pages/pipeline.html', icon: 'scan', iconActive: 'scan-line', accent: ['#0b7d69', '#6a5bc0'] },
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
      { id: 'ai', label: 'AI 配置', href: '/v5/pages/ai.html', icon: 'sparkle', iconActive: 'box', accent: ['#b46a1c', '#6a5bc0'] },
      { id: 'knowledge', label: '知识库', href: '/v5/pages/settings.html?view=knowledge', icon: 'book-open', iconActive: 'book-marked', accent: ['#256fc4', '#0b7d69'] },
    ],
  },
];

const CHAR_WIDGET_HTML = `
<div class="char-widget" id="charWidget">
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
    <button class="char-widget-expand" id="cwExpand" aria-label="展开全身角色" title="展开全身角色" aria-expanded="false">${icon('smile', '', 13)}</button>
  </div>
</div>`;

// ── Character Host（P0 稳定性专项 §四）：#charWidget 的存在性与显隐唯一写者 ──
// 维度正交：页面策略（showWidget）由本函数写内联 display；用户隐藏（LS_HIDE）
// 由 character_widget.js 写 .hidden 类（CSS 类级 display:none，与内联互不覆盖）。
// 轮询回调只更新内容，不再触碰 display —— 消除「display 双头写」（取证 M-1/M-3）。
// SPA 场景 mountShell 只执行一次，setShellRoute 每次路由经此处**补救创建**（M-2）。
function ensureCharWidget(showWidget) {
  const existing = document.getElementById('charWidget');
  if (showWidget === false) {
    if (existing) existing.style.display = 'none';   // 页面设计隐藏：确定性隐藏
    return;
  }
  let widget = existing;
  if (!widget) {
    const wrap = document.createElement('div');
    wrap.innerHTML = CHAR_WIDGET_HTML;
    widget = wrap.firstElementChild;
    if (!widget) return;
    document.body.appendChild(widget);
    import('./character_widget.js').catch((e) => {
      console.warn('[shell] character_widget.js 加载失败（角色浮层降级，主站不受影响）:', e);
    });
  }
  widget.style.display = '';   // 页面策略解除；用户隐藏态由 .hidden 类继续生效
}

// Character 与 Agent 是两个独立系统：本入口只负责呼出 Character 角色浮层/全身层，
// 不触碰 Agent 灵动岛状态。显式点击优先于页面默认隐藏策略与用户历史隐藏态。
function revealCharacter() {
  const widget = document.getElementById('charWidget');
  if (widget) {
    widget.classList.remove('hidden');
    try { localStorage.setItem('v5_char_widget_hidden', '0'); } catch { /* 隐私模式 */ }
  }
  ensureCharWidget(true);
  // Kujira 助手 chip 同样默认收起，由本入口统一呼出（核心实现不变）。
  document.body.classList.add('re0-assistant-visible');
  try { window.__charExpand?.expand?.(); } catch { /* 角色层降级不影响主站 */ }
  const btn = document.getElementById('charReveal');
  if (btn) btn.hidden = true;
}

// RE0-GLOBAL-AVATAR-002 M2.1：全身展开层提升为全页面常驻（body 级，SPA 导航天然保留）；
// 触发源 = char-widget 展开钮（部分页）+ 全局助手 chip 点击浮现按钮（全部页）。
const CHAR_EXPANDED_HTML = `
<div class="char-expanded" id="cwExpanded" hidden>
  <div class="char-expanded-head" id="cwDragBar" title="按住此处拖动可移动看板娘；点击图钉可锁定位置">
    <span class="char-expanded-title">Kujira · 全身（可拖动）</span>
    <span class="char-expanded-speaking" id="cwSpeaking" hidden>说话中</span>
    <div class="char-expanded-actions">
      <button class="char-expanded-btn" id="cwPin" aria-label="固定位置" title="固定位置（锁定后不可拖动，防误移挡视线）" aria-pressed="false">${icon('lock-open', '', 13)}</button>
      <button class="char-expanded-btn" id="cwAssistant" aria-label="打开助手工作台" title="打开助手工作台">${icon('smile', '', 13)}</button>
      <button class="char-expanded-btn" id="cwCollapse" aria-label="收起为小头像" title="收起为小头像">${icon('close', '', 13)}</button>
    </div>
  </div>
  <div class="char-expanded-body">
    <iframe class="char-expanded-frame" id="cwFrame" title="看板娘全身（RuiC-2D 运行时）" allow="autoplay"></iframe>
    <div class="char-expanded-bubble" id="cwBubble" hidden></div>
    <div class="char-expanded-catcher" id="cwCatcher" title="点击互动；双击打开工作台"></div>
  </div>
</div>
<button class="cw-reveal" id="cwReveal" hidden>展开全身</button>`;

// ── 全身展开控制器（全页面常驻；window.__charExpand 供各触发源调用） ──
const LS_CW_EXPAND = 'v5_char_expanded';
const LS_CW_POS = 'v5_char_expanded_pos';
const LS_CW_PIN = 'v5_char_expanded_pinned';
let cwFrameLoaded = false;
let cwRevealTimer = 0;
let cwDragMoved = false;   // 拖动与点击区分：拖过后抑制本次 click（防误呼出助手）

function charExpandedSuppressed() {
  // Character 页自带角色舞台（char-stage），该页抑制全局全身层防重复（T14）
  return location.pathname.startsWith('/v5/pages/character');
}

function syncCharExpandedVisibility() {
  const layer = document.getElementById('cwExpanded');
  const fab = document.getElementById('cwExpand');
  if (!layer) return;
  const on = localStorage.getItem(LS_CW_EXPAND) === '1' && !charExpandedSuppressed();
  layer.hidden = !on;
  if (fab) { fab.hidden = on; fab.setAttribute('aria-expanded', String(on)); }
  // P0 修复（看板娘刷新后空白）：frame.src 只在「点击展开」路径设置——
  // 当 localStorage 记忆为展开态时（刷新/新标签页/SPA 切页回来），
  // 全身层会显示但 iframe 永远空 src → 看板娘不渲染。这里按需补齐懒加载，
  // 与 charExpandToggle 的加载逻辑同源；失败（8797 不可达）时 iframe
  // 自然空白，不影响页面其余功能。
  if (on && !cwFrameLoaded) {
    const frame = document.getElementById('cwFrame');
    if (frame && !frame.getAttribute('src')) {
      frame.src = 'http://127.0.0.1:8797/avatar-control.html?embed=1';
      cwFrameLoaded = true;
    }
  }
}

function charExpandToggle(on, persist = true) {
  const layer = document.getElementById('cwExpanded');
  const frame = document.getElementById('cwFrame');
  if (!layer || !frame) return;
  if (on && !cwFrameLoaded) {
    frame.src = 'http://127.0.0.1:8797/avatar-control.html?embed=1';
    cwFrameLoaded = true;
  }
  if (persist) {
    if (on) localStorage.setItem(LS_CW_EXPAND, '1');
    else localStorage.removeItem(LS_CW_EXPAND);
  }
  syncCharExpandedVisibility();
  // P0 M-5：展开时探活 RuiC-2D 桥接（原实现 8797 挂掉时 iframe 静默空白，
  // 用户无法区分「加载中」与「服务死了」）。探活失败 → 气泡明确告知，不编造状态。
  if (on) probeBridgeHealth();
}

// 探活 8797 /__bridge/hello（1.5s 超时；只读，不重试轰炸）。失败时气泡提示，
// 成功时静默（不打扰）。探活结果缓存进 window.__charDiag 可查。
let bridgeProbeTimer = 0;
function probeBridgeHealth() {
  clearTimeout(bridgeProbeTimer);
  bridgeProbeTimer = setTimeout(async () => {
    const started = Date.now();
    let ok = false;
    let detail = '';
    try {
      const ctl = new AbortController();
      const t = setTimeout(() => ctl.abort(), 1500);
      // no-cors：跨源（8000→8797）默认 fetch 会被 CORS 拦截而假报
      // 「Failed to fetch」（实测 6ms 即失败但服务正常）。opaque 模式下
      // resolve=网络可达（无法读状态码，但探活只需连通性），reject=真死。
      await fetch('http://127.0.0.1:8797/__bridge/hello', { signal: ctl.signal, mode: 'no-cors' });
      clearTimeout(t);
      ok = true;
      detail = 'reachable (opaque)';
    } catch (e) {
      ok = false;
      detail = e.name === 'AbortError' ? 'timeout 1.5s' : (e.message || 'network error');
    }
    window.__charDiagLastBridge = { ok, detail, at: new Date().toISOString(), ms: Date.now() - started };
    if (!ok) {
      const bubble = document.getElementById('cwBubble');
      const layerEl = document.getElementById('cwExpanded');
      if (bubble && layerEl && !layerEl.hidden) {
        bubble.textContent = '⚠ 渲染服务(8797)未响应：全身形象可能空白。可运行 scripts/start_re0_workstation.bat 重启后刷新。';
        bubble.hidden = false;
        bubble.classList.add('show');
        clearTimeout(window.__cwBubbleTimer);
        window.__cwBubbleTimer = setTimeout(() => {
          bubble.classList.remove('show');
          bubble.hidden = true;
        }, 8000);
      }
    }
  }, 900);   // 等 iframe 开始加载后再探，避免与首屏请求挤在一起
}

// ── P0 只读诊断快照（acceptance：诊断 API 只读、无高频轮询） ──
// 用法：控制台执行 __charDiag()。返回组件实例计数/显隐来源/iframe 状态/LS 键值。
function charDiagSnapshot() {
  const w = document.getElementById('charWidget');
  const g = document.getElementById('cwGhost');
  const x = document.getElementById('cwExpanded');
  const f = document.getElementById('cwFrame');
  const count = (sel) => document.querySelectorAll(sel).length;
  return {
    at: new Date().toISOString(),
    path: location.pathname,
    widget: w ? {
      display: w.style.display || '(css)',
      hiddenClass: w.classList.contains('hidden'),
      open: w.classList.contains('open'),
      left: w.style.left || '(css)', top: w.style.top || '(css)',
      rect: w.getBoundingClientRect().toJSON(),
    } : null,
    widgetCount: count('#charWidget'),
    ghost: g ? { display: g.style.display || '(css)' } : null,
    ghostCount: count('#cwGhost'),
    expanded: x ? { hidden: x.hidden, pinned: x.dataset?.pinned || '' } : null,
    expandedCount: count('#cwExpanded'),
    frame: f ? { src: f.getAttribute('src') || '(empty)', loaded: cwFrameLoaded } : null,
    iframeCount: count('iframe'),
    ls: {
      hidden: localStorage.getItem('v5_char_widget_hidden'),
      pos: localStorage.getItem('v5_char_widget_pos'),
      expand: localStorage.getItem('v5_char_expanded'),
      expandPos: localStorage.getItem('v5_char_expanded_pos'),
      expandPin: localStorage.getItem('v5_char_expanded_pinned'),
    },
    lastBridgeProbe: window.__charDiagLastBridge || null,
    charExpandApi: !!(window.__charExpand && typeof window.__charExpand.toggle === 'function'),
  };
}
window.__charDiag = charDiagSnapshot;

function mountCharExpanded() {
  if (document.getElementById('cwExpanded')) return;   // 幂等（SPA 仅注入一次）
  const wrap = document.createElement('div');
  wrap.innerHTML = CHAR_EXPANDED_HTML;
  for (const el of [...wrap.children]) document.body.appendChild(el);

  const layer = document.getElementById('cwExpanded');
  const fab = document.getElementById('cwExpand');
  document.getElementById('cwCollapse').addEventListener('click', () => charExpandToggle(false));
  document.getElementById('cwAssistant').addEventListener('click', () => { location.href = '/v5/pages/character.html'; });
  // P1-C：全身形象点击互动（单击=动作/表情/气泡；双击=打开工作台——
  // 原「点击呼出助手」入口经双击与气泡链接保留，不删除既有功能）
  const INTERACT_PRESETS = [
    { kind: 'greet',   text: '嗨！我在的呢～有任务尽管交给我。' },
    { kind: 'hop',     text: '耶！被你点了一下，元气满满。' },
    { kind: 'shy',     text: '唔…突然点我，会害羞的啦。' },
    { kind: 'curious', text: '歪头看你——是要开新任务吗？' },
  ];
  let cwSayTimer = 0;
  const say = (html, ms = 4500) => {
    const bubble = document.getElementById('cwBubble');
    if (!bubble) return;
    bubble.innerHTML = html;
    bubble.hidden = false;
    bubble.classList.add('show');
    // P1-C：记录点击气泡展示窗口——事件气泡（character_widget C3）在此期间让位；
    // 同时清掉事件气泡遗留的 pending 隐藏定时器（否则它会在展示窗口中途把
    // 点击气泡藏掉），全部隐藏定时器共用一个槽位，后到者全覆盖。
    window.__cwSayUntil = Date.now() + ms;
    clearTimeout(window.__cwBubbleTimer);
    clearTimeout(cwSayTimer);
    cwSayTimer = setTimeout(() => { bubble.classList.remove('show'); bubble.hidden = true; }, ms);
  };
  const interact = () => {
    const p = INTERACT_PRESETS[Math.floor(Math.random() * INTERACT_PRESETS.length)];
    say(`${esc(p.text)}<br><a class="cw-bubble-link" href="/v5/pages/character.html">打开工作台 →</a>`);
    // 服务端白名单预设驱动真实渲染资产（nod/hop/shy/tilt + 表情）；失败静默（气泡仍在）
    fetch('/api/v5/character/avatar/interact', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kind: p.kind }),
    }).catch(() => { /* 桥不可达：角色侧静默，对话与工作流不受影响 */ });
  };
  // （P2-P1-C：catcher 级监听已移除——layer 级 pointer capture 会把 click
  // 重定向到 layer，catcher 永远收不到；点击语义统一由上方 layer 处理器承担）
  if (fab) fab.addEventListener('click', (e) => { e.stopPropagation(); charExpandToggle(true); });
  syncCharExpandedVisibility();
  // 审计修复（双看板娘）：SPA 导航会改 pathname 但无人重求值抑制条件，
  // Character 页自带角色舞台而全局全身层仍挂着（T14 失效）。router 在
  // window 上广播 re0:page-mounted（router.js navigate 成功后），挂 window
  // 才收得到——挂 document 收不到 window 派发的事件（E2E 实证）。
  window.addEventListener('re0:page-mounted', syncCharExpandedVisibility);

  // ── 固定（图钉）：锁定后不可拖动，防误移/防挡视线时固定在选定位（用户指定需求） ──
  const pinBtn = document.getElementById('cwPin');
  const syncPin = () => {
    const pinned = localStorage.getItem(LS_CW_PIN) === '1';
    layer.classList.toggle('pinned', pinned);
    pinBtn.setAttribute('aria-pressed', String(pinned));
    pinBtn.title = pinned ? '已固定（点击解除，恢复拖动）' : '固定位置（锁定后不可拖动）';
    try { pinBtn.innerHTML = icon(pinned ? 'lock' : 'lock-open', '', 13); } catch { /* 图标失败保留原样 */ }
  };
  pinBtn.addEventListener('click', () => {
    const next = localStorage.getItem(LS_CW_PIN) !== '1';
    if (next) localStorage.setItem(LS_CW_PIN, '1');
    else localStorage.removeItem(LS_CW_PIN);
    syncPin();
  });
  syncPin();

  // ── 拖动（全表面：头栏或身体均可拖；与点击按位移阈值区分） ──
  // P2-P1-C 实测：layer 级 setPointerCapture 会把 click 重定向到 layer，
  // catcher 子元素的 click 监听永远收不到（「点击呼出助手」自捕获加入后
  // 实际失效）。因此点击语义统一上移到 layer 层：pointerdown 记录落点区域，
  // click 处理器据此判定（不依赖 click 事件的真实 target）。
  let drag = null;
  let downOnBody = false;   // 本次按下的落点是否在身体区（非头栏按钮）
  layer.addEventListener('pointerdown', (e) => {
    downOnBody = !e.target.closest('button');
    if (e.target.closest('button')) return;
    if (localStorage.getItem(LS_CW_PIN) === '1') return;   // 固定态：不可拖
    const r = layer.getBoundingClientRect();
    layer.style.left = `${r.left}px`; layer.style.top = `${r.top}px`;
    layer.style.right = 'auto'; layer.style.bottom = 'auto';
    drag = { dx: e.clientX - r.left, dy: e.clientY - r.top, x0: e.clientX, y0: e.clientY };
    cwDragMoved = false;
    try { layer.setPointerCapture(e.pointerId); } catch { /* 拖动是增强能力 */ }
  });
  layer.addEventListener('pointermove', (e) => {
    if (!drag) return;
    if (!cwDragMoved && Math.hypot(e.clientX - drag.x0, e.clientY - drag.y0) < 6) return; // 死区：视为点击
    cwDragMoved = true;
    // P1-01：拖动范围下缘从顶栏玻璃带之下开始（灵动岛 z-index 70 < 层 984，
    // 放行到顶栏会让看板娘盖住灵动岛使其不可点）。
    const topSafe = document.querySelector('.agent-island')
      ? document.querySelector('.agent-island').getBoundingClientRect().bottom + 8
      : 0;
    const x = Math.min(Math.max(0, e.clientX - drag.dx), innerWidth - layer.offsetWidth);
    const y = Math.min(Math.max(topSafe, e.clientY - drag.dy), innerHeight - layer.offsetHeight);
    layer.style.left = `${x}px`; layer.style.top = `${y}px`;
  });
  layer.addEventListener('pointerup', () => {
    if (!drag) return;
    drag = null;
    if (!cwDragMoved) return;                               // 未拖动 = 点击，交给 click
    const r = layer.getBoundingClientRect();
    localStorage.setItem(LS_CW_POS, JSON.stringify({ x: Math.round(r.left), y: Math.round(r.top) }));
    setTimeout(() => { cwDragMoved = false; }, 0);          // click 处理器读完即复位
  });
  // 点击/双击（layer 层接收——capture 重定向后 click.target = layer）：
  // 单击身体 = 互动反馈；双击身体 = 打开工作台（原「点击呼出助手」入口保留升级）
  layer.addEventListener('click', () => {
    if (cwDragMoved) { cwDragMoved = false; return; }       // 刚拖动完：不当作点击
    if (!downOnBody) return;                                // 头栏按钮有自己的 handler
    interact();
  });
  layer.addEventListener('dblclick', (e) => {
    if (!e.target.closest('button') && downOnBody) location.href = '/v5/pages/character.html';
  });
  try {
    const pos = JSON.parse(localStorage.getItem(LS_CW_POS) || 'null');
    if (pos && Number.isFinite(pos.x) && Number.isFinite(pos.y)) {
      // P1-01：恢复同样避开顶栏（历史位置可能落在灵动岛区域）
      const topSafe = document.querySelector('.agent-island')
        ? document.querySelector('.agent-island').getBoundingClientRect().bottom + 8
        : 0;
      // P0 M-10：完整包含式夹取——原 `innerWidth - 60` 只保证左缘 60px 可见，
      // 层宽 260px 时右侧 200px 出屏，头部收起/图钉按钮够不着（多屏历史
      // 位置/窗口缩小后必现）。改为按层自身尺寸夹回视口内。
      const w = layer.offsetWidth || 260;
      const h = layer.offsetHeight || 370;
      layer.style.left = `${Math.max(0, Math.min(pos.x, innerWidth - w))}px`;
      layer.style.top = `${Math.max(topSafe, Math.min(pos.y, innerHeight - h))}px`;
      layer.style.right = 'auto'; layer.style.bottom = 'auto';
    }
  } catch { /* 位置损坏用默认右下 */ }

  // RE0-SYSTEM-WIDE-AUDIT-001 P2：说话表现订阅已随 TTS/自动朗读移除；
  // #cwSpeaking 徽章与 .speaking 样式保留为惰性 DOM（无音频事件源）。

  // 助手 chip（as-chip）点击 → 头像上方浮现"展开全身"按钮（用户指定交互；
  // chip 自身面板行为不受影响；外围适配，不改 assistant 组件文件）
  const revealFab = document.getElementById('cwReveal');
  const showReveal = () => {
    const chip = document.querySelector('.as-chip');
    if (!chip) return;
    const r = chip.getBoundingClientRect();
    revealFab.style.left = `${Math.max(8, r.right - 96)}px`;
    revealFab.style.top = `${Math.max(8, r.top - 40)}px`;
    revealFab.hidden = false;   // 不定时消失（M2.2 实测 6s 太短，用户来不及点）：
    clearTimeout(cwRevealTimer); // 仅在外部点击或展开后收起
  };
  // chip 可能随时被 assistant 模块重建：用文档级委托（捕获任意现在/未来的 chip 点击），
  // 不依赖绑定时机，也不触碰 assistant 组件文件
  document.addEventListener('click', (e) => {
    const t = e.target;
    if (t && t.closest && t.closest('.as-chip')) showReveal();
  }, true);
  document.addEventListener('click', (e) => {
    if (!revealFab.hidden && !revealFab.contains(e.target)
        && !(e.target.closest && e.target.closest('.as-chip'))) {
      revealFab.hidden = true;
    }
  }, true);
  revealFab.addEventListener('click', (e) => {
    e.stopPropagation();
    revealFab.hidden = true;
    charExpandToggle(true);
  });

  // 对外 API（char-widget FAB 等触发源）
  window.__charExpand = {
    expand: () => charExpandToggle(true),
    collapse: () => charExpandToggle(false),
    toggle: () => charExpandToggle(localStorage.getItem(LS_CW_EXPAND) !== '1'),
  };
}

let healthTimer = 0;

// ── 导航状态（选中胶囊只在导航栏内部运动） ────────────────────
let activeNavId = '';
let navGoTimer = 0;
let navRecoverTimer = 0;
// 流畅度专项：SPA 导航序号。每次点击自增，转场收尾只服务最近一次导航。
let navSeq = 0;
let pressedTimer = 0;
let pressedEl = null;   // 按压反馈：清理由当前持有者执行，避免连点后旧项残留 nav-pressed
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
function schedulePress(el) {
  // 单槽定时器 + 显式持有者：连点 A→B 时先清掉 A 的类，再给 B 计时。
  if (pressedEl && pressedEl !== el) pressedEl.classList.remove('nav-pressed');
  pressedEl = el;
  clearTimeout(pressedTimer);
  pressedTimer = setTimeout(() => {
    if (pressedEl) pressedEl.classList.remove('nav-pressed');
    pressedEl = null;
  }, 520);
}

function activateNavTarget(next) {
  if (!next) return false;
  const prev = document.querySelector('.nav-item.active');
  if (prev === next) {
    next.classList.remove('nav-pressed'); void next.offsetWidth; next.classList.add('nav-pressed');
    schedulePress(next);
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

  schedulePress(next);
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
  // V5 精修：角色浮层默认不常驻；显式入口 #charReveal 负责呼出（Agent 灵动岛不受影响）。
  if (showWidget !== undefined) ensureCharWidget(showWidget);
}

export function mountShell({ active = '', title = '', sub = '', actions = '', parent = '', crumb = '', showWidget = false } = {}) {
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
      <button class="char-reveal" id="charReveal" type="button" title="呼出 Character 角色（与 Agent 灵动岛独立）"
              aria-label="呼出 Character 角色">${icon('smile', '', 13)}<span>呼出 Character</span></button>
    </div>`;
  // Character 显式入口：默认工作台不常驻角色浮层，用户主动点击可呼出。
  document.getElementById('charReveal')?.addEventListener('click', (e) => {
    e.stopPropagation();
    revealCharacter();
  });
  // 用户从浮层内点“隐藏”后，重新提供显式入口（不篡改业务数据）。
  document.addEventListener('click', (e) => {
    if (e.target?.closest?.('#cwHide')) {
      setTimeout(() => { const b = document.getElementById('charReveal'); if (b) b.hidden = false; }, 0);
    }
  });

  topbar.innerHTML = `
    <div class="crumb">
      <a href="/v5/pages/overview.html">RE.0</a>
      ${parentLabel ? `<span class="sep">/</span><span>${esc(parentLabel)}</span>` : ''}
      <span class="sep">/</span><b>${esc(title || '')}</b>
    </div>
    <div class="top-actions">
      ${actions}
      <button class="top-avatar" title="本机单用户工作区，无账户体系" aria-label="本机工作区">R0</button>
    </div>`;
  // V5 精修：灵动岛纳入顶栏流，不再以 fixed 独立覆盖 #connPill / R0 头像；
  // 服务状态唯一权威位置为左侧 #railSys（含工具数），顶栏不再重复一份。

  // P0：widget 注入/显隐统一走 Character Host（幂等；SPA 宿主模式后续页面也由此补救）
  ensureCharWidget(showWidget);
  // RE0-GLOBAL-AVATAR-002 M2.1：全身层 + 控制器全页面常驻（body 级；含助手 chip 浮现按钮）
  mountCharExpanded();
  hydrateIcons(document);
  hydrateMorphIcons(rail);
  initNavGroups(activeId);
  initNavMotion(activeId);
  initChrome();
  startHealthPolling();
  // RE0-DYNAMIC-ISLAND-001：全局灵动岛（消费 /api/v5/character 共享轮询；
  // 回退开关 localStorage['re0.island.off']='1'；样式由模块动态注入）
  const topActions = topbar.querySelector('.top-actions');
  mountAgentIsland({ host: topActions || document.body });
  // RE0-GLOBAL-ASSISTANT-VOICE-INTEGRATION-001：全局 AI 助手（Kujira 悬浮助手；
  // 复用既有对话台/语音播放器/8797 渲染器；失败静默降级不影响外壳与业务页）
  try { mountAssistant(); } catch { /* 旁路组件失败不影响主站 */ }
  // RE0-GPU-GOVERNANCE M8：GPU 资源面板归入左侧系统状态区，不再悬浮侵占视口。
  try { mountGpuPanel({ host: rail.querySelector('.rail-foot') || document.body }); } catch { /* 旁路组件失败不影响主站 */ }
  // SPA 路由启动：以当前文档作为首个路由状态，接管后续站内导航。
  startRouter();
  // 首帧完成后再收缩液体圆幕：此时导航选中项与页面内容均已落位。
  requestAnimationFrame(() => requestAnimationFrame(() => {
    playEnter({ activeItem: navItemOf(activeId) });
  }));
}

// ── 全站动效外壳：页面过渡 / 导航联动 / 顶栏滚动态 / 隐藏暂停 / 数字滚动 ──
let chromeReady = false;
let scrollEndTimer = 0;
function initChrome() {
  if (chromeReady) return;
  chromeReady = true;
  initNumberTicker(document);

  const topbar = document.getElementById('topbar');
  // 流畅度专项：滚动期间只切一次 html.re0-scrolling（CSS 暂停 sticky 玻璃层
  // 的实时背景采样与持续动画），滚动停止 140ms 后恢复原视觉。
  // 事件本身保持 passive；classList 状态不变时不写 DOM，避免滚动帧内样式失效。
  const onScroll = () => {
    topbar?.classList.toggle('scrolled', window.scrollY > 4);
    const root = document.documentElement;
    if (!window.__re0ProgrammaticScroll && !root.classList.contains('re0-scrolling')) {
      root.classList.add('re0-scrolling');
    }
    clearTimeout(scrollEndTimer);
    scrollEndTimer = setTimeout(() => root.classList.remove('re0-scrolling'), 140);
  };
  window.addEventListener('scroll', onScroll, { passive: true });
  topbar?.classList.toggle('scrolled', window.scrollY > 4);

  const syncHidden = () => {
    document.documentElement.classList.toggle('is-hidden', document.hidden);
    if (document.hidden) {
      clearTimeout(scrollEndTimer);
      document.documentElement.classList.remove('re0-scrolling');
    }
  };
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
        spa: true,
      });
    } else {
      startLeave({ origin: a, to: null, a: '#0b7d69', b: '#1f6fb8', spa: true });
    }
    armNavRecovery();
    const veil = veilApi();
    // 点击反馈必须先真正绘制一帧，再开始内容获取；否则命中缓存时
    // 内容会在同一帧内换入，圆幕从未被看见，体感就是“内容突然跳变”。
    requestAnimationFrame(() => routeNavigate(url.href, { veil }));
  });
}

/** 转场圆幕与路由的接合：离场不阻塞内容获取，进场在内容就位后收缩。 */
function veilApi() {
  const mine = ++navSeq;
  const startedAt = performance.now();
  return {
    async leave() {
      // startLeave 已在点击处理器里同步启动；不要再挂一个 120ms 定时器，
      // 快速连点时会残留一串无主 timer。
      return;
    },
    enter() {
      const begin = () => {
        // 快速连点：过期导航的收尾不得收缩正在扩张的圆幕。
        if (mine !== navSeq) return;
        // 等离场扩张真正走完再收缩：若内容命中缓存、在同一帧内就绪，
        // 立刻反向会把还未绘制的 scale 直接拉到某个值，视觉上是“啪”地一闪。
        // 120ms 是既有的离场预算，不是额外等待；内容在此期间已可交互。
        if (performance.now() - startedAt < LEAVE_MS + 12) {
          requestAnimationFrame(begin);
          return;
        }
        const fromScale = currentVeilScale();
        const root = document.documentElement;
        root.classList.remove('re0-nav-leaving');
        delete root.dataset.liquidLeaving;
        root.classList.add('re0-nav-enter');
        const done = playEnter({ activeItem: navItemOf(activeNavId), fromScale });
        // 转场完全收尾后才允许三维/WebGL 等重负载启动，避免动画中途冻结。
        Promise.resolve(done).then(() => {
          if (mine === navSeq) window.dispatchEvent(new CustomEvent('re0:transition-settled'));
        });
      };
      requestAnimationFrame(begin);
    },
  };
}

/**
 * 把重负载（WebGL 初始化 / 大图解码）排到转场完全收尾之后。
 * 直接进入页面（无转场）时立即执行；转场被异常中断时有兜底，不会永久等待。
 */
export function afterTransition(fn) {
  const root = document.documentElement;
  const inTransition = root.classList.contains('re0-nav-enter') || root.classList.contains('re0-nav-leaving');
  // 直达页面没有圆幕，但仍让出一帧，避免脚本执行阻塞首屏绘制。
  if (!inTransition) { requestAnimationFrame(fn); return; }
  let done = false;
  const run = () => {
    if (done) return;
    done = true;
    window.removeEventListener('re0:transition-settled', run);
    fn();
  };
  window.addEventListener('re0:transition-settled', run, { once: true });
  setTimeout(run, 1200);
}

/**
 * 前进/后退：先同步目标导航项并启动圆幕，再让 router 走同一 SPA 管道。
 * router 在 popstate 里调用此钩子；这样后退也有与点击一致的连续转场。
 */
window.__re0PopVeil = () => {
  const href = location.pathname + location.search;
  let id = '';
  for (const group of NAV_GROUPS) {
    const item = [...group.items, { id: group.id, href: group.href }]
      .find(x => x.href.split('?')[0] === location.pathname);
    if (item) { id = item.id; break; }
  }
  const target = navItemOf(id) || navItemOf(activeNavId);
  if (target) activateNavTarget(target);
  startLeave({
    origin: target || document.querySelector('.nav-item.active'),
    to: id || null,
    a: target?.dataset.navA, b: target?.dataset.navB, spa: true,
  });
  armNavRecovery();
  return veilApi();
};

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
