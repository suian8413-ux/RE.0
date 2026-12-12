// RE0-GLOBAL-ASSISTANT-VOICE-INTEGRATION-001 · 全局 AI 助手运行时
// 职责：全页面可呼出的看板娘助手（Kujira 活体头像 + 真实本地模型对话 + 角色状态联动）。
// 模式：照 mountAgentIsland 先例 —— 单例守卫 / 动态注入 CSS / body 直挂 / localStorage 回退开关。
// 边界（审计约束）：
//   - Conversation Adapter = 复用 createAgentConsole 工厂（agent_console.js，非新实现）；
//   - Kujira Adapter = 8797 渲染器 embed=1 iframe（Leader/Standby 协议自理，全局唯一画布归口）；
//   - 状态覆盖（speaking）走 /api/v5/character/avatar/state（composer 20s 新鲜期自动回落）；
//   - 任何失败静默降级：对话/角色互不阻塞。
// RE0-SYSTEM-WIDE-AUDIT-001 P2：旧声音输出（voicePlayer/TTS/自动朗读）已按用户授权整体移除；
// 本文件语音面板/播报/speaking 覆盖同步退出，看板娘视觉与对话能力不受影响。

import { createAgentConsole } from '../agent_console.js';
import { subscribeCharacter } from '../character_client.js';

const CSS_HREF = '/v5/css/assistant_panel.css';
const RENDERER_URL = 'http://127.0.0.1:8797/avatar-control.html?embed=1';
const LS_KILL = 're0.assistant.off';
const LS_SIZE = 're0.assistant.size';
const SESSION_KEY = 'v5_session_re0';   // 与 character.html 对话台同一会话：统一历史
const RENDERER_PROBE_MS = 10000;        // 渲染端在线时的探活节奏
const RENDERER_DOWN_PROBE_MS = 30000;   // 渲染端不可用时降频（原 10s 恒定轮询，实测每次都失败）
const RENDERER_RELOAD_AFTER = 3;        // 连续失联 N 次重载 iframe（自愈）
const ANNOUNCE_TEXT_GAP_MS = 30000;

const STATE_LABEL = {
  IDLE: '空闲', THINKING: '思考中', EXECUTING: '任务执行中',
  WAITING_CONFIRMATION: '等待您确认', SUCCESS: '任务完成', ERROR: '任务异常',
};

