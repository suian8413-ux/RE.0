/* RE.0 V5 · 液态导航运动控制器（RE0-V5-LIQUID-NAV-TRANSITION-001）
 *
 * 桥几何来自 fluidkit 的 Metaball / Bezier Bridge 实现
 * （MIT © Yousef Hindy；研读记录见 docs/ui/liquid_nav/GITHUB_RESEARCH_REPORT.md）。
 * 在 RE.0 中只保留纯几何函数，配合自制的双弹簧（source / target）驱动：
 *   - source 弹簧跟随导航选中项，负责黏连根部；
 *   - target 弹簧跟随内容区接入点，滞后产生拉伸、回弹与腰身收窄；
 *   - 桥路径每帧由圆 + 贝塞尔桥重新计算，不使用 SVG goo filter，
 *     因此边缘保持锐利，也不会把文字/按钮一起模糊。
 *
 * 性能约束：
 *   - 只在动画期间 requestAnimationFrame，弹簧稳定后立即停帧；
 *   - 滚动、缩放、页面隐藏时只做一次瞬时刷新，不持续渲染；
 *   - 不使用 drop-shadow / blur 处理整条桥，避免逐帧重绘开销。
 */

const fmt = n => Math.round(n * 100) / 100;
const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
const angleBetween = (a, b) => Math.atan2(b.y - a.y, b.x - a.x);
const vecAt = (c, ang, r) => ({ x: c.x + Math.cos(ang) * r, y: c.y + Math.sin(ang) * r });

function circlePath(c, r) {
  if (r <= 0.5) return '';
  return `M ${fmt(c.x + r)} ${fmt(c.y)} A ${fmt(r)} ${fmt(r)} 0 1 0 ${fmt(c.x - r)} ${fmt(c.y)} A ${fmt(r)} ${fmt(r)} 0 1 0 ${fmt(c.x + r)} ${fmt(c.y)} Z `;
}

function bridgePath(c1, r1, c2, r2, waist, handle = 2.1, reach = 1.6) {
  if (r1 <= 0.5 || r2 <= 0.5) return '';
  const d = dist(c1, c2);
  if (d > (r1 + r2) * reach || d <= Math.abs(r1 - r2) + 0.5) return '';
  let u1 = 0, u2 = 0;
  if (d < r1 + r2) {
    u1 = Math.acos((r1 * r1 + d * d - r2 * r2) / (2 * r1 * d));
    u2 = Math.acos((r2 * r2 + d * d - r1 * r1) / (2 * r2 * d));
  }
  const ang = angleBetween(c1, c2);
  const maxSpread = Math.acos((r1 - r2) / d);
  const a1 = ang + u1 + (maxSpread - u1) * waist;
  const a2 = ang - u1 - (maxSpread - u1) * waist;
  const a3 = ang + Math.PI - u2 - (Math.PI - u2 - maxSpread) * waist;
  const a4 = ang - Math.PI + u2 + (Math.PI - u2 - maxSpread) * waist;
  const p1 = vecAt(c1, a1, r1), p2 = vecAt(c1, a2, r1);
  const p3 = vecAt(c2, a3, r2), p4 = vecAt(c2, a4, r2);
  const totalR = r1 + r2;
  const d2 = Math.min(waist * handle, dist(p1, p3) / totalR) * Math.min(1, (d * 2) / totalR);
  const hr1 = r1 * d2, hr2 = r2 * d2;
  const h1 = vecAt(p1, a1 - Math.PI / 2, hr1);
  const h2 = vecAt(p2, a2 + Math.PI / 2, hr1);
  const h3 = vecAt(p3, a3 + Math.PI / 2, hr2);
  const h4 = vecAt(p4, a4 - Math.PI / 2, hr2);
  return `M ${fmt(p1.x)} ${fmt(p1.y)} C ${fmt(h1.x)} ${fmt(h1.y)} ${fmt(h3.x)} ${fmt(h3.y)} ${fmt(p3.x)} ${fmt(p3.y)} L ${fmt(p4.x)} ${fmt(p4.y)} C ${fmt(h4.x)} ${fmt(h4.y)} ${fmt(h2.x)} ${fmt(h2.y)} ${fmt(p2.x)} ${fmt(p2.y)} Z `;
}

