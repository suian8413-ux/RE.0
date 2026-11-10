// RE.0 Agent 控制台：真实会话 / 计划 / 工具步骤 / 授权凭据 / 任务进度 / 结果。
// 供工作台、Agent 工作区、分割工作区、三维工作站复用；不做“万能聊天框”。
import { api, newClientMsgId, newSessionId, CONFIRM_TIMEOUT } from './api_client.js';
import { sampleFromTask } from './data/cases.js';
import {
  icon, esc, taskBadge, taskLabel, stepBadge, qcBadge, jawLabel, modeLabel,
  toast, modal, errorMessage, fmtDate, fmtBytes,
} from './ui.js';
import { morphMarkup, hydrateMorphIcons, morphTo } from './morphicon.js';

const ALLOWED_EXT = ['.obj', '.stl', '.ply'];
const TYPE_LABEL = {
  chat: '回答', clarify: '需要补充', plan: '执行计划', task_result: '任务结果', error: '错误',
};
// 后端 plan.kind 即真实意图识别结果（src/agent/v5/intent.py）
const INTENT_LABEL = {
  model_inspect: '病例查看', jaw_classify: '自动判颌', segmentation: '牙齿分割',
  qc: '质量检查', export: '报告导出', workflow: '组合工作流',
  knowledge_query: '知识检索', capability_query: '能力查询',
  identity: '身份问答', chitchat: '对话', clarification: '需要补充',
};

