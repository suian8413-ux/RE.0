// RE.0 V5 Character 工作台页逻辑
// 页面只保留「角色展示 + 对话」：状态来源唯一 /api/v5/character（快照 + task_events 事实源）。
// 对话能力来自 createAgentConsole（与 workbench/segment 同组件、同会话 v5_session_re0）。
import { createCharacterPoller, characterState } from '/v5/js/character_client.js';
import { toast, icon, taskBadge, relTime, registerCleanup } from '/v5/js/ui.js';
import { api as api_char } from '/v5/js/api_client.js';
import { createAgentConsole } from '/v5/js/agent_console.js';

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
let diag = { polls: 0, errors: 0, lastError: '' };
const TASK_STATUS = {
  CREATED: '已创建', PLANNING: '规划中', READY: '待执行', RUNNING: '执行中',
  WAITING_FOR_INPUT: '等待输入', WAITING_FOR_CONFIRMATION: '待确认',
  COMPLETED: '已完成', FAILED: '失败', CANCELLED: '已取消', INTERRUPTED: '已中断',
};
const RENDERER_LABEL = { workbench: '内置符号', ruic: '2D 形象', avatar: '2D 形象' };
const rendererLabel = r => RENDERER_LABEL[String(r || '').toLowerCase()] || r;

function setConnBadge(state) {
  const b = $('cwConnBadge');
  if (!b) return;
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
    glyph.classList.remove('pop'); void glyph.offsetWidth; glyph.classList.add('pop');
  }
  if (bubble) {
    const tool = snap?.state === 'EXECUTING' && snap?.tool ? `（工具：${esc(snap.tool)}）` : '';
    const deg = snap?.is_degraded ? `<br><span style="color:var(--st-danger)">${icon('alert', '', 12)} 服务降级</span>` : '';
    bubble.innerHTML = `${esc(cs.label)}${tool ? ' ' + tool : ''}${deg}<br>
      <span style="font-size:11px;color:var(--ink-3)">${esc(cs.desc)}</span>`;
  }
}

function kvRender(el, pairs) {
  if (!el) return;
  el.innerHTML = pairs.map(([k, v]) =>
    `<div class="k">${esc(k)}</div><div class="v">${v}</div>`).join('');
}

function render(data) {
  diag.polls++;
  setConnBadge('ok');
  const snap = data.snapshot || {};
  // 角色展示（舞台 + 角色信息）
  stageRender($('stStage'), snap);
  kvRender($('stProfile'), [
    ['显示名', esc(snap.profile?.display_name || '—')],
    ['当前形象', esc(rendererLabel(snap.profile?.renderer) || '—')],
    ['素材状态', snap.profile?.asset_ref ? '已配置' : '制作中'],
  ]);
}

const charPoller = createCharacterPoller({
  intervalMs: 2000,
  onUpdate: render,
  onError: (e) => {
    if (e) { diag.errors++; diag.lastError = `${e.code || 'ERR'}: ${e.message || ''}`; setConnBadge('err'); }
  },
});
registerCleanup(() => charPoller.stop());

// ── 对话工作台：与助手对话、下达任务（IA-16 契约）────────────────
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
      sampleParam ? `检查病例 ${sampleParam} 有没有缺牙` : '检查病例有没有缺牙',
      '判断上颌还是下颌',
      '有哪些工具和能力',
    ],
    onTask: payload => {
      $('currentTaskBadge').innerHTML = taskBadge(payload.status);
      const steps = payload.plan?.steps || [];
      const done = steps.filter(s => ['succeeded', 'skipped'].includes(s.status)).length;
      $('currentTask').innerHTML = `
        <div class="kv">
          <span class="k">状态</span><span class="v">${taskBadge(payload.status)}</span>
          <span class="k">进度</span><span class="v">${done}/${steps.length} 步</span>
        </div>
        <div class="progress" style="margin-top:8px"><i style="width:${steps.length ? done / steps.length * 100 : 0}%"></i></div>
        <a class="btn btn-sm btn-block" style="margin-top:8px" href="/v5/pages/tasks.html?task=${encodeURIComponent(payload.task_id)}">查看任务详情</a>`;
    },
    onResult: () => loadChatHistory(),
  });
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
            <span class="desc">${esc(relTime(t.recorded_at || t.created_at))}</span>
          </span>
          <span class="tail">${taskBadge(t.status)}</span>
        </a>`).join('') : '<div class="empty-inline">暂无任务记录</div>';
    } catch (e) {
      $('historyList').innerHTML = `<div class="empty-inline">历史读取失败</div>`;
    }
  }
  loadChatHistory();
}
