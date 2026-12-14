// AI 配置页：只与 /api/v5/ai/* 交互，不接触密钥明文（后端只回 key_set）。
const $ = (id) => document.getElementById(id);
const enc = (s) => encodeURIComponent(String(s || ''));

async function api(path, options = {}) {
  const r = await fetch(path, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
  });
  const data = await r.json().catch(() => ({ ok: false, error_message: '响应不是 JSON' }));
  if (!r.ok || data.ok === false) {
    throw new Error(data.error_message || data.error || `HTTP ${r.status}`);
  }
  return data;
}

function log(msg) { $('setupLog').textContent = String(msg); }
function esc(s) {
  return String(s ?? '').replace(/[&<>"]/g, (c) =>
    ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
}

let _config = null;

async function refresh() {
  try {
    const [cfg, status] = await Promise.all([
      api('/api/v5/ai/config'),
      api('/api/v5/ai/status'),
    ]);
    _config = cfg.config;
    const models = _config.models || [];
    const providers = _storeProviders(_config.providers || []);
    $('statConn').textContent = status.configured ? '已配置' : '未配置';
    $('statConnMeta').textContent = status.mode || '—';
    $('statModels').textContent = String(models.length);
    $('statModelsMeta').textContent = `${providers.length} 个服务`;
    const stats = status.stats || {};
    $('statCalls').textContent = String(stats.total_calls ?? 0);
    $('statTokens').textContent = String(
      Object.values(stats.providers || {}).reduce(
        (n, p) => n + (p.input_tokens || 0) + (p.output_tokens || 0), 0));
    $('statCallsMeta').textContent = '真实调用记录';
    $('statTokensMeta').textContent = '输入 + 输出';
    $('statConn').className = 'value ' + (status.configured ? '' : '');

    renderProviders(providers);
    renderRoutes(models);
    $('fAllowImages').checked = !!_config.allow_external_patient_images;
    $('usageLog').textContent = JSON.stringify(stats, null, 2);
    const health = status.providers || [];
    $('healthList').innerHTML = health.length
      ? health.map((h) => `<div class="ai-item"><div><strong>${esc(h.provider || h.name || 'provider')}</strong>
          <span class="pill ${h.ok ? 'ok' : 'bad'}">${h.ok ? '健康' : '异常'}</span></div>
          <div class="meta">${esc(h.error || (h.models ? `模型数 ${h.models}` : ''))}</div></div>`).join('')
      : '<div class="empty-inline">尚未配置云端服务；无需健康检查。</div>';
  } catch (e) {
    log('读取配置失败：' + e.message);
  }
}

function _storeProviders(list) {
  return (list || []).map((p) => ({ ...p, key_id: p.name }));
}

function renderProviders(providers) {
  const box = document.getElementById('providerList');
  if (!providers.length) {
    box.innerHTML = '<div class="empty-inline">尚未配置云端服务。填写左侧表单添加。</div>';
    return;
  }
  box.innerHTML = providers.map((p) => `
    <div class="ai-item">
      <div>
        <div><strong>${esc(p.name)}</strong> <span class="pill ${p.enabled ? 'ok' : 'off'}">${p.enabled ? '启用' : '停用'}</span> ${p.key_set ? '<span class="pill ok">密钥已保存</span>' : '<span class="pill bad">无密钥</span>'}</div>
        <div class="meta">${esc(p.kind)} · ${esc(p.base_url)}</div>
      </div>
      <div class="ai-actions">
        <button class="btn btn-sm" data-act="toggle" data-name="${esc(p.name)}" data-enabled="${!p.enabled}">${p.enabled ? '停用' : '启用'}</button>
        <button class="btn btn-sm" data-act="del" data-name="${esc(p.name)}">删除</button>
      </div>
    </div>`).join('');
  box.querySelectorAll('button[data-act]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const { act, name, enabled } = btn.dataset;
      try {
        if (act === 'toggle') {
          await api(`/api/v5/ai/providers/${enc(name)}/toggle`, {
            method: 'POST', body: JSON.stringify({ enabled: enabled === 'true' }),
          });
        } else if (act === 'del') {
          await api(`/api/v5/ai/providers/${enc(name)}`, { method: 'DELETE' });
        }
        await refresh();
      } catch (e) { log('操作失败：' + e.message); }
    });
  });
}

const TASKS = [
  ['default', '默认模型'], ['brain.decide', '中央决策'], ['chat.reply', '对话回复'],
  ['chat.route', '意图路由'], ['vlm.qc', '图像质检'], ['vlm.describe', '图像理解'],
  ['avatar.decide', '角色大脑'],
];

