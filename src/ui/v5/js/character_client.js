// RE.0 V5 Character 共享客户端（CHAR-AUTO-002.1）
// 全局组件与独立工作台的**同一状态来源**：轮询 /api/v5/character。
// 前端只消费快照与事件，不自行推断/修改 Agent 业务状态（§2.3 契约）。
import { api } from './api_client.js';
import { characterState } from './states.js';

export { characterState };

export function mapEventToMessage(e) {
  // 事件 → 人读消息（真实事件数据驱动；工具名取结构化 tool 或 detail 白名单）
  const time = new Date((e.ts || 0) * 1000);
  const hh = isNaN(time.getTime()) ? '' :
    time.toLocaleTimeString('zh-CN', { hour12: false });
  const tool = e.tool || (e.event_type === 'step_started' &&
    /^[a-z][a-z0-9_.]{0,63}$/.test(e.detail || '') ? e.detail : '');
  const map = {
    task_created:            { text: '收到新任务', kind: 'info' },
    task_started:            { text: '任务开始执行', kind: 'info' },
    task_confirmed:          { text: '用户已确认，继续执行', kind: 'success' },
    task_finished:           { text: e.status === 'COMPLETED' ? '任务完成'
                               : e.status === 'FAILED' ? '任务失败'
                               : e.status === 'CANCELLED' ? '任务已取消'
                               : e.status === 'INTERRUPTED' ? '任务被中断'
                               : `等待输入（${e.status || ''}）`,
                               kind: e.status === 'COMPLETED' ? 'success'
                                 : e.status === 'FAILED' ? 'error' : 'warn' },
    task_failed:             { text: '任务失败', kind: 'error' },
    task_cancelled:          { text: '任务已取消', kind: 'warn' },
    task_interrupted:        { text: '任务被中断（需人工处理）', kind: 'warn' },
    task_rejected:           { text: '用户拒绝该计划', kind: 'warn' },
    step_started:            { text: tool ? `调用工具 ${tool}` : '执行步骤', kind: 'tool' },
    step_succeeded:          { text: tool ? `步骤完成（${tool}）` : '步骤完成', kind: 'success' },
    step_needs_confirmation: { text: '需要您确认后继续', kind: 'warn' },
    step_skipped:            { text: '步骤跳过', kind: 'info' },
    step_failed:             { text: '步骤失败', kind: 'error' },
    cancel_requested:        { text: '收到取消请求', kind: 'warn' },
  };
  const m = map[e.event_type] || { text: e.event_type, kind: 'info' };
  return { time: hh, ...m, tool };
}

// 共享轮询（2s；页面隐藏由 store.js 的 visibility 机制之外的轻量实现）
export function createCharacterPoller({ intervalMs = 2000, onUpdate, onError } = {}) {
  let stopped = false, timer = null, backoff = 0;
  async function tick() {
    if (stopped) return;
    try {
      const data = await api.character();
      backoff = 0;
      onUpdate(data);
      onError && onError(null);
    } catch (e) {
      backoff = Math.min((backoff || 1) * 2, 30);
      onError && onError(e);
    }
    if (stopped) return;
    if (document.hidden) {
      // 页面隐藏：拉长间隔（可见态的 4 倍）并保留错误退避，避免隐藏窗口高频打点。
      timer = setTimeout(tick, Math.max(intervalMs * 4, intervalMs * (backoff || 1)));
    } else {
      timer = setTimeout(tick, intervalMs * (backoff || 1));
    }
  }
  tick();
  return { stop() { stopped = true; clearTimeout(timer); } };
}

// ── 单轮询多订阅（RE0-FUSION-DESIGN-001 §2.4，G3：同一页面多个消费方
//    ——全局 widget、工作台 char-dock 等——共享一次请求，避免轮询倍增）──
const _subs = new Set();
let _sharedPoller = null;

export function subscribeCharacter(onUpdate, onError) {
  _subs.add(onUpdate);
  if (!_sharedPoller) {
    _sharedPoller = createCharacterPoller({
      intervalMs: 2000,
      onUpdate: (d) => { for (const fn of _subs) { try { fn(d); } catch { /* 单订阅者异常不断链 */ } } },
      onError: (e) => { for (const fn of _subs) { try { fn(null, e); } catch { /* 忽略 */ } } },
    });
  }
  return () => {
    _subs.delete(onUpdate);
    // 全部退订后停掉共享轮询（页面级生命周期自管理）
    if (!_subs.size && _sharedPoller) { _sharedPoller.stop(); _sharedPoller = null; }
  };
}
