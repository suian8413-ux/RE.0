// RE.0 UI 基础工具：转义、时间、图标、状态徽标、模态、Toast、空/错状态。
// 无构建，供全部页面复用；仅依赖静态 FDI 领域知识。
import { fdiName } from './fdi.js';
import { LUCIDE_SVG } from './icons.js';

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

export function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, c => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
  ));
}

export function fmtBytes(n) {
  if (!Number.isFinite(Number(n)) || Number(n) <= 0) return '—';
  const v = Number(n);
  if (v < 1024) return `${v} B`;
  if (v < 1024 ** 2) return `${(v / 1024).toFixed(1)} KB`;
  if (v < 1024 ** 3) return `${(v / 1024 ** 2).toFixed(1)} MB`;
  return `${(v / 1024 ** 3).toFixed(2)} GB`;
}

export function fmtDate(value) {
  if (!value) return '—';
  const d = new Date(String(value).replace(' ', 'T'));
  if (Number.isNaN(d.getTime())) return String(value);
  const p = n => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

export function relTime(value) {
  if (!value) return '—';
  const d = new Date(String(value).replace(' ', 'T'));
  if (Number.isNaN(d.getTime())) return String(value);
  const diff = Date.now() - d.getTime();
  if (diff < 60e3) return '刚刚';
  if (diff < 3600e3) return `${Math.floor(diff / 60e3)} 分钟前`;
  if (diff < 86400e3) return `${Math.floor(diff / 3600e3)} 小时前`;
  if (diff < 7 * 86400e3) return `${Math.floor(diff / 86400e3)} 天前`;
  return fmtDate(value);
}

// ── 图标（线性 SVG，统一 1.6 描边） ──────────────────────────
const ICONS = {
  overview: '<path d="M4 13h6V4H4v9Zm0 7h6v-5H4v5Zm10 0h6v-9h-6v9Zm0-16v5h6V4h-6Z"/>',
  cases: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z"/><path d="M3 11h18"/>',
  cube: '<path d="m12 3 8 4.5v9L12 21l-8-4.5v-9L12 3Z"/><path d="m4 7.5 8 4.5 8-4.5M12 12v9"/>',
  agent: '<rect x="4" y="7" width="16" height="12" rx="3"/><path d="M12 3v4M9 13h.01M15 13h.01M9.5 16.5c1.6 1 3.4 1 5 0"/>',
  tasks: '<path d="M9 5h10M9 12h10M9 19h10"/><path d="m4 5 1 1 2-2M4 12l1 1 2-2M4 19l1 1 2-2"/>',
  qc: '<path d="M12 3 5 6v5c0 4.4 3 8.4 7 10 4-1.6 7-5.6 7-10V6l-7-3Z"/><path d="m9 12 2 2 4-4"/>',
  artifacts: '<path d="M4 7h6l2 2h8v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7Z"/><path d="M8 14h8"/>',
  knowledge: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v16H6.5A2.5 2.5 0 0 0 4 21.5v-16Z"/><path d="M8 7h8M8 11h6"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-2.8 2.8-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.6V21h-4v-.1a1.7 1.7 0 0 0-1-1.6 1.7 1.7 0 0 0-1.9.3l-.1.1L4.2 17l.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.6-1H3v-4h.1a1.7 1.7 0 0 0 1.6-1 1.7 1.7 0 0 0-.3-1.9L4.2 7 7 4.2l.1.1A1.7 1.7 0 0 0 9 4.6a1.7 1.7 0 0 0 1-1.6V3h4v.1a1.7 1.7 0 0 0 1 1.6 1.7 1.7 0 0 0 1.9-.3l.1-.1L19.8 7l-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.6 1h.1v4H21a1.7 1.7 0 0 0-1.6 1Z"/>',
  character: '<circle cx="12" cy="12" r="9"/><path d="M8.5 14.5c2 1.6 5 1.6 7 0M9 9.5h.01M15 9.5h.01"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  upload: '<path d="M12 16V4m0 0L7 9m5-5 5 5"/><path d="M4 15v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>',
  download: '<path d="M12 4v12m0 0 5-5m-5 5-5-5"/><path d="M4 19h16"/>',
  refresh: '<path d="M20 11a8 8 0 1 0-2.3 6.3"/><path d="M20 4v7h-7"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
  check: '<path d="m5 12 4.5 4.5L19 7"/>',
  alert: '<path d="M12 4 3 20h18L12 4Z"/><path d="M12 10v4M12 17h.01"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
  chevron: '<path d="m9 6 6 6-6 6"/>',
  chevronDown: '<path d="m6 9 6 6 6-6"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  play: '<path d="M8 5v14l11-7L8 5Z"/>',
  stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
  shield: '<path d="M12 3 5 6v5c0 4.4 3 8.4 7 10 4-1.6 7-5.6 7-10V6l-7-3Z"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  file: '<path d="M6 3h8l5 5v13H6V3Z"/><path d="M14 3v5h5"/>',
  layers: '<path d="m12 3 9 5-9 5-9-5 9-5Z"/><path d="m3 13 9 5 9-5"/>',
  eye: '<path d="M2 12s3.6-6 10-6 10 6 10 6-3.6 6-10 6S2 12 2 12Z"/><circle cx="12" cy="12" r="2.6"/>',
  eyeOff: '<path d="m4 4 16 16"/><path d="M9.9 5.4A10.6 10.6 0 0 1 12 5c6.4 0 10 6 10 6a17 17 0 0 1-3 3.6M6.2 7.1A16.6 16.6 0 0 0 2 11s3.6 6 10 6c1.4 0 2.7-.3 3.8-.8"/>',
  fit: '<path d="M4 9V5a1 1 0 0 1 1-1h4M20 9V5a1 1 0 0 0-1-1h-4M4 15v4a1 1 0 0 0 1 1h4M20 15v4a1 1 0 0 1-1 1h-4"/>',
  camera: '<path d="M4 8h3l2-2h6l2 2h3v11H4V8Z"/><circle cx="12" cy="13" r="3.2"/>',
  grid: '<path d="M4 4h16v16H4V4Z"/><path d="M4 9.3h16M4 14.6h16M9.3 4v16M14.6 4v16"/>',
  wire: '<path d="m12 3 8 4.5v9L12 21l-8-4.5v-9L12 3Z"/><path d="M4 7.5 12 12l8-4.5M12 12v9"/>',
  rotate: '<path d="M4 12a8 8 0 1 1 2.3 5.7"/><path d="M4 20v-7h7"/>',
  tooth: '<path d="M12 3c3.3 0 6 2.4 6 5.6 0 2.2-.8 3.3-1.4 5.3-.5 1.6-.7 3.5-1.1 5.1-.3 1.3-1 2-1.9 2-1.2 0-1.3-1.4-1.6-3-.2-1.2-.6-2-1-2s-.8.8-1 2c-.3 1.6-.4 3-1.6 3-.9 0-1.6-.7-1.9-2-.4-1.6-.6-3.5-1.1-5.1C6.8 11.9 6 10.8 6 8.6 6 5.4 8.7 3 12 3Z"/>',
  server: '<rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 7.5h.01M7 16.5h.01"/>',
  spark: '<path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3Z"/><path d="M19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8L19 16Z"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z"/>',
  arrowRight: '<path d="M4 12h16m0 0-6-6m6 6-6 6"/>',
  arrowUp: '<path d="M12 20V4m0 0-6 6m6-6 6 6"/>',
  arrowDown: '<path d="M12 4v16m0 0 6-6m-6 6-6-6"/>',
  external: '<path d="M14 4h6v6M20 4l-9 9"/><path d="M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5"/>',
  send: '<path d="m4 12 16-8-5.5 16-3.5-6.5L4 12Z"/>',
  paperclip: '<path d="M20 11.5 12 19.5a5 5 0 0 1-7-7l8-8a3.5 3.5 0 0 1 5 5l-8 8a2 2 0 0 1-2.8-2.8l7-7"/>',
  dot: '<circle cx="12" cy="12" r="4"/>',
};

// V5 精修：一级导航使用的 kebab-case 名称（package-check / layout-panel-left /
// box / smile / book-open / lock-open ...）此前不在本字典中，静默落回 ICONS.info，
// 造成多个导航项都显示 (i)。统一从 icons.js 的 Lucide 源生成 body，单一事实来源，
// 只补缺项，不覆盖已有的项目定制图标（如 character/cube）。
const LUCIDE_BODIES = Object.entries(LUCIDE_SVG).map(([kebab, svg]) => ({
  kebab,
  camel: kebab.replace(/-([a-z])/g, (_, c) => c.toUpperCase()),
  body: String(svg).replace(/^<svg[^>]*>/, '').replace(/<\/svg>\s*$/, ''),
}));
for (const { kebab, camel, body } of LUCIDE_BODIES) {
  // shell.js 传 kebab-case，页面组件常用 camelCase：两种名字都注册。
  if (!(kebab in ICONS)) ICONS[kebab] = body;
  if (!(camel in ICONS)) ICONS[camel] = body;
}

// 未知图标不再统一退化为 info：按名称稳定散列到中性轮廓图标，并只警告一次。
const FALLBACK_ICONS = ['cube', 'grid', 'layers', 'folder'];
const warnedIcons = new Set();
function fallbackBody(name) {
  if (!warnedIcons.has(name)) {
    warnedIcons.add(name);
    console.warn('[ui] 未知道具图标名，已使用中性兜底:', name);
  }
  let hash = 0;
  for (let i = 0; i < name.length; i++) hash = (hash * 31 + name.charCodeAt(i)) | 0;
  return ICONS[FALLBACK_ICONS[Math.abs(hash) % FALLBACK_ICONS.length]];
}

export function icon(name, cls = '', size = 16) {
  const body = ICONS[name] || fallbackBody(String(name || 'unknown'));
  return `<svg class="ico ${cls}" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
}

/** 把 [data-ico] 占位替换为 SVG 图标（静态 HTML 用；动态模板直接调 icon()）。 */
export function hydrateIcons(root = document) {
  root.querySelectorAll('[data-ico]').forEach(el => {
    if (el.dataset.icoReady === '1') return;
    el.dataset.icoReady = '1';
    el.innerHTML = icon(el.dataset.ico, '', Number(el.dataset.icoSize) || 18);
  });
}

// ── 状态徽标（任务 / QC / 节点） ─────────────────────────────
const TASK_BADGE = {
  CREATED: ['b-neutral', '已创建'],
  READY: ['b-neutral', '待执行'],
  PLANNING: ['b-running', '规划中'],
  QUEUED: ['b-neutral', '排队中'],
  RUNNING: ['b-running', '执行中'],
  WAITING_FOR_CONFIRMATION: ['b-warning', '待授权'],
  WAITING_CONFIRMATION: ['b-warning', '待授权'],
  WAITING_USER: ['b-warning', '待补充'],
  WAITING_FOR_INPUT: ['b-warning', '待补充'],
  COMPLETED: ['b-success', '已完成'],
  FAILED: ['b-danger', '失败'],
  CANCELLED: ['b-muted', '已取消'],
  INTERRUPTED: ['b-muted', '已中断'],
  PAUSED: ['b-review', '已暂停'],
  NEEDS_REVIEW: ['b-review', '待复核'],
  // /api/tasks 旧展示词
  succeeded: ['b-success', '已完成'],
  failed: ['b-danger', '失败'],
  cancelled: ['b-muted', '已取消'],
  interrupted: ['b-muted', '已中断'],
  needs_review: ['b-warning', '待授权'],
  running: ['b-running', '执行中'],
  pending: ['b-neutral', '已创建'],
  needs_input: ['b-warning', '待补充'],
};

const QC_BADGE = {
  PASS: ['b-success', 'PASS'],
  WARNING: ['b-warning', 'WARNING'],
  FAIL: ['b-danger', 'FAIL'],
  NOT_EVALUATED: ['b-muted', 'NOT_EVALUATED'],
};

const STEP_BADGE = {
  pending: ['b-muted', '待执行'],
  planning: ['b-running', '规划中'],
  running: ['b-running', '执行中'],
  needs_confirmation: ['b-warning', '待确认'],
  succeeded: ['b-success', '已完成'],
  skipped: ['b-muted', '已跳过'],
  failed: ['b-danger', '失败'],
  cancelled: ['b-muted', '已取消'],
  interrupted: ['b-muted', '已中断'],
  paused: ['b-review', '已暂停'],
};

export function taskBadge(status) {
  const [cls, label] = TASK_BADGE[status] || ['b-muted', status || '未知'];
  return `<span class="badge ${cls}">${esc(label)}</span>`;
}
export function taskLabel(status) {
  return (TASK_BADGE[status] || ['', status || '未知'])[1];
}
export function qcBadge(status) {
  const [cls, label] = QC_BADGE[status] || ['b-muted', status || 'NOT_EVALUATED'];
  return `<span class="badge ${cls}"><span class="dot"></span>${esc(label)}</span>`;
}
export function stepBadge(status) {
  const [cls, label] = STEP_BADGE[status] || ['b-muted', status || '未知'];
  return `<span class="badge ${cls}">${esc(label)}</span>`;
}
export function jawLabel(jaw) {
  return jaw === 'upper' ? '上颌' : jaw === 'lower' ? '下颌' : (jaw || '未知');
}
export function modeLabel(mode) {
  return mode === 'cut' ? '牙冠切割' : mode === 'no_cut' ? '不切割' : (mode || '—');
}

// ── Toast ────────────────────────────────────────────────────
export function toast(message, type = 'info') {
  let wrap = $('.toast-wrap');
  if (!wrap) {
    wrap = document.createElement('div');
    wrap.className = 'toast-wrap';
    document.body.appendChild(wrap);
  }
  const el = document.createElement('div');
  el.className = `toast toast-${type}`;
  el.innerHTML = `<span class="toast-ico">${icon(type === 'error' ? 'alert' : type === 'success' ? 'check' : 'info', '', 15)}</span><span>${esc(message)}</span>`;
  wrap.appendChild(el);
  setTimeout(() => { el.classList.add('out'); setTimeout(() => el.remove(), 180); }, 3400);
}

// ── 动效工具 ─────────────────────────────────────────────────
export function prefersReducedMotion() {
  return !!window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches;
}
// 与 CSS 遮罩淡出 --dur-2 (180ms) 对齐：旧默认 160ms 会砍断末尾 20ms。
function motionMs(ms = 180) { return prefersReducedMotion() ? 0 : ms; }

// ── 模态 ─────────────────────────────────────────────────────
export function modal({ title, subtitle = '', body = '', actions = [], width = 520, danger = false, dismissible = true }) {
  return new Promise(resolve => {
    const mask = document.createElement('div');
    mask.className = 'modal-mask';
    mask.innerHTML = `
      <div class="modal ${danger ? 'modal-danger' : ''}" style="width:min(${width}px,100%)" role="dialog" aria-modal="true" aria-label="${esc(title)}">
        <div class="modal-head">
          <div>
            <h3>${esc(title)}</h3>
            ${subtitle ? `<div class="sub">${esc(subtitle)}</div>` : ''}
          </div>
          ${dismissible ? `<button class="modal-x" data-x aria-label="关闭">${icon('close', '', 15)}</button>` : ''}
        </div>
        <div class="modal-body">${body}</div>
        <div class="modal-foot">
          ${actions.map((a, i) => `<button class="btn ${a.className || ''}" data-idx="${i}">${esc(a.label)}</button>`).join('')}
        </div>
      </div>`;
    const close = value => {
      if (mask.dataset.closing === '1') return;
      mask.dataset.closing = '1';
      document.removeEventListener('keydown', onKey);
      mask.classList.add('closing');
      setTimeout(() => { mask.remove(); resolve(value); }, motionMs());
    };
    const onKey = e => {
      if (e.key === 'Escape' && dismissible) close(null);
    };
    mask.addEventListener('click', e => {
      if (e.target === mask && dismissible) close(null);
      const x = e.target.closest('[data-x]');
      if (x) close(null);
      const btn = e.target.closest('[data-idx]');
      if (btn) close(Number(btn.dataset.idx));
    });
    document.addEventListener('keydown', onKey);
    document.body.appendChild(mask);
    const first = mask.querySelector('.modal-foot .btn-primary, .modal-foot .btn');
    if (first) first.focus();
  });
}

export async function confirmDialog({ title, message, confirmLabel = '确认', danger = false }) {
  const idx = await modal({
    title,
    body: `<p class="modal-text">${esc(message)}</p>`,
    danger,
    actions: [
      { label: '取消', className: 'btn-ghost' },
      { label: confirmLabel, className: danger ? 'btn-danger' : 'btn-primary' },
    ],
  });
  return idx === 1;
}

// ── 骨架 / 空态 / 错误态 ─────────────────────────────────────
export function skeleton(rows = 3, height = 14) {
  return `<div class="skeleton-stack">${Array.from({ length: rows }, (_, i) =>
    `<div class="skeleton" style="height:${height}px;width:${i === rows - 1 ? 62 : 100 - i * 8}%"></div>`).join('')}</div>`;
}

export function emptyState({ title = '暂无数据', desc = '', action = '', iconName = 'folder' } = {}) {
  return `<div class="state empty">
    <div class="icon">${icon(iconName, '', 19)}</div>
    <div class="title">${esc(title)}</div>
    ${desc ? `<div class="desc">${esc(desc)}</div>` : ''}
    ${action}
  </div>`;
}

export function errorState({ title = '加载失败', desc = '', retry = '' } = {}) {
  return `<div class="state error">
    <div class="icon">${icon('alert', '', 19)}</div>
    <div class="title">${esc(title)}</div>
    ${desc ? `<div class="desc">${esc(desc)}</div>` : ''}
    ${retry}
  </div>`;
}

export function loadingState(text = '正在加载…') {
  return `<div class="state"><span class="spinner"></span><div class="desc">${esc(text)}</div></div>`;
}

export function pageHead({ title, sub = '', actions = '' }) {
  return `<div class="page-head">
    <div><h1>${esc(title)}</h1>${sub ? `<div class="sub">${esc(sub)}</div>` : ''}</div>
    ${actions ? `<div class="actions">${actions}</div>` : ''}
  </div>`;
}

export function errorMessage(err) {
  if (!err) return '未知错误';
  if (typeof err === 'string') return err;
  return err.message || err.error_message || err.msg || err.code || '未知错误';
}

// ── F2 统一错误反馈（P0 §一）：错误码 → 用户下一步可执行指引 ──
// 原则：不吞真实异常——完整信息仍由 errorMessage 承载并记入控制台；
// errorHint 只决定"用户看到的行动指引"，两类信息在 UI 上并列。
const ERROR_HINTS = {
  // 授权 / 确认 / 票据
  PERMISSION_DENIED: '您没有执行该操作的权限。若刚完成授权，请刷新页面或回到工作台重新确认；票据是一次性的，成功消费后不能复用。',
  AUTH_REQUIRED: '该操作需要授权：请在对话确认条中点击「授权并继续」。', TIMEOUT: '等待超时：任务仍在后台执行，回复稍后会出现在会话中；请勿连续重发（每次重发都会排队）。',
  NETWORK: '网络异常或服务不可用：请确认工作站服务已启动（端口 8000），然后重试。',
  INTERNAL_ERROR: '服务内部错误：已记录完整日志。请稍后重试；若反复出现，请把任务号提供给维护者。',
  DB_ERROR: '数据读写失败：请稍后重试；任务记录不会因此丢失。',
  FILE_NOT_FOUND: '文件不存在：可能已被清理或路径变化。请重新上传病例文件。',
  INVALID_PARAM: '参数不正确：请按页面提示检查输入格式后重试。',
  API_ERROR: '接口返回异常：请重试一次；若持续失败请查看服务日志。',
  HTTP_404: '请求的资源不存在：可能已被删除或链接过期，请刷新列表。',
  HTTP_500: '服务处理失败：请稍后重试，或查看任务中心确认任务实际状态。',
  HTTP_502: '服务暂时不可用：后台服务可能正在重启，请稍等片刻后重试。',
  HTTP_503: '服务过载或维护中：请稍后再试。',
};

export function errorHint(err) {
  if (!err) return '';
  const code = typeof err === 'object' ? (err.code || err.error_code || '') : '';
  if (code && ERROR_HINTS[code]) return ERROR_HINTS[code];
  const msg = errorMessage(err);
  // 文本兜底：票据类失败给恢复路径
  if (/票据|凭据|确认/.test(msg)) {
    return '凭据是一次性的：刷新页面或重新发起确认即可获取新凭据，然后再次执行该操作。';
  }
  if (/超时|timeout/i.test(msg)) return ERROR_HINTS.TIMEOUT;
  if (/网络|network|无法连接|不可达/i.test(msg)) return ERROR_HINTS.NETWORK;
  if (/不存在/i.test(msg)) return ERROR_HINTS.FILE_NOT_FOUND;
  return '';
}

/** 统一失败反馈：真实错误信息 + 用户行动指引（P0 §一，不吞异常）。 */
export function showError(err, { toast: useToast = true, context = '' } = {}) {
  const msg = errorMessage(err);
  const hint = errorHint(err);
  const full = context ? `${context}：${msg}` : msg;
  console.error('[RE.0]', full, hint || '', err);
  if (useToast) toast(hint ? `${full}。${hint}` : full, 'error');
  return { message: full, hint };
}

export function debounce(fn, ms = 220) {
  let t = 0;
  return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
}

// ── 时间格式（页面统一入口） ─────────────────────────────────
export const fmtTime = fmtDate;

export function fmtClock(value) {
  const d = value instanceof Date ? value : new Date(String(value).replace(' ', 'T'));
  if (Number.isNaN(d.getTime())) return String(value ?? '—');
  const p = n => String(n).padStart(2, '0');
  return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}

// ── 任务状态规范化 ───────────────────────────────────────────
// /api/tasks 历史接口返回旧展示词，任务详情返回原始状态；统一收敛到后端真实语义。
const LEGACY_TO_RAW = {
  succeeded: 'COMPLETED',
  failed: 'FAILED',
  cancelled: 'CANCELLED',
  interrupted: 'INTERRUPTED',
  needs_review: 'WAITING_FOR_CONFIRMATION',
  running: 'RUNNING',
  pending: 'CREATED',
  queued: 'READY',
  needs_input: 'WAITING_FOR_INPUT',
  planning: 'PLANNING',
};

export function canonicalStatus(status) {
  if (!status) return 'CREATED';
  return LEGACY_TO_RAW[status] || String(status).toUpperCase();
}

const STATUS_META = {
  CREATED: { label: '已创建', tone: 'neutral', icon: '○' },
  READY: { label: '待执行', tone: 'neutral', icon: '○' },
  PLANNING: { label: '规划中', tone: 'run', icon: '◔' },
  RUNNING: { label: '执行中', tone: 'run', icon: '▸' },
  WAITING_FOR_CONFIRMATION: { label: '待授权', tone: 'warn', icon: '!' },
  WAITING_FOR_INPUT: { label: '待补充', tone: 'warn', icon: '?' },
  COMPLETED: { label: '已完成', tone: 'ok', icon: '✓' },
  FAILED: { label: '失败', tone: 'danger', icon: '✕' },
  CANCELLED: { label: '已取消', tone: 'neutral', icon: '—' },
  INTERRUPTED: { label: '已中断', tone: 'neutral', icon: '⏸' },
  PAUSED: { label: '已暂停', tone: 'warn', icon: '⏸' },
  NEEDS_REVIEW: { label: '待复核', tone: 'warn', icon: '!' },
};

const TONE_BADGE = { ok: 'b-success', warn: 'b-warning', danger: 'b-danger', run: 'b-running', neutral: 'b-neutral' };

export function statusMeta(status) {
  const raw = canonicalStatus(status);
  return { raw, ...(STATUS_META[raw] || { label: raw, tone: 'neutral', icon: '·' }) };
}

export function statusBadge(status) {
  const m = statusMeta(status);
  return `<span class="badge ${TONE_BADGE[m.tone] || 'b-neutral'}"><span class="dot"></span>${esc(m.label)}</span>`;
}

export function isTerminal(status) {
  return ['COMPLETED', 'FAILED', 'CANCELLED', 'INTERRUPTED'].includes(canonicalStatus(status));
}

// ── QC 四态 ─────────────────────────────────────────────────
const QC_TILE = {
  PASS: { label: 'PASS', tile: 'pass', tone: 'ok' },
  WARNING: { label: 'WARNING', tile: 'warn', tone: 'warn' },
  FAIL: { label: 'FAIL', tile: 'fail', tone: 'danger' },
  NOT_EVALUATED: { label: '未评估', tile: 'unknown', tone: 'neutral' },
};

export function qcMeta(status) {
  const key = String(status || '').toUpperCase();
  return { status: key, ...(QC_TILE[key] || QC_TILE.NOT_EVALUATED) };
}

// ── FDI 牙位 ────────────────────────────────────────────────
export function toothName(fdi) { return fdiName(fdi); }

export function fdiJaw(fdi) {
  const q = Math.floor(Number(fdi) / 10);
  return { 1: '右上颌', 2: '左上颌', 3: '左下颌', 4: '右下颌' }[q] || '—';
}

// QC → 逐牙状态（仅依据真实 manifest + QC 报告，不做猜测）
export function toothStates(manifest, qc) {
  const map = {};
  const overall = qc?.overall || null;
  for (const id of manifest?.fdi_ids || []) {
    let state = 'pass';
    if (!overall) state = 'unknown';
    else if (overall === 'FAIL') state = 'fail';
    else if (overall === 'WARNING') state = 'warn';
    else if (overall === 'NOT_EVALUATED') state = 'unknown';
    map[id] = state;
  }
  for (const r of qc?.reports || []) {
    for (const c of r.checks || []) {
      if (['missing_teeth', 'unexpected_teeth', 'no_wisdom'].includes(c.name) && c.status !== 'PASS') {
        const ids = String(c.detail || '').match(/\b[1-4][1-8]\b/g) || [];
        for (const raw of ids) {
          const id = Number(raw);
          if (manifest?.fdi_ids?.includes(id)) map[id] = 'fail';
        }
      }
    }
  }
  return map;
}

// ── 事件展示 ────────────────────────────────────────────────
const EVENT_LABEL = {
  task_created: '任务已创建',
  task_started: '任务开始执行',
  task_confirmed: '授权已确认',
  task_finished: '任务完成',
  task_failed: '任务失败',
  task_cancelled: '任务已取消',
  task_interrupted: '任务中断',
  task_rejected: '计划被拒绝',
  cancel_requested: '请求取消（安全点停止）',
  step_started: '步骤开始',
  step_succeeded: '步骤完成',
  step_failed: '步骤失败',
  step_skipped: '步骤跳过',
  step_needs_confirmation: '等待授权确认',
};

export function eventLabel(type) { return EVENT_LABEL[type] || type || '事件'; }

export function eventTone(type, status) {
  const t = String(type || '');
  if (t.includes('fail') || status === 'failed') return 'err';
  if (t.includes('succeed') || t.includes('finish') || status === 'succeeded') return 'ok';
  if (t.includes('running') || t.includes('start')) return 'run';
  return '';
}

// ── 通用状态块 / 骨架 ───────────────────────────────────────
export function stateBlock({ type = 'empty', icon: glyph = '·', title = '', desc = '', action = '' } = {}) {
  return `<div class="state ${type === 'error' ? 'error' : 'empty'}">
    <div class="icon">${esc(glyph)}</div>
    ${title ? `<div class="title">${esc(title)}</div>` : ''}
    ${desc ? `<div class="desc">${esc(desc)}</div>` : ''}
    ${action}
  </div>`;
}

export function skeletonRows(rows = 4) {
  return `<div class="skeleton-stack">${Array.from({ length: rows }, (_, i) =>
    `<div class="skeleton" style="height:14px;width:${Math.max(46, 100 - i * 11)}%"></div>`).join('')}</div>`;
}

// ── 交互模态（Promise 协议之外的按钮式弹窗） ──────────────────
export function openModal({
  title = '', sub = '', body = '', confirmText = '确认', cancelText = '取消',
  danger = false, dismissible = true, width = 520, onConfirm = null,
} = {}) {
  const mask = document.createElement('div');
  mask.className = 'modal-mask';
  mask.innerHTML = `
    <div class="modal ${danger ? 'modal-danger' : ''}" style="width:min(${Number(width)}px,100%)" role="dialog" aria-modal="true" aria-label="${esc(title)}">
      <div class="modal-head">
        <div><h3>${esc(title)}</h3>${sub ? `<div class="sub">${esc(sub)}</div>` : ''}</div>
        ${dismissible ? `<button class="modal-x" data-x aria-label="关闭">${icon('close', '', 14)}</button>` : ''}
      </div>
      <div class="modal-body">${body}</div>
      <div class="modal-foot">
        <button class="btn btn-ghost" data-cancel>${esc(cancelText)}</button>
        <button class="btn ${danger ? 'btn-danger' : 'btn-primary'}" data-ok>${esc(confirmText)}</button>
      </div>
    </div>`;

  const close = () => {
    if (mask.dataset.closing === '1') return;
    mask.dataset.closing = '1';
    document.removeEventListener('keydown', onKey);
    mask.classList.add('closing');
    setTimeout(() => mask.remove(), motionMs());
  };
  const onKey = e => { if (e.key === 'Escape' && dismissible) close(); };

  mask.addEventListener('click', async e => {
    if (e.target === mask && dismissible) { close(); return; }
    if (e.target.closest('[data-x]') || e.target.closest('[data-cancel]')) { close(); return; }
    const ok = e.target.closest('[data-ok]');
    if (!ok || ok.dataset.busy === '1') return;
    if (!onConfirm) { close(); return; }
    ok.dataset.busy = '1';
    const html = ok.innerHTML;
    ok.disabled = true;
    ok.innerHTML = '<span class="spinner"></span>';
    try {
      const keep = await onConfirm();
      if (keep === false) {
        ok.dataset.busy = '0'; ok.disabled = false; ok.innerHTML = html;
        return;
      }
      close();
    } catch (err) {
      ok.dataset.busy = '0'; ok.disabled = false; ok.innerHTML = html;
      toast(errorMessage(err), 'error');
    }
  });

  document.addEventListener('keydown', onKey);
  document.body.appendChild(mask);
  mask.querySelector('[data-ok]')?.focus();
  return { el: mask, close };
}

// ── 数字滚动：真实数值更新时从旧值过渡到新值（不伪造数据） ──
// 只观察统计卡数值节点；reduced-motion 下直接显示终值。
export function initNumberTicker(root = document) {
  if (window.__re0NumTicker) return;
  window.__re0NumTicker = true;
  if (prefersReducedMotion() || typeof MutationObserver === 'undefined') return;
  const scope = root.querySelector?.('.page, .wb-page, .viewer-page') || root.body || root;
  if (!scope) return;
  const SEL = '.stat .value, .mini-stat .v, .ov-qc-side .n b';
  const numOf = text => {
    const m = String(text ?? '').match(/-?\d[\d,]*(?:\.\d+)?/);
    return m ? Number(m[0].replace(/,/g, '')) : null;
  };
  scope.querySelectorAll(SEL).forEach(el => {
    el.dataset.numPrev = String(numOf(el.textContent) ?? 0);
  });

  function tick(el) {
    const text = el.textContent;
    const m = String(text).match(/-?\d[\d,]*(?:\.\d+)?/);
    if (!m) return;
    const target = Number(m[0].replace(/,/g, ''));
    const prev = Number(el.dataset.numPrev);
    el.dataset.numPrev = String(target);
    if (!Number.isFinite(target) || !Number.isFinite(prev) || prev === target) return;
    if (Math.abs(target - prev) > 100000) return;
    const prefix = text.slice(0, m.index);
    const suffix = text.slice(m.index + m[0].length);
    const decimals = (m[0].split('.')[1] || '').length;
    const fmt = v => {
      const fixed = v.toFixed(decimals);
      const [i, f] = fixed.split('.');
      const grouped = i.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
      return f ? `${grouped}.${f}` : grouped;
    };
    const start = performance.now();
    const dur = Math.min(760, 340 + Math.abs(target - prev) * 10);
    el.dataset.ticking = '1';
    const step = now => {
      const p = Math.min(1, (now - start) / dur);
      const eased = 1 - Math.pow(1 - p, 3);
      el.textContent = prefix + fmt(prev + (target - prev) * eased) + suffix;
      if (p < 1) { requestAnimationFrame(step); return; }
      el.dataset.ticking = '0';
      el.textContent = text;
      const next = el.dataset.tickNext;
      delete el.dataset.tickNext;
      if (next != null && next !== text) { el.textContent = next; tick(el); }
    };
    requestAnimationFrame(step);
  }

  const obs = new MutationObserver(muts => {
    for (const m of muts) {
      const host = m.target.nodeType === 1 ? m.target : m.target.parentElement;
      const el = host?.closest?.(SEL);
      if (!el) continue;
      if (el.dataset.ticking === '1') { el.dataset.tickNext = el.textContent; continue; }
      tick(el);
    }
  });
  obs.observe(scope, { childList: true, characterData: true, subtree: true });
}

// ── 按钮忙碌态（保留原 disabled 语义） ───────────────────────
export function setBusy(btn, busy, label = '处理中…') {
  if (!btn) return;
  if (busy) {
    if (btn.dataset.busy === '1') return;
    btn.dataset.busyHtml = btn.innerHTML;
    btn.dataset.busyWasDisabled = btn.disabled ? '1' : '0';
    btn.dataset.busy = '1';
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner"></span><span>${esc(label)}</span>`;
  } else {
    if (btn.dataset.busy !== '1') return;
    btn.dataset.busy = '0';
    btn.disabled = btn.dataset.busyWasDisabled === '1';
    if (btn.dataset.busyHtml != null) btn.innerHTML = btn.dataset.busyHtml;
    delete btn.dataset.busyHtml;
    delete btn.dataset.busyWasDisabled;
  }
}

// ── SPA 离场清理协议（RE0-V5-FRONTEND-PERFORMANCE-ARCHITECTURE-001） ──
// 页面/组件在初始化时注册清理函数；router 在每次路由离开前统一执行。
// 兼容旧约定：window.__re0PageCleanup 单函数仍被 router 读取。
export function registerCleanup(fn) {
  if (typeof fn !== 'function') return () => {};
  (window.__re0PageCleanups = window.__re0PageCleanups || []).push(fn);
  return () => {
    const list = window.__re0PageCleanups || [];
    const i = list.indexOf(fn);
    if (i >= 0) list.splice(i, 1);
  };
}