class Spring {
  constructor(value, stiffness, damping) {
    this.value = value;
    this.target = value;
    this.velocity = 0;
    this.k = stiffness;
    this.d = damping;
  }
  step(dt) {
    const a = (this.target - this.value) * this.k - this.velocity * this.d;
    this.velocity += a * dt;
    this.value += this.velocity * dt;
  }
  get settled() {
    return Math.abs(this.velocity) < 0.08 && Math.abs(this.target - this.value) < 0.12;
  }
}

export class LiquidNav {
  constructor({ rail, main, nav, pill, reduced = false }) {
    this.rail = rail;
    this.main = main;
    this.nav = nav;
    this.pill = pill;
    this.reduced = reduced;
    this.active = null;
    this.source = null;
    this.target = null;
    this.raf = 0;
    this.last = 0;
    this.svg = null;
    this.capsule = null;
    this.path = null;
    this.rim = null;
    this.spec = null;
    this.grad = null;
  }

  mount() {
    if (this.svg) return;
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.classList.add('lf-svg');
    svg.setAttribute('aria-hidden', 'true');
    svg.innerHTML = `
      <defs>
        <linearGradient id="lfGrad" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="100" y2="0">
          <stop offset="0" stop-color="#0b7d69" stop-opacity=".98"/>
          <stop offset=".72" stop-color="#1f6fb8" stop-opacity=".82"/>
          <stop offset="1" stop-color="#1f6fb8" stop-opacity=".48"/>
        </linearGradient>
        <radialGradient id="lfPool">
          <stop offset="0" stop-color="rgba(255,255,255,.55)"/>
          <stop offset=".55" stop-color="rgba(255,255,255,.16)"/>
          <stop offset="1" stop-color="rgba(255,255,255,0)"/>
        </radialGradient>
        <linearGradient id="lfRim" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="100" y2="0">
          <stop offset="0" stop-color="rgba(255,255,255,.1)"/>
          <stop offset=".45" stop-color="rgba(255,255,255,.9)"/>
          <stop offset="1" stop-color="rgba(255,255,255,.2)"/>
        </linearGradient>
      </defs>
      <circle class="lf-pool" fill="url(#lfPool)" opacity=".55"></circle>
      <path class="lf-bridge"></path>
      <path class="lf-rim" stroke="url(#lfRim)"></path>
      <path class="lf-specular"></path>`;
    document.body.appendChild(svg);
    this.svg = svg;
    this.path = svg.querySelector('.lf-bridge');
    this.rim = svg.querySelector('.lf-rim');
    this.spec = svg.querySelector('.lf-specular');
    this.pool = svg.querySelector('.lf-pool');
    this.grad = svg.querySelector('#lfGrad');

    const cap = document.createElement('div');
    cap.className = 'lf-glass';
    cap.setAttribute('aria-hidden', 'true');
    document.body.appendChild(cap);
    this.capsule = cap;

    this.measure();
    this.render();
  }

  measure() {
    this.railRect = this.rail.getBoundingClientRect();
    this.mainRect = this.main.getBoundingClientRect();
    this.navRect = this.nav.getBoundingClientRect();
  }

  itemCenter(item) {
    const r = item.getBoundingClientRect();
    return { x: r.left + r.width / 2, y: r.top + r.height / 2, top: r.top, height: r.height };
  }

  setActive(item, { instant = false } = {}) {
    if (!item) return;
    this.mount();
    this.measure();
    this.active = item;
    const c = this.itemCenter(item);
    const a = item.dataset.navA || '#0b7d69';
    const b = item.dataset.navB || '#1f6fb8';
    const stops = this.grad.querySelectorAll('stop');
    stops[0].setAttribute('stop-color', a);
    stops[1].setAttribute('stop-color', b);
    this.pill.style.setProperty('--nav-a', a);
    this.pill.style.setProperty('--nav-b', b);

    if (instant || this.reduced || !this.source) {
      this.source = new Spring(c.y, 260, 26);
      this.target = new Spring(c.y, 120, 18);
      this.render();
      this.svg.dataset.state = 'idle';
      return;
    }
    this.source.target = c.y;
    this.target.target = c.y;
    this.start();
  }

