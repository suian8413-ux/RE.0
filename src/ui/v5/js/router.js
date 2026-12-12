/* RE.0 V5 · 客户端路由（RE0-V5-FRONTEND-PERFORMANCE-ARCHITECTURE-001）
 *
 * 模式：fetch-提取-执行（HTML-over-the-wire）。
 *   1. 拦截 /v5/pages/*.html 的站内点击，fetch 目标文档（本地 1–5ms）；
 *   2. DOMParser 提取 <main> 内容与内联 module 脚本；
 *   3. 离场清理（__re0PageCleanups：viewport.dispose / SSE close / 轮询停止 / agent.dispose）；
 *   4. 替换 #main 内容并重建脚本元素（内联 module 重新 append 会重新执行）；
 *   5. 页面脚本里的 mountShell() 在宿主模式下自动降级为路由更新（shell.js 处理）；
 *   6. history.pushState / popstate 同管道；刷新与直接打开旧 URL 仍是完整文档。
 *
 * 回退：非 /v5/pages 路径、fetch 失败、非同源、修饰键/新标签点击 → 浏览器原生行为。
 */

const CONTENT_CACHE_MAX = 8;

const state = {
  started: false,
  current: { path: '', search: '' },
  cache: new Map(),   // path+search -> { mainHTML, scripts[] }（LRU，上限 CONTENT_CACHE_MAX）
  busy: false,
  seq: 0,
};

// 深链别名：旧 URL 在 SPA 内的归并（工作空间整合）。
// redirect: 导航后立即 replaceState 到目标路径（保持一次历史记录）。
const ALIASES = {
  '/v5/pages/agent.html': { to: '/v5/pages/character.html', params: { view: 'agent' } },
};

function keyOf(path, search) { return path + (search || ''); }

function normalize(url) {
  return { path: url.pathname, search: url.search };
}

function aliasOf(path) { return ALIASES[path] || null; }

/** 提取文档内容：main 内层 HTML + 内联 module 脚本文本。 */
async function extract(doc) {
  const main = doc.querySelector('main');
  const frag = doc.createElement('div');
  if (main) {
    frag.innerHTML = main.innerHTML;
    // 宿主已承担外壳；页面 main 里不应再出现外壳容器（旧文档安全带）。
    frag.querySelectorAll('#rail, #topbar, .fusion-topmask, #charWidget, #liquidVeil')
      .forEach(el => el.remove());
  }
  const scripts = [...doc.querySelectorAll('script[type="module"]:not([src])')]
    .map(s => s.textContent)
    .filter(t => t && t.trim());
  // 外链 module：浏览器模块表按 URL 去重，重新 append 不会重新执行；
  // 取回源码以内联模块注入，保证每次导航页面逻辑都重新运行。
  const srcs = [...doc.querySelectorAll('script[type="module"][src]')].map(s => s.getAttribute('src'));
  for (const src of srcs) {
    try {
      const res = await fetch(new URL(src, location.href), { credentials: 'same-origin' });
      if (res.ok) {
        const code = await res.text();
        if (code.trim()) scripts.push(code);
      }
    } catch { /* 单个模块取回失败不阻断整页 */ }
  }
  return { mainHTML: frag.innerHTML, scripts };
}

async function loadContent(path, search) {
  const key = keyOf(path, search);
  const hit = state.cache.get(key);
  if (hit) { state.cache.delete(key); state.cache.set(key, hit); return hit; }
  const res = await fetch(path + (search || ''), { credentials: 'same-origin' });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const html = await res.text();
  const doc = new DOMParser().parseFromString(html, 'text/html');
  const content = await extract(doc);
  state.cache.set(key, content);
  if (state.cache.size > CONTENT_CACHE_MAX) {
    state.cache.delete(state.cache.keys().next().value);
  }
  return content;
}

async function runCleanups() {
  const g = window;
  const fns = [...(g.__re0PageCleanups || [])];
  g.__re0PageCleanups = [];
  const single = g.__re0PageCleanup;
  g.__re0PageCleanup = null;
  if (typeof single === 'function') fns.push(single);
  for (const fn of fns) {
    try { await fn(); } catch (e) { console.warn('[router] cleanup 异常', e); }
  }
}

function mountScripts(container, scripts) {
  for (const code of scripts) {
    const el = document.createElement('script');
    el.type = 'module';
    el.textContent = code;
    container.appendChild(el);
  }
}

/**
 * 工作空间页面专用：把另一页面的内容模块嵌入本页容器（不改路由、不写历史）。
 * 被嵌入页面的脚本正常执行（其中的 mountShell 在宿主模式下只更新路由态），
 * 其注册的清理函数由返回的 disembed() 精确回收（不含宿主自身的注册项）。
 */
export async function embedPageContent(rawUrl, container) {
  const url = new URL(rawUrl, location.href);
  const content = await loadContent(url.pathname, url.search);
  const list = (window.__re0PageCleanups = window.__re0PageCleanups || []);
  const startIdx = list.length;
  container.innerHTML = content.mainHTML;
  mountScripts(container, content.scripts);
  return function disembed() {
    const fns = list.splice(startIdx);
    for (const fn of fns) {
      try { fn(); } catch (e) { console.warn('[router] disembed cleanup 异常', e); }
    }
    container.innerHTML = '';
  };
}

