// rail_fx.js — RE0-BC-INTERACTION-IMPLEMENTATION-001
// B 方案：rail 玻璃光斑跟随（--mx/--my 驱动，纯视觉层）
// C 方案：导航项轻磁吸（≤3px，spring 回位，仅 hover 项）
// 生命周期：单 RAF 循环、pointer:fine 守卫、prefers-reduced-motion 守卫、
//           document.hidden 暂停、destroy() 可完整回收（SPA 外壳单次挂载，通常无需调用）。
// 不触碰 NavPillController / Morphicons / 路由 / 业务逻辑；全部为叠加的装饰层。

const MAG_MAX = 3;      // 磁吸最大位移 px（C 方案「轻量」约束）
const MAG_GAIN = 0.15;  // 指针偏移 → 位移增益
const STIFFNESS = 320;  // 与 NavPill/ morphicons spring-B「snappy」同参数语言
const DAMPING = 26;
const GLARE_W = 170;    // 光斑半径 px
const GLARE_H = 130;

export function mountRailFx({ rail, nav, reduced = false } = {}) {
  if (!rail || !nav || reduced) return null;
  const finePointer = window.matchMedia?.('(pointer: fine)');
  if (finePointer && !finePointer.matches) return null; // 触屏/粗指针设备不做磁吸

  // ---- 光斑层（B）：一次性插入，CSS 变量驱动，无 JS 逐帧成本 ----
  let glare = rail.querySelector('.rail-glare');
  if (!glare) {
    glare = document.createElement('span');
    glare.className = 'rail-glare';
    glare.setAttribute('aria-hidden', 'true');
    rail.appendChild(glare);
  }
  // 高刷新率专项：pointermove 不再逐次 getBoundingClientRect（强制同步布局）。
  // rail 是 fixed 面板，矩形只在 resize / 页面进入时改变；进入时测一次即可。
  let railRect = null;
  const measureRail = () => { railRect = rail.getBoundingClientRect(); };
  // 输入与呈现解耦：高轮询鼠标（500/1000Hz）每秒可产生远超刷新率的 pointermove。
  // 只保存最新坐标，统一在 rAF 帧内写一次样式，避免每事件一次 style 失效 +
  // 合成器重算；对显示而言仍是「下一帧即跟随」，不增加可感知延迟。
  let pendingGlare = null;
  const onRailMove = (e) => {
    if (!railRect) measureRail();
    pendingGlare = { x: e.clientX - railRect.left, y: e.clientY - railRect.top };
    glare.classList.add('on');
    wake();
  };
  const onRailLeave = () => { glare.classList.remove('on'); pendingGlare = null; };
  rail.addEventListener('pointerenter', measureRail, { passive: true });
  rail.addEventListener('pointermove', onRailMove, { passive: true });
  rail.addEventListener('pointerleave', onRailLeave, { passive: true });

  // ---- 磁吸（C）：仅指针悬停项，spring 写 --mag-x/--mag-y ----
  const items = Array.from(nav.querySelectorAll('.nav-item'));
  const states = new Map(); // el -> {x, y, vx, vy, tx, ty}
  let raf = 0;
  let lastTick = 0;

  // 高刷新率专项：原实现每帧固定 k=0.016，120Hz 下弹簧速度是 60Hz 的 2 倍、
  // 144Hz 下 2.4 倍（MDN rAF 明确要求用 timestamp 推进）。改用真实 dt，
  // 并按 120Hz 上限拆子步，保证高刷与 60Hz 的弹簧手感一致且数值稳定。
  const springTick = (now) => {
    raf = 0;
    let live = false;
    // 光斑与磁吸共用同一 rAF：每个呈现帧最多一次样式写入。
    if (pendingGlare) {
      glare.style.setProperty('--mx', `${pendingGlare.x}px`);
      glare.style.setProperty('--my', `${pendingGlare.y}px`);
      pendingGlare = null;
    }
    const dt = Math.min(0.05, Math.max(0, (now - lastTick) / 1000 || 0));
    lastTick = now;
    const sub = Math.max(1, Math.min(4, Math.ceil(dt * 120)));
    const k = dt / sub;
    for (const [el, s] of states) {
      for (let i = 0; i < sub; i++) {
        const ax = STIFFNESS * (s.tx - s.x) - DAMPING * s.vx;
        const ay = STIFFNESS * (s.ty - s.y) - DAMPING * s.vy;
        s.vx += ax * k; s.vy += ay * k;
        s.x += s.vx * k; s.y += s.vy * k;
      }
      if (Math.abs(s.x - s.tx) > 0.05 || Math.abs(s.y - s.ty) > 0.05 ||
          Math.abs(s.vx) > 0.05 || Math.abs(s.vy) > 0.05) {
        live = true;
        el.style.setProperty('--mag-x', `${s.x.toFixed(2)}px`);
        el.style.setProperty('--mag-y', `${s.y.toFixed(2)}px`);
        el.classList.add('magnet-on');
      } else {
        s.x = s.tx; s.y = s.ty; s.vx = 0; s.vy = 0;
        el.style.setProperty('--mag-x', '0px');
        el.style.setProperty('--mag-y', '0px');
        el.classList.remove('magnet-on');
      }
    }
    if (live) raf = requestAnimationFrame(springTick);
  };
  const wake = () => {
    if (!raf && !document.hidden) { lastTick = performance.now(); raf = requestAnimationFrame(springTick); }
  };

  // 与光斑同理：pointermove 内不再逐次读取 getBoundingClientRect。
  const itemRects = new Map();
  const measureItems = () => {
    itemRects.clear();
    for (const el of items) itemRects.set(el, el.getBoundingClientRect());
  };
  nav.addEventListener('pointerenter', measureItems, { passive: true });
  nav.addEventListener('scroll', measureItems, { passive: true });
  window.addEventListener('resize', measureItems, { passive: true });

  const clampMag = (v) => Math.max(-MAG_MAX, Math.min(MAG_MAX, v));
  const onNavMove = (e) => {
    const hit = e.target.closest?.('.nav-item');
    for (const [el, s] of states) {
      if (el === hit) continue;
      s.tx = 0; s.ty = 0;              // 非悬停项弹簧归零
    }
    if (!hit) { wake(); return; }
    let s = states.get(hit);
    if (!s) { s = { x: 0, y: 0, vx: 0, vy: 0, tx: 0, ty: 0 }; states.set(hit, s); }
    const r = itemRects.get(hit) || hit.getBoundingClientRect();
    // 指针相对项中心的偏移 → 磁吸目标（增益 + 上限钳制）
    s.tx = clampMag((e.clientX - (r.left + r.width / 2)) * MAG_GAIN);
    s.ty = clampMag((e.clientY - (r.top + r.height / 2)) * MAG_GAIN);
    wake();
  };
  const onNavLeave = () => {
    for (const s of states.values()) { s.tx = 0; s.ty = 0; }
    wake();
  };
  nav.addEventListener('pointermove', onNavMove, { passive: true });
  nav.addEventListener('pointerleave', onNavLeave, { passive: true });

  // ---- 生命周期：页面隐藏暂停 / 恢复 ----
  const onVis = () => {
    if (document.hidden) {
      if (raf) { cancelAnimationFrame(raf); raf = 0; }
      glare.classList.remove('on');
      pendingGlare = null;
    }
  };
  document.addEventListener('visibilitychange', onVis);

  return {
    destroy() {
      rail.removeEventListener('pointerenter', measureRail);
      rail.removeEventListener('pointermove', onRailMove);
      rail.removeEventListener('pointerleave', onRailLeave);
      nav.removeEventListener('pointerenter', measureItems);
      nav.removeEventListener('scroll', measureItems);
      window.removeEventListener('resize', measureItems);
      nav.removeEventListener('pointermove', onNavMove);
      nav.removeEventListener('pointerleave', onNavLeave);
      document.removeEventListener('visibilitychange', onVis);
      if (raf) cancelAnimationFrame(raf);
      for (const [el] of states) { el.classList.remove('magnet-on'); }
      states.clear();
      glare.remove();
    },
  };
}
