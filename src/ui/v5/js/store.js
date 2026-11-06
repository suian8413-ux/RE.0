// RE.0 V5 轻量单例 store + 统一轮询（frontend_technology_contract §4/§5）
import { api } from './api_client.js';
import { taskState, STEP_STATES } from './states.js';

const LS_CASE = 'v5_current_case';

export const store = {
  sessionId: null,
  currentCase: localStorage.getItem(LS_CASE) || '',
  currentModel: null,        // 当前查看模型（快速分割/智能工作台共享）
  lastPlan: null,            // 最近 Plan（摘要）
  lastTaskId: null,
  capabilities: [],
  health: null,
  listeners: {},
};

export function subscribe(key, fn) {
  (store.listeners[key] = store.listeners[key] || []).push(fn);
}
export function publish(key) {
  (store.listeners[key] || []).forEach(fn => fn(store));
}

export function setCurrentCase(caseId) {
  store.currentCase = caseId || '';
  if (caseId) localStorage.setItem(LS_CASE, caseId);
  else localStorage.removeItem(LS_CASE);
  publish('case');
}

// ── 统一轮询（api_contract_final §6：差异化周期/退避/终态停止） ──
const pollers = new Map(); // key -> {timer, interval, backoff, fn, stopped}

function schedule(key) {
  const p = pollers.get(key);
  if (!p || p.stopped) return;
  p.timer = setTimeout(async () => {
    try { await p.fn(); p.backoff = 0; }
    catch (e) {
      if (e.retriable) p.backoff = Math.min((p.backoff || 1) * 2, 30);
      else { stopPolling(key); return; }
    }
    if (!p.stopped) {
      p.interval = p.backoff ? p.baseInterval * p.backoff : p.baseInterval;
      schedule(key);
    }
  }, p.interval);
}

export function startPolling(key, fn, intervalMs) {
  stopPolling(key);
  pollers.set(key, { baseInterval: intervalMs, interval: intervalMs, backoff: 0, fn, stopped: false });
  schedule(key);
}
export function stopPolling(key) {
  const p = pollers.get(key);
  if (p) { p.stopped = true; clearTimeout(p.timer); pollers.delete(key); }
}
// 页面隐藏时暂停全部轮询（api_contract_final §6）
document.addEventListener('visibilitychange', () => {
  pollers.forEach(p => {
    if (document.hidden) { clearTimeout(p.timer); p._hidden = true; }
    else if (p._hidden) { p._hidden = false; schedule(p._key || p); }
  });
});

// 任务轮询便捷封装：终态自动停止
export function pollTask(taskId, onUpdate) {
  startPolling(`task:${taskId}`, async () => {
    const data = await api.task(taskId);
    const status = data.task ? data.task.status : data.status;
    onUpdate(data, status);
    if (['COMPLETED', 'FAILED', 'CANCELLED', 'INTERRUPTED'].includes(status)) stopPolling(`task:${taskId}`);
  }, 2000);
}

export function toast(message, isError = false) {
  let wrap = document.querySelector('.v5-toast-wrap');
  if (!wrap) { wrap = document.createElement('div'); wrap.className = 'v5-toast-wrap'; document.body.appendChild(wrap); }
  const el = document.createElement('div');
  el.className = 'v5-toast' + (isError ? ' t-error' : '');
  el.textContent = message;
  wrap.appendChild(el);
  setTimeout(() => el.remove(), 3200);
}
