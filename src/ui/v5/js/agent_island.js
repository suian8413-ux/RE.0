// agent_island.js — RE0-DYNAMIC-ISLAND-RESEARCH-AND-IMPLEMENTATION-001 正式组件
// 架构（技术决策报告）：Agent Runtime → /api/v5/character → 状态适配层（本模块） → 岛 UI
// 原则：
//   - 唯一真实状态来源 = /api/v5/character（复用 subscribeCharacter 共享轮询，零重复 poller）
//   - 不伪造进度百分比；不自行推断成功/失败（全部来自 snapshot.state / events）
//   - 不显示/不记录授权 token；确认操作 = 引导至既有确认流（Agent Workspace）
//   - 零新依赖；单实例；生命周期守卫与 rail_fx 同模式（reduced-motion / hidden / destroy）
// 命令式 API：mountAgentIsland() → { expand, collapse, setOverride, destroy }

import { subscribeCharacter } from './character_client.js';

const OFF_KEY = 're0.island.off';

/* ── 状态适配层：纯函数（唯一状态转换点） ─────────────────────────
   输入 = /api/v5/character 响应；输出 = 岛渲染模型。
   真实词表：snapshot.state ∈ CharacterState（models.py:32-41）
     IDLE/LISTENING/THINKING/PLANNING/EXECUTING/WAITING_CONFIRMATION/
     COMPLETED/WARNING/ERROR/OFFLINE
   phase_hint：'planning'（G2，规划期区分思考）                          */
export function mapCharacterToIsland(data) {
  const snap = data?.snapshot || {};
  const state = String(snap.state || 'OFFLINE').toUpperCase();
  const hint = String(data?.phase_hint || '').toLowerCase();
  const events = Array.isArray(data?.events) ? data.events : [];

  // 最近一条任务事件（task_events 行：event_id/task_id/ts/event_type/step_id/status/detail）
  const last = events.length ? events[events.length - 1] : null;

  let st, c, ai, title, sub, kind = 'none';
  const LBL = {
    IDLE: 'AI 待命', LISTENING: 'AI 待命', THINKING: '正在理解目标',
    PLANNING: '正在规划任务', EXECUTING: '正在执行任务',
    WAITING_CONFIRMATION: '等待你的确认', COMPLETED: '任务已完成',
    WARNING: '任务警告', ERROR: '任务执行失败', OFFLINE: 'Agent 离线',
  };
  const COLOR = { THINKING: 'var(--aux-violet, #6a5bc0)', PLANNING: 'var(--aux-violet, #6a5bc0)',
    EXECUTING: 'var(--st-running, #256fc4)', WAITING_CONFIRMATION: 'var(--st-warning, #a56a12)',
    COMPLETED: 'var(--st-success, #0b8a68)', WARNING: 'var(--st-warning, #a56a12)',
    ERROR: 'var(--st-danger, #b83730)' };

  switch (state) {
    case 'IDLE': case 'LISTENING':
      st = 'idle'; c = 'var(--st-idle, #60726a)'; ai = 'AI'; title = LBL.IDLE; break;
    case 'THINKING':
      st = hint === 'planning' ? 'plan' : 'think';
      c = 'var(--aux-violet, #6a5bc0)'; ai = 'AI'; kind = 'dots';
      title = st === 'plan' ? LBL.PLANNING : (last?.detail || LBL.THINKING).slice(0, 40);
      break;
    case 'PLANNING':
      st = 'plan'; c = 'var(--aux-violet, #6a5bc0)'; ai = 'AI'; kind = 'dots';
      title = last?.detail?.slice(0, 40) || LBL.PLANNING; break;
    case 'EXECUTING': {
      // 工具调用细分：最近事件为 step_started/tool_call 类 → TOOL_CALLING
      const t = String(last?.event_type || '');
      const toolish = /tool|step_started|export|collect/i.test(t);
      st = toolish ? 'tool' : 'run';
      c = 'var(--st-running, #256fc4)'; ai = 'AI'; kind = 'ring';
      title = (last?.detail || LBL.EXECUTING).slice(0, 44);
      sub = last?.step_id ? `step ${last.step_id}` : '';
      break;
    }
    case 'WAITING_CONFIRMATION':
      st = 'confirm'; c = 'var(--st-warning, #a56a12)'; ai = '🔒'; kind = 'none';
      title = (last?.detail || LBL.WAITING_CONFIRMATION).slice(0, 44);
      sub = '点击展开处理'; break;
    case 'COMPLETED':
      st = 'done'; c = 'var(--st-success, #0b8a68)'; ai = '✓';
      title = (last?.detail || LBL.COMPLETED).slice(0, 44);
      sub = '3 秒后收起'; break;
    case 'WARNING':
      st = 'warn'; c = 'var(--st-warning, #a56a12)'; ai = '!';
      title = (last?.detail || LBL.WARNING).slice(0, 44); break;
    case 'ERROR':
      st = 'fail'; c = 'var(--st-danger, #b83730)'; ai = '✕';
      title = (last?.detail || LBL.ERROR).slice(0, 44);
      sub = '展开查看详情'; break;
    default: // OFFLINE / 未知
      st = 'idle'; c = 'var(--st-idle, #60726a)'; ai = 'AI'; title = LBL.OFFLINE;
  }

  // 事件流：最近 3 条倒序，按 event_id 去重（幂等）
  const seen = new Set(); const feed = [];
  for (let i = events.length - 1; i >= 0 && feed.length < 3; i--) {
    const ev = events[i];
    const id = String(ev.event_id ?? `${ev.task_id}|${ev.ts}|${ev.event_type}`);
    if (seen.has(id)) continue;
    seen.add(id);
    feed.push({ type: String(ev.event_type || ''), detail: String(ev.detail || '').slice(0, 60),
                ts: String(ev.ts || '').slice(11, 19), taskId: String(ev.task_id || '') });
  }

  return { st, c, ai, title, sub: sub || '', kind, feed,
           taskId: last?.taskId || last?.task_id || String(last?.task_id || '') };
}

