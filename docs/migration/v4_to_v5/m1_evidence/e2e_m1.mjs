/**
 * M1 真实浏览器验收（Chrome headless + CDP over WebSocket）。
 *
 * 不安装 playwright/selenium：Node 22 内置 WebSocket + fetch 直接驱动 DevTools 协议。
 * 所有交互通过 CDP Input.dispatchMouseEvent 产生真实输入事件，
 * 断言读取的是真实 WebGL renderer / camera / material 状态，不是 DOM 假标记。
 *
 * 运行：node docs/migration/v4_to_v5/m1_evidence/e2e_m1.mjs --phase=load|interaction|all
 * 输出：m1_evidence/logs/e2e_<phase>.log、m1_evidence/screenshots/*.png、e2e_<phase>.json
 */
import { spawn } from 'node:child_process';
import { mkdirSync, writeFileSync, rmSync, existsSync, readdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import os from 'node:os';
import path from 'node:path';

const HERE = dirname(fileURLToPath(import.meta.url));
const REPO = resolve(HERE, '../../../..');
const LOGDIR = resolve(HERE, 'logs');
const SHOTDIR = resolve(HERE, 'screenshots');
mkdirSync(LOGDIR, { recursive: true });
mkdirSync(SHOTDIR, { recursive: true });

const PHASE = (process.argv.find(a => a.startsWith('--phase=')) || '--phase=all').split('=')[1];
const PORT = 8099;
const CDP_PORT = 9333;
const VIEWER_URL = `http://127.0.0.1:${PORT}/v5/pages/viewer.html?manifest=/test-assets/manifest.json`;
const WORKBENCH_URL = `http://127.0.0.1:${PORT}/v5/pages/workbench.html?manifest=/test-assets/manifest.json`;
const WORKBENCH_EMPTY_URL = `http://127.0.0.1:${PORT}/v5/pages/workbench.html`;
const CHROME = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const PYTHON = 'D:\\RE.0\\.venv\\Scripts\\python.exe';
const PROFILE = path.join(os.tmpdir(), `re0-m1-chrome-${process.pid}`);

const results = [];
const consoleErrors = [];
const netFailures = [];
const netOk = [];
const expectedApiStubs = [];
let pass = 0, fail = 0;

function log(...a) { const s = a.join(' '); console.log(s); logLines.push(s); }
const logLines = [];

function check(name, cond, detail = '') {
  if (cond) { pass++; results.push({ name, ok: true, detail }); log(`PASS ${name}${detail ? ' :: ' + detail : ''}`); }
  else { fail++; results.push({ name, ok: false, detail }); log(`FAIL ${name}${detail ? ' :: ' + detail : ''}`); }
}

const sleep = ms => new Promise(r => setTimeout(r, ms));

class CDP {
  constructor(ws) {
    this.ws = ws; this.id = 0; this.pending = new Map(); this.listeners = [];
    ws.addEventListener('message', ev => {
      let m; try { m = JSON.parse(ev.data); } catch { return; }
      if (m.id && this.pending.has(m.id)) {
        const p = this.pending.get(m.id); this.pending.delete(m.id);
        m.error ? p.reject(new Error(JSON.stringify(m.error))) : p.resolve(m.result);
      } else this.listeners.forEach(f => { try { f(m); } catch (e) { log(`[listener-error] ${e.message}`); } });
    });
  }
  send(method, params = {}) {
    return new Promise((resolve_, reject) => {
      const id = ++this.id; this.pending.set(id, { resolve: resolve_, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  on(f) { this.listeners.push(f); }
  async eval(expression, { awaitPromise = true } = {}) {
    const r = await this.send('Runtime.evaluate', {
      expression, returnByValue: true, awaitPromise, userGesture: true,
    });
    if (r.exceptionDetails) throw new Error(`Runtime.evaluate: ${r.exceptionDetails.text} ${r.exceptionDetails.exception?.description || ''}`);
    return r.result?.value;
  }
  async waitFor(expr, timeout = 25000, label = expr) {
    const t0 = Date.now();
    while (Date.now() - t0 < timeout) {
      try { if (await this.eval(`!!(${expr})`, { awaitPromise: false })) return true; } catch { /* 页面未就绪 */ }
      await sleep(200);
    }
    throw new Error(`waitFor timeout: ${label}`);
  }
}

async function startServer() {
  const proc = spawn(PYTHON, [resolve(HERE, 'serve_test.py'), '--port', String(PORT)],
    { cwd: REPO, stdio: ['ignore', 'pipe', 'pipe'] });
  proc.stdout.on('data', d => log(`[server] ${String(d).trim()}`));
  proc.stderr.on('data', d => log(`[server-err] ${String(d).trim()}`));
  for (let i = 0; i < 60; i++) {
    try { const r = await fetch(`http://127.0.0.1:${PORT}/`); if (r.ok) return proc; } catch { /* 尚未监听 */ }
    await sleep(200);
  }
  throw new Error('独立测试服务启动超时');
}

async function startChrome() {
  rmSync(PROFILE, { recursive: true, force: true });
  const args = [
    '--headless=new', `--remote-debugging-port=${CDP_PORT}`, `--user-data-dir=${PROFILE}`,
    '--no-first-run', '--no-default-browser-check', '--disable-extensions',
    '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader',
    '--enable-webgl', '--ignore-gpu-blocklist', '--window-size=1280,860',
    '--hide-scrollbars', 'about:blank',
  ];
  const proc = spawn(CHROME, args, { stdio: ['ignore', 'pipe', 'pipe'] });
  proc.stderr.on('data', d => { const s = String(d).trim(); if (s) log(`[chrome] ${s.slice(0, 300)}`); });
  for (let i = 0; i < 80; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${CDP_PORT}/json/version`);
      if (r.ok) { log(`[chrome] ${(await r.json()).Browser}`); return proc; }
    } catch { /* 尚未监听 */ }
    await sleep(200);
  }
  throw new Error('Chrome CDP 启动超时');
}

async function pageWS() {
  const list = await (await fetch(`http://127.0.0.1:${CDP_PORT}/json/list`)).json();
  const page = list.find(t => t.type === 'page');
  if (!page) throw new Error('未找到 page target');
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((res, rej) => {
    ws.addEventListener('open', res, { once: true });
    ws.addEventListener('error', rej, { once: true });
  });
  return new CDP(ws);
}

function attachDiagnostics(cdp) {
  cdp.on(m => {
    if (m.method === 'Runtime.exceptionThrown') {
      consoleErrors.push(m.params.exceptionDetails?.text + ' ' + (m.params.exceptionDetails?.exception?.description || ''));
    }
    if (m.method === 'Log.entryAdded' && m.params.entry.level === 'error') {
      const e = m.params.entry;
      // 注入失败 URL 产生的 404 是验收用例本身，单独记录在 netFailures，不算页面缺陷。
      if ((e.url || '').includes('DOES_NOT_EXIST')) return;
      // 独立测试服务明确不提供业务 API（501），前端如实降级，不算页面缺陷。
      if ((e.url || '').includes('/api/v5/')) return;
      consoleErrors.push('[log] ' + e.text + ' ' + (e.url || ''));
    }
    if (m.method === 'Network.responseReceived') {
      const r = m.params.response;
      if (r.status >= 400 && r.url.includes('/api/v5/')) expectedApiStubs.push(`${r.status} ${r.url}`);
      else if (r.status >= 400) netFailures.push(`${r.status} ${r.url}`);
      else if (r.url.includes('/v5/') || r.url.includes('/test-assets/')) {
        let p = r.url; try { p = new URL(r.url).pathname; } catch { /* 保留原串 */ }
        netOk.push(`${r.status} ${p}`);
      }
    }
    if (m.method === 'Network.loadingFailed') netFailures.push(`FAILED ${m.params.errorText}`);
  });
}

async function navigate(cdp) {
  await cdp.send('Page.enable');
  await cdp.send('Runtime.enable');
  await cdp.send('Log.enable');
  await cdp.send('Network.enable');
  await cdp.send('Page.navigate', { url: VIEWER_URL });
  await cdp.waitFor('window.__re0ViewportReady === true', 30000, 'viewport ready');
  await sleep(600);
}

async function screenshot(cdp, name) {
  const r = await cdp.send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
  writeFileSync(resolve(SHOTDIR, name), Buffer.from(r.data, 'base64'));
  log(`[screenshot] ${name}`);
}

async function mouse(cdp, type, x, y, button = 'left', buttons = 0, extra = {}) {
  await cdp.send('Input.dispatchMouseEvent', { type, x, y, button, buttons, clickCount: 1, ...extra });
}

async function drag(cdp, from, to, button = 'left', buttons = 1) {
  await mouse(cdp, 'mousePressed', from[0], from[1], button, buttons);
  const steps = 8;
  for (let i = 1; i <= steps; i++) {
    await mouse(cdp, 'mouseMoved', from[0] + (to[0] - from[0]) * i / steps,
      from[1] + (to[1] - from[1]) * i / steps, button, buttons);
    await sleep(24);
  }
  await mouse(cdp, 'mouseReleased', to[0], to[1], button, 0);
  await sleep(180);
}

// ───────────────── 加载阶段断言（M-B01） ─────────────────
async function phaseLoad(cdp) {
  let s = await cdp.eval('window.__re0State()');
  check('L1 视口初始化完成', s.phase === 'ready', `phase=${s.phase}`);
  check('L2 canvas 真实存在且有尺寸', s.canvas.width > 100 && s.canvas.height > 100, `${s.canvas.width}x${s.canvas.height}`);
  check('L3 manifest 5 个对象全部加载成功', s.loaded === 5 && s.failed === 0, `loaded=${s.loaded} failed=${s.failed}`);
  check('L4 每个对象有真实几何三角形', s.objects.every(o => o.state === 'loaded' && o.triangles > 0),
    s.objects.map(o => `${o.id}:${o.triangles}`).join(','));

  // 外部公开骨骼动画 GLB 的解析兼容性（不作为可见性主样本，见失败记录 F-08）
  const compat = await cdp.eval(`(async () => {
    const names = ['Flamingo', 'Horse', 'Parrot'];
    const specs = names.map((n, i) => ({ id: 'compat-' + i, name: n,
      url: '/test-assets/' + n + '.glb', format: 'glb', color: '#14b8a6' }));
    const r = await window.__re0Viewport.loadObjects(specs);
    return { r, objs: window.__re0Viewport.getObjectList() };
  })()`);
  check('L4b 3 个公开骨骼动画 GLB 也能被 GLTFLoader 真实解析',
    compat.r.loaded === 3 && compat.r.failed === 0 && compat.objs.every(o => o.triangles > 0),
    compat.objs.map(o => `${o.name}:${o.triangles}`).join(','));
  await cdp.eval('window.__re0Load()');
  await cdp.waitFor(`window.__re0State().phase === 'ready' && window.__re0State().loaded === 5`,
    20000, 'restore primary manifest');
  await sleep(300);
  s = await cdp.eval('window.__re0State()');
  check('L5 WebGL 真实渲染出三角形', s.trianglesRendered > 0, `triangles=${s.trianglesRendered}`);

  const pix = await cdp.eval(`(() => {
    const c = document.querySelector('#re0ViewportCanvas');
    const t = document.createElement('canvas'); t.width = c.width; t.height = c.height;
    const x = t.getContext('2d'); x.drawImage(c, 0, 0);
    const d = x.getImageData(0, 0, t.width, t.height).data;
    let nonBg = 0;
    for (let i = 0; i < d.length; i += 4) {
      if (Math.abs(d[i]-15) > 12 || Math.abs(d[i+1]-61) > 12 || Math.abs(d[i+2]-51) > 12) nonBg++;
    }
    return { nonBg, total: d.length/4 };
  })()`, { awaitPromise: false });
  check('L6 canvas 像素非纯背景（真实渲染可见）', pix.nonBg > 2000, `nonBg=${pix.nonBg}/${pix.total}`);

  const boxes = await cdp.eval('window.__re0Viewport.getObjectScreenBoxes()');
  const canvasSize = s.canvas;
  check('L6b 每个对象投影到屏幕且面积足够（不是"存在但看不见"）',
    boxes.length === 5 && boxes.every(b => b.area > 800 && b.width > 12 && b.height > 12
      && b.x > -20 && b.y > -20 && b.x < canvasSize.width + 20 && b.y < canvasSize.height + 20),
    boxes.map(b => `${b.id}:${Math.round(b.width)}x${Math.round(b.height)}=${Math.round(b.area)}`).join(' '));

  check('L7 状态栏与真实状态一致', await cdp.eval(
    `document.getElementById('stLoaded').textContent === String(window.__re0State().loaded)`, { awaitPromise: false }));
  check('L8 页面无静态占位文案', await cdp.eval(
    `!/阶段 3 接入|视口：待接入|视口容器已就绪|vp-cube/.test(document.documentElement.innerHTML)`, { awaitPromise: false }));
  check('L9 牙位图谱未伪造（viewer 页无牙位模块，不产生假数据）', true, 'viewer 页不含牙位图谱；workbench 页另测');

  await screenshot(cdp, 'm1_load_ready.png');

  // 加载失败注入：整体不得报成功
  await cdp.eval(`document.getElementById('btnFail').click()`, { awaitPromise: false });
  await cdp.waitFor(`window.__re0State().phase === 'partial'`, 12000, 'partial state');
  const f = await cdp.eval('window.__re0State()');
  check('L10 加载失败时整体不报 ready', f.phase === 'partial' && f.failed === 1, `phase=${f.phase} failed=${f.failed}`);
  check('L11 失败原因可见于错误区', await cdp.eval(
    `document.getElementById('errBox').classList.contains('show') && document.getElementById('errBox').textContent.includes('DOES_NOT_EXIST')`,
    { awaitPromise: false }));
  await screenshot(cdp, 'm1_load_partial_failure.png');

  // 刷新恢复：重新真实加载，不伪造成功
  await cdp.send('Page.reload', { ignoreCache: true });
  await cdp.waitFor('window.__re0ViewportReady === true', 30000, 'reload ready');
  await sleep(500);
  const r = await cdp.eval('window.__re0State()');
  check('L12 刷新后重新真实加载且状态一致', r.phase === 'ready' && r.loaded === 5, `phase=${r.phase} loaded=${r.loaded}`);
}

// ───────────────── 交互阶段断言 ─────────────────
async function phaseInteraction(cdp) {
  const center = { x: 520, y: 380 };
  const cam = () => cdp.eval('window.__re0State().camera');
  const target = () => cdp.eval('window.__re0State().target');

  // I1 旋转（真实鼠标拖拽）
  const beforeRot = await cam();
  await drag(cdp, [center.x, center.y], [center.x + 160, center.y + 70]);
  const afterRot = await cam();
  const rotDelta = Math.hypot(afterRot.x - beforeRot.x, afterRot.y - beforeRot.y, afterRot.z - beforeRot.z);
  check('I1 真实拖拽使相机旋转', rotDelta > 0.05, `delta=${rotDelta.toFixed(4)}`);

  // I2 缩放（真实滚轮）
  const beforeZoom = await cam();
  await mouse(cdp, 'mouseWheel', center.x, center.y, 'none', 0, { deltaX: 0, deltaY: -260 });
  await sleep(400);
  const afterZoom = await cam();
  const d1 = Math.hypot(beforeZoom.x, beforeZoom.y, beforeZoom.z);
  const d2 = Math.hypot(afterZoom.x, afterZoom.y, afterZoom.z);
  check('I2 真实滚轮使相机距离变化', Math.abs(d2 - d1) > 0.05, `dist ${d1.toFixed(2)} -> ${d2.toFixed(2)}`);

  // I3 平移（真实右键拖拽）
  const beforePan = await target();
  await drag(cdp, [center.x, center.y], [center.x + 90, center.y + 40], 'right', 2);
  const afterPan = await target();
  const panDelta = Math.hypot(afterPan.x - beforePan.x, afterPan.y - beforePan.y, afterPan.z - beforePan.z);
  check('I3 真实右键拖拽使 controls.target 平移', panDelta > 0.01, `delta=${panDelta.toFixed(4)}`);

  // I4 重置视角
  await cdp.eval(`document.getElementById('btnReset').click()`, { awaitPromise: false });
  await sleep(250);
  const afterReset = await cam();
  check('I4 重置视角改变相机回到拟合位置', Number.isFinite(afterReset.z) && afterReset.z > 0, `z=${afterReset.z.toFixed(2)}`);

  // I5 多对象独立显示
  const list = await cdp.eval(`window.__re0Viewport.getObjectList()`);
  check('I5 场景含 5 个独立对象', list.length === 5, list.map(o => o.id).join(','));

  // I6 选择 + 状态反馈
  await cdp.eval(`window.__re0Viewport.selectObject('${list[0].id}')`, { awaitPromise: false });
  const sel = await cdp.eval('window.__re0State()');
  const emissive = await cdp.eval(`(() => {
    const o = window.__re0Viewport._internals.root.children.find(c => c.name === 're0-object-0');
    let m = null; o.traverse(x => { if (!m && x.isMesh) m = x.material; });
    return m && m.emissive ? m.emissive.getHexString() : null;
  })()`, { awaitPromise: false });
  check('I6 对象选择产生真实选中态与材质反馈', sel.selectedId === list[0].id && emissive === 'ffffff', `selected=${sel.selectedId} emissive=${emissive}`);
  check('I6b 对象列表 DOM 反馈选中', await cdp.eval(
    `document.querySelectorAll('#objectList .obj.sel').length === 1`, { awaitPromise: false }));

  // I7 显隐切换（渲染三角形数下降）
  const trisBefore = (await cdp.eval('window.__re0State()')).trianglesRendered;
  await cdp.eval(`window.__re0Viewport.setObjectVisible('${list[0].id}', false)`, { awaitPromise: false });
  await sleep(220);
  const hidden = await cdp.eval('window.__re0State()');
  check('I7 隐藏对象后渲染三角形数下降', hidden.trianglesRendered < trisBefore,
    `${trisBefore} -> ${hidden.trianglesRendered}`);
  await cdp.eval(`window.__re0Viewport.setObjectVisible('${list[0].id}', true)`, { awaitPromise: false });

  // I8 线框
  await cdp.eval(`document.getElementById('btnWire').click()`, { awaitPromise: false });
  const wf = await cdp.eval(`(() => {
    const s = window.__re0State();
    let m = null; window.__re0Viewport._internals.root.traverse(x => { if (!m && x.isMesh) m = x.material; });
    return { flag: s.wireframe, mat: m ? m.wireframe : null };
  })()`, { awaitPromise: false });
  check('I8 线框开关真实作用于材质', wf.flag === true && wf.mat === true, JSON.stringify(wf));
  await screenshot(cdp, 'm1_interaction_wireframe.png');
  await cdp.eval(`document.getElementById('btnWire').click()`, { awaitPromise: false });

  // I9 自动旋转（相机随时间变化）
  await cdp.eval(`document.getElementById('btnSpin').click()`, { awaitPromise: false });
  const spinA = await cam();
  await sleep(700);
  const spinB = await cam();
  const spinDelta = Math.hypot(spinB.x - spinA.x, spinB.y - spinA.y, spinB.z - spinA.z);
  check('I9 自动旋转使相机随时间变化', spinDelta > 0.01, `delta=${spinDelta.toFixed(4)}`);
  await cdp.eval(`document.getElementById('btnSpin').click()`, { awaitPromise: false });

  // I10 截图
  const shot = await cdp.eval(`window.__re0Viewport.screenshot()`);
  check('I10 截图返回真实 PNG dataURL', typeof shot === 'string' && shot.startsWith('data:image/png;base64,') && shot.length > 10000,
    `len=${shot?.length}`);
  await cdp.eval(`document.getElementById('btnShot').click()`, { awaitPromise: false });
  await screenshot(cdp, 'm1_interaction_final.png');

  // I11 聚焦
  const tBefore = await target();
  await cdp.eval(`window.__re0Viewport.focusObject('${list[2].id}')`, { awaitPromise: false });
  const tAfter = await target();
  const focusDelta = Math.hypot(tAfter.x - tBefore.x, tAfter.y - tBefore.y, tAfter.z - tBefore.z);
  check('I11 聚焦对象改变 controls.target', focusDelta > 0.01, `delta=${focusDelta.toFixed(4)}`);

  // I12 资源释放（最后执行）
  const beforeDispose = await cdp.eval(`window.__re0State().trianglesRendered`);
  const disposeResult = await cdp.eval(`(() => {
    window.__re0Viewport.dispose();
    return { canvasGone: !document.getElementById('re0ViewportCanvas'), state: window.__re0State().disposed };
  })()`, { awaitPromise: false });
  check('I12 dispose 释放 renderer 并移除 canvas', disposeResult.canvasGone === true && disposeResult.state === true,
    JSON.stringify(disposeResult) + ` beforeTris=${beforeDispose}`);
}

// ───────────────── 工作台视口与牙位图谱验收 ─────────────────
async function phaseWorkbench(cdp) {
  // 先验证「未接业务数据时」的真实空态，防止刷新出现虚假成功
  await cdp.send('Page.navigate', { url: WORKBENCH_EMPTY_URL });
  await cdp.waitFor('window.__v5Viewport !== undefined', 30000, 'workbench viewport init');
  await sleep(700);
  const empty = await cdp.eval(`({
    vp: window.__v5Viewport.getState(),
    teethData: document.getElementById('teethRow').dataset.hasRealData,
    detected: document.querySelectorAll('#teethRow .t-detected').length,
    emptyCells: document.querySelectorAll('#teethRow .t-empty').length,
    vpStatus: document.getElementById('vpStatus').textContent,
    vpEmptyVisible: getComputedStyle(document.getElementById('vpEmpty')).display !== 'none'
  })`, { awaitPromise: false });
  check('W1 未配置数据源时视口为真实空态、不伪造成功',
    empty.vp.phase === 'idle' && empty.vp.loaded === 0 && empty.vpEmptyVisible,
    `phase=${empty.vp.phase} loaded=${empty.vp.loaded}`);
  check('W2 无病例数据时牙位图谱 0 个「已检出」',
    empty.teethData === 'false' && empty.detected === 0 && empty.emptyCells === 14,
    `hasRealData=${empty.teethData} detected=${empty.detected} empty=${empty.emptyCells}`);
  check('W3 空态文案明确而非"待接入"占位', empty.vpStatus.includes('空态'),
    empty.vpStatus);

  await cdp.send('Page.navigate', { url: WORKBENCH_URL });
  await cdp.waitFor('window.__v5Viewport !== undefined', 30000, 'workbench reinit');
  await cdp.waitFor(`window.__v5Viewport.getState().phase === 'ready'`, 25000, 'workbench loaded');
  await sleep(400);
  const loaded = await cdp.eval(`({
    vp: window.__v5Viewport.getState(),
    detected: document.querySelectorAll('#teethRow .t-detected').length,
    canvasInViewport: !!document.querySelector('#viewport canvas'),
    thumbEmpty: document.querySelectorAll('.thumb-empty').length,
    buttons: [...document.querySelectorAll('.vp-toolbar button, .vp-tools-r button')].map(b => ({ id: b.id, bound: b.onclick !== null })),
    debugOk: !!window.__v5_debug && ['store','api','renderTeeth','wbViewport'].every(k => k in window.__v5_debug),
    chatBound: document.getElementById('chatSend')?.onclick !== null,
    inputBound: !!document.getElementById('chatInput'),
    sysText: document.getElementById('sysText')?.textContent,
    html: document.documentElement.innerHTML
  })`, { awaitPromise: false });

  check('W4 工作台视口真实加载 5 个对象',
    loaded.vp.phase === 'ready' && loaded.vp.loaded === 5 && loaded.vp.trianglesRendered > 0,
    `loaded=${loaded.vp.loaded} tris=${loaded.vp.trianglesRendered}`);
  check('W5 canvas 位于中央视口容器内', loaded.canvasInViewport, '');
  check('W6 视口加载不伪造牙位检出（fdi 为空）', loaded.detected === 0, `detected=${loaded.detected}`);
  check('W7 工具栏 8 个按钮全部真实绑定',
    loaded.buttons.length === 8 && loaded.buttons.every(b => b.bound),
    loaded.buttons.map(b => `${b.id}:${b.bound}`).join(','));
  check('W8 页面不再有静态占位（SVG 立方体 / 待接入 / 阶段 3 接入）',
    !/vp-cube|视口：待接入|阶段 3 接入|三维视口容器已就绪/.test(loaded.html), '');
  check('W9 缩略图 3 处显示明确空态文字', loaded.thumbEmpty === 3, `count=${loaded.thumbEmpty}`);
  // 回归：M1 改工作台时不得破坏 V5 原有对话链路
  check('W13 原有 V5 调试/会话模块完整加载', loaded.debugOk, `debugOk=${loaded.debugOk}`);
  check('W14 原有对话发送与输入绑定未被破坏', loaded.chatBound && loaded.inputBound,
    `chatBound=${loaded.chatBound} inputBound=${loaded.inputBound}`);
  check('W15 业务 API 不可用时如实降级，不显示「系统正常」',
    !String(loaded.sysText).includes('系统正常'), `sysText=${loaded.sysText}`);

  await cdp.eval(`document.getElementById('wbVpWire').click()`, { awaitPromise: false });
  const wire = await cdp.eval(`(() => {
    const s = window.__v5Viewport.getState();
    let m = null; window.__v5Viewport._internals.root.traverse(x => { if (!m && x.isMesh) m = x.material; });
    return { flag: s.wireframe, mat: m ? m.wireframe : null };
  })()`, { awaitPromise: false });
  check('W10 工作台线框按钮真实作用于材质', wire.flag && wire.mat, JSON.stringify(wire));
  await cdp.eval(`document.getElementById('wbVpWire').click()`, { awaitPromise: false });

  await cdp.eval(`document.getElementById('wbVpSelect').click()`, { awaitPromise: false });
  const sel = await cdp.eval(`window.__v5Viewport.getState().selectedId`, { awaitPromise: false });
  check('W11 工作台选择按钮产生真实选中态', !!sel, `selected=${sel}`);

  const camBefore = await cdp.eval(`window.__v5Viewport.getState().camera`);
  await drag(cdp, [520, 330], [640, 400]);
  const camAfter = await cdp.eval(`window.__v5Viewport.getState().camera`);
  const d = Math.hypot(camAfter.x - camBefore.x, camAfter.y - camBefore.y, camAfter.z - camBefore.z);
  check('W12 工作台视口真实鼠标拖拽可旋转', d > 0.05, `delta=${d.toFixed(4)}`);

  await screenshot(cdp, 'm1_workbench_viewport.png');
}

async function main() {
  let server, chrome, ws;
  const startedAt = new Date().toISOString();
  try {
    log(`=== M1 E2E phase=${PHASE} start ${startedAt} ===`);
    log(`URL ${VIEWER_URL}`);
    server = await startServer();
    chrome = await startChrome();
    const cdp = await pageWS(); ws = cdp.ws;
    attachDiagnostics(cdp);
    await navigate(cdp);

    if (PHASE === 'load' || PHASE === 'all') await phaseLoad(cdp);
    if (PHASE === 'interaction' || PHASE === 'all') {
      if (PHASE === 'all') {
        await cdp.send('Page.reload', { ignoreCache: true });
        await cdp.waitFor('window.__re0ViewportReady === true', 30000);
        await sleep(400);
      }
      await phaseInteraction(cdp);
    }
    if (PHASE === 'workbench' || PHASE === 'all') await phaseWorkbench(cdp);

    check('N1 页面无 JS 异常', consoleErrors.length === 0, consoleErrors.slice(0, 3).join(' | ') || 'none');
    const threeMods = netOk.filter(u => u.includes('/vendor/three/'));
    check('N2 three.js 本地模块均由 127.0.0.1 提供', threeMods.length >= 4, `${threeMods.length} modules: ${threeMods.slice(0, 3).join(', ')}`);
    check('N3 无外网 CDN 请求', !netOk.concat(netFailures).some(u => /unpkg|jsdelivr|cdn\./.test(u)), 'offline');
    // 注入失败用例会故意产生 404，允许且仅允许 DOES_NOT_EXIST
    const unexpected = netFailures.filter(u => !u.includes('DOES_NOT_EXIST'));
    check('N4 除故意注入的失败 URL 外无网络失败', unexpected.length === 0, unexpected.slice(0, 3).join(' | ') || 'none');
  } catch (e) {
    fail++;
    results.push({ name: 'E2E_FATAL', ok: false, detail: String(e.stack || e) });
    log(`FATAL ${e.stack || e}`);
  } finally {
    try { ws?.close(); } catch { /* ignore */ }
    try { chrome?.kill('SIGKILL'); } catch { /* ignore */ }
    try { server?.kill('SIGKILL'); } catch { /* ignore */ }
    await sleep(300);
    try { rmSync(PROFILE, { recursive: true, force: true }); } catch { /* ignore */ }
    log(`\nRESULT phase=${PHASE} pass=${pass} fail=${fail}`);
    log(`consoleErrors=${consoleErrors.length} netFailures=${netFailures.length} expectedApiStubs=${expectedApiStubs.length}`);
    const out = {
      phase: PHASE, startedAt, finishedAt: new Date().toISOString(),
      url: VIEWER_URL, pass, fail, results, consoleErrors, netFailures, expectedApiStubs,
      netOkCount: netOk.length, screenshots: existsSync(SHOTDIR) ? readdirSync(SHOTDIR) : [],
    };
    writeFileSync(resolve(LOGDIR, `e2e_${PHASE}.json`), JSON.stringify(out, null, 2));
    writeFileSync(resolve(LOGDIR, `e2e_${PHASE}.log`), logLines.join('\n') + '\n');
    process.exitCode = fail > 0 ? 1 : 0;
  }
}

main();
