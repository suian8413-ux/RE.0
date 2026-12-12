/* RE.0 V5 · 导航选中指示器（RE0-V5-SEPARATE-SHELL-004）
 *
 * 当前设计：导航栏与主内容区是两块彼此独立、边界清晰的玻璃卡片，
 *          中间保留真实间隙，不再有任何跨区连接图形。
 *
 * 本模块只负责一件事：把选中胶囊（.fusion-pill）弹性滑动到当前导航项。
 * 所有运动都发生在 .rail-nav 内部，不读取 .main 的几何、不向 body 追加图层。
 *
 * 历史变更（均已移除，勿再恢复）：
 *   - 早期「两个圆 + 收腰贝塞尔桥」的 Metaball 连接（视觉上呈哑铃）；
 *   - 随后的连续液态玻璃膜：SVG feGaussianBlur 融合带、水平 alpha 遮罩、
 *     backdrop-filter 折射层 .lf-refraction、玻璃雾 .lf-glass、光晕与高光线。
 *   这些层都跨越 rail 与 main 之间的间隙，会让两块面板看起来被黏在一起。
 *
 * 对外契约不变：mount / setActive / refresh / pause / destroy，
 *   以及 shell.js 挂载的 window.__re0Liquid 只读观察钩子。
 * 历史类名 LiquidNav 作为别名保留，避免外部脚本/验收工具引用失效。
 * 性能：requestAnimationFrame 只在弹簧运动期间运行，稳定即停帧。
 */

const fmt = n => Math.round(n * 100) / 100;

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

export class NavPillController {
  constructor({ rail, main, nav, pill, reduced = false }) {
    this.rail = rail;
    this.main = main;
    this.nav = nav;
    this.pill = pill;
    this.reduced = reduced;
    this.active = null;
    this.y = null;
    this.raf = 0;
    this.last = 0;
    this.mounted = false;
  }

  /**
   * 不再创建任何跨区图层。保留 mount() 作为生命周期入口，并顺手清理
   * 历史版本可能残留的 DOM（浏览器 bfcache / 热更新 / 旧缓存脚本）。
   */
  mount() {
    document.querySelectorAll('.lf-svg, .lf-refraction, .lf-glass').forEach(el => el.remove());
    this.mounted = true;
    this.measure();
  }

  measure() {
    this.navRect = this.nav.getBoundingClientRect();
    // 胶囊高度只在窗口尺寸变化时改变；缓存后避免弹簧每帧读 offsetHeight
    // （在点击处理器里，这会与 getBoundingClientRect 一起触发同步布局）。
    this.pillH = this.pill.offsetHeight || 46;
  }

  itemCenter(item) {
    const r = item.getBoundingClientRect();
    return { y: r.top + r.height / 2 };
  }

  setActive(item, { instant = false } = {}) {
    if (!item) return;
    // 点击路径上不再 measure()：滚动/缩放/分组切换已有 refresh() 负责重测。
    // 这里省下的一次全文档同步布局，直接决定点击反馈能否当帧开始。
    if (!this.mounted) this.mount();
    this.active = item;
    const c = this.itemCenter(item);
    // 选中胶囊自身着色；paintNav() 另把同一组色同步到根变量供其它装饰使用。
    this.pill.style.setProperty('--fusion-a', item.dataset.navA || '#0b7d69');
    this.pill.style.setProperty('--fusion-b', item.dataset.navB || '#1f6fb8');

    if (instant || this.reduced || !this.y) {
      this.y = new Spring(c.y, 240, 24);
      this.render();
      return;
    }
    this.y.target = c.y;
    this.start();
  }

  refresh({ instant = true } = {}) {
    if (!this.active) return;
    this.measure();
    const c = this.itemCenter(this.active);
    if (!this.y) { this.y = new Spring(c.y, 240, 24); this.render(); return; }
    if (instant) {
      this.y.value = this.y.target = c.y;
      this.y.velocity = 0;
      this.pause();
      this.render();
    } else {
      this.y.target = c.y;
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
      if (this.y.settled) {
        this.y.value = this.y.target;
        this.y.velocity = 0;
        this.render();
        this.raf = 0;
        return;
      }
      this.render();
      this.raf = requestAnimationFrame(loop);
    };
    this.raf = requestAnimationFrame(loop);
  }

  step(dt) {
    const sub = 2;
    for (let i = 0; i < sub; i++) this.y.step(dt / sub);
  }

  render() {
    if (!this.y || !this.active || !this.navRect) return;
    const pillH = this.pillH || this.pill.offsetHeight || 46;
    const pillY = this.y.value - this.navRect.top + this.nav.scrollTop - pillH / 2;
    this.pill.style.setProperty('--pill-y', `${fmt(pillY)}px`);
  }

  /** 页面隐藏时停帧；恢复时由 refresh({ instant: true }) 对齐。 */
  pause() {
    if (this.raf) cancelAnimationFrame(this.raf);
    this.raf = 0;
  }

  destroy() {
    this.pause();
    this.active = null;
    this.y = null;
    this.mounted = false;
  }
}

/** 兼容历史 import 名称；新代码请使用 NavPillController。 */
export { NavPillController as LiquidNav };
