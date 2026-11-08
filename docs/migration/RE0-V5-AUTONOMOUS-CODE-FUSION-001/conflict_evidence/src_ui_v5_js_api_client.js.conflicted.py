<<<<<<< HEAD
// RE.0 V5 统一 API Client（frontend_technology_contract §4；api_contract_final 冻结契约）
// 所有页面经此访问后端，禁止自行 fetch/拼 URL。

const DEFAULT_TIMEOUT = 15000;
const CHAT_TIMEOUT = 30000;

async function request(method, path, opts = {}) {
  const { body, params, timeout = DEFAULT_TIMEOUT, signal } = opts;
  const url = new URL(path, window.location.origin);
  if (params) for (const [k, v] of Object.entries(params)) url.searchParams.set(k, v);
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
      const err = (data && data.error_code)
        ? data
        : { error_code: `HTTP_${resp.status}`, error_message: `请求失败（${resp.status}）`, detail: {} };
      throw normalizeError(err);
    }
    return data;
  } catch (e) {
    if (e.name === 'AbortError') throw { code: 'TIMEOUT', message: '请求超时', retriable: true, detail: {} };
    if (e.code) throw e; // 已归一化
    throw { code: 'NETWORK', message: '网络异常或服务不可用', retriable: true, detail: {} };
  } finally { clearTimeout(timer); }
}

function normalizeError(err) {
  return { code: err.error_code, message: err.error_message, retriable: ['NETWORK', 'TIMEOUT', 'DB_ERROR', 'INTERNAL_ERROR'].includes(err.error_code), detail: err.detail || {} };
}

// ── 会话与对话（api_contract_final §1） ──────────────────────────
export const api = {
  chat({ sessionId, message, clientMsgId, action, confirmStep, confirmationToken, fileIds }) {
    // B005-R02：确认授权必须携带服务端签发的一次性凭据（随 waiting/plan
    // 响应的 data.confirmation 下发）；客户端自报 step_id 不构成授权。
    return request('POST', '/api/v5/chat', {
      body: { session_id: sessionId, message, client_msg_id: clientMsgId, action: action || null, confirm_step: confirmStep || null, confirmation_token: confirmationToken || null, file_ids: fileIds || [] },
      timeout: CHAT_TIMEOUT,
    });
  },
  sessions() { return request('GET', '/api/v5/sessions'); },
  uploadFiles(sessionId, fileList, timeout = 120000) {
    // multipart 上传（白名单 .obj/.stl/.ply）；返回 {ok, files:[{file_id,...}]}
    const fd = new FormData();
    fd.append('session_id', sessionId);
    fileList.forEach(f => fd.append('files', f));
    return request('POST', '/api/v5/files', { body: fd, timeout });
  },
  messages(sessionId, afterSeq = 0, limit = 200) {
    return request('GET', `/api/v5/sessions/${encodeURIComponent(sessionId)}/messages`, { params: { after_seq: afterSeq, limit } });
  },
  plan(planId) { return request('GET', `/api/v5/plans/${encodeURIComponent(planId)}`); },
  capabilities() { return request('GET', '/api/v5/capabilities'); },
  health() { return request('GET', '/api/v5/health'); },
  // 复用端点（零改动）
  tasks(status, limit = 20) { return request('GET', '/api/tasks', { params: status ? { status, limit } : { limit } }); },
  task(taskId) { return request('GET', `/api/tasks/${encodeURIComponent(taskId)}`); },
  taskEvents(taskId, limit = 300) { return request('GET', `/api/tasks/${encodeURIComponent(taskId)}/events`, { params: { limit } }); },
  cancelTask(taskId) { return request('POST', `/api/tasks/${encodeURIComponent(taskId)}/cancel`); },
  files() { return request('GET', '/api/files/list').catch(() => null); }, // 阶段3接入

  // ── 产物与视口（M4-B / M4-C；全部只读 GET） ──────────────────
  // 注意：不要在这里拼产物文件地址。文件 URL 由 manifest 的 objects[].url
  // 给出（后端签发的受控端点），前端只负责原样加载。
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
  viewportManifest(sampleId) {
    return request('GET', `/api/v5/samples/${encodeURIComponent(sampleId)}/viewport-manifest`);
  },
};

