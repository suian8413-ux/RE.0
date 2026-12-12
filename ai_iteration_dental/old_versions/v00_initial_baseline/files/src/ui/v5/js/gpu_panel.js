// RE0-GLOBAL-GPU-MEMORY-GOVERNANCE-001 · M8 前端 GPU 资源面板
// 职责：全局 GPU 状态 chip（显存水位/利用率）+ 可展开详情（模型/队列/事件）。
// 纪律：
//   - 照 mountAgentIsland 先例：单例守卫 / 动态注入 CSS / body 直挂 / kill switch；
//   - 数据只读 /api/gpu/snapshot（治理 API），**不伪造数字**：任何字段不可用显示 N/A；
//   - 服务端无治理路由（旧实例）→ chip 显示 "GPU N/A"（诚实降级，不隐藏）；
//   - 性能契约：紧凑态零 backdrop-filter；隐藏页停轮询；5s 轮询（只读轻端点）。

const CSS_HREF = '/v5/css/gpu_panel.css';
const LS_KILL = 're0.gpu_panel.off';
const POLL_MS = 5000;

function _lsGet(k) { try { return window.localStorage.getItem(k); } catch { return null; } }
function _lsSet(k, v) { try { window.localStorage.setItem(k, v); } catch { /* 隐私模式 */ } }

function injectCss() {
  if (document.querySelector(`link[href="${CSS_HREF}"]`)) return;
  const link = document.createElement('link');
  link.rel = 'stylesheet';
  link.href = CSS_HREF;
  document.head.appendChild(link);
}

async function fetchSnapshot() {
  try {
    const ctrl = new AbortController();
    const t = setTimeout(() => ctrl.abort(), 4000);
    const r = await fetch('/api/gpu/snapshot', { signal: ctrl.signal });
    clearTimeout(t);
    if (!r.ok) return null;
    return await r.json();
  } catch { return null; }
}

