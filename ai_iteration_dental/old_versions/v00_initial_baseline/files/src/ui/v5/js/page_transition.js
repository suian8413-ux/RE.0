/* RE.0 V5 · MPA 液体页面转场（RE0-V5-LIQUID-NAV-TRANSITION-001）
 *
 * 协议：
 *   1. 点击站内链接 → startLeave() 从点击项位置扩张液体圆幕，并把目标信息
 *      写入 sessionStorage['re0.nav.transition']；
 *   2. 新文档 <head> 中的 boot-transition.js 在首帧前读状态、预铺圆幕
 *      （html.re0-nav-enter），避免 MPA 白闪；
 *   3. 新页面外壳初始化完成后 playEnter() 把圆幕收缩到真实选中项。
 *
 * 约束：
 *   - 不替换页面容器、不拦截 history，不重新挂载任何业务组件；
 *   - 快速连点只更新目标与颜色，不重启扩张动画，并返回剩余等待时间；
 *   - prefers-reduced-motion 时完全跳过圆幕，直接按普通链接跳转。
 */

export const TRANSITION_KEY = 're0.nav.transition';
// SPA 架构（RE0-V5-FRONTEND-PERFORMANCE-ARCHITECTURE-001）下导航不再等待动画：
// 圆幕只做与内容获取并行的视觉反馈（router 的 Promise.all 以先到者为准）。
// 历史值：480/620 → 300/420（MPA 时代）→ 120/240（SPA 时代）。
export const LEAVE_MS = 120;
export const ENTER_MS = 240;

let leaveStartedAt = 0;

export function prefersReducedMotion() {
  return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
}