/**
 * 路由导航主流程。veil 参数由 shell 注入（转场反馈与内容获取并行）。
 */
export async function navigate(rawUrl, { push = true, veil = null } = {}) {
  let url;
  try { url = new URL(rawUrl, location.href); } catch { return false; }
  if (url.origin !== location.origin) return false;
  const { path, search } = normalize(url);
  if (path === state.current.path && search === state.current.search) return false;
  if (!/^\/v5\/pages\/[a-z0-9_]+\.html$/.test(path)) return false;   // 非业务页走原生

  const alias = aliasOf(path);
  const seq = ++state.seq;
  state.busy = true;
  try {
    const targetPath = alias ? alias.to : path;
    const targetSearch = alias
      ? '?' + new URLSearchParams({ ...Object.fromEntries(new URLSearchParams(search)), ...alias.params }).toString()
      : search;

    // 流畅度专项：内容请求与离场清理并行（原为串行等待清理后才开始 fetch）。
    // 清理仍严格先于 DOM 替换执行，语义不变；只吃掉清理时间这一段临界路径。
    const contentPromise = loadContent(targetPath, targetSearch);
    void contentPromise.catch(() => { });   // 导航被取消时避免未处理拒绝
    await runCleanups();
    if (seq !== state.seq) return true;

    // 圆幕是纯装饰：只启动、不等待。换页临界路径（fetch+extract+swap）
    // 不依赖任何 setTimeout——未聚焦窗口的定时器节流（实测可达 ~900ms）
    // 不再影响导航速度，内容就绪即换。
    if (veil) { try { veil.leave(); } catch { /* 装饰失败不阻断 */ } }
    const content = await contentPromise;
    if (seq !== state.seq) return true;

    // 内容容器：V5 外壳结构为 .main > main.page（无 id）。
    const mainEl = document.querySelector('.main > main');
    if (!mainEl) return false;
    mainEl.innerHTML = content.mainHTML;
    mountScripts(mainEl, content.scripts);

    state.current = { path: targetPath, search: targetSearch };
    const finalUrl = targetPath + (targetSearch || '');
    if (push) {
      history.pushState({ re0Route: true }, '', finalUrl);
    } else {
      history.replaceState({ re0Route: true }, '', finalUrl);
    }
    // alias 归并（如 agent → character?view=agent）不新增历史项
    if (alias && push) history.replaceState({ re0Route: true }, '', finalUrl);

    // RE0-GLOBAL-ASSISTANT-001：页面脚本已重建完毕的广播点——全局常驻组件
    // （助手/语音播放器等外壳级模块）在此重申所有权或注入页面上下文。
    try { window.dispatchEvent(new CustomEvent('re0:page-mounted', { detail: { path: targetPath, search: targetSearch } })); } catch { /* 无观察者不阻断 */ }

    // 程序化回顶不应触发滚动期合成降级（那会带来一次全站样式失效）。
    window.__re0ProgrammaticScroll = true;
    window.scrollTo(0, 0);
    requestAnimationFrame(() => { window.__re0ProgrammaticScroll = false; });
    if (veil) veil.enter();
    return true;
  } catch (e) {
    console.warn('[router] 导航失败，回退整页加载', e);
    location.href = path + (search || '');   // 优雅降级：MPA 行为
    return false;
  } finally {
    if (seq === state.seq) state.busy = false;
  }
}

/** 站内链接点击判定（shell 的点击拦截器改为调用此函数）。 */
export function shouldHandleClick(a) {
  if (!a || a.target || a.hasAttribute('download')) return false;
  const href = a.getAttribute('href') || '';
  if (!href || href.startsWith('#')) return false;
  let url;
  try { url = new URL(a.href, location.href); } catch { return false; }
  if (!/^https?:$/.test(url.protocol) || url.origin !== location.origin) return false;
  if (url.pathname === location.pathname && url.search === location.search) return false;
  if (/\.(stl|glb|obj|ply|zip|png|jpe?g|svg|json|pdf|csv)$/i.test(url.pathname)) return false;
  return /^\/v5\/pages\/[a-z0-9_]+\.html$/.test(url.pathname);
}

export function currentRoute() { return { ...state.current }; }

/** 由 boot 页调用：以当前文档作为首个路由状态。 */
export function start() {
  if (state.started) return;
  state.started = true;
  state.current = normalize(location);
  window.addEventListener('popstate', () => {
    // 浏览器前进/后退：走同一 SPA 管道（push=false 不再改历史）。
    // 外壳在 popstate 中先启动转场圆幕并把 veilApi 挂在这里，避免后退时
    // 内容瞬间跳变而没有任何连续反馈。
    let veil = null;
    try {
      if (typeof window.__re0PopVeil === 'function') veil = window.__re0PopVeil();
    } catch { /* 外壳尚未就绪时按无转场处理 */ }
    navigate(location.href, { push: false, veil });
  });
}

// 部署验证标记（验收脚本只读；排查陈旧缓存混搭用）。
window.__re0RouterVersion = 'perf1-v3';
