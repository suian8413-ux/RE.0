import { morphMarkup, hydrateMorphIcons, morphTo } from '/src/ui/v5/js/morphicon.js';
import { LiquidNav } from './poc-liquid.js';
import { playEnter, startLeave, resetTransition, prefersReducedMotion } from './poc-transition.js';

const NAV = [
  { id: 'overview', label: '总览', href: 'index.html', icon: 'layout-grid', active: 'layout-dashboard', a: '#0b7d69', b: '#1f6fb8', title: '液态总览' },
  { id: 'cases', label: '病例', href: 'cases.html', icon: 'folder', active: 'folder-open', a: '#a84e71', b: '#b46a1c', title: '液态病例' },
  { id: 'tasks', label: '任务', href: 'tasks.html', icon: 'list-checks', active: 'clipboard-check', a: '#a84e71', b: '#6a5bc0', title: '液态任务' },
];

const pageId = document.body.dataset.page || 'overview';
const current = NAV.find(x => x.id === pageId) || NAV[0];
const reduced = prefersReducedMotion();

const rail = document.getElementById('rail');
const main = document.getElementById('main');
const nav = document.createElement('nav');
nav.className = 'poc-nav';
nav.innerHTML = `
  <span class="poc-pill" id="pocPill" aria-hidden="true"></span>
  <div class="poc-label">工作空间</div>
  ${NAV.map(item => `
    <a class="poc-item ${item.id === pageId ? 'active' : ''}" href="${item.href}"
       data-nav-id="${item.id}" data-nav-a="${item.a}" data-nav-b="${item.b}"
       data-idle-icon="${item.icon}" data-active-icon="${item.active}"
       ${item.id === pageId ? 'aria-current="page"' : ''} aria-label="${item.label}">
      <span class="ni">${morphMarkup(item.id === pageId ? item.active : item.icon, { size: 18, spring: 'snappy', sw: 1.9 })}</span>
      <span class="nx">${item.label}</span>
    </a>`).join('')}`;

rail.innerHTML = `
  <div class="poc-brand"><span class="mark">R0</span><div class="brand-text"><b>RE.0</b><span>LIQUID NAV POC</span></div></div>
  ${nav.outerHTML}
  <div class="poc-foot">PoC · 真几何桥 + 双弹簧 + 液体幕</div>`;
document.getElementById('topbarTitle').textContent = current.title;

hydrateMorphIcons(rail);
const activeItem = rail.querySelector('.poc-item.active');
const pill = document.getElementById('pocPill');
const liquid = new LiquidNav({ rail, main, nav: document.querySelector('.poc-nav'), pill, reduced });
liquid.mount();
liquid.setActive(activeItem, { instant: true });
window.__pocLiquid = liquid;   // PoC 测试钩子：驱动桥弹簧，不触发导航

// 首帧后收缩圆幕；无 sessionStorage 状态时为空操作
requestAnimationFrame(() => requestAnimationFrame(() => playEnter({ activeItem })));

let navTimer = 0;
let leaving = false;

function activate(next) {
  if (!next) return;
  const prev = rail.querySelector('.poc-item.active');
  if (prev === next) return;
  if (prev) {
    prev.classList.remove('active');
    prev.removeAttribute('aria-current');
    const slot = prev.querySelector('.mico');
    if (slot) morphTo(slot, prev.dataset.idleIcon);
  }
  next.classList.add('active');
  next.setAttribute('aria-current', 'page');
  const slot = next.querySelector('.mico');
  if (slot) morphTo(slot, next.dataset.activeIcon);
  liquid.setActive(next);
  return true;
}

document.addEventListener('click', e => {
  const a = e.target.closest('.poc-item[href]');
  if (!a) return;
  e.preventDefault();
  if (a.dataset.navId === pageId) return;
  activate(a);
  const delay = startLeave({
    origin: a,
    to: a.dataset.navId,
    a: a.dataset.navA,
    b: a.dataset.navB,
  });
  leaving = true;
  document.documentElement.dataset.liquidLeaving = '1';
  clearTimeout(navTimer);
  navTimer = setTimeout(() => { location.href = a.href; }, delay);
});

window.addEventListener('resize', () => liquid.refresh({ instant: true }), { passive: true });
document.querySelector('.poc-nav')?.addEventListener('scroll', () => liquid.refresh({ instant: true }), { passive: true });

window.addEventListener('pageshow', event => {
  if (event.persisted) resetTransition();
  leaving = false;
  clearTimeout(navTimer);
  const target = rail.querySelector(`.poc-item[data-nav-id="${pageId}"]`);
  if (target) {
    rail.querySelectorAll('.poc-item').forEach(item => {
      const on = item === target;
      item.classList.toggle('active', on);
      if (on) item.setAttribute('aria-current', 'page'); else item.removeAttribute('aria-current');
    });
    liquid.setActive(target, { instant: true });
  }
});

document.addEventListener('visibilitychange', () => {
  if (document.hidden && liquid.raf) {
    cancelAnimationFrame(liquid.raf);
    liquid.raf = 0;
    liquid.svg.dataset.state = 'idle';
  }
});
