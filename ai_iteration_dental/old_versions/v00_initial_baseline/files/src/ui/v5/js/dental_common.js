// -*- coding: utf-8 -*-
// 牙科工作区共享组件（RE0-DENTAL-FEATURES-001 产品成熟度整改）
//
// 提供：
//   1. mountCasePicker(container, opts) —— 病例选择器（复用病例管理页的数据层
//      data/cases.js 与成熟页样式类 .search-box/.segmented/.table，不另造组件体系）；
//   2. mountStepsBar(container, steps) —— 步骤指示条（当前步骤高亮）；
//   3. mountImportPanel(container, { onImported }) —— 本地扫描文件导入
//      （复用分割工作区的 dropzone + /api/v5/files + Agent 控制台既有链路，
//      不新建孤立上传系统）。
//
// 视觉纪律：只用全局已有类（.panel/.btn/.badge/.table/.emptyState 等），
// 本模块仅注入少量牙科专属布局类（dcp-* 前缀），不污染主题 CSS 文件。
import { listCases, sortCases, sampleFromTask } from '/v5/js/data/cases.js';
import { createAgentConsole } from '/v5/js/agent_console.js';
import { icon, esc, emptyState, skeleton, jawLabel, toast, errorMessage,
         registerCleanup, setBusy } from '/v5/js/ui.js';

const STYLE_ID = 'dental-common-style';
const DCP_CSS = `
.dcp-toolbar { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-bottom: 10px; }
.dcp-toolbar .search-box { flex: 1; min-width: 180px; }
.dcp-file { font-size: var(--fs-xs, 12px); color: var(--ink-3); max-width: 180px;
            overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dcp-steps { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 14px; }
.dcp-step { display: inline-flex; align-items: center; gap: 6px; padding: 5px 12px;
            border-radius: 999px; border: 1px solid var(--line); background: var(--surface-2);
            font-size: 12.5px; color: var(--ink-3); }
.dcp-step .n { width: 18px; height: 18px; border-radius: 50%; background: var(--line);
               color: var(--ink-2); display: grid; place-items: center; font-size: 11px; font-weight: 800; }
.dcp-step.active { border-color: var(--teal, #178f7a); background: rgba(23,143,122,.08);
                   color: var(--ink); font-weight: 700; }
.dcp-step.active .n { background: var(--teal, #178f7a); color: #fff; }
.dcp-step.done { color: var(--ink-2); }
.dcp-step.done .n { background: var(--st-ok-bg, #e7f4ef); color: #176f5a; }
`;

function injectStyles() {
  if (document.getElementById(STYLE_ID)) return;
  const st = document.createElement('style');
  st.id = STYLE_ID;
  st.textContent = DCP_CSS;
  document.head.appendChild(st);
}

// ── 步骤指示条 ──────────────────────────────────────────────
export function mountStepsBar(container, steps, activeIndex) {
  injectStyles();
  const render = (idx) => {
    container.innerHTML = `<div class="dcp-steps">${steps.map((s, i) => `
      <span class="dcp-step ${i === idx ? 'active' : i < idx ? 'done' : ''}">
        <span class="n">${i < idx ? '✓' : i + 1}</span>${esc(s)}</span>`).join('')}</div>`;
  };
  render(activeIndex);
  return { set: render };
}

