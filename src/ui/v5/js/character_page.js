// RE.0 V5 Character 工作台页逻辑（CHAR-AUTO-002.1 Phase 5/6）
// 状态来源唯一：/api/v5/character（CharacterRuntime 快照 + task_events 事实源）。
import { createCharacterPoller, mapEventToMessage, characterState } from '/v5/js/character_client.js';
import { toast, icon, taskBadge, relTime } from '/v5/js/ui.js';
import { hbarChart, mountCharts } from '/v5/js/charts.js';

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
let diag = { polls: 0, eventsReceived: 0, lastEventAt: null, errors: 0, reconnects: 0, lastError: '' };
let lastData = null;
let tlFilter = 'all';

// ── 标签切换 ──
document.querySelectorAll('#cwTabs .cw-tab').forEach(btn => {
  btn.onclick = () => {
    document.querySelectorAll('#cwTabs .cw-tab').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    document.querySelectorAll('.cw-panel').forEach(p => p.classList.remove('active'));
    document.querySelector(`.cw-panel[data-panel="${btn.dataset.tab}"]`).classList.add('active');
  };
});

function setConnBadge(state) {
  const b = $('cwConnBadge');
  if (state === 'ok') { b.className = 'v5-badge b-success'; b.textContent = '已连接'; }
  else if (state === 'err') { b.className = 'v5-badge b-danger'; b.textContent = '连接异常'; }
  else { b.className = 'v5-badge b-neutral'; b.textContent = '连接中…'; }
}

function stageRender(stageEl, snap) {
  if (!stageEl) return;
  const cs = characterState(snap?.state);
  const glyph = stageEl.querySelector('.glyph span');
  const bubble = stageEl.querySelector('.bubble');
  stageEl.classList.toggle('executing', snap?.state === 'EXECUTING');
  if (glyph && glyph.textContent !== cs.glyph) {
    glyph.textContent = cs.glyph;
    glyph.classList.remove('pop');
    void glyph.offsetWidth;
    glyph.classList.add('pop');
  }
  if (bubble) {
    const tool = snap?.state === 'EXECUTING' && snap?.tool ? `（工具：${esc(snap.tool)}）` : '';
    const deg = snap?.is_degraded ? `<br><span style="color:var(--st-danger)">${icon('alert', '', 12)} 运行时曾降级</span>` : '';
    bubble.innerHTML = `${esc(cs.label)}${tool ? ' ' + tool : ''}${deg}<br>
      <span style="font-size:11px;color:var(--ink-3)">${esc(cs.desc)}</span>`;
  }
}

function kvRender(el, pairs) {
  if (!el) return;
  el.innerHTML = pairs.map(([k, v]) =>
    `<div class="k">${esc(k)}</div><div class="v">${v}</div>`).join('');
}

function timelineRender(el, events, { limit = 0, filter = 'all' } = {}) {
  if (!el) return;
  let list = events.slice().reverse(); // 最新在前
  if (filter !== 'all') list = list.filter(e => {
    const k = (mapEventToMessage(e) || {}).kind;
    return filter === k;
  });
  if (limit) list = list.slice(0, limit);
  el.innerHTML = list.length ? list.map(e => {
    const m = mapEventToMessage(e);
    const cls = m.kind === 'error' ? 'error' : m.kind === 'warn' ? 'warn' : m.kind === 'success' ? 'success' : '';
    const tagCls = { success: 'b-success', error: 'b-danger', warn: 'b-warning', tool: 'b-running', info: 'b-neutral' }[m.kind] || 'b-neutral';
    return `<div class="tl-row ${cls}"><span class="t">${esc(m.time)}</span>
      <span class="tag v5-badge ${tagCls}">${esc(e.event_type)}</span>
      <span class="txt">${esc(m.text)}${e.task_id ? ` · ${esc(e.task_id.slice(0, 18))}` : ''}</span></div>`;
  }).join('') : '<div class="v5-empty">暂无事件</div>';
}

