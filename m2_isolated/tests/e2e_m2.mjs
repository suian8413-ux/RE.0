/**
 * M2 前端契约真实浏览器验收（Chrome headless + CDP，Node 22 内置 WebSocket）。
 *
 * 验证 M2-B 生成的 re0.viewport.manifest/v1 能被 M1 的 viewport_core.loadManifest
 * 真实加载，且单牙 GLB 在 WebGL 中可见、可交互；不依赖任何 Mock 成功状态。
 *
 * 运行： node m2_isolated/tests/e2e_m2.mjs
 * 输出： m2_isolated/logs/e2e_m2.{log,json}、m2_isolated/screenshots/m2_viewport.png
 */
import { spawn } from 'node:child_process';
import { mkdirSync, writeFileSync, rmSync, existsSync, readdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import os from 'node:os';
import path from 'node:path';

const HERE = dirname(fileURLToPath(import.meta.url));
const ISO = resolve(HERE, '..');
const REPO = resolve(ISO, '..');
const LOGDIR = resolve(ISO, 'logs');
const SHOTDIR = resolve(ISO, 'screenshots');
mkdirSync(LOGDIR, { recursive: true });
mkdirSync(SHOTDIR, { recursive: true });

const PORT = 8100;
const CDP_PORT = 9334;
const PAGE_URL = `http://127.0.0.1:${PORT}/v5/pages/viewer.html?manifest=/m2-assets/viewport_manifest.json`;
const MANIFEST_URL = `http://127.0.0.1:${PORT}/m2-assets/viewport_manifest.json`;
const CHROME = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const PYTHON = 'D:\\RE.0\\.venv\\Scripts\\python.exe';
const PROFILE = path.join(os.tmpdir(), `re0-m2-chrome-${process.pid}`);

const results = [], consoleErrors = [], netFailures = [], netOk = [];
const lines = [];
let pass = 0, fail = 0;
const log = (...a) => { const s = a.join(' '); console.log(s); lines.push(s); };
const sleep = ms => new Promise(r => setTimeout(r, ms));

function check(name, cond, detail = '') {
  if (cond) { pass++; results.push({ name, ok: true, detail }); log(`PASS ${name}${detail ? ' :: ' + detail : ''}`); }
  else { fail++; results.push({ name, ok: false, detail }); log(`FAIL ${name}${detail ? ' :: ' + detail : ''}`); }
}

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
    return new Promise((res, rej) => {
      const id = ++this.id; this.pending.set(id, { resolve: res, reject: rej });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  on(f) { this.listeners.push(f); }
  async eval(expression, awaitPromise = true) {
    const r = await this.send('Runtime.evaluate',
      { expression, returnByValue: true, awaitPromise, userGesture: true });
    if (r.exceptionDetails) throw new Error(`eval: ${r.exceptionDetails.text} ${r.exceptionDetails.exception?.description || ''}`);
    return r.result?.value;
  }
  async waitFor(expr, timeout = 30000, label = expr) {
    const t0 = Date.now();
    while (Date.now() - t0 < timeout) {
      try { if (await this.eval(`!!(${expr})`, false)) return true; } catch { /* not ready */ }
      await sleep(200);
    }
    throw new Error(`waitFor timeout: ${label}`);
  }
}

async function startServer() {
  const p = spawn(PYTHON, [resolve(ISO, 'serve_m2.py')], { cwd: REPO, stdio: ['ignore', 'pipe', 'pipe'] });
  p.stdout.on('data', d => log(`[server] ${String(d).trim()}`));
  p.stderr.on('data', d => log(`[server-err] ${String(d).trim()}`));
  for (let i = 0; i < 60; i++) {
    try { if ((await fetch(`http://127.0.0.1:${PORT}/`)).ok) return p; } catch { /* waiting */ }
    await sleep(200);
  }
  throw new Error('M2 测试服务启动超时');
}

async function startChrome() {
  rmSync(PROFILE, { recursive: true, force: true });
  const args = ['--headless=new', `--remote-debugging-port=${CDP_PORT}`,
    `--user-data-dir=${PROFILE}`, '--no-first-run', '--no-default-browser-check',
    '--disable-extensions', '--use-gl=angle', '--use-angle=swiftshader',
    '--enable-unsafe-swiftshader', '--enable-webgl', '--ignore-gpu-blocklist',
    '--window-size=1280,860', '--hide-scrollbars', 'about:blank'];
  const p = spawn(CHROME, args, { stdio: ['ignore', 'pipe', 'pipe'] });
  p.stderr.on('data', d => { const s = String(d).trim(); if (s) log(`[chrome] ${s.slice(0, 200)}`); });
  for (let i = 0; i < 80; i++) {
    try { if ((await fetch(`http://127.0.0.1:${CDP_PORT}/json/version`)).ok) return p; } catch { /* waiting */ }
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

function diagnostics(cdp) {
  cdp.on(m => {
    if (m.method === 'Runtime.exceptionThrown')
      consoleErrors.push(m.params.exceptionDetails?.text + ' ' + (m.params.exceptionDetails?.exception?.description || ''));
    if (m.method === 'Log.entryAdded' && m.params.entry.level === 'error') {
      const e = m.params.entry;
      if ((e.url || '').includes('/api/v5/')) return;
      consoleErrors.push('[log] ' + e.text + ' ' + (e.url || ''));
    }
    if (m.method === 'Network.responseReceived') {
      const r = m.params.response;
      if (r.status >= 400 && r.url.includes('/api/v5/')) return; // 明确 501 stub
      if (r.status >= 400) netFailures.push(`${r.status} ${r.url}`);
      else netOk.push(`${r.status} ${r.url}`);
    }
  });
}

async function mouse(cdp, type, x, y, button = 'left', buttons = 0, extra = {}) {
  await cdp.send('Input.dispatchMouseEvent', { type, x, y, button, buttons, clickCount: 1, ...extra });
}
async function drag(cdp, from, to) {
  await mouse(cdp, 'mousePressed', from[0], from[1], 'left', 1);
  for (let i = 1; i <= 8; i++) {
    await mouse(cdp, 'mouseMoved', from[0] + (to[0] - from[0]) * i / 8,
      from[1] + (to[1] - from[1]) * i / 8, 'left', 1);
    await sleep(24);
  }
  await mouse(cdp, 'mouseReleased', to[0], to[1], 'left', 0);
  await sleep(180);
}

async function main() {
  let server, chrome, ws;
  const startedAt = new Date().toISOString();
  try {
    log(`=== M2 E2E start ${startedAt} ===`);
    log(`URL ${PAGE_URL}`);
    server = await startServer();
    chrome = await startChrome();
    const cdp = await pageWS(); ws = cdp.ws;
    diagnostics(cdp);
    await cdp.send('Page.enable'); await cdp.send('Runtime.enable');
    await cdp.send('Log.enable'); await cdp.send('Network.enable');

    // M2-B manifest 内容断言（后端产物契约，不经前端伪造）
    const mf = await (await fetch(MANIFEST_URL)).json();
    check('C1 manifest schema 为 M1 契约', mf.schema === 're0.viewport.manifest/v1', mf.schema);
    check('C2 4 个单牙对象且 FDI 正确',
      mf.objects.length === 4 && JSON.stringify(mf.objects.map(o => o.fdi)) === '[31,32,41,42]',
      JSON.stringify(mf.objects.map(o => o.fdi)));
    check('C3 合成样本与 NOT_VERIFIED 如实标注',
      mf.sample_kind === 'synthetic' && mf.dental_semantics === 'NOT_VERIFIED',
      `${mf.sample_kind}/${mf.dental_semantics}`);
    check('C4 QC FAIL 原样保留未降级',
      mf.qc_summary?.overall === 'FAIL', JSON.stringify(mf.qc_summary?.types));
    check('C5 warnings 含 no_annotation 与 synthetic_sample',
      mf.warnings.includes('no_annotation') && mf.warnings.includes('synthetic_sample'),
      JSON.stringify(mf.warnings));
    check('C6 URL 均由后端给定且不含绝对路径',
      mf.objects.every(o => o.url.startsWith('/m2-assets/') && !o.url.includes('..')),
      mf.objects.map(o => o.url).join(','));

    await cdp.send('Page.navigate', { url: PAGE_URL });
    await cdp.waitFor('window.__re0ViewportReady === true', 30000, 'viewport ready');
    await sleep(500);

    const s = await cdp.eval('window.__re0State()');
    check('V1 M1 视口真实加载 M2 产物', s.phase === 'ready' && s.loaded === 4,
      `phase=${s.phase} loaded=${s.loaded}`);
    check('V2 WebGL 真实渲染出三角形', s.trianglesRendered > 0,
      `triangles=${s.trianglesRendered}`);
    const boxes = await cdp.eval('window.__re0Viewport.getObjectScreenBoxes()');
    check('V3 4 个单牙对象投影可见', boxes.length === 4 && boxes.every(b => b.area > 800),
      boxes.map(b => `${b.id}:${Math.round(b.area)}`).join(','));

    const camBefore = await cdp.eval('window.__re0State().camera');
    await drag(cdp, [500, 360], [620, 430]);
    const camAfter = await cdp.eval('window.__re0State().camera');
    const d = Math.hypot(camAfter.x - camBefore.x, camAfter.y - camBefore.y, camAfter.z - camBefore.z);
    check('V4 真实鼠标拖拽可旋转', d > 0.05, `delta=${d.toFixed(4)}`);

    const t0 = s.trianglesRendered;
    await cdp.eval(`window.__re0Viewport.setObjectVisible('${boxes[0].id}', false)`, false);
    await sleep(220);
    const t1 = (await cdp.eval('window.__re0State()')).trianglesRendered;
    check('V5 单牙显隐真实影响渲染', t1 < t0, `${t0} -> ${t1}`);
    await cdp.eval(`window.__re0Viewport.setObjectVisible('${boxes[0].id}', true)`, false);

    const shot = await cdp.send('Page.captureScreenshot', { format: 'png' });
    writeFileSync(resolve(SHOTDIR, 'm2_viewport.png'), Buffer.from(shot.data, 'base64'));
    log('[screenshot] m2_viewport.png');

    // 刷新后必须重新真实加载，不得伪造
    await cdp.send('Page.reload', { ignoreCache: true });
    await cdp.waitFor('window.__re0ViewportReady === true', 30000, 'reload ready');
    await sleep(400);
    const r = await cdp.eval('window.__re0State()');
    check('V6 刷新后重新真实加载且状态一致', r.phase === 'ready' && r.loaded === 4,
      `phase=${r.phase} loaded=${r.loaded}`);

    check('N1 页面无 JS 异常', consoleErrors.length === 0,
      consoleErrors.slice(0, 2).join(' | ') || 'none');
    check('N2 无外网 CDN 请求', !netOk.concat(netFailures).some(u => /unpkg|jsdelivr|cdn\./.test(u)), 'offline');
    check('N3 无意外网络失败', netFailures.length === 0,
      netFailures.slice(0, 2).join(' | ') || 'none');
    check('N4 three.js 本地模块可用', netOk.filter(u => u.includes('/vendor/three/')).length >= 4,
      `${netOk.filter(u => u.includes('/vendor/three/')).length} modules`);
  } catch (e) {
    fail++; results.push({ name: 'E2E_FATAL', ok: false, detail: String(e.stack || e) });
    log(`FATAL ${e.stack || e}`);
  } finally {
    try { ws?.close(); } catch { /* ignore */ }
    try { chrome?.kill('SIGKILL'); } catch { /* ignore */ }
    try { server?.kill('SIGKILL'); } catch { /* ignore */ }
    await sleep(300);
    try { rmSync(PROFILE, { recursive: true, force: true }); } catch { /* ignore */ }
    log(`\nRESULT pass=${pass} fail=${fail}`);
    const out = { startedAt, finishedAt: new Date().toISOString(), url: PAGE_URL,
      pass, fail, results, consoleErrors, netFailures,
      screenshots: existsSync(SHOTDIR) ? readdirSync(SHOTDIR) : [] };
    writeFileSync(resolve(LOGDIR, 'e2e_m2.json'), JSON.stringify(out, null, 2));
    writeFileSync(resolve(LOGDIR, 'e2e_m2.log'), lines.join('\n') + '\n');
    process.exitCode = fail > 0 ? 1 : 0;
  }
}
main();