export function mountAssistant({ host = document.body } = {}) {
  if (typeof window === 'undefined') return null;
  if (window.__re0Assistant) return window.__re0Assistant;        // 单例守卫（灵动岛先例）
  try { if (window.localStorage.getItem(LS_KILL) === '1') return null; } catch { /* 隐私模式 */ }

  injectCss();

  const root = document.createElement('div');
  root.id = 're0Assistant';
  root.innerHTML = `
    <button class="as-chip" data-chip data-state="" data-renderer="down"
            title="Kujira · RE.0 助手（点击展开/收起）" aria-label="呼出 AI 助手" aria-expanded="false">
      <span class="as-fallback" aria-hidden="true">🐟</span>
    </button>
    <section class="as-panel" data-panel hidden aria-label="Kujira 助手面板">
      <header class="as-head">
        <div class="as-title">
          <span class="as-name">Kujira · RE.0 助手</span>
          <span class="as-sub" data-sub>真实对话 · 本地模型 · 角色联动</span>
        </div>
        <span class="as-spacer"></span>
        <button class="as-btn" data-reset title="角色回正">回正</button>
        <button class="as-btn" data-size-btn title="切换面板尺寸">尺寸</button>
        <button class="as-btn" data-minimize title="收起面板">收起</button>
      </header>
      <div class="as-announce" data-announce hidden></div>
      <div class="as-console" data-console></div>
    </section>`;
  host.appendChild(root);

  const $ = sel => root.querySelector(sel);
  const chip = $('[data-chip]');
  const panel = $('[data-panel]');
  const sub = $('[data-sub]');
  const announceEl = $('[data-announce]');

  // ── Conversation Adapter：真实对话台（复用工厂；showHeader=false 紧凑嵌入） ──
  let consoleApi = null;
  try {
    consoleApi = createAgentConsole({
      root: $('[data-console]'),
      sessionKey: SESSION_KEY,
      showHeader: false,
      greeting: '我是 Kujira，RE.0 全局助手。病例信息、判颌、分割、质检、报告都可以交办；'
        + '写操作会生成计划并请求授权。',
      chips: ['查看病例信息', '有哪些工具和能力', '当前任务进展如何', '判断上颌还是下颌'],
      onTask: () => { /* 计划卡/授权条由控制台自理；全局状态另有订阅 */ },
    });
  } catch (e) {
    console.warn('[assistant] 对话台创建失败（文字输入不可用，面板其余功能不受影响）', e);
    sub.textContent = '对话服务不可用';
  }

  // RE0-SYSTEM-WIDE-AUDIT-001 P2：Voice Adapter（claimVoice/语音按钮）已随 TTS 移除。
  // 页面脚本可能在导航时重建：re0:page-mounted 时重申页面上下文注入。
  window.addEventListener('re0:page-mounted', () => { injectPageContext(); });

  // ── Kujira Adapter：渲染端健康自愈（avatar.html 先例）＋回正 ──
  // 流畅度专项：渲染端不可达时不再每 10s 失败重连 + 每 3 次重载重型 iframe。
  // iframe 仅在探活成功时按需创建；失联探测降频到 30s，服务恢复后自动回到 10s。
  let rendererMiss = 0;
  let probeTimer = 0;
  function ensureRendererFrame() {
    if (chip.querySelector('iframe')) return;
    const f = document.createElement('iframe');
    f.title = 'Kujira 渲染（RuiC-2D 运行时）';
    f.allow = 'autoplay';
    f.loading = 'lazy';
    f.tabIndex = -1;
    f.src = RENDERER_URL;
    chip.insertBefore(f, chip.firstChild);
  }
  async function probeRenderer() {
    try {
      await fetch(RENDERER_URL, { method: 'GET', mode: 'no-cors', cache: 'no-store' });
      const wasDown = chip.dataset.renderer !== 'up';
      chip.dataset.renderer = 'up';
      rendererMiss = 0;
      if (wasDown) ensureRendererFrame();
    } catch {
      rendererMiss += 1;
      chip.dataset.renderer = 'down';
      if (rendererMiss >= RENDERER_RELOAD_AFTER) {
        rendererMiss = 0;
        try { const f = chip.querySelector('iframe'); if (f && f.src) f.src = f.src; } catch { /* 重载失败下轮再试 */ }
      }
    }
  }
  function scheduleProbe() {
    clearTimeout(probeTimer);
    probeTimer = setTimeout(async () => {
      await probeRenderer();
      scheduleProbe();
    }, chip.dataset.renderer === 'up' ? RENDERER_PROBE_MS : RENDERER_DOWN_PROBE_MS);
  }
  probeRenderer().then(scheduleProbe);

  $('[data-reset]').addEventListener('click', async () => {
    try { await fetch('/api/v5/character/avatar/reset', { method: 'POST' }); } catch { /* 桥不可达：静默 */ }
  });

  // ── 尺寸（M5：可调整；记忆） ──
  try {
    const savedSize = window.localStorage.getItem(LS_SIZE);
    if (savedSize) panel.dataset.size = savedSize;
  } catch { /* 隐私模式 */ }
  // 注意：按钮用 data-size-btn —— data-size 留给 panel 自身的 CSS 钩子，
  // 避免 dataset.size 写入后 querySelector 歧义命中 panel（E2E 实证 bug）。
  $('[data-size-btn]').addEventListener('click', () => {
    const order = ['', 's', 'l'];
    const cur = order.indexOf(panel.dataset.size || '');
    panel.dataset.size = order[(cur + 1) % order.length] || '';
    try { window.localStorage.setItem(LS_SIZE, panel.dataset.size); } catch { /* 忽略 */ }
  });

  // ── 展开 / 收起 / 隐藏 ──
  function setPanel(open) {
    panel.hidden = !open;
    chip.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (open) { panel.classList.remove('as-enter'); void panel.offsetWidth; panel.classList.add('as-enter'); }
  }
  chip.addEventListener('click', () => setPanel(panel.hidden));
  $('[data-minimize]').addEventListener('click', () => setPanel(false));
  window.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !panel.hidden) setPanel(false);   // Esc 收起（M5 键盘交互）
  });

  // ── Event Coordinator（P2 后仅保留任务状态染色；speaking 覆盖随语音移除） ──
  function assertState(state) {
    try {
      fetch('/api/v5/character/avatar/state', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ state }),
      }).catch(() => { /* 静默：角色状态不阻塞 */ });
    } catch { /* 静默 */ }
  }

  // ── Context Adapter + 任务播报（M9）：订阅共享角色轮询（零新增轮询） ──
  let prevState = '';
  let lastTextAnnounce = Object.create(null);
  try {
    subscribeCharacter((d) => {
      const snap = (d && d.snapshot) || {};
      const cur = String(snap.state || '');
      chip.dataset.characterState = cur;
      applyChipState();
      maybeAnnounce(cur, snap);
      prevState = cur;
    });
  } catch { /* 共享轮询不可用：面板仍可用 */ }

  function applyChipState() {
    // 优先级：任务等待确认 > 任务错误 > 思考中 > 无
    let state = '';
    const cs = chip.dataset.characterState || '';
    if (cs === 'WAITING_CONFIRMATION') state = 'waiting';
    else if (cs === 'ERROR') state = 'error';
    else if (cs === 'THINKING') state = 'thinking';
    if (chip.dataset.state !== state) chip.dataset.state = state;
  }

  function maybeAnnounce(cur, snap) {
    if (!cur || cur === prevState) return;
    const kind = cur === 'WAITING_CONFIRMATION' ? 'waiting'
      : cur === 'ERROR' ? 'error'
      : cur === 'SUCCESS' ? 'success' : '';
    if (!kind) return;                                    // 执行中不播报（进度在控制台可见）
    const taskId = String(snap.task_id || '');
    const label = STATE_LABEL[cur] || cur;
    const now = Date.now();
    const gap = kind === 'waiting' ? 30000 : ANNOUNCE_TEXT_GAP_MS;
    if (lastTextAnnounce[kind] && now - lastTextAnnounce[kind] < gap) return;
    lastTextAnnounce[kind] = now;
    showAnnounce(kind, taskId ? `任务 ${taskId.slice(0, 12)}… ${label}` : label);
    // RE0-SYSTEM-WIDE-AUDIT-001 P2：语音播报分支已随 TTS 移除（文本条播报保留）
  }

  function showAnnounce(kind, text) {
    announceEl.hidden = false;
    announceEl.dataset.kind = kind === 'waiting' ? 'warn' : kind;
    announceEl.textContent = text;
    clearTimeout(showAnnounce._t);
    showAnnounce._t = setTimeout(() => { announceEl.hidden = true; }, 12000);
  }

  // ── Context Adapter：当前页面注入对话上下文（console setContext） ──
  function injectPageContext() {
    if (!consoleApi) return;
    try {
      const page = document.body.dataset.page || '';
      if (page) consoleApi.setContext(`<span style="font-size:11px;color:var(--ink-3)">当前页面：${page.replace(/^\w/, c => c.toUpperCase())}</span>`);
    } catch { /* 上下文装饰失败不影响对话 */ }
  }
  injectPageContext();

  const api = { root, chip, panel, open: () => setPanel(true), close: () => setPanel(false) };
  window.__re0Assistant = api;
  return api;
}

function injectCss() {
  if (document.querySelector(`link[href="${CSS_HREF}"]`)) return;   // 已注入（灵动岛先例）
  const link = document.createElement('link');
  link.rel = 'stylesheet';
  link.href = CSS_HREF;
  document.head.appendChild(link);
}