export function mountGpuPanel({ host = document.body } = {}) {
  if (typeof window === 'undefined') return null;
  if (window.__re0GpuPanel) return window.__re0GpuPanel;
  if (_lsGet(LS_KILL) === '1') return null;
  injectCss();

  const root = document.createElement('div');
  root.id = 're0GpuPanel';
  // V5 精修：挂到 .rail-foot 时进入系统状态区，不再以 fixed chip 侵占三维视口。
  if (host !== document.body) root.classList.add('is-docked');
  root.innerHTML = `
    <button class="gpu-chip" data-chip title="GPU 资源状态（点击展开详情）" aria-expanded="false">
      <span class="gpu-dot" data-dot></span>
      <span class="gpu-label" data-label>GPU …</span>
    </button>
    <section class="gpu-card" data-card hidden aria-label="GPU 资源详情">
      <header class="gpu-head">
        <b>GPU 资源</b><span class="gpu-sub" data-sub></span>
        <span class="gpu-spacer"></span>
        <button class="gpu-btn" data-close title="收起">收起</button>
      </header>
      <div class="gpu-meters" data-meters></div>
      <div class="gpu-sec" data-models><div class="gpu-sec-title">模型状态</div>
        <div class="gpu-table" data-model-rows><div class="gpu-na">N/A</div></div></div>
      <div class="gpu-sec" data-queue><div class="gpu-sec-title">推理队列</div>
        <div class="gpu-table" data-queue-rows><div class="gpu-na">N/A</div></div></div>
      <div class="gpu-sec" data-events><div class="gpu-sec-title">最近事件</div>
        <div class="gpu-events" data-event-rows><div class="gpu-na">N/A</div></div></div>
    </section>`;
  host.appendChild(root);

  const $ = sel => root.querySelector(sel);
  const chip = $('[data-chip]');
  const card = $('[data-card]');
  const label = $('[data-label]');
  const dot = $('[data-dot]');
  const sub = $('[data-sub]');
  const meters = $('[data-meters]');

  let open = false;
  chip.addEventListener('click', () => {
    open = !open;
    card.hidden = !open;
    chip.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (open) render(last || degraded());
  });
  $('[data-close]').addEventListener('click', () => { open = false; card.hidden = true; });

  const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  function degraded() { return { degraded: true }; }

  function pctColor(p) { // p: 已用百分比
    if (p == null) return '';
    if (p >= 90) return 'danger';
    if (p >= 80) return 'warn';
    return 'ok';
  }

  function fmtNA(v, suffix = '') { return (v === null || v === undefined) ? 'N/A' : v + suffix; }

  function render(d) {
    if (!d || d.degraded || d.ok === false) {
      label.textContent = 'GPU N/A';
      dot.className = 'gpu-dot';
      sub.textContent = '治理指标不可用（实例未升级或服务未启动）';
      meters.innerHTML = '';
      $('[data-model-rows]').innerHTML = '<div class="gpu-na">N/A</div>';
      $('[data-queue-rows]').innerHTML = '<div class="gpu-na">N/A</div>';
      $('[data-event-rows]').innerHTML = '<div class="gpu-na">N/A</div>';
      return;
    }
    const mem = d.monitor && d.monitor.memory || {};
    const usedPct = (mem.used_mb != null && mem.total_mb) ? Math.round(mem.used_mb / mem.total_mb * 100) : null;
    const tone = pctColor(usedPct);
    dot.className = 'gpu-dot ' + tone;
    label.textContent = mem.used_mb != null ? `GPU ${usedPct}%` : 'GPU N/A';
    const updatedAt = d.monitor && d.monitor.ts ? new Date(d.monitor.ts * 1000).toLocaleTimeString('zh-CN', { hour12: false }) : 'N/A';
    sub.textContent = `更新于 ${updatedAt} · 窗口峰值 ${fmtNA(d.monitor?.window_5min?.peak_used_mb, 'MB')} · 计算进程 ${fmtNA(d.monitor?.compute_procs)}${d.monitor?.degraded ? ' · 采集降级' : ''}`;
    meters.innerHTML = `
      <div class="meter"><span>专用显存</span>
        <div class="bar"><i class="${tone}" style="width:${usedPct ?? 0}%"></i></div>
        <b>${fmtNA(mem.used_mb, 'MB')} / ${fmtNA(mem.total_mb, 'MB')}</b></div>
      <div class="meter"><span>利用率</span><b>${fmtNA(mem.util_pct, '%')}</b></div>
      <div class="meter"><span>温度</span><b>${fmtNA(mem.temp_c, '°C')}</b></div>
      <div class="meter"><span>安全预留</span><b>${fmtNA(d.safe_reserve_mb, 'MB')}</b></div>`;

    const models = Array.isArray(d.models) ? d.models : [];
    const svc = (d.monitor && d.monitor.services) || {};
    $('[data-model-rows]').innerHTML = models.length ? models.map(m => `
      <div class="grow"><span class="mid">${esc(m.model_id)}</span>
        <span class="badge ${m.state === 'BUSY' ? 'busy' : m.state === 'READY' ? 'ready' : ''}">${esc(m.state)}</span>
        <span>权重 ${fmtNA(m.vram_weight_mb, 'MB')} · 峰值 ${fmtNA(m.vram_peak_mb, 'MB')}</span>
        <span class="dim">${esc(m.current_task || '空闲')}</span></div>`).join('')
      + (Object.keys(svc).length ? Object.entries(svc).map(([k, v]) => `
        <div class="grow"><span class="mid">${esc(k)}（自报）</span>
          <span class="badge ready">REPORTED</span>
          <span>alloc ${fmtNA(v.allocated_mb, 'MB')} / peak ${fmtNA(v.peak_mb, 'MB')}</span>
          <span class="dim"></span></div>`).join('') : '')
      : '<div class="gpu-na">暂无登记模型</div>';

    const gate = (d.gates && (d.gates.gate || d.gates)) || null;
    const sched = d.scheduler || {};
    $('[data-queue-rows]').innerHTML = gate ? `
      <div class="grow"><span class="mid">${esc(gate.gate || 'gate')}</span>
        <span class="badge ${gate.busy ? 'busy' : 'ready'}">${gate.busy ? 'BUSY' : 'IDLE'}</span>
        <span>等待 ${fmtNA(gate.waiting)} · 累计超时 ${fmtNA(gate.timeout_total)}</span>
        <span class="dim">max_wait ${fmtNA(gate.max_wait_s, 's')} / avg ${fmtNA(gate.avg_wait_s, 's')}</span></div>
      <div class="grow"><span class="mid">任务槽</span>
        <span class="badge ${sched.running_count ? 'busy' : 'ready'}">${fmtNA(sched.running_count)} 运行</span>
        <span class="dim">${esc((sched.running || []).map(r => r.kind).join('、') || '无')}</span></div>`
      : `<div class="gpu-na">推理服务指标不可达（8010 /metrics）</div>`;

    const evs = (d.monitor && d.monitor.events) || [];
    $('[data-event-rows]').innerHTML = evs.length ? evs.slice(-8).reverse().map(e => `
      <div class="gevent ${esc(e.kind)}"><span>${new Date((e.ts || 0) * 1000).toLocaleTimeString('zh-CN', { hour12: false })}</span>
        <span class="k">${esc(e.kind)}</span><span class="dim">${esc(JSON.stringify(e.detail || {}).slice(0, 90))}</span></div>`).join('')
      : '<div class="gpu-na">暂无事件</div>';
  }

  let last = null;
  async function tick() {
    if (document.hidden) { setTimeout(tick, POLL_MS * 4); return; }  // 隐藏页降频（项目节流矩阵先例）
    last = await fetchSnapshot();
    render(last || degraded());
    setTimeout(tick, POLL_MS);
  }
  tick();

  const api = { root, chip, card, refresh: () => { last = null; } };
  window.__re0GpuPanel = api;
  return api;
}
