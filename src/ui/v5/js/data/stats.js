// 统计数据适配层：/api/v5/stats 唯一出口（模式对齐 data/cases.js）。
// 全部来自后端真实聚合（任务库 + output/ 病例目录），不做任何前端补造。

import { api } from '../api_client.js?v=perf1';
import { TASK_STATES, LEGACY_STATES } from '../states.js?v=perf1';

const TTL_MS = 60_000;
let cache = { at: 0, data: null };
let inflight = null;

export async function fetchStats({ force = false } = {}) {
  const now = Date.now();
  if (!force && cache.data && now - cache.at < TTL_MS) return cache.data;
  if (!force && inflight) return inflight;
  inflight = api.stats().then(data => {
    cache = { at: Date.now(), data };
    return data;
  }).finally(() => { inflight = null; });
  return inflight;
}

// ── 系列整形辅助（供各页图表直接消费） ──

// 近 14 日任务趋势：{ labels, created, completed }
export function taskDailySeries(stats) {
  const daily = (stats && stats.tasks && Array.isArray(stats.tasks.daily))
    ? stats.tasks.daily : [];
  return {
    labels: daily.map(d => d.date),
    created: daily.map(d => Number(d.created) || 0),
    completed: daily.map(d => Number(d.completed) || 0),
  };
}

// 近 14 日病例新增
export function caseDailySeries(stats) {
  const daily = (stats && stats.cases && Array.isArray(stats.cases.daily))
    ? stats.cases.daily : [];
  return {
    labels: daily.map(d => d.date),
    values: daily.map(d => Number(d.count) || 0),
  };
}

// 任务状态分布（环形图 items，按数量降序）
// 语义图表用状态四色（对齐 ui.js 徽标语义），不用装饰性辅助色。
export const TASK_STATUS_COLOR = {
  COMPLETED: 'var(--st-success)', succeeded: 'var(--st-success)',
  RUNNING: 'var(--st-running)', PLANNING: 'var(--st-running)', running: 'var(--st-running)',
  CREATED: 'var(--st-idle)', QUEUED: 'var(--st-idle)', pending: 'var(--st-idle)',
  WAITING_FOR_CONFIRMATION: 'var(--st-review)', WAITING_FOR_INPUT: 'var(--st-review)',
  NEEDS_REVIEW: 'var(--st-review)', needs_review: 'var(--st-review)',
  FAILED: 'var(--st-danger)', failed: 'var(--st-danger)',
  CANCELLED: 'var(--st-idle)', cancelled: 'var(--st-idle)',
  INTERRUPTED: 'var(--st-idle)', interrupted: 'var(--st-idle)',
};

// DB 状态词与 states.js 展示键不完全一致（如 WAITING_FOR_CONFIRMATION
// vs TASK_STATES.WAITING_CONFIRMATION），此处显式对齐中文标签。
const TASK_STATUS_LABEL = {
  WAITING_FOR_CONFIRMATION: '等待确认',
  WAITING_FOR_INPUT: '等待补充',
};

export function taskStatusItems(stats) {
  const by = (stats && stats.tasks && stats.tasks.by_status) || {};
  return Object.entries(by)
    .map(([status, count]) => ({
      label: TASK_STATUS_LABEL[status]
        || (TASK_STATES[status] || LEGACY_STATES[status] || {}).label
        || status,
      value: Number(count) || 0,
      color: TASK_STATUS_COLOR[status] || 'var(--st-idle)',
    }))
    .sort((a, b) => b.value - a.value);
}

// 病例颌分布（环形图 items）
export function caseJawItems(stats) {
  const jaw = (stats && stats.cases && stats.cases.jaw) || {};
  return [
    { label: '上颌', value: Number(jaw.upper) || 0, color: 'var(--aux-mint)' },
    { label: '下颌', value: Number(jaw.lower) || 0, color: 'var(--aux-cyan)' },
    { label: '未登记', value: Number(jaw.unknown) || 0, color: 'var(--bg-soft)' },
  ];
}

// 每例牙数分布（柱状图 items）
export function toothBucketItems(stats) {
  const buckets = (stats && stats.cases && Array.isArray(stats.cases.tooth_buckets))
    ? stats.cases.tooth_buckets : [];
  return buckets.map(b => ({ label: `${b.label} 颗`, value: Number(b.count) || 0 }));
}