export function readTransition() {
  try {
    const raw = sessionStorage.getItem(TRANSITION_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch { return null; }
}

export function clearTransition() {
  try { sessionStorage.removeItem(TRANSITION_KEY); } catch { /* 无痕模式/存储不可用 */ }
}

function veilParts() {
  return { veil: document.getElementById('liquidVeil'), disc: document.querySelector('#liquidVeil .lv-disc') };
}

function sizeFor(x, y) {
  const vw = window.innerWidth, vh = window.innerHeight;
  return 2 * Math.hypot(Math.max(x, vw - x), Math.max(y, vh - y)) + 80;
}

function setDisc(x, y, a, b) {
  const { disc } = veilParts();
  const size = sizeFor(x, y);
  const root = document.documentElement;
  root.style.setProperty('--veil-x', `${x}px`);
  root.style.setProperty('--veil-y', `${y}px`);
  root.style.setProperty('--veil-size', `${size}px`);
  if (a) root.style.setProperty('--veil-a', a);
  if (b) root.style.setProperty('--veil-b', b);
  return { disc, size };
}

function centerOf(el) {
  const r = el.getBoundingClientRect();
  return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
}

function discAvailable() {
  const { veil, disc } = veilParts();
  return !!(veil && disc);
}

function readVarPx(name) {
  const raw = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  if (!raw) return null;
  const v = parseFloat(raw);
  return Number.isFinite(v) ? v : null;
}

/** 读取圆幕当前真实缩放（WAAPI 动画中的插值），用于离场→进场无缝衔接。 */
export function currentVeilScale() {
  const { disc } = veilParts();
  if (!disc) return 1;
  const t = getComputedStyle(disc).transform;
  const m = /matrix\(([-\d.]+)/.exec(t || '');
  return m ? Math.max(0, Math.min(1, +m[1])) : (t === 'none' ? 0 : 1);
}

/** 新页面首帧后调用：把已铺满的圆幕收缩回目标导航项。 */
export function playEnter({ activeItem = null, fromScale = null } = {}) {
  const root = document.documentElement;
  if (!root.classList.contains('re0-nav-enter')) return Promise.resolve(false);
  // 进入动画尚未启动时用户已再次点击：离场圆幕已经开始扩张，
  // 此时不能再启动收缩动画，否则会把离场方向反转。
  if (root.classList.contains('re0-nav-leaving')) {
    root.classList.remove('re0-nav-enter');
    delete root.dataset.navTransition;
    clearTransition();
    return Promise.resolve(false);
  }
  const { veil, disc } = veilParts();
  if (!veil || !disc) {
    root.classList.remove('re0-nav-enter');
    clearTransition();
    return Promise.resolve(false);
  }

  const state = readTransition();
  clearTransition();
  // 连续性：收缩必须沿用离场的圆心与配色。换页目标与点击源是同一侧栏项时
  // 圆心本就相同；若临时换成另一坐标，整幕会在开始收缩的那一帧横向跳变。
  // MPA 新文档由 boot-transition.js 预铺满屏，本文档内没有离场动画可读，
  // 因此 computed scale 为 0 时按 1 处理；SPA 会显式传入插值起点。
  const startScale = fromScale === null ? (currentVeilScale() || 1) : fromScale;

  disc.getAnimations().forEach(anim => anim.cancel());
  veil.hidden = false;
  // 不再写 inline transform / 强制 offsetWidth：WAAPI 关键帧显式给出起点，
  // 取消旧动画与启动新动画在同一任务完成，不会出现 scale 归零的中间帧。
  const duration = prefersReducedMotion() ? 1 : Math.max(120, ENTER_MS * startScale);
  const anim = disc.animate(
    [{ transform: `scale(${startScale})` }, { transform: 'scale(0)' }],
    { duration, easing: 'cubic-bezier(.4,0,.2,1)', fill: 'forwards' }
  );
  let settled = false;
  let fallback = 0;
  const finish = () => {
    if (settled) return;
    settled = true;
    clearTimeout(fallback);
    root.classList.remove('re0-nav-enter');
    delete root.dataset.navTransition;
    // 进入动画期间用户可能已点击下一次导航：此时离场圆幕正在扩张，
    // 不能把 veil 隐藏或清空 transform，否则会出现闪白。
    if (!root.classList.contains('re0-nav-leaving')) {
      veil.hidden = true;
      disc.style.transform = '';
    }
    anim.cancel();
  };
  // 浏览器在首次绘制被长任务推迟时可能延迟推进 WAAPI 时间轴；
  // 超时兜底确保任何情况下都不会残留全屏圆幕。
  fallback = setTimeout(finish, duration + 1600);
  return anim.finished.then(() => { finish(); return true; })
    .catch(() => { finish(); return false; });
}

/**
 * 离场：圆幕从点击项扩张到全屏。返回导航前应等待的毫秒数。
 * 快速连点只更新 sessionStorage 目标与颜色，不重启动画，并返回剩余时间。
 */
export function startLeave({ origin, to, a, b, spa = false }) {
  if (prefersReducedMotion()) return 0;
  if (!origin) return 0;
  const root = document.documentElement;
  const already = root.classList.contains('re0-nav-leaving');
  const entering = !already && root.classList.contains('re0-nav-enter');
  const c = centerOf(origin);

  // 进场收缩中再次点击：不能走「全新离场」分支。那条分支会把 disc 先强制
  // scale(0) 再扩张，视觉上从 ~0.8 瞬间归零再放大（明显反向闪跳）。
  // 正确做法是从当前真实插值继续扩张，圆心/配色沿用正在收缩的这一幕。
  if (entering && discAvailable()) {
    const { disc } = veilParts();
    const from = currentVeilScale();
    if (a) root.style.setProperty('--veil-a', a);
    if (b) root.style.setProperty('--veil-b', b);
    const payload = {
      t: Date.now(), to, from: location.pathname,
      x: readVarPx('--veil-x') ?? c.x, y: readVarPx('--veil-y') ?? c.y,
      size: readVarPx('--veil-size') ?? sizeFor(c.x, c.y), a, b,
    };
    try { sessionStorage.setItem(TRANSITION_KEY, JSON.stringify(payload)); } catch { /* 存储不可用 */ }
    leaveStartedAt = performance.now();
    root.classList.remove('re0-nav-enter');
    root.classList.add('re0-nav-leaving');
    if (!spa) root.dataset.liquidLeaving = '1';
    const veil = document.getElementById('liquidVeil');
    if (veil) veil.hidden = false;
    disc.getAnimations().forEach(anim => anim.cancel());
    const remain = Math.max(80, Math.round(LEAVE_MS * (1 - from)));
    disc.animate(
      [{ transform: `scale(${from})` }, { transform: 'scale(1)' }],
      { duration: remain, easing: 'cubic-bezier(.4,0,.2,1)', fill: 'forwards' }
    );
    return remain;
  }

  if (already) {
    // 快速连点：只更新目标与配色，绝不移动正在扩张的圆幕——
    // 旧实现每次都 setDisc(新点击项)，圆心会在扩张中横向跳一帧。
    if (a) root.style.setProperty('--veil-a', a);
    if (b) root.style.setProperty('--veil-b', b);
    const prev = readTransition() || {};
    const payload = {
      t: Date.now(), to, from: location.pathname,
      x: prev.x ?? c.x, y: prev.y ?? c.y, size: prev.size ?? sizeFor(c.x, c.y), a, b,
    };
    try { sessionStorage.setItem(TRANSITION_KEY, JSON.stringify(payload)); } catch { /* 存储不可用 */ }
    return Math.max(80, LEAVE_MS - (performance.now() - leaveStartedAt));
  }

  const { disc } = setDisc(c.x, c.y, a, b);
  const payload = {
    t: Date.now(), to, from: location.pathname,
    x: c.x, y: c.y, size: sizeFor(c.x, c.y), a, b,
  };
  try { sessionStorage.setItem(TRANSITION_KEY, JSON.stringify(payload)); } catch { /* 存储不可用则普通跳转 */ }

  leaveStartedAt = performance.now();
  root.classList.add('re0-nav-leaving');
  // SPA 圆幕本身已完全遮挡，再给 .main 加 blur 会让整页重新栅格化；
  // 仅 MPA（离场后整页导航）保留原视觉。
  if (!spa) root.dataset.liquidLeaving = '1';
  delete root.dataset.leaving;
  const veil = document.getElementById('liquidVeil');
  if (veil) veil.hidden = false;
  if (!disc) return LEAVE_MS;
  disc.getAnimations().forEach(anim => anim.cancel());
  disc.style.transform = 'scale(0)';
  disc.animate(
    [{ transform: 'scale(0)' }, { transform: 'scale(1)' }],
    { duration: LEAVE_MS, easing: 'cubic-bezier(.4,0,.2,1)', fill: 'forwards' }
  );
  return LEAVE_MS;
}

export function resetTransition() {
  const root = document.documentElement;
  root.classList.remove('re0-nav-enter', 're0-nav-leaving');
  delete root.dataset.navTransition;
  delete root.dataset.liquidLeaving;
  delete root.dataset.leaving;
  clearTransition();
  leaveStartedAt = 0;
  const { veil, disc } = veilParts();
  if (disc) disc.getAnimations().forEach(anim => anim.cancel());
  if (veil) veil.hidden = true;
}