function render(data) {
  diag.polls++;
  setConnBadge('ok');
  const snap = data.snapshot || {};
  // G2：规划期无事件词，后端经 phase_hint 显式给出；前端不自行推断
  const effState = (snap.state === 'THINKING' && data.phase_hint === 'planning')
    ? 'PLANNING' : (snap.state || '');
  const cs = characterState(effState);
  const events = data.events || [];
  diag.eventsReceived = events.length;
  if (events.length) diag.lastEventAt = events[events.length - 1].ts;

  // 总览
  const pet = data.pet || {};
  const runtimeOk = data.runtime_attached;
  $('ovRuntime').className = 'v5-badge ' + (runtimeOk ? 'b-success' : 'b-danger');
  $('ovRuntime').textContent = runtimeOk ? '运行时在线' : '未挂接';
  $('ovGlyph').textContent = cs.glyph;
  $('ovBubble').innerHTML = `${esc(cs.label)} — ${esc(cs.desc)}${snap.tool ? `（${esc(snap.tool)}）` : ''}`;
  const ovStage = $('ovStage');
  ovStage.classList.toggle('executing', snap.state === 'EXECUTING');
  kvRender($('ovStats'), [
    ['Agent 数量', 1], ['工作中', snap.state === 'EXECUTING' ? 1 : 0],
    ['等待确认', snap.state === 'WAITING_CONFIRMATION' ? 1 : 0],
    ['异常', snap.state === 'ERROR' ? 1 : 0],
    ['桌宠连接', pet.started ? '已连接' : '未启用/离线'],
  ]);
  $('ovAgents').innerHTML = `<div class="agent-row sel">
    <span class="v5-badge ${cs.cls}">${esc(cs.label)}</span>
    <span>RE.0 工作站（re0）</span>
    <span style="margin-left:auto;font-size:10px">${esc(snap.updated_at || '')}</span></div>`;
  kvRender($('ovNow'), [
    ['当前状态', cs.label], ['当前任务', esc(snap.task_id || '—')],
    ['任务状态', esc(snap.task_status || '—')], ['当前工具', esc(snap.tool || '—')],
    ['等待确认任务数', (snap.counters ? Object.keys(snap).length && (snap.task_id ? 1 : 0) : 0)],
    ['更新时间', esc(snap.updated_at || '—')],
  ]);
  kvRender($('ovPet'), [
    ['通道启用', pet.enabled === false ? '否' : '是'],
    ['写线程', pet.started ? '运行中' : '停止'],
    ['最近输出状态', esc(pet.last_state_word || '—')],
    ['通道错误', (pet.errors || []).length ? esc(pet.errors.join(',')) : '无'],
  ]);
  kvRender($('ovDiag'), [
    ['轮询次数', diag.polls], ['接收事件数', diag.eventsReceived],
    ['最近事件', diag.lastEventAt ? esc(String(diag.lastEventAt)) : '—'],
    ['连接错误', diag.errors], ['最近错误', esc(diag.lastError || '—')],
  ]);
  timelineRender($('ovRecent'), events, { limit: 8 });

  // 角色展示
  stageRender($('stStage'), snap);
  kvRender($('stProfile'), [
    ['角色 ID', esc(snap.profile?.character_id || '—')],
    ['显示名', esc(snap.profile?.display_name || '—')],
    ['渲染器', esc(snap.profile?.renderer || '—')],
    ['素材', esc(snap.profile?.asset_ref || '占位（P5 制作）')],
  ]);
  kvRender($('stInfo'), [
    ['状态', cs.label], ['任务', esc(snap.task_id || '—')],
    ['任务状态', esc(snap.task_status || '—')], ['工具', esc(snap.tool || '—')],
    ['降级', snap.is_degraded ? '是（曾降级）' : '否'],
    ['等待任务数', Array.isArray(snap.counters) ? '—' : '（见诊断 counters.seen）'],
  ]);

  // Agent 监控
  $('agList').innerHTML = `<div class="agent-row sel">
    <span class="v5-badge ${cs.cls}">${esc(cs.label)}</span> RE.0 工作站（re0）</div>`;
  kvRender($('agDetail'), [
    ['Agent ID', 're0'], ['在线', runtimeOk ? '是' : '否'],
    ['状态', cs.label], ['任务', esc(snap.task_id || '—')],
    ['工具', esc(snap.tool || '—')], ['最近更新', esc(snap.updated_at || '—')],
    ['消费事件数', snap.counters?.consumed ?? '—'], ['去重数', snap.counters?.duplicates ?? '—'],
    ['未知词', snap.counters?.unknown ?? '—'], ['吸收数', snap.counters?.protected ?? '—'],
    ['错误数', snap.counters?.errors ?? '—'],
  ]);
  const toolEvents = events.filter(e => e.event_type === 'step_started' || e.event_type === 'step_succeeded' || e.event_type === 'step_failed');
  timelineRender($('agTools'), toolEvents, { limit: 12 });

  // 时间线（含过滤）
  const kinds = ['all', 'info', 'tool', 'success', 'warn', 'error'];
  const tf = $('tlFilters');
  if (tf && !tf.childElementCount) {
    tf.innerHTML = kinds.map(k => `<span class="chip ${k === 'all' ? 'on' : ''}" data-k="${k}">${k === 'all' ? '全部' : { info: '信息', tool: '工具', success: '成功', warn: '注意', error: '错误' }[k]}</span>`).join('');
    tf.querySelectorAll('.chip').forEach(c => c.onclick = () => {
      tlFilter = c.dataset.k;
      tf.querySelectorAll('.chip').forEach(x => x.classList.toggle('on', x === c));
      timelineRender($('tlList'), events, { filter: tlFilter });
    });
  }
  $('tlCount').textContent = `共 ${events.length} 条（最近）`;
  timelineRender($('tlList'), events, { filter: tlFilter });

  // 事件类型分布（真实事件窗口统计；颜色与时间线徽标语义一致）
  const KIND_COLOR = { info: 'var(--st-idle)', tool: 'var(--st-running)', success: 'var(--st-success)', warn: 'var(--st-warning)', error: 'var(--st-danger)' };
  const KIND_LABEL = { info: '信息', tool: '工具', success: '成功', warn: '注意', error: '错误' };
  const kindCount = { info: 0, tool: 0, success: 0, warn: 0, error: 0 };
  events.forEach(e => {
    const k = (mapEventToMessage(e) || {}).kind;
    if (k in kindCount) kindCount[k]++;
  });
  const tlChart = $('tlChart');
  if (tlChart) {
    tlChart.innerHTML = hbarChart({
      title: '事件类型分布', unit: '条',
      items: Object.entries(kindCount).map(([k, n]) => ({ label: KIND_LABEL[k], value: n, color: KIND_COLOR[k] })),
      note: '统计当前事件窗口内各类事件的数量；工具事件越多代表 Agent 执行活动越密集。',
    });
    tlChart.hidden = false;
  }

  // 消息中心
  const msgEvents = events.slice().reverse().map(e => ({ e, m: mapEventToMessage(e) }))
    .filter(x => x.m.kind !== 'tool' || x.m.tool);
  $('msgList').innerHTML = msgEvents.length ? msgEvents.slice(0, 40).map(({ e, m }) => {
    const cls = m.kind === 'error' ? 'error' : m.kind === 'warn' ? 'warn' : m.kind === 'success' ? 'success' : '';
    return `<div class="tl-row ${cls}"><span class="t">${esc(m.time)}</span>
      <span class="txt">${esc(m.text)}${m.tool ? ` · ${esc(m.tool)}` : ''}</span></div>`;
  }).join('') : '<div class="v5-empty">暂无消息</div>';

  // 桌宠联动面板
  kvRender($('petHealth'), [
    ['通道启用', pet.enabled === false ? '否' : '是'],
    ['写线程', pet.started ? '<span class="badge-ok">运行中</span>' : '<span class="badge-bad">停止</span>'],
    ['写者锁', pet.writer_lock ? '持有（单写者）' : '未持有'],
    ['最近输出状态', esc(pet.last_state_word || '—')],
    ['已写事件', pet.wrote_any ? '是' : '否'],
    ['通道错误', (pet.errors || []).length ? `<span class="badge-bad">${esc(pet.errors.join(','))}</span>` : '无'],
  ]);
  timelineRender($('petEvents'), events, { limit: 10 });

  // 测试面板 + 诊断
  const tSnap = data.test?.snapshot;
  stageRender($('tStage'), tSnap);
  kvRender($('tDiag'), [
    ['API 状态', data.ok ? '<span class="badge-ok">正常</span>' : '<span class="badge-bad">异常</span>'],
    ['运行时挂接', data.runtime_attached ? '是' : '否'],
    ['轮询次数', diag.polls], ['接收事件数', diag.eventsReceived],
    ['最近事件', diag.lastEventAt ? esc(String(diag.lastEventAt)) : '—'],
    ['轮询错误', diag.errors], ['最近错误', esc(diag.lastError || '—')],
  ]);
  const tEv = data.test?.events || [];
  $('tEvents').innerHTML = tEv.length ? tEv.slice().reverse().map(e => {
    const csT = characterState(e.state);
    return `<div class="tl-row"><span class="t">${new Date(e.ts * 1000).toLocaleTimeString('zh-CN', { hour12: false })}</span>
      <span class="tag v5-badge ${csT.cls}">${esc(csT.label)}</span>
      <span class="txt">${esc(e.event_type)}${e.tool ? ` · ${esc(e.tool)}` : ''} → ${esc(e.target || '')}</span></div>`;
  }).join('') : '<div class="v5-empty">暂无测试事件</div>';
}