  refresh({ instant = true } = {}) {
    if (!this.active) return;
    this.measure();
    const c = this.itemCenter(this.active);
    if (instant) {
      if (!this.source) return;
      this.source.value = this.source.target = c.y;
      this.source.velocity = 0;
      this.target.value = this.target.target = c.y;
      this.target.velocity = 0;
      this.render();
    } else {
      this.source.target = c.y;
      this.target.target = c.y;
      this.start();
    }
  }

  start() {
    if (this.raf || this.reduced) return;
    this.last = performance.now();
    const loop = now => {
      const dt = Math.min(32, now - this.last) / 1000;
      this.last = now;
      this.step(dt);
      if (this.source.settled && this.target.settled) {
        this.source.value = this.source.target;
        this.target.value = this.target.target;
        this.source.velocity = this.target.velocity = 0;
        this.render();
        this.raf = 0;
        this.svg.dataset.state = 'idle';
        return;
      }
      this.render();
      this.raf = requestAnimationFrame(loop);
    };
    this.svg.dataset.state = 'moving';
    this.raf = requestAnimationFrame(loop);
  }

  step(dt) {
    const sub = 2;
    for (let i = 0; i < sub; i++) {
      this.source.step(dt / sub);
      this.target.step(dt / sub);
    }
  }

  render() {
    if (!this.source || !this.active) return;
    const mobile = this.railRect.width < 120;
    const c1 = { x: this.railRect.right - 8, y: this.source.value };
    const c2 = { x: this.mainRect.left + (mobile ? 4 : 14), y: this.target.value };
    const dy = Math.abs(c1.y - c2.y);
    const stretch = Math.min(1, dy / 220);
    const waist = 0.64 - stretch * 0.28;
    const r1 = (mobile ? 11 : 18) * (1 + Math.min(.18, Math.abs(this.source.velocity) * 0.0009));
    const r2 = (mobile ? 10 : 20) * (1 + Math.min(.16, Math.abs(this.target.velocity) * 0.0007));
    const d = circlePath(c1, r1) + bridgePath(c1, r1, c2, r2, waist) + circlePath(c2, r2);
    if (this.pool) {
      this.pool.setAttribute('cx', String(c2.x));
      this.pool.setAttribute('cy', String(c2.y));
      this.pool.setAttribute('r', String(mobile ? 18 : 30));
    }
    this.path.setAttribute('d', d);
    this.rim.setAttribute('d', d);
    this.spec.setAttribute('d', bridgePath(c1, r1 * .92, c2, r2 * .92, waist * .85));
    this.grad.setAttribute('x1', String(c1.x));
    this.grad.setAttribute('x2', String(c2.x));
    this.grad.setAttribute('y1', String(c1.y));
    this.grad.setAttribute('y2', String(c2.y));

    const itemRect = this.active.getBoundingClientRect();
    const visible = itemRect.bottom > this.railRect.top + 6 && itemRect.top < this.railRect.bottom - 6;
    this.svg.style.opacity = visible ? '1' : '0';
    this.capsule.style.opacity = visible ? '1' : '0';
    this.capsule.style.transform = `translate3d(${c1.x}px, ${c1.y}px, 0) scale(${1 - Math.min(.12, Math.abs(this.source.velocity) * 0.0006)}, ${1 + Math.min(.22, Math.abs(this.source.velocity) * 0.001)})`;

    const pillH = this.pill.offsetHeight || 46;
    const pillY = this.source.value - this.navRect.top + this.nav.scrollTop - pillH / 2;
    this.pill.style.setProperty('--pill-y', `${Math.round(pillY * 100) / 100}px`);
  }

  /** 页面隐藏时停帧，避免后台持续渲染；恢复时由 refresh({ instant: true }) 对齐。 */
  pause() {
    if (this.raf) cancelAnimationFrame(this.raf);
    this.raf = 0;
    if (this.svg) this.svg.dataset.state = 'idle';
  }

  destroy() {
    this.pause();
    this.svg?.remove();
    this.capsule?.remove();
    this.svg = null;
    this.capsule = null;
  }
}