// ── 病例选择器 ──────────────────────────────────────────────
export function mountCasePicker(container, { onSelect, requireManifest = true,
                                             autoSelect = true } = {}) {
  injectStyles();
  container.innerHTML = `
    <div class="dcp-toolbar">
      <div class="search-box"><span></span><input class="dcp-q" placeholder="搜索病例名 / 颌位" aria-label="搜索病例"></div>
      <div class="segmented dcp-jaw">
        <button class="active" data-jaw="">全部</button>
        <button data-jaw="upper">上颌</button>
        <button data-jaw="lower">下颌</button>
      </div>
      <button class="btn btn-sm dcp-refresh" title="刷新病例列表">${icon('refresh', '', 13)}</button>
    </div>
    <div class="dcp-list" style="max-height:280px;overflow:auto"><div style="padding:20px">${skeleton(5, 14)}</div></div>
    <div class="small muted dcp-count" style="margin-top:6px"></div>`;
  const qEl = container.querySelector('.dcp-q');
  const jawEl = container.querySelector('.dcp-jaw');
  const listEl = container.querySelector('.dcp-list');
  const cntEl = container.querySelector('.dcp-count');
  let cases = [];
  let selected = null;
  let filters = { q: '', jaw: '' };
  let alive = true;
  registerCleanup(() => { alive = false; });

  function filtered() {
    const q = filters.q.trim().toLowerCase();
    return sortCases(cases, 'new').filter(c => {
      if (filters.jaw && c.jaw !== filters.jaw) return false;
      if (!q) return true;
      return [c.name, c.jaw, ...(c.fdi_ids || [])].join(' ').toLowerCase().includes(q);
    });
  }

  function renderList() {
    const rows = filtered();
    cntEl.textContent = `已载入 ${rows.length} 例${rows.length < cases.length ? `（筛选自 ${cases.length} 例）` : ''}`;
    if (!rows.length) {
      listEl.innerHTML = emptyState({
        title: cases.length ? '没有匹配的病例' : '暂无病例',
        desc: cases.length ? '调整搜索或颌位筛选。'
          : '还没有任何病例。可在下方「导入扫描文件」上传，或到分割工作区创建。',
        iconName: 'folder',
      });
      return;
    }
    listEl.innerHTML = `<table class="table compact"><tbody>${rows.map(c => {
      const ok = !!c.has_manifest;
      const file = c.input_path ? String(c.input_path).split(/[\\/]/).pop() : '';
      const unusable = requireManifest && !ok;
      return `<tr data-name="${esc(c.name)}" class="${selected?.name === c.name ? 'selected' : ''}"
                  style="${unusable ? 'opacity:.55' : ''}">
        <td><div class="cell-main"><b class="mono">${esc(c.name)}</b>
          ${c.status === 'failed' ? '<span class="badge b-danger">处理异常</span>'
            : ok ? '' : '<span class="badge b-muted">分割未完成</span>'}</div>
          ${unusable ? '<span class="small muted">尚无分割结果，暂不能做缺牙分析</span>' : ''}</td>
        <td class="nowrap">${c.jaw ? `<span class="badge b-neutral">${esc(jawLabel(c.jaw))}</span>` : '<span class="muted">—</span>'}</td>
        <td class="nowrap"><b>${esc(c.tooth_count)}</b> 颗</td>
        <td class="nowrap"><span class="dcp-file" title="${esc(c.input_path || '')}">${esc(file || '—')}</span></td>
      </tr>`;
    }).join('')}</tbody></table>`;
    listEl.querySelectorAll('tbody tr').forEach(tr => {
      tr.addEventListener('click', () => {
        const c = cases.find(x => x.name === tr.dataset.name);
        if (!c) return;
        // 无 manifest 的病例不再硬拦截：交给工作区决定（缺牙工作区会尝试
        // 回读历史分析，无历史时才提示不可用）——不伪造 manifest/颌位。
        selected = c;
        renderList();
        onSelect?.(c);
      });
    });
  }

  async function refresh(force = false) {
    listEl.innerHTML = `<div style="padding:20px">${skeleton(5, 14)}</div>`;
    try {
      // P6 修复：listCases 内部是"先截取后排序"，服务器目录序下 limit 80
      // 会把最新病例（如刚导入的）截掉——这里取大上限保证新病例可见。
      cases = await listCases({ limit: 500, force });
      if (!alive) return;
      // 深链病例可能刚生成、尚未进入列表缓存：命中不到时强制刷新一次，
      // 防止「URL 指定 A，页面却展示自动选中的 B」的串病例展示。
      const urlSample = new URLSearchParams(location.search).get('sample');
      if (urlSample && !cases.find(c => c.name === urlSample) && !force) {
        cases = await listCases({ limit: 500, force: true });
        if (!alive) return;
        renderList();
      }
      renderList();
      // URL 指定病例优先；否则自动选首个可用病例
      const target = (urlSample && cases.find(c => c.name === urlSample))
        || (autoSelect ? (sortCases(cases, 'new').find(c => c.has_manifest
              && Number(c.tooth_count) >= 8) || sortCases(cases, 'new').find(c => c.has_manifest)) : null);
      if (target && target.has_manifest && selected?.name !== target.name) {
        selected = target;
        renderList();
        onSelect?.(target);
      }
    } catch (e) {
      if (!alive) return;
      listEl.innerHTML = emptyState({ title: '病例列表读取失败',
        desc: `${errorMessage(e)}——请点右上角刷新重试。`, iconName: 'alert' });
    }
  }

  qEl.addEventListener('input', () => { filters.q = qEl.value; renderList(); });
  jawEl.addEventListener('click', e => {
    const b = e.target.closest('button'); if (!b) return;
    filters.jaw = b.dataset.jaw;
    [...jawEl.children].forEach(x => x.classList.toggle('active', x === b));
    renderList();
  });
  container.querySelector('.dcp-refresh').addEventListener('click', () => refresh(true));

  refresh();
  return {
    refresh,
    selectByName(name) {
      const c = cases.find(x => x.name === name);
      if (!c) return false;
      selected = c; renderList(); onSelect?.(c); return true;
    },
    get selected() { return selected; },
  };
}