// 测试面板按钮
document.querySelectorAll('.test-grid [data-t]').forEach(btn => {
  btn.onclick = async () => {
    try {
      await api_char.characterTest({ target: btn.dataset.t, tool: $('testTool').value.trim() });
    } catch (e) { toast(e.message || '测试失败', 'error'); }
  };
});
document.querySelector('.test-grid [data-action="reset"]').onclick = async () => {
  try { await api_char.characterTest({ action: 'reset' }); }
  catch (e) { toast(e.message || '重置失败', 'error'); }
};

// api_char 引用（api_client 的 character 端点）
import { api as api_char } from '/v5/js/api_client.js';

import { registerCleanup } from '/v5/js/ui.js';

const charPoller = createCharacterPoller({
  intervalMs: 2000,
  onUpdate: render,
  onError: (e) => {
    if (e) { diag.errors++; diag.lastError = `${e.code || 'ERR'}: ${e.message || ''}`; setConnBadge('err'); }
  },
});
// SPA 离场清理：停止 Character 状态轮询。
registerCleanup(() => charPoller.stop());
mountCharts(document.body);

// ── 对话工作台（RE0-V5-FRONTEND-PERFORMANCE-ARCHITECTURE-001 决策 1.1）────────
// 原 Agent 工作区能力并入 Character：同一 createAgentConsole 组件、同一会话
// v5_session_re0、同一授权流；本页不建立第二套任务状态（当前任务/历史只是只读视图）。
import { createAgentConsole } from '/v5/js/agent_console.js';

