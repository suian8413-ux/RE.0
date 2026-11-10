/* RE.0 页面转场预绘制（head 同步脚本，非 module）
 * 目的：在新文档首帧前铺好液体圆幕，避免 MPA 白闪。
 * 只读 sessionStorage，不依赖任何页面模块；失败静默降级为普通跳转。
 */
(function () {
  try {
    var raw = sessionStorage.getItem('re0.nav.transition');
    if (!raw) return;
    var s = JSON.parse(raw);
    if (!s || !s.t || Date.now() - s.t > 8000) { sessionStorage.removeItem('re0.nav.transition'); return; }
    var nav = performance.getEntriesByType && performance.getEntriesByType('navigation')[0];
    if (nav && nav.type === 'reload') { sessionStorage.removeItem('re0.nav.transition'); return; }
    if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      sessionStorage.removeItem('re0.nav.transition');
      return;
    }
    var root = document.documentElement;
    root.classList.add('re0-nav-enter');
    root.dataset.navTransition = 'enter';
    if (s.x != null) root.style.setProperty('--veil-x', s.x + 'px');
    if (s.y != null) root.style.setProperty('--veil-y', s.y + 'px');
    if (s.size != null) root.style.setProperty('--veil-size', s.size + 'px');
    if (s.a) root.style.setProperty('--veil-a', s.a);
    if (s.b) root.style.setProperty('--veil-b', s.b);
  } catch (e) { /* 无痕模式/存储不可用：普通跳转 */ }
})();