function renderRoutes(models) {
  const box = document.getElementById('taskRoutes');
  if (!models.length) {
    box.innerHTML = '<div class="empty-inline">暂无模型</div>';
    return;
  }
  box.innerHTML = TASKS.map(([task, label]) => {
    const current = (_config.routes || {})[task] || [];
    const opts = models.map((m) => `<option value="${esc(m.name)}" ${current.includes(m.name) ? 'selected' : ''}>${esc(m.name)}</option>`).join('');
    return `<div class="ai-task"><label>${esc(label)}</label><select data-task="${task}"><option value="">（不启用）</option>${opts}</select></div>`;
  }).join('');
}

async function testConnection(real = false) {
  const provider = document.getElementById('fProvider').value.trim();
  const base = document.getElementById('fBase').value.trim();
  const key = document.getElementById('fKey').value.trim();
  const model = document.getElementById('fModel').value.trim();
  if (!provider || !base || !key) { log('请填写供应商名称、API 地址和 API Key。'); return; }
  log('正在测试连接…（不产生费用的探活）');
  try {
    await api(`/api/v5/ai/providers/${enc(provider)}`, {
      method: 'PUT',
      body: JSON.stringify({
        kind: document.getElementById('fKind').value,
        base_url: base, api_key: key, enabled: true,
      }),
    });
    const res = await api(`/api/v5/ai/providers/${enc(provider)}/test`, {
      method: 'POST',
      body: JSON.stringify(real && model ? { real: true, model_id: model } : {}),
    });
    log('连接测试通过：' + JSON.stringify(res.result));
    await refresh();
  } catch (e) { log('连接测试失败：' + e.message); }
}

async function discover() {
  const provider = document.getElementById('fProvider').value.trim();
  if (!provider) { log('请先填写供应商名称并保存。'); return; }
  log('正在拉取模型列表…');
  try {
    const res = await api(`/api/v5/ai/providers/${enc(provider)}/models/discover`, {
      method: 'POST', body: JSON.stringify({ register: false }),
    });
    log(`共 ${res.total} 个模型：\n` + (res.models || []).slice(0, 30).join('\n'));
  } catch (e) { log('获取模型列表失败：' + e.message); }
}

async function setup() {
  const body = {
    provider: document.getElementById('fProvider').value.trim(),
    kind: document.getElementById('fKind').value,
    base_url: document.getElementById('fBase').value.trim(),
    api_key: document.getElementById('fKey').value.trim(),
    model_id: document.getElementById('fModel').value.trim(),
    model_name: document.getElementById('fModelName').value.trim() || undefined,
    tasks: TASKS.map(([t]) => t),
    real: true,
  };
  if (!body.provider || !body.base_url || !body.api_key || !body.model_id) {
    log('请填写供应商名称、API 地址、API Key 和模型名称。'); return;
  }
  log('正在配置并验证（将执行一次真实调用以确认可用）…');
  try {
    const res = await api('/api/v5/ai/setup', {
      method: 'POST', body: JSON.stringify(body),
    });
    log((res.steps || []).map((s) => `[${s.status}] ${s.step} ${s.detail}`).join('\n')
      + `\n验证结果：${res.verified ? '通过' : '未完全通过'}`);
    await refresh();
  } catch (e) { log('配置失败：' + e.message); }
}

$('btnRefresh').addEventListener('click', refresh);
$('btnTest').addEventListener('click', () => testConnection(false));
$('btnDiscover').addEventListener('click', discover);
$('btnSetup').addEventListener('click', setup);
$('fAllowImages').addEventListener('change', async (e) => {
  try {
    await api('/api/v5/ai/privacy', {
      method: 'POST',
      body: JSON.stringify({ allow_external_patient_images: e.target.checked }),
    });
    log(e.target.checked
      ? '已允许外发患者影像（请确保已获得授权并确认合规边界）。'
      : '已禁止外发患者影像。');
  } catch (err) { log('设置失败：' + err.message); }
});
$('btnSaveRoutes').addEventListener('click', async () => {
  const routes = {};
  document.querySelectorAll('#taskRoutes select').forEach((sel) => {
    if (sel.value) routes[sel.dataset.task] = [sel.value];
  });
  try {
    await api('/api/v5/ai/routes', { method: 'PUT', body: JSON.stringify({ routes }) });
    log('任务分配已保存，立即生效。');
    await refresh();
  } catch (e) { log('保存失败：' + e.message); }
});

refresh();