export function newClientMsgId() {
  return 'cm_' + (crypto.randomUUID ? crypto.randomUUID() : Date.now() + '_' + Math.random().toString(36).slice(2));
}
export function newSessionId() {
  return 's_' + (crypto.randomUUID ? crypto.randomUUID().slice(0, 8) : Math.random().toString(36).slice(2, 10));
}
export { normalizeError };
=======
// RE.0 V5 统一 API Client（frontend_technology_contract §4；api_contract_final 冻结契约）
// 所有页面经此访问后端，禁止自行 fetch/拼 URL。

const DEFAULT_TIMEOUT = 15000;
const CHAT_TIMEOUT = 30000;

async function request(method, path, opts = {}) {
  const { body, params, timeout = DEFAULT_TIMEOUT, signal } = opts;
  const url = new URL(path, window.location.origin);
  if (params) for (const [k, v] of Object.entries(params)) url.searchParams.set(k, v);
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
      const err = (data && data.error_code)
        ? data
        : { error_code: `HTTP_${resp.status}`, error_message: `请求失败（${resp.status}）`, detail: {} };
      throw normalizeError(err);
    }
    return data;
  } catch (e) {
    if (e.name === 'AbortError') throw { code: 'TIMEOUT', message: '请求超时', retriable: true, detail: {} };
    if (e.code) throw e; // 已归一化
    throw { code: 'NETWORK', message: '网络异常或服务不可用', retriable: true, detail: {} };
  } finally { clearTimeout(timer); }
}

function normalizeError(err) {
  return { code: err.error_code, message: err.error_message, retriable: ['NETWORK', 'TIMEOUT', 'DB_ERROR', 'INTERNAL_ERROR'].includes(err.error_code), detail: err.detail || {} };
}

// ── 会话与对话（api_contract_final §1） ──────────────────────────
export const api = {
  chat({ sessionId, message, clientMsgId, action, confirmationToken, fileIds }) {
    // B005-R02：确认授权走服务端一次性凭据 confirmationToken；
    // confirm_step 自报通道已废除（客户端声明的步骤号不构成授权）
    return request('POST', '/api/v5/chat', {
      body: { session_id: sessionId, message, client_msg_id: clientMsgId, action: action || null, confirmation_token: confirmationToken || null, file_ids: fileIds || [] },
      timeout: CHAT_TIMEOUT,
    });
  },
  sessions() { return request('GET', '/api/v5/sessions'); },
  uploadFiles(sessionId, fileList, timeout = 120000) {
    // multipart 上传（白名单 .obj/.stl/.ply）；返回 {ok, files:[{file_id,...}]}
    const fd = new FormData();
    fd.append('session_id', sessionId);
    fileList.forEach(f => fd.append('files', f));
    return request('POST', '/api/v5/files', { body: fd, timeout });
  },
  messages(sessionId, afterSeq = 0, limit = 200) {
    return request('GET', `/api/v5/sessions/${encodeURIComponent(sessionId)}/messages`, { params: { after_seq: afterSeq, limit } });
  },
  plan(planId) { return request('GET', `/api/v5/plans/${encodeURIComponent(planId)}`); },
  capabilities() { return request('GET', '/api/v5/capabilities'); },
  health() { return request('GET', '/api/v5/health'); },
  // Character 工作台（CHAR-AUTO-002.1；只读快照 + 隔离测试）
  character() { return request('GET', '/api/v5/character'); },
  characterTest(payload) { return request('POST', '/api/v5/character/test', { body: payload }); },
  // 复用端点（零改动）
  tasks(status, limit = 20) { return request('GET', '/api/tasks', { params: status ? { status, limit } : { limit } }); },
  task(taskId) { return request('GET', `/api/tasks/${encodeURIComponent(taskId)}`); },
  taskEvents(taskId, limit = 300) { return request('GET', `/api/tasks/${encodeURIComponent(taskId)}/events`, { params: { limit } }); },
  cancelTask(taskId) { return request('POST', `/api/tasks/${encodeURIComponent(taskId)}/cancel`); },
  files() { return request('GET', '/api/files/list').catch(() => null); }, // 阶段3接入
};

export function newClientMsgId() {
  return 'cm_' + (crypto.randomUUID ? crypto.randomUUID() : Date.now() + '_' + Math.random().toString(36).slice(2));
}
export function newSessionId() {
  return 's_' + (crypto.randomUUID ? crypto.randomUUID().slice(0, 8) : Math.random().toString(36).slice(2, 10));
}
export { normalizeError };
>>>>>>> main