export function createAgentConsole({
  root,
  sessionKey = 'v5_session',
  showHeader = true,
  greeting = '您好，我是 RE.0 医学影像助手。可以交办：病例信息、判颌、牙齿分割、质量检查、报告导出。',
  chips = ['这个病例的下颌牙齿分割并检查质量', '查看病例信息', '判断上颌还是下颌', '检查病例质量'],
  onTask = () => {},
  onResult = () => {},
  onSession = () => {},
} = {}) {
  const state = {
    sessionId: sessionStorage.getItem(sessionKey) || newSessionId(),
    pendingFiles: [],
    lastPlan: null,
    taskId: null,
    confirmation: null,
    confirmTimer: 0,
    pollTimer: 0,
    sending: false,
    authorizing: false,
    lastResultKey: '',
    disposed: false,
  };
  sessionStorage.setItem(sessionKey, state.sessionId);
  onSession(state.sessionId);

  root.classList.add('agent-console');
  root.innerHTML = `
    ${showHeader ? `
      <div class="ac-head">
        <div class="ac-identity">
          <span class="ac-avatar">${icon('agent', '', 17)}</span>
          <div><div class="ac-name">RE.0 智能助手</div><div class="ac-sub" data-conn>连接检测中…</div></div>
        </div>
        <span class="badge b-muted" data-session title="当前会话 ID">${esc(state.sessionId)}</span>
      </div>` : ''}
    <div class="ac-context" data-context hidden></div>
    <div class="ac-log" data-log aria-live="polite"></div>
    <div class="ac-attach" data-attach></div>
    <div class="ac-compose">
      <div class="ac-chips">${chips.map(c => `<button class="chip" data-fill="${esc(c)}">${esc(c)}</button>`).join('')}</div>
      <div class="ac-box">
        <button class="ac-attach-btn" data-pick title="添加病例文件（.obj / .stl / .ply）">${morphMarkup('plus', { size: 16, spring: 'snappy', sw: 1.8 })}</button>
        <textarea data-input rows="1" maxlength="4000" placeholder="描述目标，或拖入病例文件…" aria-label="消息输入"></textarea>
        <button class="ac-send" data-send title="发送">${morphMarkup('arrow-right', { size: 16, spring: 'snappy', sw: 1.9 })}</button>
      </div>
      <div class="ac-foot"><span>Enter 发送 · Shift+Enter 换行</span><span data-taskhint></span></div>
      <input type="file" data-file multiple accept=".obj,.stl,.ply" hidden>
    </div>
    <div class="ac-drop">松开以添加病例文件（.obj / .stl / .ply）</div>`;

  const $ = sel => root.querySelector(sel);
  const log = $('[data-log]');
  const input = $('[data-input]');
  const sendBtn = $('[data-send]');
  const attachBtn = $('[data-pick]');
  const attachBox = $('[data-attach]');
  const connEl = $('[data-conn]');
  const sendSlot = () => sendBtn.querySelector('.mico');
  const attachSlot = () => attachBtn.querySelector('.mico');
  hydrateMorphIcons(root);

  // ── 连接状态 ─────────────────────────────────────────────
  api.health().then(d => {
    if (!connEl) return;
    const ok = d.layers?.agent_core?.status === 'ok';
    connEl.innerHTML = `<span class="dot ${ok ? 'ok' : 'warn'}"></span>${ok ? '在线 · 工具已注册' : '服务降级'}`;
  }).catch(() => {
    if (connEl) connEl.innerHTML = '<span class="dot warn"></span>服务不可达';
  });

  // ── 基础渲染 ─────────────────────────────────────────────
  function scroll() { log.scrollTop = log.scrollHeight; }

  function appendUser(text) {
    text = String(text ?? '').trim();
    if (!text) return;
    const el = document.createElement('div');
    el.className = 'msg user';
    el.innerHTML = `<div class="msg-text">${esc(text)}</div>`;
    log.appendChild(el);
    scroll();
  }

  function appendAgent(text, type = 'chat', meta = '') {
    text = String(text ?? '').trim();
    if (!text) return;
    const el = document.createElement('div');
    el.className = 'msg agent' + (type === 'error' ? ' err' : '');
    el.innerHTML = `
      <div class="msg-tag">${esc(TYPE_LABEL[type] || '助手')}${meta ? ` · ${esc(meta)}` : ''}</div>
      <div class="msg-text">${esc(text)}</div>`;
    log.appendChild(el);
    scroll();
  }

  function appendNode(node) { log.appendChild(node); scroll(); }

  function clearNode(sel) { root.querySelectorAll(sel).forEach(n => n.remove()); }

  // ── 真实等待态：API 请求在途时才显示思考指示，响应到达立即移除 ──
  let thinkingEl = null;
  function showThinking() {
    if (thinkingEl) return;
    thinkingEl = document.createElement('div');
    thinkingEl.className = 'ac-thinking';
    thinkingEl.setAttribute('role', 'status');
    thinkingEl.setAttribute('aria-label', '等待服务端响应');
    thinkingEl.innerHTML = '<i></i><i></i><i></i>';
    log.appendChild(thinkingEl);
    scroll();
  }
  function hideThinking() {
    if (thinkingEl) { thinkingEl.remove(); thinkingEl = null; }
  }

  // ── 文件附件 ─────────────────────────────────────────────
  function syncAttachIcon() {
    morphTo(attachSlot(), state.pendingFiles.length ? 'check' : 'plus');
    attachBtn.title = state.pendingFiles.length
      ? `已添加 ${state.pendingFiles.length} 个文件，点击继续添加`
      : '添加病例文件（.obj / .stl / .ply）';
  }

  function addFiles(files) {
    for (const file of files) {
      const ext = '.' + (file.name.split('.').pop() || '').toLowerCase();
      if (!ALLOWED_EXT.includes(ext)) { toast(`不支持 ${file.name}（仅 .obj / .stl / .ply）`, 'error'); continue; }
      if (state.pendingFiles.some(p => p.file === file)) continue;
      const chip = document.createElement('span');
      chip.className = 'att-chip';
      chip.innerHTML = `${icon('file', '', 13)}<span class="att-name">${esc(file.name)}</span><button class="att-x" title="移除" aria-label="移除">${icon('close', '', 11)}</button>`;
      chip.querySelector('.att-x').onclick = () => {
        state.pendingFiles = state.pendingFiles.filter(p => p.file !== file);
        chip.remove();
        syncAttachIcon();
      };
      attachBox.appendChild(chip);
      state.pendingFiles.push({ file, chip });
    }
    syncAttachIcon();
  }

  async function uploadPending() {
    const todo = state.pendingFiles.filter(p => !p.fileId);
    if (!todo.length) return state.pendingFiles.map(p => p.fileId);
    todo.forEach(p => p.chip.classList.add('uploading'));
    try {
      const d = await api.uploadFiles(state.sessionId, todo.map(p => p.file));
      for (const p of todo) {
        const hit = (d.files || []).find(x => x.original_filename === p.file.name);
        p.chip.classList.remove('uploading');
        if (hit) p.fileId = hit.file_id;
        else p.chip.classList.add('failed');
      }
      const ids = state.pendingFiles.filter(p => p.fileId).map(p => p.fileId);
      if (!ids.length) throw new Error('文件上传失败');
      return ids;
    } catch (e) {
      todo.forEach(p => { p.chip.classList.remove('uploading'); p.chip.classList.add('failed'); });
      throw e;
    }
  }

  function clearAttachments() {
    state.pendingFiles.forEach(p => p.chip.remove());
    state.pendingFiles = [];
    syncAttachIcon();
  }

  // ── 计划卡片 ─────────────────────────────────────────────
  function planCard(plan, taskId, status) {
    clearNode('.ac-plan');
    if (!plan) return;
    state.lastPlan = plan;
    const steps = plan.steps || [];
    const done = steps.filter(s => s.status === 'succeeded' || s.status === 'skipped').length;
    const total = steps.length;
    const card = document.createElement('div');
    card.className = 'ac-plan';
    card.dataset.planId = plan.plan_id || '';
    card.innerHTML = `
      <div class="ac-plan-head">
        <div class="row" style="gap:8px">
          <span class="ac-plan-title">${icon('layers', '', 15)} 执行计划</span>
          <span class="badge b-neutral">v${esc(plan.version || plan.plan_version || 1)}</span>
          ${plan.kind ? `<span class="badge b-muted" title="后端意图识别 plan.kind">意图 · ${esc(INTENT_LABEL[plan.kind] || plan.kind)}</span>` : ''}
          ${status ? `<span data-plan-status>${taskBadge(status)}</span>` : ''}
        </div>
        <span class="small muted">${done}/${total} 步</span>
      </div>
      <div class="progress ac-progress"><i style="width:${total ? (done / total) * 100 : 0}%"></i></div>
      <div class="ac-steps">
        ${steps.map((s, i) => stepRow(s, i, total)).join('')}
      </div>
      <div class="ac-plan-foot">
        <span class="small muted">任务 ${esc(taskId || '—')}</span>
        <div class="row" style="gap:6px">
          <button class="btn btn-sm btn-quiet" data-replan>${icon('rotate', '', 13)} 调整目标</button>
          ${taskId ? `<a class="btn btn-sm btn-quiet" href="/v5/pages/tasks.html?task=${encodeURIComponent(taskId)}">任务详情 ${icon('chevron', '', 12)}</a>` : ''}
        </div>
      </div>
      <div class="ac-confirm" data-confirm hidden></div>`;
    appendNode(card);
    hydrateMorphIcons(card);
    card.querySelector('[data-replan]').onclick = openReplan;
    renderConfirmBar();
    syncPlanStatus(status);
    // 确认条/步骤渲染后才确定最终高度，再滚到底部一次
    setTimeout(scroll, 30);
    return card;
  }

  function stepRow(step, index, total) {
    const deps = (step.depends_on || []).length ? `依赖 ${step.depends_on.join(', ')}` : '';
    const optional = step.optional ? '可选' : '';
    const resultHint = step.error
      ? `<div class="ac-step-err">${esc(step.error)}</div>`
      : '';
    return `<div class="ac-step" data-step="${esc(step.step_id)}" data-status="${esc(step.status)}">
      <span class="ac-step-idx">${index + 1}</span>
      <div class="ac-step-body">
        <div class="ac-step-line">
          <span class="ac-step-name">${esc(step.description || step.action)}</span>
          <span data-step-badge>${stepBadge(step.status)}</span>
        </div>
        <div class="ac-step-meta">
          <span class="tool-tag">${step.status === 'succeeded' ? icon('check', '', 11) : morphMarkup('sparkle', { size: 11, spring: 'snappy', sw: 1.6 })} ${esc(step.action)}</span>
          ${deps ? `<span>${esc(deps)}</span>` : ''}
          ${optional ? `<span>${esc(optional)}</span>` : ''}
        </div>
        ${resultHint}
      </div>
    </div>`;
  }

  function updateSteps(plan, status) {
    const card = root.querySelector('.ac-plan');
    if (!card || !plan) return;
    const steps = plan.steps || [];
    const done = steps.filter(s => s.status === 'succeeded' || s.status === 'skipped').length;
    const bar = card.querySelector('.ac-progress i');
    if (bar) bar.style.width = `${steps.length ? (done / steps.length) * 100 : 0}%`;
    const counter = card.querySelector('.ac-plan-head .small');
    if (counter) counter.textContent = `${done}/${steps.length} 步`;
    for (const step of steps) {
      const row = card.querySelector(`[data-step="${CSS.escape(String(step.step_id))}"]`);
      if (!row) continue;
      const prev = row.dataset.status;
      row.dataset.status = step.status;
      const badge = row.querySelector('[data-step-badge]');
      if (badge) badge.innerHTML = stepBadge(step.status);
      // 工具图标：步骤真实成功 ⇒ sparkle morph 为 check（轮询事件驱动、一次性）
      if (step.status === 'succeeded' && prev && prev !== 'succeeded') {
        const slot = row.querySelector('.tool-tag .mico');
        if (slot) morphTo(slot, 'check');
      }
      const err = row.querySelector('.ac-step-err');
      if (step.error && !err) {
        const div = document.createElement('div');
        div.className = 'ac-step-err';
        div.textContent = step.error;
        row.querySelector('.ac-step-body')?.appendChild(div);
      }
    }
    syncPlanStatus(status);
  }

  function syncPlanStatus(status) {
    const card = root.querySelector('.ac-plan');
    if (!card || !status) return;
    const raw = String(status).toUpperCase();
    card.dataset.state = ['RUNNING', 'PLANNING'].includes(raw) ? 'running'
      : raw === 'COMPLETED' ? 'done' : '';
    const slot = card.querySelector('[data-plan-status]');
    if (slot) slot.innerHTML = taskBadge(status);
    const hint = root.querySelector('[data-taskhint]');
    if (hint) hint.textContent = status ? `任务状态：${taskLabel(status)}` : '';
  }

  // ── 授权确认（B005-R02：服务端一次性凭据） ─────────────────
  function setConfirmation(confirmation) {
    state.confirmation = confirmation || null;
    if (state.confirmTimer) { clearInterval(state.confirmTimer); state.confirmTimer = 0; }
    renderConfirmBar();
    if (state.confirmation) {
      state.confirmTimer = setInterval(() => {
        renderConfirmBar();
        if (!state.confirmation) { clearInterval(state.confirmTimer); state.confirmTimer = 0; }
      }, 1000);
    }
  }

  function renderConfirmBar() {
    const bar = root.querySelector('[data-confirm]');
    if (!bar) return;
    const c = state.confirmation;
    if (!c) { bar.hidden = true; bar.innerHTML = ''; return; }
    const issued = c._issuedAt || Date.now();
    const left = Math.max(0, Math.round((c.expires_in_s || 300) - (Date.now() - issued) / 1000));
    // 倒计时每秒重绘本栏；禁用态必须由 state 驱动，否则会把 authorize()
    // 设置的 disabled 冲掉，导致同一一次性票据被点击两次。
    const busy = !!state.authorizing;
    // 执行中即使凭据倒计时归零也不能显示「已过期」：票据已被消费，
    // 长任务（分割可能数分钟）仍在后台执行。
    if (!busy && left <= 0) {
      bar.hidden = false;
      bar.innerHTML = `<div class="ac-confirm-note danger">${icon('clock', '', 13)} 确认凭据已过期，请重新生成计划</div>`;
      return;
    }
    const lock = busy ? 'disabled' : '';
    const authorizeLabel = busy
      ? '<span class="spinner"></span> 授权中…'
      : `${icon('check', '', 13)} 授权并继续`;
    bar.hidden = false;
    const note = busy
      ? '步骤正在执行，可能需要数分钟；进度会实时更新，完成后自动展示结果。'
      : `步骤 <b>${esc(c.step_id)}</b> 属于写操作，需要您的授权。凭据 ${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')} 后过期。`;
    bar.innerHTML = `
      <div class="ac-confirm-note">
        ${icon('shield', '', 14)}
        <span>${note}</span>
      </div>
      <div class="ac-confirm-actions">
        <button class="btn btn-sm btn-ghost" data-reject ${lock}>拒绝</button>
        <button class="btn btn-sm btn-primary" data-authorize ${lock}>${authorizeLabel}</button>
      </div>`;
    bar.querySelector('[data-reject]').onclick = () => rejectPlan(bar);
    bar.querySelector('[data-authorize]').onclick = () => authorize();
  }

  // G4 凭据恢复条：页面刷新后，待确认计划经消息 metadata（脱敏）重放时展示。
  // 与 renderConfirmBar 共用 [data-confirm] 容器；任一真实凭据到达时由
  // setConfirmation→renderConfirmBar 覆盖本条。
  function renderResumeBar({ plan, confirmation }) {
    const bar = root.querySelector('[data-confirm]');
    if (!bar || state.confirmation) return;
    bar.hidden = false;
    const goal = plan.goal || '原目标';
    bar.innerHTML = `
      <div class="ac-confirm-note">
        ${icon('shield', '', 14)}
        <span>刷新前的计划仍在等待授权：步骤 <b>${esc(confirmation?.step_id || '')}</b>。
        原一次性凭据按安全契约不可复用，可按原目标重新生成计划。</span>
      </div>
      <div class="ac-confirm-actions">
        <button class="btn btn-sm btn-ghost" data-resume-dismiss>放弃</button>
        <button class="btn btn-sm btn-primary" data-resume-replan>重新生成计划并执行</button>
      </div>`;
    bar.querySelector('[data-resume-dismiss]').onclick = () => {
      bar.hidden = true; bar.innerHTML = '';
    };
    bar.querySelector('[data-resume-replan]').onclick = async (e) => {
      const btn = e.currentTarget;
      btn.disabled = true;
      bar.hidden = true;
      appendUser(`继续执行：${goal}`);
      await runChat({ text: `继续执行：${goal}`, action: 'replan', silentUser: true });
    };
  }

  async function authorize() {
    const c = state.confirmation;
    // 服务端一次性票据：分割可能同步执行数分钟，请求 pending 期间必须锁住
    // 入口。旧实现把 disabled 只挂在 DOM 上，1 秒后即被倒计时重绘冲掉。
    if (!c || state.authorizing) return;
    state.authorizing = true;
    state.sending = true;          // 执行期间禁止并发对话写入同一会话
    sendBtn.disabled = true;
    root.dataset.busy = '1';
    renderConfirmBar();
    // 长任务反馈：确认请求本身要等分割结束才返回，这里并行轮询任务状态，
    // 让步骤进度、当前 running 步骤在等待期间持续更新。
    if (state.taskId) startPolling(state.taskId);
    try {
      const d = await api.chat({
        sessionId: state.sessionId,
        message: `确认执行步骤 ${c.step_id}`,
        action: 'confirm',
        confirmationToken: c.token,
        clientMsgId: newClientMsgId(),
        timeout: CONFIRM_TIMEOUT,
      });
      // 旧票据已被消费：先清空，若响应带回下一步凭据由 handleReply 重新设置
      setConfirmation(null);
      handleReply(d, { silentUser: true });
      const planStatus = d?.plan?.status || '';
      if (planStatus === 'completed' || d?.task_status === 'COMPLETED') {
        toast('任务已完成', 'success');
      } else if (planStatus === 'failed' || d?.task_status === 'FAILED') {
        toast('任务未完成，请查看失败原因', 'error');
      } else {
        toast('已授权，任务继续执行', 'success');
      }
    } catch (e) {
      if (e?.code === 'TIMEOUT') {
        // 服务端可能仍在执行：保留轮询，提示用户以任务中心为准
        toast('确认请求等待超时；任务可能仍在执行，请查看任务进度或任务中心', 'info');
      } else {
        toast(errorMessage(e), 'error');
      }
    } finally {
      state.authorizing = false;
      state.sending = false;
      sendBtn.disabled = false;
      delete root.dataset.busy;
      renderConfirmBar();
    }
  }

  async function rejectPlan(bar) {
    const btn = bar?.querySelector('[data-reject]');
    if (state.authorizing || btn?.disabled) return;
    if (btn) btn.disabled = true;
    try {
      const d = await api.chat({
        sessionId: state.sessionId,
        message: '拒绝该计划',
        action: 'reject',
        clientMsgId: newClientMsgId(),
      });
      setConfirmation(null);
      handleReply(d, { silentUser: true });
      syncPlanStatus(null);
      toast('已拒绝该计划', 'info');
    } catch (e) {
      toast(errorMessage(e), 'error');
      if (btn) btn.disabled = false;
    }
  }

  function openReplan() {
    if (!state.lastPlan) return;
    modal({
      title: '调整执行目标',
      subtitle: `当前计划 v${state.lastPlan.version || state.lastPlan.plan_version || 1} 将被重新规划`,
      body: `<label class="label" for="replanText">新的目标</label>
             <textarea class="textarea" id="replanText" rows="4" placeholder="例如：只做上颌分割，不生成报告">${esc(state.lastPlan.goal || '')}</textarea>
             <div class="hint" style="margin-top:6px">重新规划会作废旧计划的全部待确认凭据。</div>`,
      actions: [{ label: '取消', className: 'btn-ghost' }, { label: '重新规划', className: 'btn-primary' }],
    }).then(async idx => {
      if (idx !== 1) return;
      const text = document.getElementById('replanText')?.value.trim();
      if (!text) { toast('请填写新的目标', 'error'); return; }
      appendUser(`调整目标：${text}`);
      await runChat({ text, action: 'replan' });
    });
  }

  // ── 任务进度与结果 ───────────────────────────────────────
  function startPolling(taskId) {
    if (!taskId) return;
    state.taskId = taskId;
    if (state.pollTimer) clearTimeout(state.pollTimer);
    const tick = async () => {
      if (state.disposed) return;
      try {
        const payload = await api.task(taskId);
        const status = payload.status || payload.task?.status;
        const plan = payload.plan;
        if (plan) updateSteps(plan, status);
        syncPlanStatus(status);
        onTask(payload);
        if (['COMPLETED', 'FAILED', 'CANCELLED', 'INTERRUPTED'].includes(status)) {
          state.pollTimer = 0;
          renderTaskResult(payload);
          return;
        }
        state.pollTimer = setTimeout(tick, 2200);
      } catch {
        state.pollTimer = setTimeout(tick, 5000);
      }
    };
    state.pollTimer = setTimeout(tick, 900);
  }

  // 只读工具的真实结构化结果（不臆造字段，缺什么就少显示什么）
  function renderStepResults(steps) {
    const blocks = [];
    for (const s of steps || []) {
      const r = s.result;
      if (!r || typeof r !== 'object' || s.status !== 'succeeded') continue;
      if (s.action === 'get_sample_info') {
        const m = r.manifest;
        const sid = r.sample_id || m?.sample_id || '';
        if (!m) {
          blocks.push(`<div class="small muted">该病例缺少 manifest.json，仅检测到 ${esc(r.tooth_count ?? 0)} 个 STL 产物。</div>`);
          continue;
        }
        const d = m.detected || {};
        blocks.push(`
          <div class="ac-result-grid">
            <div><span class="k">病例</span><b class="mono">${esc(sid)}</b></div>
            <div><span class="k">颌</span><b>${esc(jawLabel(m.jaw))}${d.jaw_confidence != null ? ` · ${(d.jaw_confidence * 100).toFixed(1)}%` : ''}</b></div>
            <div><span class="k">牙数</span><b>${esc(r.tooth_count ?? (m.fdi_ids || []).length)}</b></div>
            <div><span class="k">模式</span><b>${esc(modeLabel(m.mode))}</b></div>
          </div>
          <div class="small muted mono" style="margin-top:6px">FDI ${esc((m.fdi_ids || []).join(', ') || '—')}</div>
          <div class="row wrap" style="gap:6px;margin-top:8px">
            <a class="btn btn-sm btn-primary" href="/v5/pages/viewer.html?sample=${encodeURIComponent(sid)}">三维工作站</a>
            <a class="btn btn-sm" href="/v5/pages/qc.html?sample=${encodeURIComponent(sid)}">QC 报告</a>
            <a class="btn btn-sm" href="/v5/pages/cases.html?sample=${encodeURIComponent(sid)}">病例详情</a>
          </div>`);
      } else if (s.action === 'run_quality_control') {
        const reports = r.reports || [];
        const pass = reports.filter(x => x.overall === 'PASS').length;
        blocks.push(`<div class="row wrap" style="gap:8px">${qcBadge(r.overall)}<span class="small muted">${reports.length} 类检查 · ${pass} 类 PASS</span></div>
          ${r.note ? `<div class="small muted" style="margin-top:4px">${esc(r.note)}</div>` : ''}`);
      } else if (s.action === 'check_mesh') {
        const checks = r.checks || [];
        const pass = checks.filter(c => c.status === 'PASS').length;
        blocks.push(`<div class="row wrap" style="gap:8px">${qcBadge(r.overall)}<span class="small muted">${checks.length} 项检查 · ${pass} 项 PASS</span></div>
          ${checks.map(c => `<div class="row" style="justify-content:space-between;gap:10px;padding:4px 0;border-bottom:1px solid var(--line)">
            <span class="small">${esc(c.name)}</span>
            <span class="small muted truncate" style="max-width:62%">${esc(String(c.detail || '').slice(0, 60))}</span></div>`).join('')}`);
      } else if (s.action === 'detect_jaw') {
        blocks.push(`<div class="ac-result-grid">
          <div><span class="k">判颌</span><b>${esc(jawLabel(r.jaw))}</b></div>
          <div><span class="k">置信度</span><b>${r.confidence != null ? `${(r.confidence * 100).toFixed(1)}%` : '—'}</b></div>
          <div><span class="k">来源</span><b>${esc(r.source || '—')}</b></div>
        </div>`);
      } else if (s.action === 'explain_fdi') {
        blocks.push(`<div class="ac-result-grid">
          <div><span class="k">FDI</span><b class="mono">${esc(r.tooth_id ?? '—')}</b></div>
          <div><span class="k">名称</span><b>${esc(r.name || '—')}</b></div>
          <div><span class="k">牙弓 · 侧</span><b>${esc(r.arch || '—')} · ${esc(r.side || '—')}</b></div>
          <div><span class="k">模型覆盖</span><b>${r.supported_by_current_model ? '已覆盖' : '未覆盖'}</b></div>
        </div>`);
      } else if (s.action === 'search_docs') {
        const hits = r.results || [];
        blocks.push(hits.length
          ? `<div class="small muted">检索到 ${hits.length} 条文档引用（BM25）</div>` + hits.map(h => `
            <div class="ac-hit">
              <div class="ac-hit-title">${esc(h.heading || h.path || '')}</div>
              <div class="ac-hit-meta mono">${esc(h.path || '')}${h.lines ? `:${esc(h.lines)}` : ''}${h.score != null ? ` · BM25 ${esc(h.score)}` : ''}</div>
              <div class="ac-hit-text">${esc(String(h.text || '').slice(0, 240))}${String(h.text || '').length > 240 ? '…' : ''}</div>
            </div>`).join('')
          : '<div class="small muted">未检索到匹配文档。</div>');
      } else if (s.action === 'export_report') {
        const rel = String(r.zip_path || '').replace(/^.*?[\\/]output[\\/]/, '').split('\\').join('/');
        blocks.push(`<div class="ac-result-grid">
            <div><span class="k">报告包</span><b class="mono truncate">${esc(rel || '—')}</b></div>
            <div><span class="k">文件</span><b>${esc(r.file_count ?? '—')} 个</b></div>
            <div><span class="k">大小</span><b>${fmtBytes(r.size_bytes)}</b></div>
          </div>
          ${rel ? `<div class="row wrap" style="margin-top:8px"><a class="btn btn-sm btn-primary" href="/output/${encodeURI(rel)}">下载报告 zip</a></div>` : ''}`);
      } else if (s.action === 'query_task_history') {
        const rows = r.tasks || [];
        blocks.push(`<div class="small muted">命中 ${esc(r.total ?? rows.length)} 条任务记录</div>`);
      }
    }
    return blocks.join('<div class="divider" style="margin:8px 0"></div>');
  }

  function renderTaskResult(payload) {
    if (!payload) return;
    // 确认请求与进度轮询会并行到达终态：同一任务同一状态只渲染一张结果卡，
    // 避免长任务完成时出现重复结果或重复 onResult 回调。
    const resultKey = `${payload.task_id || ''}:${payload.status || ''}`;
    if (resultKey && state.lastResultKey === resultKey) return;
    state.lastResultKey = resultKey;
    const status = payload.status;
    const rescued = sampleFromTask(payload);
    const warning = rescued?.warning || '';
    const result = rescued?.result || payload.result || {};
    const plan = payload.plan || {};
    const steps = plan.steps || [];
    const done = steps.filter(s => s.status === 'succeeded' || s.status === 'skipped').length;

    const card = document.createElement('div');
    card.className = `ac-result ${status === 'COMPLETED' ? 'ok' : status === 'FAILED' ? 'fail' : ''}${warning ? ' warn' : ''}`;
    const sampleId = result.sample_id || '';
    // 部分任务快照顶层 tooth_count 未回填（为 0），用真实 FDI 数兜底
    const toothCount = Number(result.tooth_count) || (result.fdi_ids || []).length || null;
    const qc = result.qc_overall || result.qc?.overall;
    const kindLabel = INTENT_LABEL[plan.kind] || '';
    card.innerHTML = `
      <div class="ac-result-head">
        <span class="ac-result-title">${icon(status === 'COMPLETED' ? 'check' : 'alert', '', 15)} ${kindLabel ? `${esc(kindLabel)} · ` : ''}${esc(taskLabel(status))}</span>
        <span class="small muted">${done}/${steps.length} 步 · ${esc(payload.task_id || '')}</span>
      </div>
      ${payload.error ? `<div class="ac-step-err">${esc(payload.error)}</div>` : ''}
      ${warning ? `<div class="notice warn" style="margin-top:8px"><span class="i">!</span><span>${esc(warning)}</span></div>` : ''}
      ${sampleId ? `
        <div class="ac-result-grid">
          <div><span class="k">病例</span><b class="mono">${esc(sampleId)}</b></div>
          <div><span class="k">牙数</span><b>${toothCount ?? '—'}</b></div>
          <div><span class="k">判颌</span><b>${esc(jawLabel(result.jaw))}</b></div>
          <div><span class="k">模式</span><b>${esc(modeLabel(result.mode))}</b></div>
        </div>
        <div class="row wrap" style="gap:6px;margin-top:8px">
          ${qc ? qcBadge(qc) : ''}
          ${result.manifest_status ? `<span class="badge b-neutral">manifest ${esc(result.manifest_status)}</span>` : ''}
        </div>
        <div class="row wrap" style="gap:6px;margin-top:10px">
          <a class="btn btn-sm btn-primary" href="/v5/pages/viewer.html?sample=${encodeURIComponent(sampleId)}">${icon('cube', '', 13)} 打开三维工作站</a>
          <a class="btn btn-sm" href="/v5/pages/qc.html?sample=${encodeURIComponent(sampleId)}">QC 报告</a>
          <a class="btn btn-sm" href="/v5/pages/cases.html?sample=${encodeURIComponent(sampleId)}">病例详情</a>
        </div>${renderStepResults(steps) ? `<div class="divider" style="margin:9px 0"></div>${renderStepResults(steps)}` : ''}` : `
        ${renderStepResults(steps) || '<div class="small muted" style="margin-top:6px">本次任务没有可展示的结构化结果。</div>'}`}
    `;
    appendNode(card);
    onResult(payload);
  }

  // ── 知识检索结果 ─────────────────────────────────────────
  function renderKnowledge(data) {
    const hits = data?.hits?.results || data?.results || [];
    if (!hits.length) return;
    const card = document.createElement('div');
    card.className = 'ac-knowledge';
    card.innerHTML = `<div class="ac-knowledge-head">${icon('knowledge', '', 14)} 文档引用 <span class="small muted">${hits.length} 条</span></div>
      ${hits.map(h => `
        <div class="ac-hit">
          <div class="ac-hit-title">${esc(h.heading || h.path || '文档片段')}</div>
          <div class="ac-hit-meta mono">${esc(h.path || '')}${h.lines ? `:${esc(h.lines)}` : ''}${h.score != null ? ` · BM25 ${esc(h.score)}` : ''}</div>
          <div class="ac-hit-text">${esc(String(h.text || '').slice(0, 360))}${String(h.text || '').length > 360 ? '…' : ''}</div>
        </div>`).join('')}`;
    appendNode(card);
  }

  // ── 对话主流程 ───────────────────────────────────────────
  function handleReply(d, { silentUser = false } = {}) {
    if (!d) return;
    if (d.ok === false) {
      appendAgent(d.error_message || '请求失败', 'error');
      return;
    }
    const type = d.type || 'chat';
    const msg = d.message || {};
    const plan = d.plan || d.data?.plan || null;
    const status = d.task_status || (plan ? ({
      pending: 'CREATED', running: 'RUNNING', needs_confirmation: 'WAITING_FOR_CONFIRMATION',
      completed: 'COMPLETED', failed: 'FAILED', cancelled: 'CANCELLED', interrupted: 'INTERRUPTED',
    }[plan.status]) : null);

    if (msg.text) appendAgent(msg.text, type);

    if (d.data?.confirmation) {
      setConfirmation({ ...d.data.confirmation, _issuedAt: Date.now() });
    } else if (type !== 'plan') {
      // 非等待确认的响应不应继续展示旧凭据
      setConfirmation(null);
    }

    if (plan) planCard(plan, d.task_id, status);
    if (d.data?.hits || d.data?.results) renderKnowledge(d.data);
    if (d.task_id) startPolling(d.task_id);
    else if (type === 'task_result' && d.data?.report) {
      // 只读任务：无写操作、无 task_id 的情形，按报告直接展示
      appendAgent(`完成 ${d.data.report.steps?.filter(s => s.status === 'succeeded').length || 0} 个步骤。`, 'chat');
    }
  }

  async function runChat({ text, action = null, token = null, fileIds = [], silentUser = false }) {
    if (state.sending) return;
    state.sending = true;
    sendBtn.disabled = true;
    root.dataset.busy = '1';
    morphTo(sendSlot(), 'sparkle');
    showThinking();
    try {
      const d = await api.chat({
        sessionId: state.sessionId, message: text, clientMsgId: newClientMsgId(),
        action, confirmationToken: token, fileIds,
      });
      hideThinking();
      handleReply(d, { silentUser });
    } catch (e) {
      hideThinking();
      appendAgent(errorMessage(e), 'error');
      toast(errorMessage(e), 'error');
    } finally {
      hideThinking();
      state.sending = false;
      sendBtn.disabled = false;
      delete root.dataset.busy;
      morphTo(sendSlot(), 'arrow-right');
      input.focus();
    }
  }

  async function send() {
    const text = input.value.trim();
    if ((!text && !state.pendingFiles.length) || state.sending) return;
    input.value = '';
    input.style.height = 'auto';
    const display = text || `已上传 ${state.pendingFiles.length} 个病例文件，请检查并给出建议`;
    appendUser(display);
    try {
      let fileIds = [];
      if (state.pendingFiles.length) fileIds = await uploadPending();
      clearAttachments();
      await runChat({ text: text || '', fileIds });
    } catch (e) {
      appendAgent(errorMessage(e), 'error');
    }
  }

  function bindChips() {
    root.querySelectorAll('[data-fill]').forEach(c => {
      c.onclick = () => { input.value = c.dataset.fill; input.focus(); };
    });
  }
  bindChips();

  // ── 事件绑定 ─────────────────────────────────────────────
  sendBtn.onclick = send;
  input.addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); }
  });
  input.addEventListener('input', () => {
    input.style.height = 'auto';
    input.style.height = `${Math.min(input.scrollHeight, 120)}px`;
  });
  $('[data-pick]').onclick = () => $('[data-file]').click();
  $('[data-file]').addEventListener('change', e => { addFiles([...e.target.files]); e.target.value = ''; });
  root.addEventListener('dragover', e => { e.preventDefault(); root.classList.add('dragover'); });
  root.addEventListener('dragleave', e => {
    if (root.contains(e.relatedTarget)) return;
    root.classList.remove('dragover');
  });
  root.addEventListener('drop', e => {
    e.preventDefault(); root.classList.remove('dragover');
    if (e.dataTransfer?.files?.length) addFiles([...e.dataTransfer.files]);
  });

  // ── 历史恢复 ─────────────────────────────────────────────
  (async () => {
    try {
      const d = await api.messages(state.sessionId);
      const rows = d.messages || [];
      if (!rows.length) { appendAgent(greeting); return; }
      let resumeCandidate = null;
      for (const m of rows) {
        if (!String(m.content || '').trim() && !(m.metadata?.attachments?.length)) continue;
        if (m.role === 'user') {
          appendUser(m.metadata?.attachments?.length
            ? `${m.content}\n${m.metadata.attachments.map(a => `附件：${a.filename}`).join('\n')}`
            : m.content);
        } else {
          appendAgent(m.content, m.message_type === 'plan_card' ? 'plan' : m.message_type === 'task_result' ? 'task_result' : 'chat');
          const plan = m.metadata?.plan;
          if (plan) {
            planCard(plan, m.task_id, plan.status === 'needs_confirmation' ? 'WAITING_FOR_CONFIRMATION' : null);
            // G4 凭据恢复：待确认计划随消息落库（脱敏，无 token）——
            // 刷新后提供"重新生成计划"恢复入口（replan 不需要旧凭据）
            if (plan.status === 'needs_confirmation' && m.metadata?.confirmation) {
              resumeCandidate = { plan, confirmation: m.metadata.confirmation };
            }
          }
        }
      }
      // G4：重放结束后恢复"待确认"入口（服务端账本 token 不可复用是
      // 安全契约；此处走 replan 重新生成，不需要旧凭据）
      if (resumeCandidate) renderResumeBar(resumeCandidate);
    } catch {
      appendAgent(greeting);
    }
  })();

  return {
    send,
    submit(text) {
      input.value = text || '';
      input.dispatchEvent(new Event('input'));
      return send();
    },
    attachFiles(files) { addFiles([...files]); input.focus(); },
    setChips(items) {
      const row = root.querySelector('.ac-chips');
      if (!row || !Array.isArray(items)) return;
      row.innerHTML = items.map(c => `<button class="chip" data-fill="${esc(c)}">${esc(c)}</button>`).join('');
      bindChips();
    },
    focus: () => input.focus(),
    get sessionId() { return state.sessionId; },
    get taskId() { return state.taskId; },
    setContext(html) {
      const el = root.querySelector('[data-context]');
      if (!el) return;
      el.hidden = !html;
      el.innerHTML = html || '';
    },
    dispose() {
      state.disposed = true;
      if (state.pollTimer) clearTimeout(state.pollTimer);
      if (state.confirmTimer) clearInterval(state.confirmTimer);
    },
    openReplan,
    appendAgent,
  };
}