// ── 本地扫描文件导入（复用分割工作区既有链路） ──────────────
// 与 segment.html 相同的交互：dropzone 选文件 → attachFiles → Agent submit；
// 上传/完整性检查/授权/分割全部由 Agent 控制台组件完成（不重复造上传）。
export function mountImportPanel(container, { onImported } = {}) {
  injectStyles();
  container.innerHTML = `
    <div class="dropzone dcp-dz" tabindex="0" role="button" aria-label="选择或拖入扫描文件">
      <b>拖入口扫模型文件，或点击选择</b>
      <span>支持 .obj / .stl / .ply；上传后由助手检查完整性并自动规划分割</span>
      <input type="file" class="dcp-file-input" accept=".obj,.stl,.ply" multiple hidden>
    </div>
    <div class="chip-row dcp-chips" style="margin-top:10px"></div>
    <div class="row wrap" style="margin-top:12px;gap:8px">
      <button class="btn btn-primary dcp-plan" disabled>上传并生成分割计划</button>
      <button class="btn btn-ghost dcp-clear" disabled>清空</button>
      <span class="hint-row dcp-hint">尚未选择文件</span>
    </div>
    <div class="small muted" style="margin-top:8px">说明：与分割工作区同一条链路——上传后助手会先检查
      文件完整性，再规划分割；执行前需要您在下方对话中确认授权。分割完成后本页会自动提示可分析的病例。</div>
    <div class="agent-console dcp-console" style="margin-top:12px"></div>`;
  const dz = container.querySelector('.dcp-dz');
  const input = container.querySelector('.dcp-file-input');
  const chips = container.querySelector('.dcp-chips');
  const planBtn = container.querySelector('.dcp-plan');
  const clearBtn = container.querySelector('.dcp-clear');
  const hint = container.querySelector('.dcp-hint');
  const EXT = ['.obj', '.stl', '.ply'];
  let pending = [];

  function renderChips() {
    chips.innerHTML = pending.map((f, i) => `
      <span class="att-chip"><span>${icon('file', '', 12)}</span>
        <span class="att-name">${esc(f.name)}</span>
        <button class="att-x" data-rm="${i}" title="移除">${icon('close', '', 11)}</button></span>`).join('');
    chips.querySelectorAll('[data-rm]').forEach(b => b.onclick = () => {
      pending.splice(Number(b.dataset.rm), 1); renderChips();
    });
    planBtn.disabled = !pending.length;
    clearBtn.disabled = !pending.length;
    hint.textContent = pending.length ? `已选 ${pending.length} 个文件` : '尚未选择文件';
  }

  function addFiles(list) {
    for (const f of list) {
      const ext = '.' + (f.name.split('.').pop() || '').toLowerCase();
      if (!EXT.includes(ext)) { toast(`不支持的格式：${f.name}（仅 .obj / .stl / .ply）`, 'error'); continue; }
      if (f.size === 0) { toast(`文件为空：${f.name}——请重新选择有效文件。`, 'error'); continue; }
      if (!pending.some(p => p.name === f.name && p.size === f.size)) pending.push(f);
    }
    renderChips();
  }

  dz.onclick = () => input.click();
  dz.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') input.click(); });
  input.addEventListener('change', e => { addFiles([...e.target.files]); e.target.value = ''; });
  ['dragenter', 'dragover'].forEach(ev => dz.addEventListener(ev, e => {
    e.preventDefault(); dz.classList.add('drag');
  }));
  ['dragleave', 'drop'].forEach(ev => dz.addEventListener(ev, e => {
    e.preventDefault(); dz.classList.remove('drag');
    if (ev === 'drop' && e.dataTransfer?.files?.length) addFiles([...e.dataTransfer.files]);
  }));
  clearBtn.onclick = () => { pending = []; renderChips(); };

  // Agent 控制台（与分割工作区同组件、同会话）：上传/授权/分割由其完成
  const agent = createAgentConsole({
    root: container.querySelector('.dcp-console'),
    sessionKey: 'v5_session_re0',
    greeting: '导入扫描文件后，我会先检查文件完整性，再规划分割步骤——执行前需要您在对话中确认授权。',
    chips: ['先检查文件完整性，再分割并检查质量', '执行三维牙齿分割'],
    onTask: payload => {
      const st = sampleFromTask(payload);
      if (st?.sampleId && ['COMPLETED', 'FAILED'].includes(payload.status)) {
        onImported?.(st.sampleId, payload);
      }
    },
  });
  registerCleanup(() => { try { agent?.dispose?.(); } catch { /* 已清理 */ } });

  planBtn.onclick = async () => {
    if (!pending.length) return;
    const files = [...pending];
    const btn = planBtn;
    setBusy(btn, true, '提交中…');
    try {
      agent.attachFiles(files);
      await agent.submit('先检查这个文件的完整性，再分割并检查质量');
      pending = []; renderChips();
      toast('已提交给助手规划分割——请在下方对话中确认授权。', 'info');
    } catch (e) {
      toast(`提交失败：${errorMessage(e)}——文件已保留在列表，可重试。`, 'error');
      agent.attachFiles(files);
    } finally {
      setBusy(btn, false);
      btn.disabled = !pending.length;
    }
  };
}
