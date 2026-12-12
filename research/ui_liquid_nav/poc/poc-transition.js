/* PoC 页面转场：MPA 液体圆幕。与生产 page_transition.js 同一协议。 */
export const TRANSITION_KEY = 're0.nav.transition';
export const LEAVE_MS = 460;
export const ENTER_MS = 640;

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
  try { sessionStorage.removeItem(TRANSITION_KEY); } catch { /* ignore */ }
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

/** 新页面首帧后调用：把已铺满的圆幕收缩回目标导航项。 */
export function playEnter({ activeItem = null } = {}) {
  const root = document.documentElement;
  if (!root.classList.contains('re0-nav-enter')) return Promise.resolve(false);
  const { veil, disc } = veilParts();
  if (!veil || !disc) { root.classList.remove('re0-nav-enter'); clearTransition(); return Promise.resolve(false); }

  const state = readTransition();
  clearTransition();
  if (activeItem) {
    const c = centerOf(activeItem);
    setDisc(c.x, c.y, state?.a, state?.b);
  } else if (state) {
    setDisc(state.x || 130, state.y || 220, state.a, state.b);
  }

  disc.getAnimations().forEach(a => a.cancel());
  veil.hidden = false;
  disc.style.transform = 'scale(1)';
  void disc.offsetWidth;
  const anim = disc.animate(
    [{ transform: 'scale(1)' }, { transform: 'scale(0)' }],
    { duration: prefersReducedMotion() ? 1 : ENTER_MS, easing: 'cubic-bezier(.22,.9,.3,1)', fill: 'forwards' }
  );
  return anim.finished.catch(() => {}).then(() => {
    root.classList.remove('re0-nav-enter');
    delete root.dataset.navTransition;
    veil.hidden = true;
    disc.style.transform = '';
    anim.cancel();
    return true;
  });
}

/**
 * 离场：圆幕从点击项扩张到全屏。返回导航前应等待的毫秒数。
 * 快速连点只更新 sessionStorage 目标，不重启动画。
 */
export function startLeave({ origin, to, a, b }) {
  if (prefersReducedMotion()) return 0;
  const root = document.documentElement;
  const c = centerOf(origin);
  const { disc } = setDisc(c.x, c.y, a, b);
  const already = root.classList.contains('re0-nav-leaving');
  const payload = {
    t: Date.now(), to, from: location.pathname,
    x: c.x, y: c.y, size: sizeFor(c.x, c.y), a, b,
  };
  try { sessionStorage.setItem(TRANSITION_KEY, JSON.stringify(payload)); } catch { /* ignore */ }
  if (already) return LEAVE_MS;

  root.classList.add('re0-nav-leaving');
  root.dataset.liquidLeaving = '1';
  const veil = document.getElementById('liquidVeil');
  if (veil) veil.hidden = false;
  if (!disc) return LEAVE_MS;
  disc.getAnimations().forEach(a => a.cancel());
  disc.style.transform = 'scale(0)';
  void disc.offsetWidth;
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
  clearTransition();
  const { veil, disc } = veilParts();
  if (disc) disc.getAnimations().forEach(a => a.cancel());
  if (veil) veil.hidden = true;
}
