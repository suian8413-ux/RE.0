// RE.0 V5 统一 API Client（前端唯一网络出口）
// 所有页面经此访问后端，禁止自行 fetch/拼业务 URL。

const DEFAULT_TIMEOUT = 15000;
// RE0-FILE-REQUEST-TIMEOUT-AND-BUG-AUDIT-001（2026-11-15）：chat 超时与后端预算对齐。
// 根因实证（docs/audit/FILE-TIMEOUT-ROOT-CAUSE.md）：RE0_AGENT_BRAIN=on 时
// /api/v5/chat 同步执行 4B decide_initial，后端自身预算 300s（src/agent/v5/brain/client.py:34
// timeout=300）；共享 GPU 显存高压下 4B 生成实测退化 ~15 倍（96 token ≈ 50s， Brain 探针实测
// 252.6s 成功返回）。旧值 40s 使「上传文件后提问」必然在前端误报「请求超时」，而后端
// 实际完成并落库（故障会话 s_b84d067b：用户消息 09:06:58 → 回复落库 09:09:30，共 152s）。
// 与 CONFIRM_TIMEOUT 同一失败模式（下方注释），同解法：对齐后端预算 + 余量。
// 后端可能的最坏路径 = brain 300s 超时 + 规则回退，330s 覆盖之。
const CHAT_TIMEOUT = 330 * 1000;
// 授权确认会在服务端同步执行分割（工具超时 900s）+ 后续 QC。
// 旧值 40s 会让慢病例在前端被 AbortController 主动中断，但服务端仍在执行，
// 造成「页面报超时、任务实际还在跑」的假失败。这里与后端工具预算对齐，
// 并保留足够余量；等待期间 UI 会并行轮询任务进度。
export const CONFIRM_TIMEOUT = 25 * 60 * 1000;

async function request(method, path, opts = {}) {
  const { body, params, timeout = DEFAULT_TIMEOUT, signal } = opts;
  const url = new URL(path, window.location.origin);
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined && v !== null && v !== '') url.searchParams.set(k, v);
    }
  }
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  if (signal) signal.addEventListener('abort', () => controller.abort());
  try {
    const isForm = (typeof FormData !== 'undefined') && body instanceof FormData;
    const resp = await fetch(url.toString(), {
      method,
      headers: (body !== undefined && !isForm) ? { 'Content-Type': 'application/json' } : undefined,
      body: body !== undefined ? (isForm ? body : JSON.stringify(body)) : undefined,
      signal: controller.signal,
    });
    let data = null;
    try { data = await resp.json(); } catch { /* 非 JSON 响应 */ }
    if (!resp.ok) {
      const err = (data && (data.error_code || data.error_message))
        ? data
        : { error_code: `HTTP_${resp.status}`, error_message: `请求失败（${resp.status}）`, detail: {} };
      throw normalizeError(err);
    }
    // V4 端点以 HTTP 200 + code:1 表达错误；不得当作成功。
    if (data && data.ok === false) throw normalizeError(data);
    if (data && data.code === 1) {
      throw { code: 'API_ERROR', message: data.msg || '请求失败', retriable: false, detail: {} };
    }
    return data;
  } catch (e) {
    if (e && e.name === 'AbortError') {
      // RE0-FILE-REQUEST-TIMEOUT-AND-BUG-AUDIT-001：abort 只中断前端等待，
      // 服务端继续执行并会把回复写入会话历史（实证：abort 后回复最晚 ~300s 落库）。
      // 文案如实告知「后台仍在处理」，避免引导用户立即重试——每次重试都会在
      // 4B GPU 串行队列上再叠加一个任务，进一步拉长全部等待。
      // 文案如实告知「后台仍在处理」；retriable 保持 true 以维持共享轮询层的
      // 退避语义（store.js:41）——重试约束靠文案传达，不改错误协议。
      throw { code: 'TIMEOUT', message: '请求超时：处理仍在后台进行，回复稍后会出现在会话历史中；请勿连续重发', retriable: true, detail: {} };
    }
    if (e && e.code) throw e;
    throw { code: 'NETWORK', message: '网络异常或服务不可用', retriable: true, detail: {} };
  } finally { clearTimeout(timer); }
}

function normalizeError(err) {
  return {
    code: err.error_code || err.code || 'ERROR',
    message: err.error_message || err.message || err.msg || '请求失败',
    retriable: ['NETWORK', 'TIMEOUT', 'DB_ERROR', 'INTERNAL_ERROR'].includes(err.error_code),
    detail: err.detail || {},
  };
}