const agentRoot = $('agentConsole');
if (agentRoot) {
  const sampleParam = new URLSearchParams(location.search).get('sample');

  const agent = createAgentConsole({
    root: agentRoot,
    sessionKey: 'v5_session_re0',
    greeting: '我是 RE.0 专业助手。可以查看病例、判颌、执行分割、质检、生成报告；写操作会生成计划并要求您授权。',
    chips: [
      sampleParam ? `查看病例 ${sampleParam} 的信息` : '查看病例信息',
      sampleParam ? `检查病例 ${sampleParam} 的质量` : '检查病例质量',
      '判断上颌还是下颌',
      '有哪些工具和能力',
    ],
    onTask: payload => {
      $('currentTaskBadge').innerHTML = taskBadge(payload.status);
      const steps = payload.plan?.steps || [];
      const done = steps.filter(s => ['succeeded', 'skipped'].includes(s.status)).length;
      $('currentTask').innerHTML = `
        <div class="kv">
          <span class="k">任务</span><span class="v mono">${esc(payload.task_id)}</span>
          <span class="k">状态</span><span class="v">${esc(payload.status)}</span>
          <span class="k">进度</span><span class="v">${done}/${steps.length} 步</span>
        </div>
        <div class="progress" style="margin-top:8px"><i style="width:${steps.length ? done / steps.length * 100 : 0}%"></i></div>
        <a class="btn btn-sm btn-block" style="margin-top:8px" href="/v5/pages/tasks.html?task=${encodeURIComponent(payload.task_id)}">查看任务详情</a>`;
    },
    onResult: () => loadChatHistory(),
  });

  // SPA 离场清理：停止控制台轮询与授权倒计时。
  registerCleanup(() => { try { agent.dispose(); } catch { /* 已清理 */ } });

  if (sampleParam) {
    agent.setContext(`<div class="row" style="gap:6px;flex-wrap:wrap"><b>当前关注病例</b><span class="mono">${esc(sampleParam)}</span>
      <a class="small" href="/v5/pages/viewer.html?sample=${encodeURIComponent(sampleParam)}">在三维工作站打开 →</a></div>`);
  }

  async function loadChatHistory() {
    try {
      const d = await api_char.taskList({ limit: 6 });
      const rows = d.tasks || [];
      $('historyList').innerHTML = rows.length ? rows.map(t => `
        <a class="list-row" style="padding:8px 0;text-decoration:none;color:inherit;display:flex" href="/v5/pages/tasks.html?task=${encodeURIComponent(t.task_id)}">
          <span class="main-cell">
            <span class="title" style="font-size:11.5px">${esc(String(t.goal || t.task_id).slice(0, 34))}</span>
            <span class="desc">${esc(relTime(t.recorded_at || t.created_at))} · ${esc(t.task_type || '')}</span>
          </span>
          <span class="tail">${taskBadge(t.status)}</span>
        </a>`).join('') : '<div class="empty-inline">暂无任务记录</div>';
    } catch (e) {
      $('historyList').innerHTML = `<div class="empty-inline">历史读取失败</div>`;
    }
  }
  loadChatHistory();
}