/* ── 组件：单实例挂载 ─────────────────────────────────────────── */
export function mountAgentIsland({ host = document.body } = {}) {
  if (window.__re0Island) return window.__re0Island;            // 单实例
  if (localStorage.getItem(OFF_KEY) === '1') return null;        // 回退开关
  // 样式注入：单点引入 island.css（免改 16 个页面 <head>；重复加载由浏览器去重）
  if (!document.querySelector('link[data-island-css]')) {
    const link = document.createElement('link');
    link.rel = 'stylesheet'; link.href = '/v5/css/island.css';
    link.setAttribute('data-island-css', '1');
    document.head.appendChild(link);
  }
  const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches;

  const root = document.createElement('div');
  root.className = 'agent-island';
  root.dataset.st = 'idle';
  root.setAttribute('role', 'status');
  root.setAttribute('aria-live', 'polite');
  root.setAttribute('tabindex', '0');
  root.setAttribute('aria-label', 'Agent 灵动岛：当前任务状态');
  root.innerHTML = `
    <span class="island-x" role="button" aria-label="收起">✕</span>
    <div class="island-compact" style="display:flex;align-items:center;gap:9px;min-width:0">
      <span class="island-ai" aria-hidden="true">AI</span>
      <span class="island-dots" style="display:none" aria-hidden="true"><i></i><i></i><i></i></span>
      <span class="island-ring" style="display:none" aria-hidden="true"></span>
      <span class="island-lbl">AI 待命</span>
      <span class="island-sub"></span>
      <span class="island-kbd">点击展开</span>
    </div>
    <div class="island-exp">
      <div class="island-sum">
        <span class="k">状态</span><span class="v" data-f="stv">—</span>
        <span class="k">最近事件</span><span class="v" data-f="ev1">—</span>
        <span class="k">时间</span><span class="v" data-f="ts1">—</span>
        <span class="k">任务</span><span class="v" data-f="task">—</span>
      </div>
      <div class="island-evs" data-f="feed"></div>
      <div class="island-ops">
        <span class="island-op pri" data-op="open">打开 Agent Workspace</span>
        <span class="island-op" data-op="confirm">处理待确认</span>
      </div>
    </div>`;
  host.appendChild(root);
  const $ = (sel) => root.querySelector(sel);

  // ── 渲染（按适配模型；expanded 时内容区复用同一模型） ──
  let expanded = false;
  let model = null;
  function render() {
    if (!model) return;
    const { st, c, ai, title, sub, kind, feed, taskId } = model;
    root.dataset.st = expanded ? 'expand' : st;
    root.style.setProperty('--island-c', c);
    const aiEl = $('.island-ai'); aiEl.textContent = ai;
    aiEl.style.color = c;
    $('.island-dots').style.display = kind === 'dots' ? 'flex' : 'none';
    $('.island-ring').style.display = kind === 'ring' ? 'block' : 'none';
    root.querySelectorAll('.island-dots i').forEach(el => el.style.background = c);
    $('.island-ring').style.borderTopColor = c;
    $('.island-lbl').textContent = title;
    $('.island-sub').textContent = expanded ? '' : sub;
    // 展开摘要（全部来自真实数据）
    const STV = { idle: '空闲', think: '思考中', plan: '规划中', run: '执行中',
      tool: '工具调用中', confirm: '等待确认', done: '已完成', fail: '执行失败', warn: '警告' };
    $('[data-f="stv"]').textContent = STV[st] || st;
    $('[data-f="stv"]').style.color = st === 'fail' ? 'var(--st-danger, #b83730)' : 'var(--ink, #12201b)';
    const ev1 = feed[0];
    $('[data-f="ev1"]').textContent = ev1 ? `${ev1.type} · ${ev1.detail || '—'}` : '—';
    $('[data-f="ev1"]').title = ev1 ? `${ev1.type} ${ev1.detail}` : '';
    $('[data-f="ts1"]').textContent = ev1?.ts || '—';
    $('[data-f="task"]').textContent = taskId || '—';
    $('[data-f="feed"]').innerHTML = feed.map(f =>
      `<div class="island-ev"><b>${esc(f.type)}</b> ${esc(f.detail)}<span>${esc(f.ts)}</span></div>`
    ).join('') || '<div class="island-ev"><b>—</b> 暂无事件</div>';
    // 确认操作仅在真实等待确认态出现
    const confirmOp = $('[data-op="confirm"]');
    confirmOp.style.display = st === 'confirm' ? '' : 'none';
  }
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g,
    (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));

  // ── 数据订阅：复用共享轮询（零新增 poller） ──
  // character_client 共享轮询契约：每次成功拉取后还会以 (null, null) 复调
  // 订阅者清障、失败时以 (null, error) 复调（扇出走同一订阅者集合）。
  // 因此 onData 必须双参守卫：err 真值 → 连接中断；空载荷 → 忽略（不是离线）。
  let lastSt = '';
  let doneTimer = 0;
  let popAnim = null;   // 状态切换微弹：重复触发先取消上一条，避免叠加跳变
  const onData = (data, err) => {
    if (err) {
      // 轮询失败：岛显示离线态（不编造状态）
      model = { st: 'idle', c: 'var(--st-idle, #60726a)', ai: 'AI', title: 'Agent 连接中断 · 重试中',
                sub: '', kind: 'none', feed: [], taskId: '' };
      render();
      return;
    }
    if (!data || !data.snapshot) return;   // 成功后的清障复调：忽略，不覆盖真实状态
    model = mapCharacterToIsland(data);
    // COMPLETED 短暂展示后回空闲：旧实现只 render()，model.st 仍是 done，
    // 渲染结果不变，岛会永久停在完成态。这里显式写入 idle 模型再渲染。
    if (model.st === 'done' && !expanded) {
      clearTimeout(doneTimer);
      doneTimer = setTimeout(() => {
        model = { st: 'idle', c: 'var(--st-idle, #60726a)', ai: 'AI', title: 'AI 待命',
                  sub: '', kind: 'none', feed: [], taskId: '' };
        lastSt = 'idle';
        render();
      }, 3000);
    } else if (model.st !== 'done') {
      clearTimeout(doneTimer);
    }
    if (model.st !== lastSt) {
      lastSt = model.st;
      if (!reduced && !expanded && root.dataset.st !== 'expand') {
        // 状态切换微弹：通过 WAAPI 在合成线程跑独立关键帧，既不写 inline transform
        // 与 :hover 争用，也不会被单 rAF 的样式折叠吞掉。重复触发先取消上一条。
        if (popAnim) popAnim.cancel();
        popAnim = root.animate(
          [{ transform: 'scale(1)' }, { transform: 'scale(.985)', offset: .45 }, { transform: 'scale(1)' }],
          { duration: 220, easing: 'cubic-bezier(.34,1.42,.64,1)' }
        );
      }
    }
    render();
  };
  // 订阅：错误经 onData(null, err) 统一处理（subscribeCharacter 以同一订阅者
  // 集合扇出更新与清障/错误，第二参数仅为契约占位）
  const unsub = subscribeCharacter(onData);

  // ── 交互 ──
  const openWorkspace = () => { location.href = '/v5/pages/character.html'; };
  root.addEventListener('click', (e) => {
    if (e.target.closest('.island-x')) { collapse(); return; }
    if (e.target.closest('[data-op="open"]')) { openWorkspace(); return; }
    if (e.target.closest('[data-op="confirm"]')) { openWorkspace(); return; } // 复用既有确认流入口
    expanded ? collapse() : expand();
  });
  root.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !expanded) { expand(); e.preventDefault(); }
    if (e.key === 'Escape' && expanded) { collapse(); e.preventDefault(); }
  });
  const onDocClick = (e) => { if (expanded && !root.contains(e.target)) collapse(); };
  document.addEventListener('click', onDocClick);

  function expand() { expanded = true; render(); }
  function collapse() { expanded = false; render(); }

  // ── 生命周期：hidden 时轮询由 character_client 退避；此处停掉完成回跳定时器 ──
  const onVis = () => { if (document.hidden) clearTimeout(doneTimer); };
  document.addEventListener('visibilitychange', onVis);

  const api = {
    expand, collapse,
    setOverride(patch) { Object.assign(model || {}, patch); render(); },
    destroy() {
      unsub(); document.removeEventListener('click', onDocClick);
      document.removeEventListener('visibilitychange', onVis);
      clearTimeout(doneTimer); root.remove(); window.__re0Island = null;
    },
  };
  window.__re0Island = api;
  return api;
}