export const api = {
  // ── Agent 会话与对话（api_contract_final §1） ──
  chat({ sessionId, message, clientMsgId, action, confirmationToken, fileIds, timeout = CHAT_TIMEOUT }) {
    // B005-R02：确认授权走服务端一次性凭据，客户端自报步骤号不构成授权
    return request('POST', '/api/v5/chat', {
      body: {
        session_id: sessionId, message, client_msg_id: clientMsgId,
        action: action || null, confirmation_token: confirmationToken || null,
        file_ids: fileIds || [],
      },
      timeout,
    });
  },
  sessions() { return request('GET', '/api/v5/sessions'); },
  messages(sessionId, afterSeq = 0, limit = 200) {
    return request('GET', `/api/v5/sessions/${encodeURIComponent(sessionId)}/messages`, { params: { after_seq: afterSeq, limit } });
  },
  uploadFiles(sessionId, fileList, timeout = 120000) {
    const fd = new FormData();
    fd.append('session_id', sessionId);
    fileList.forEach(f => fd.append('files', f));
    return request('POST', '/api/v5/files', { body: fd, timeout });
  },
  plan(planId) { return request('GET', `/api/v5/plans/${encodeURIComponent(planId)}`); },

  // ── 系统与能力 ──
  capabilities() { return request('GET', '/api/v5/capabilities'); },
  health() { return request('GET', '/api/v5/health'); },
  identity() { return request('GET', '/api/identity'); },
  stats() { return request('GET', '/api/v5/stats', { timeout: 25000 }); },
  mcpStatus() { return request('GET', '/api/mcp/status'); },
  vlmStatus() { return request('GET', '/agent/vlm/status', { timeout: 8000 }); },

  // ── 任务（统一 TaskService 事实源） ──
  taskList({ status, limit = 20, sampleId } = {}) {
    return request('GET', '/api/tasks', { params: { status, limit, sample_id: sampleId } });
  },
  task(taskId, sessionId = '') {
    // F1（P0 §二）：sessionId 存在时服务端会为 WAITING_FOR_CONFIRMATION
    // 任务签发/复用一次性确认票据（G-P8-01/G-P8-02）；不传时 confirmation=null。
    return request('GET', `/api/tasks/${encodeURIComponent(taskId)}`,
      sessionId ? { params: { session_id: sessionId } } : {});
  },
  taskEvents(taskId, limit = 300) {
    return request('GET', `/api/tasks/${encodeURIComponent(taskId)}/events`, { params: { limit } });
  },
  cancelTask(taskId) { return request('POST', `/api/tasks/${encodeURIComponent(taskId)}/cancel`); },
  eventSource(taskId) { return new EventSource(`/api/tasks/${encodeURIComponent(taskId)}/events`); },
  confirmTask(taskId, token, sessionId = '') {
    return request('POST', `/api/tasks/${encodeURIComponent(taskId)}/confirm`,
      { body: { confirmation_token: token, session_id: sessionId } });
  },

  // ── 产物与视口（central 线 M4-B / M4-C；全部只读 GET） ──────────
  // 注意：不要在这里拼产物文件地址。文件 URL 由 manifest 的 objects[].url 提供。
  sampleArtifacts(sampleId, params = {}) {
    return request('GET', `/api/v5/samples/${encodeURIComponent(sampleId)}/artifacts`, { params });
  },
  taskArtifacts(taskId, params = {}) {
    return request('GET', `/api/v5/tasks/${encodeURIComponent(taskId)}/artifacts`, { params });
  },
  artifact(artifactId) {
    return request('GET', `/api/v5/artifacts/${encodeURIComponent(artifactId)}`);
  },
  sampleQc(sampleId, overall) {
    return request('GET', `/api/v5/samples/${encodeURIComponent(sampleId)}/qc`, { params: overall ? { overall } : undefined });
  },
  sampleMissing(sampleId) {
    return request('GET', `/api/v5/samples/${encodeURIComponent(sampleId)}/missing`);
  },
  // ── 缺牙分析（写入型 API：真实 TaskService 任务 + 样例级标注版本链） ──
  missingAnalyze(sampleId, jaw = 'lower') {
    return request('POST', '/api/missing/analyze',
      { body: { sample_id: sampleId, jaw }, timeout: 180000 });
  },
  // P7 实时化：真实 TaskService 任务 + SSE 阶段事件；立即返回 task_id。
  missingAnalyzeAsync(sampleId, jaw = 'lower') {
    return request('POST', '/api/missing/analyze-async',
      { body: { sample_id: sampleId, jaw }, timeout: 30000 });
  },
  missingSampleAnnotations(sampleId) {
    return request('GET', `/api/missing/samples/${encodeURIComponent(sampleId)}/annotations`);
  },
  missingAnnotate(taskId, fdi, state, note = '') {
    return request('POST',
      `/api/missing/tasks/${encodeURIComponent(taskId)}/annotations`,
      { body: { fdi, state, note } });
  },
  // 样例级复核写入：历史结果/复制病例不依赖 task_id，避免写错病例目录。
  missingAnnotateSample(sampleId, fdi, state, note = '') {
    return request('POST',
      `/api/missing/samples/${encodeURIComponent(sampleId)}/annotations`,
      { body: { fdi, state, note } });
  },

  // ── 修复管理（RE0-DENTAL-FILLING-001：医生记录版本链 + 方案） ──
  restorationState(sampleId) {
    return request('GET', `/api/restoration/samples/${encodeURIComponent(sampleId)}/state`);
  },
  restorationNeeds(sampleId) {
    return request('GET', `/api/restoration/samples/${encodeURIComponent(sampleId)}/needs`);
  },
  restorationRecord(sampleId, payload) {
    return request('POST', `/api/restoration/samples/${encodeURIComponent(sampleId)}/records`,
      { body: payload });
  },
  restorationHistory(sampleId) {
    return request('GET', `/api/restoration/samples/${encodeURIComponent(sampleId)}/history`);
  },
  restorationPlan(sampleId) {
    return request('POST', `/api/restoration/samples/${encodeURIComponent(sampleId)}/plan`,
      { timeout: 30000 });
  },
  restorationRestore(sampleId, version) {
    return request('POST',
      `/api/restoration/samples/${encodeURIComponent(sampleId)}/records/restore`,
      { body: { version } });
  },
  // ── 牙位图可视化：真实数据绑定快照 + 结果包登记（P6 专项） ──
  dentalVisualization(sampleId) {
    return request('GET', `/api/v5/samples/${encodeURIComponent(sampleId)}/dental-visualization`);
  },
  dentalVisualizationSnapshot(sampleId) {
    return request('POST',
      `/api/v5/samples/${encodeURIComponent(sampleId)}/dental-visualization/snapshot`,
      { timeout: 30000 });
  },
  missingAnnotationHistory(sampleId) {
    return request('GET',
      `/api/missing/samples/${encodeURIComponent(sampleId)}/annotation-history`);
  },
  restorationRecordsAt(sampleId, version) {
    return request('GET',
      `/api/restoration/samples/${encodeURIComponent(sampleId)}/records`,
      { params: { version } });
  },
  viewportManifest(sampleId) {
    return request('GET', `/api/v5/samples/${encodeURIComponent(sampleId)}/viewport-manifest`);
  },

  // ── 病例与产物（只读目录扫描 + 静态产物） ──
  samples() { return request('GET', '/api/samples', { timeout: 25000 }); },
  teeth(sampleId) { return request('GET', `/api/teeth/${encodeURIComponent(sampleId)}`); },
  qc(sampleId) { return request('GET', `/api/qc/${encodeURIComponent(sampleId)}`, { timeout: 40000 }); },
  manifest(sampleId) {
    return request('GET', `/output/${encodeURI(sampleId)}/manifest.json`, { timeout: 12000 });
  },
  metrics(sampleId) {
    return request('GET', `/output/${encodeURI(sampleId)}/agent/metrics.json`, { timeout: 15000 });
  },
  renderSummary(sampleId) {
    return request('GET', `/output/${encodeURI(sampleId)}/agent/render_summary.json`, { timeout: 12000 });
  },
  outputUrl(sampleId, filename) {
    return `/output/${encodeURIComponent(sampleId)}/${String(filename).split('/').map(encodeURIComponent).join('/')}`;
  },

  // ── Character（旁路只读） ──
  character() { return request('GET', '/api/v5/character'); },
  characterTest(payload) { return request('POST', '/api/v5/character/test', { body: payload }); },

  // 目前后端无文件列表端点（/api/files/list 不存在）；保留显式失败，不伪造。
  files() { return Promise.resolve(null); },
};

export function newClientMsgId() {
  return 'cm_' + (crypto.randomUUID ? crypto.randomUUID() : Date.now() + '_' + Math.random().toString(36).slice(2));
}
export function newSessionId() {
  return 's_' + (crypto.randomUUID ? crypto.randomUUID().slice(0, 8) : Math.random().toString(36).slice(2, 10));
}
export { normalizeError };
