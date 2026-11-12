// RE.0 V5 动态图标集成层 — Morphicons 2.0.2 官方绑定 + Lucide 数据的统一收口。
// 设计规范：docs/ui/morphicons/PHASE2_MOTION_DESIGN_SPEC.md
// 原则（与全局规范一致）：
//   1. 动效只表达状态变化：事件驱动、一次性、停在终态；hover / 页面加载不触发。
//   2. 降级安全：vendor 加载失败或浏览器过旧 ⇒ 全站退回静态 SVG，控件功能不受影响。
//   3. reducedMotion 恒为 "user"（跟随 OS 设置），本层不提供关闭它的入口。
//   4. 命名空间独立（.mico / morph*），不与 ui.js 的 icon()/toast 符号冲突。
// 依赖说明：vendor 走动态 import —— 本模块本身永远可加载，页面主流程不因
//   morphicons 缺文件而中断（静态 import 会让整页脚本一起死掉，故不采用）。

import { LUCIDE_SVG } from './icons.js?v=perf1';

// ── 状态 ─────────────────────────────────────────────────────
let initPromise = null;   // 单飞：vendor 加载 + 图标数据解析只做一次
let ready = false;        // true ⇒ morph-icon 可用；false ⇒ 静态降级
const NODES = {};         // name -> IconNode（引用稳定，命中端点对 plan 缓存）

/** 触发 vendor 加载（幂等）。resolve 值 = 是否可用。 */
function ensure() {
  if (!initPromise) {
    initPromise = Promise.all([
      import('./vendor/morphicons/element.js?v=perf1'),
      import('./vendor/morphicons/adapters.js?v=perf1'),
    ]).then(([elementMod, adapterMod]) => {
      elementMod.defineMorphIcon();
      let bad = 0;
      for (const [name, markup] of Object.entries(LUCIDE_SVG)) {
        try { NODES[name] = adapterMod.svgToIcon(markup); }
        catch (err) { bad++; console.warn(`[mico] 图标数据无效，跳过 ${name}:`, err); }
      }
      ready = Object.keys(NODES).length > 0;   // 个别坏数据只跳过该图标，不拖垮全站
      if (bad) console.warn(`[mico] ${bad} 个图标数据无效已跳过`);
      return ready;
    }).catch(err => {
      console.warn('[mico] morphicons 加载失败，图标降级为静态 SVG：', err);
      ready = false;
      return false;
    });
  }
  return initPromise;
}

// ── 静态降级渲染（与 ui.js icon() 同构：24 网格描边 SVG） ──────
export function staticSvg(name, size = 16, sw = 2) {
  const markup = LUCIDE_SVG[name] || LUCIDE_SVG.check;
  const body = markup.replace(/^<svg[^>]*>/, '').replace(/<\/svg>\s*$/, '');
  return `<svg viewBox="0 0 24 24" width="${size}" height="${size}" fill="none" stroke="currentColor" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
}

/**
 * 生成动态图标占位 markup（用于 innerHTML 模板串）。
 * 实际内容由 hydrate() 填充：可用 ⇒ morph-icon；不可用 ⇒ 静态 SVG。
 * @param {string} name   图标名（Lucide 数据键）
 * @param {{size?:number, spring?:string, sw?:number}} opts
 */
export function morphMarkup(name, { size = 16, spring = 'snappy', sw = 2 } = {}) {
  return `<span class="mico" data-mi="${name}" data-size="${size}" data-spring="${spring}" data-sw="${sw}" aria-hidden="true"></span>`;
}

/** 填充 root 内全部未初始化的 .mico 占位（页面 innerHTML 渲染后调用）。 */
export function hydrateMorphIcons(root = document) {
  ensure().then(ok => {
    const slots = root.querySelectorAll('.mico:not([data-ready])');
    if (!slots.length) return;
    for (const slot of slots) {
      slot.dataset.ready = '1';
      const name = slot.dataset.mi;
      slot.textContent = '';   // 先清槽：morphTo 可能已抢先填入静态降级 SVG
      if (!ok || !NODES[name]) { slot.innerHTML = staticSvg(name, slot.dataset.size || 16, slot.dataset.sw || 2); continue; }
      const el = document.createElement('morph-icon');
      el.setAttribute('size', String(slot.dataset.size || 16));
      el.setAttribute('stroke-width', String(slot.dataset.sw || 2));
      el.reducedMotion = 'user';          // 规范 §6.1：恒跟随 OS，不提供关闭入口
      el.spring = slot.dataset.spring || 'snappy';
      el.icon = NODES[name];              // IconNode 必须走 JS 属性（多元素图标 HTML 属性做不到）
      slot.appendChild(el);
    }
  });
}

/**
 * 把一个 .mico 槽位切换到目标状态（唯一入口；重复同名为 no-op）。
 * @param {Element} el   .mico 槽位（或其内部 morph-icon）
 * @param {string} name  目标图标名
 * @param {{spring?:string|{stiffness:number,damping:number}}} [opts]
 */
export function morphTo(el, name, opts = {}) {
  const slot = el?.closest?.('.mico') || (el?.classList?.contains('mico') ? el : null);
  if (!slot) return;
  if (slot.dataset.mi === name) return;   // 重复切换 no-op：不重播动画
  slot.dataset.mi = name;
  ensure().then(ok => {
    if (!slot.isConnected) return;        // 槽位已被重绘销毁：放弃本次飞行
    const child = slot.querySelector('morph-icon');
    if (ok && child && NODES[name]) child.morphTo(NODES[name], opts.spring);
    else { slot.dataset.ready = '1'; slot.innerHTML = staticSvg(name, slot.dataset.size || 16, slot.dataset.sw || 2); }
  });
}

/**
 * 给按钮绑定“刷新 → 完成”的真实动作反馈。
 * - 点击开始：图标回到 refresh（若已是 check）
 * - async run 成功：morph 到 check；失败：回到 refresh
 * 不使用定时器伪造进度，不替换按钮 innerHTML。
 */
export function bindRefreshMorph(button, run, { idle = 'refresh-cw', done = 'check', size = 13 } = {}) {
  if (!button) return;
  let slot = button.querySelector('.mico');
  if (!slot) {
    button.insertAdjacentHTML('afterbegin', morphMarkup(idle, { size, spring: 'snappy', sw: 1.8 }));
    slot = button.querySelector('.mico');
    hydrateMorphIcons(button);
  }
  let busy = false;
  let resetTimer = 0;
  button.addEventListener('click', async (event) => {
    if (busy) return;
    busy = true;
    clearTimeout(resetTimer);
    button.disabled = true;
    button.setAttribute('aria-busy', 'true');
    morphTo(slot, idle);
    try {
      await run(event);
      morphTo(slot, done);
      // 完成反馈停留片刻后回到 idle，避免刷新按钮永久显示“已完成”
      resetTimer = setTimeout(() => { if (!busy) morphTo(slot, idle); }, 1500);
    } catch {
      morphTo(slot, idle);
    } finally {
      busy = false;
      button.disabled = false;
      button.removeAttribute('aria-busy');
    }
  });
}
