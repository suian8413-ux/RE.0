// RE.0 Agent 控制台：真实会话 / 计划 / 工具步骤 / 授权凭据 / 任务进度 / 结果。
// 供工作台、Agent 工作区、分割工作区、三维工作站复用；不做“万能聊天框”。
import { api, newClientMsgId, newSessionId, CONFIRM_TIMEOUT } from './api_client.js';
import { sampleFromTask } from './data/cases.js';
import {
  icon, esc, taskBadge, taskLabel, stepBadge, qcBadge, jawLabel, modeLabel,
  toast, modal, errorMessage, errorHint, fmtDate, fmtBytes,
} from './ui.js';
import { morphMarkup, hydrateMorphIcons, morphTo } from './morphicon.js';

const ALLOWED_EXT = ['.obj', '.stl', '.ply'];
const TYPE_LABEL = {
  chat: '回答', clarify: '需要补充', plan: '执行计划', task_result: '任务结果', error: '错误',
};
// 后端 plan.kind 即真实意图识别结果（src/agent/v5/intent.py）
// M3-E：牙科意图（只读分析 / 缺牙报告 / 修复记录与方案 / 多工具组合）
// 必须在此登记中文标签，否则计划卡会直接显示后端英文 kind。
const INTENT_LABEL = {
  model_inspect: '病例查看', jaw_classify: '自动判颌', segmentation: '牙齿分割',
  qc: '质量检查', export: '报告导出', workflow: '组合工作流',
  knowledge_query: '知识检索', capability_query: '能力查询',
  identity: '身份问答', chitchat: '对话', clarification: '需要补充',
  dental_analysis: '缺牙与修复几何分析', missing_analysis: '七态缺牙分析',
  restoration: '修复能力说明', restoration_status: '修复现状',
  restoration_record: '修复记录写入', restoration_plan: '修复方案记录单',
  dental_workflow: '牙科组合分析',
  validate_input: '输入校验', imaging_result: '分割结果', artifact_query: '产物查询',
  qc_report: 'QC 报告', task_status: '任务状态', imaging_collect: '产物登记',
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
        <button class="ac-mic" data-mic title="语音输入（本地识别）" aria-label="语音输入" aria-pressed="false">${morphMarkup('mic', { size: 16, spring: 'snappy', sw: 1.9 })}</button>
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
    if (!text) return null;
    const el = document.createElement('div');
    el.className = 'msg user';
    el.innerHTML = `<div class="msg-text">${esc(text)}</div>`;
    log.appendChild(el);
    scroll();
    return el;
  }

  // P3-UX P1-2：发送失败标记——消息未落库（服务端只存成功处理的请求），
  // 刷新后会消失；灰化+角标避免用户误以为已送达（幽灵气泡）。
  function markNotDelivered(el) {
    if (!el) return;
    el.classList.add('bounced');
    const t = el.querySelector('.msg-text');
    if (t && !t.dataset.bounced) {
      t.dataset.bounced = '1';
      const note = document.createElement('span');
      note.className = 'bounce-note';
      note.textContent = '（未送达——请重试；刷新后本条将消失）';
      t.appendChild(note);
    }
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
      // P3-UX P1-1/P2-2：按服务端逐文件结果区分成功/失败（部分成功不再被
      // 平均化）。服务端契约：{files:[{file_id, original_filename,…}],
      // errors:[{filename, error}]|null}（v5_agent_api.py:539-587）。
      const failed = new Map((d.errors || []).map(x => [x.filename, x.error]));
      for (const p of todo) {
        const hit = (d.files || []).find(x => x.original_filename === p.file.name);
        p.chip.classList.remove('uploading');
        if (hit) { p.fileId = hit.file_id; p.chip.classList.add('done'); }
        else {
          p.chip.classList.add('failed');
          p.failReason = failed.get(p.file.name)
            || '服务端未返回该文件的记录（可能重名或处理异常）';
        }
      }
      const ids = state.pendingFiles.filter(p => p.fileId).map(p => p.fileId);
      if (!ids.length) throw new Error('文件上传失败');
      return ids;
    } catch (e) {
      // 网络级失败：所有待传文件标记失败并记录原因（chip 保留，可重试）
      todo.forEach(p => {
        p.chip.classList.remove('uploading');
        p.chip.classList.add('failed');
        p.failReason = String(e?.message || e).slice(0, 120);
      });
      throw e;
    }
  }

  function clearAttachments() {
    // P3-UX P1-1：只清理已成功上传（有 fileId）的项——失败文件保留 chip
    // 与 failReason，用户可识别后修复重传，不会被静默丢弃。
    for (const p of state.pendingFiles) {
      if (p.fileId) p.chip.remove();
    }
    state.pendingFiles = state.pendingFiles.filter(p => !p.fileId);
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
    if (!c) { bar.hidden = true; bar.innerHTML = ''; delete bar.dataset.confirmSig; return; }
    // P0 §二根因修复：GrantAuthority.public_view 契约字段是 confirmation_token /
    // expires_at（绝对时间戳）；旧 ConfirmationLedger 时代的 token/expires_in_s
    // 字段已不存在——旧代码读 c.token 得 undefined，确认请求必然 403
    // 「需要服务端签发的确认票据」（用户报告：确认后一模块成功另一模块没票据）。
    const token = c.confirmation_token || c.token || '';
    const issued = c._issuedAt || Date.now();
    const left = Number.isFinite(c.expires_at)
      ? Math.max(0, Math.round(c.expires_at - Date.now() / 1000))
      : Math.max(0, Math.round((c.expires_in_s || 300) - (Date.now() - issued) / 1000));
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
    const cd = `${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}`;
    bar.hidden = false;

    // 交互稳定性：倒计时每秒只更新一个文本节点。旧实现每秒整段 innerHTML 重建，
    // 会摧毁 spinner 节点（旋转归零）、按钮 :active 按压态与键盘焦点。
    // 仅在「同一凭据 + 授权态」第一次渲染时建 DOM；倒计时/状态变化走增量路径。
    const sig = `${token}|${busy ? 1 : 0}`;
    if (bar.dataset.confirmSig === sig) {
      const cdEl = bar.querySelector('[data-countdown]');
      if (cdEl) cdEl.textContent = cd;
      return;
    }
    bar.dataset.confirmSig = sig;
    const note = busy
      ? '步骤正在执行，可能需要数分钟；进度会实时更新，完成后自动展示结果。'
      : `步骤 <b>${esc(c.step_id)}</b> 属于写操作，需要您的授权。凭据 <span data-countdown>${cd}</span> 后过期。`;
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
      const userEl = appendUser(`继续执行：${goal}`);
      await runChat({ text: `继续执行：${goal}`, action: 'replan', silentUser: true, onFail: () => markNotDelivered(userEl) });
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
        confirmationToken: c.confirmation_token || c.token || '',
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
      const userEl = appendUser(`调整目标：${text}`);
      await runChat({ text, action: 'replan', onFail: () => markNotDelivered(userEl) });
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
        // P1-05：任务已终态时撤下"等待授权"恢复条——历史重放的旧计划卡
        // 不应诱导用户对一个已经完成/失败的任务重新确认（票据也会被
        // 终态守卫拒绝）。
        if (['COMPLETED', 'FAILED', 'CANCELLED', 'INTERRUPTED'].includes(status)) {
          const resumeBar = root.querySelector('[data-confirm]');
          if (resumeBar && resumeBar.querySelector('[data-resume-replan]')) {
            resumeBar.hidden = true;
            resumeBar.innerHTML = '';
          }
        }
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
      // F2 统一错误反馈：真实错误 + 行动指引（不吞异常，指引只做引导）
      const hint = errorHint({ code: d.error_code, message: d.error_message });
      appendAgent(hint ? `${d.error_message || '请求失败'}。${hint}` : (d.error_message || '请求失败'), 'error');
      return;
    }
    const type = d.type || 'chat';
    const msg = d.message || {};
    const plan = d.plan || d.data?.plan || null;
    const status = d.task_status || (plan ? ({
      pending: 'CREATED', running: 'RUNNING', needs_confirmation: 'WAITING_FOR_CONFIRMATION',
      completed: 'COMPLETED', failed: 'FAILED', cancelled: 'CANCELLED', interrupted: 'INTERRUPTED',
    }[plan.status]) : null);

    if (msg.text) {
      appendAgent(msg.text, type);
      // RE0-SYSTEM-WIDE-AUDIT-001 P2：自动朗读通知钩子已随 TTS 系统移除
    }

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

  async function runChat({ text, action = null, token = null, fileIds = [], silentUser = false, onFail = null }) {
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
      const hint = errorHint(e);
      const msg = hint ? `${errorMessage(e)}。${hint}` : errorMessage(e);
      appendAgent(msg, 'error');
      toast(msg, 'error');
      if (onFail && e?.code !== 'TIMEOUT') onFail();
      // P1-2 边界：TIMEOUT 时请求可能已被后台受理（错误文案即"请勿连续
      // 重发"），不能标"未送达"误导用户；其余失败（网络/服务端拒绝）均未落库。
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
    // P3-UX P1-1：先上传后上屏——气泡口径=实际送达数；失败文件保留
    // chip（clearAttachments 只清成功项）并在上传阶段即时 toast。
    let fileIds = [];
    try {
      if (state.pendingFiles.length) fileIds = await uploadPending();
    } catch (e) {
      const hint = errorHint(e);
      const msg = hint ? `${errorMessage(e) || '文件上传失败'}。${hint}` : (errorMessage(e) || '文件上传全部失败，请检查网络后重试');
      toast(msg, 'error');
      appendAgent(msg, 'error');
      return;   // 全部失败：不上用户气泡（消息未发出，无幽灵）
    }
    const total = fileIds.length + state.pendingFiles.filter(p => !p.fileId).length;
    const failedNames = state.pendingFiles.filter(p => !p.fileId).map(p => p.file.name);
    let display = text || `已上传 ${fileIds.length} 个病例文件，请检查并给出建议`;
    if (state.pendingFiles.length && failedNames.length) {
      display = `已上传 ${fileIds.length}/${total} 个病例文件，失败：${failedNames.join('、')}，请检查并给出建议`;
    }
    if (failedNames.length) {
      toast(`以下文件未上传成功，已保留附件栏可重试：${failedNames.join('、')}`, 'error');
    }
    const userEl = appendUser(display);
    clearAttachments();   // P1-1：仅移除成功项；失败 chip 留在附件栏
    await runChat({ text: text || '', fileIds, onFail: () => markNotDelivered(userEl) });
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

  // ── 语音输入（RE0-SYSTEM-WIDE-AUDIT-001 P3）：本地 ASR（sherpa-onnx :8021，经 Flask 代理）──
  // 流程：getUserMedia 录音 → 浏览器端混单声道+线性重采样 16k → 编码 16-bit PCM wav
  // → POST /api/v5/asr/transcribe → 预览可编辑（用户保持控制权）→ 确认填入输入框。
  // 识别只产生文字，发送仍由用户点发送键；ASR 不可用/权限拒绝时明确提示，不影响文字输入。
  const micBtn = $('[data-mic]');
  let micSession = null;   // { stream, recorder, chunks, mime }
  function micCleanup(session) {
    try { session.recorder.state !== 'inactive' && session.recorder.stop(); } catch { /* 已停 */ }
    try { session.stream.getTracks().forEach(t => t.stop()); } catch { /* 已停 */ }
  }
  function micReset() {
    micSession = null;
    micBtn.classList.remove('recording');
    micBtn.setAttribute('aria-pressed', 'false');
    micBtn.title = '语音输入（本地识别）';
  }
  function blobToWav16k(blob) {
    return blob.arrayBuffer().then(buf => {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      const ctx = new Ctx();
      return ctx.decodeAudioData(buf).then(audio => {
        const rate = 16000;
        const n = Math.max(1, Math.round(audio.duration * rate));
        const ch = audio.numberOfChannels;
        const mono = new Float32Array(audio.length);
        for (let c = 0; c < ch; c++) {
          const d = audio.getChannelData(c);
          for (let i = 0; i < d.length; i++) mono[i] += d[i] / ch;
        }
        const out = new Float32Array(n);
        const step = audio.sampleRate / rate;
        for (let i = 0; i < n; i++) {
          const t = i * step;
          const i0 = Math.floor(t), i1 = Math.min(i0 + 1, audio.length - 1);
          out[i] = mono[i0] + (mono[i1] - mono[i0]) * (t - i0);
        }
        const buffer = new ArrayBuffer(44 + out.length * 2);
        const v = new DataView(buffer);
        const wstr = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
        wstr(0, 'RIFF'); v.setUint32(4, 36 + out.length * 2, true); wstr(8, 'WAVE');
        wstr(12, 'fmt '); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
        v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
        wstr(36, 'data'); v.setUint32(40, out.length * 2, true);
        let o = 44;
        for (let i = 0; i < out.length; i++, o += 2) {
          const s = Math.max(-1, Math.min(1, out[i]));
          v.setInt16(o, s < 0 ? s * 0x8000 : s * 0x7FFF, true);
        }
        return new Blob([buffer], { type: 'audio/wav' });
      }).finally(() => { try { ctx.close(); } catch { /* 已关 */ } });
    });
  }
  async function micFinish(session) {
    micBtn.classList.add('busy');
    try {
      const blob = new Blob(session.chunks, { type: session.mime || 'audio/webm' });
      const wav = await blobToWav16k(blob);
      const r = await fetch('/api/v5/asr/transcribe', {
        method: 'POST', headers: { 'Content-Type': 'audio/wav' }, body: await wav.arrayBuffer(),
      });
      const d = await r.json().catch(() => ({ ok: false, error: 'bad-response' }));
      if (!r.ok || !d.ok) {
        // P3-UX P2-3：服务端 hint（如 ASR 服务未启动的启动指引）真实存在
        // （asr_api.py:59）；旧写法 hint 两个分支都是空串（永不展示），已修复。
        toast(`语音识别失败：${d.error || r.status}${d.hint ? `（${d.hint}）` : ''}`, 'error');
        return;
      }
      const text = String(d.text || '').trim();
      if (!text) { toast('未识别到语音内容', 'info'); return; }
      // 预览可编辑：确认才写入输入框（不自动发送）
      const edited = await modal({
        title: '语音识别结果',
        subtitle: `本地识别 · ${d.duration_ms ?? '—'} ms · 可编辑后确认`,
        body: `<textarea class="textarea" data-asr-text rows="4" aria-label="识别文本">${esc(text)}</textarea>`,
        actions: [
          { id: 'cancel', label: '取消', kind: '' },
          { id: 'ok', label: '填入输入框', kind: 'primary' },
        ],
      });
      if (edited === 'ok' || edited === 1) {
        const ta = document.querySelector('[data-asr-text]');
        const finalText = String(ta?.value || text).trim();
        if (finalText) {
          input.value = finalText;
          input.dispatchEvent(new Event('input', { bubbles: true }));
          input.focus();
        }
      }
    } catch (e) {
      toast(`语音识别失败：${String(e?.message || e).slice(0, 80)}`, 'error');
    } finally {
      micBtn.classList.remove('busy');
    }
  }
  micBtn.addEventListener('click', async () => {
    if (micSession) {                       // 停止并转写
      const session = micSession;
      micReset();
      micCleanup(session);
      try { await micFinish(session); } catch { /* micFinish 内部已提示 */ }
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) { toast('当前环境不支持麦克风录音', 'error'); return; }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mime = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4']
        .find(m => window.MediaRecorder?.isTypeSupported?.(m)) || '';
      const recorder = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
      const session = { stream, recorder, chunks: [], mime: recorder.mimeType };
      recorder.ondataavailable = ev => { if (ev.data?.size) session.chunks.push(ev.data); };
      recorder.start(250);
      micSession = session;
      micBtn.classList.add('recording');
      micBtn.setAttribute('aria-pressed', 'true');
      micBtn.title = '停止录音并识别';
    } catch (e) {
      const denied = String(e?.name || '').includes('NotAllowed');
      toast(denied ? '麦克风权限被拒绝：请在浏览器地址栏授权后重试' : `录音启动失败：${String(e?.message || e).slice(0, 60)}`, 'error');
    }
  });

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
      let resumeTaskId = '';   // P0 §三：恢复后流程条也要接真实任务（onTask 经轮询触发）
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
            if (m.task_id) resumeTaskId = m.task_id;
          }
        }
      }
      // G4：重放结束后恢复"待确认"入口（服务端账本 token 不可复用是
      // 安全契约；此处走 replan 重新生成，不需要旧凭据）
      if (resumeCandidate) renderResumeBar(resumeCandidate);
      // P0 §三：重放最近任务 → 轮询把真实计划快照喂给 onTask，
      // 工作台流程条/任务信息随之恢复（中断/刷新后不再显示示意流程）。
      if (resumeTaskId) startPolling(resumeTaskId);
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
      // P3-UX P2-1：录音会话随组件销毁——停止 MediaRecorder 并释放
      // getUserMedia 轨道，避免切页后麦克风持续占用（只清理本组件持有的
      // micSession，不触碰其他组件的媒体资源）。
      if (micSession) {
        const session = micSession;
        micReset();
        micCleanup(session);
      }
    },
    openReplan,
    appendAgent,
  };
}
