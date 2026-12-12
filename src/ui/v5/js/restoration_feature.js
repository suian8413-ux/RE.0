// -*- coding: utf-8 -*-
// 修复管理功能模块（RE0-DENTAL-FEATURES-001 · P6 可视化专项整改版）
//
// 三层图形化表达：
//   1. 全口牙弓图：上/下颌 + FDI + 修复体类型颜色 + 需求角标 + 选中高亮；
//   2. 单牙结构示意：只按真实 surfaces 文本逐字标注面位，无数据不画；
//   3. 方案可视化：字段卡片 + 版本切换 + 修改前后差异。
//
// 能力边界：这是**方案管理**，不是自动修复设计；示意图不是 CAD 修复体。
import { api, normalizeError } from '/v5/js/api_client.js';
import { mountStepsBar, mountCasePicker } from '/v5/js/dental_common.js?v=20261201c';
import { esc, toast, errorMessage, setBusy } from '/v5/js/ui.js';
import {
  buildCells, renderLegend, renderSingleToothSVG, mountArch,
  fdiName, parseSurfaces, RESTORATION_TYPES, NEED_STATES,
} from '/v5/js/dental_chart.js?v=20261201p6a';
import { mountDental3DPanel } from '/v5/js/dental_3d_panel.js?v=20261201p7a';

const FEATURE_STYLE_ID = 'restoration-feature-style-p6';
const FEATURE_CSS = `
.rf-editor { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; font-size: 13px; }
.rf-editor label { font-size: 12px; color: var(--ink-3); display: block; margin-bottom: 2px; }
.rf-editor select, .rf-editor input { width: 100%; padding: 7px 10px; border: 1px solid var(--line);
                                      border-radius: 8px; font-size: 13px; box-sizing: border-box; background: var(--surface); }
.rf-editor .full { grid-column: 1/-1; }
.rf-editor textarea { width: 100%; padding: 7px 10px; border: 1px solid var(--line);
                      border-radius: 8px; font-size: 13px; box-sizing: border-box; font-family: inherit; }
.rf-empty { border: 1.5px dashed var(--line); border-radius: 12px; padding: 24px 16px;
            text-align: center; color: var(--ink-3); font-size: 13px; background: var(--surface-2); }
.rf-note-box { font-size: 12.5px; color: #92400e; background: #fffbeb; border: 1px solid #fde68a;
               border-radius: 10px; padding: 8px 12px; margin-top: 12px; }
.rf-item { padding: 6px 10px; border-radius: 8px; background: var(--surface-2);
           font-size: 12.5px; margin-bottom: 4px; }
.rf-item b { font-weight: 800; }
.rf-kv { font-size: 12px; color: var(--ink-3); }
.rf-hist-row { display: flex; gap: 10px; align-items: center; padding: 7px 10px;
               border-radius: 8px; background: var(--surface-2); font-size: 12.5px;
               margin-bottom: 5px; flex-wrap: wrap; }
.rf-hist-row .v { font-weight: 800; min-width: 46px; }
.rf-hist-row.latest { border: 1px solid #bfe8da; background: var(--st-ok-bg, #e7f4ef); }
`;

const RTYPE_ZH = Object.fromEntries(RESTORATION_TYPES.map(t => [t.key, t.label]));
const NEED_ZH_FULL = Object.fromEntries(NEED_STATES.map(n => [n.key, n.label]));
const DIFF_FIELDS = [
  ['restoration_type', '修复类型'], ['need_status', '需求状态'],
  ['material', '材料'], ['surfaces', '面位'], ['note', '备注'],
];

let selectedCase = null;
let currentSample = null;
let records = {};
let recordVersion = 0;
let viewRecords = {};
let viewVersion = 'current';
let prevRecords = null;
let historyRows = [];
let selectedFdi = null;
let steps = null;
let saving = false;
let chart = null;
let d3d = null;
let missingFindings = [];

const $ = (id) => document.getElementById(id);

function injectStyles() {
  if (document.getElementById(FEATURE_STYLE_ID)) return;
  const st = document.createElement('style');
  st.id = FEATURE_STYLE_ID;
  st.textContent = FEATURE_CSS;
  document.head.appendChild(st);
}

function setStep(idx) { steps?.set(idx); }

function currentCells() {
  return buildCells({ mode: 'restoration', records: viewRecords, selected: selectedFdi });
}

function d3dState() {
  return {
    sampleId: currentSample,
    fdis: [...Object.keys(viewRecords).map(Number), ...missingFindings.map(f => Number(f.fdi))],
    findings: missingFindings,
    records: viewRecords,
    selectedFdi,
    planRecord: selectedFdi ? (viewRecords[String(selectedFdi)] || null) : null,
  };
}

function syncD3D() { d3d?.update(d3dState()); }

function rtypeLabel(v) { return RTYPE_ZH[v] || v || '—'; }
function needLabel(v) { return NEED_ZH_FULL[v] || v || '—'; }

// ── 第二步：全口牙位图 ──────────────────────────────────────
function renderTeeth() {
  chart?.update(currentCells());
  syncD3D();
  $('legendRestoration').innerHTML = renderLegend('restoration');
  const humanCount = Object.values(records).filter(r => r.source === 'human').length;
  const confirmed = Object.values(records).filter(r =>
    r.need_status === 'CONFIRMED_NEED' || r.need_status === 'TREATED').length;
  const versionText = viewVersion === 'current' ? `v${recordVersion}` : `历史 v${viewVersion}`;
  $('rteethMeta').innerHTML = `
    <div class="d-count"><b>${Object.keys(viewRecords).length}</b><span>本版本记录牙位</span></div>
    <div class="d-count"><b>${humanCount}</b><span>医生记录（当前）</span></div>
    <div class="d-count"><b>${confirmed}</b><span>已确认需要处理</span></div>
    <div class="d-count"><b>${esc(versionText)}</b><span>当前展示版本</span></div>`;
}

// ── 第三步：单牙示意 + 方案字段 + 编辑器 ────────────────────
function renderSingleTooth() {
  const body = $('singleToothR');
  if (!currentSample || !selectedFdi) {
    body.innerHTML = '<div class="rf-empty">在牙弓图上选择牙位后显示该牙的结构示意</div>';
    return;
  }
  const rec = viewRecords[String(selectedFdi)];
  const state = rec?.restoration_type || 'NO_RECORD';
  body.innerHTML = renderSingleToothSVG({
    mode: 'restoration', fdi: selectedFdi, state,
    label: rtypeLabel(state), surfaces: rec?.surfaces || '',
  });
  const parsed = parseSurfaces(rec?.surfaces || '');
  $('surfaceNotice').innerHTML = parsed.length
    ? `面位来自医生记录「${esc(rec.surfaces)}」，逐字识别为 ${parsed.map(s => esc(s)).join('、')}；这是文本标注，不是几何测量，也不是 CAD 修复体。`
    : '当前牙位没有可逐字识别的牙面数据，示意只标记牙位，不标注任何牙面区域。示意图不是 CAD 修复体，也不是临床设计结果。';
}

function renderPlanVisual() {
  const body = $('planVisual');
  if (!currentSample || !selectedFdi) {
    body.innerHTML = '<div class="rf-empty">选择牙位后显示修复方案字段与版本</div>';
    return;
  }
  const rec = viewRecords[String(selectedFdi)];
  if (!rec) {
    body.innerHTML = `<div class="rf-empty">FDI ${selectedFdi} · ${esc(fdiName(selectedFdi))}<br>本版本没有该牙位的修复记录（不等于原生牙体）</div>`;
    return;
  }
  const parsed = parseSurfaces(rec.surfaces || '');
  const area = rec.surfaces
    ? `${esc(rec.surfaces)}${parsed.length ? `（逐字识别：${parsed.map(esc).join(' / ')}）` : '（无逐字可识别面位，不标注牙面）'}`
    : '无牙面数据（不标注牙面）';
  const evidence = (rec.evidence || []).map(e =>
    `<div class="d-evidence"><b>${esc(e.kind)}</b> · ${esc(e.source || '—')} · ${esc(e.detail || '')}</div>`).join('')
    || '<div class="d-empty-inline">无证据记录</div>';
  const version = viewVersion === 'current' ? `v${recordVersion}（当前）` : `v${viewVersion}（历史查看）`;
  body.innerHTML = `
    <div class="d-detail-head"><span class="badge b-neutral">FDI ${selectedFdi}</span>
      <b>${esc(fdiName(selectedFdi))}</b></div>
    <div class="d-plan-card">
      <div><span class="field"><span>修复类型：</span>${esc(rtypeLabel(rec.restoration_type))}</span>
        <span class="field"><span>涉及牙位：</span>${selectedFdi}</span></div>
      <div><span class="field"><span>涉及区域：</span>${area}</span></div>
      <div><span class="field"><span>材料：</span>${esc(rec.material || '未记录')}</span>
        <span class="field"><span>需求状态：</span>${esc(needLabel(rec.need_status))}</span></div>
      <div><span class="field"><span>来源：</span>${esc(rec.source === 'human' ? '医生记录' : rec.source === 'upstream_import' ? '上游导入' : rec.source)}</span>
        <span class="field"><span>更新：</span>${esc(rec.updated_at || '—')}</span></div>
      <div><span>医生备注：</span>${rec.note ? esc(rec.note) : '—'}</div>
    </div>
    <div class="d-detail-grid" style="margin-top:8px">
      <span class="k">当前版本</span><span class="v">v${recordVersion}</span>
      <span class="k">正在查看</span><span class="v">${esc(version)}</span>
      <span class="k">历史版本</span><span class="v">${historyRows.length} 个（见第四步）</span>
    </div>
    <div class="d-block"><div class="d-block-title">记录证据</div>${evidence}</div>`;
}

function renderEditor() {
  const body = $('reditBody');
  if (!currentSample) {
    $('reditTarget').textContent = '未选择病例';
    body.innerHTML = '<div class="rf-empty">先在第一步选择病例</div>';
    return;
  }
  if (!selectedFdi) {
    $('reditTarget').textContent = '未选择牙位';
    body.innerHTML = '<div class="rf-empty">在牙弓图上点选一个牙位（如 36），即可查看现有信息并记录</div>';
    return;
  }
  const rec = records[String(selectedFdi)];   // 编辑永远针对最新版本
  const historical = viewVersion !== 'current';
  $('reditTarget').textContent = `牙位 ${selectedFdi}${historical ? '（正在查看历史版本，保存写入当前版本）' : ''}`;
  body.innerHTML = `
    ${historical ? '<div class="d-notice-soft" style="margin-bottom:8px">你正在查看历史版本；下面的编辑框显示<b>当前版本</b>记录，保存会写入新的当前版本。</div>' : ''}
    <div class="kv" style="margin-bottom:10px">
      <span class="k">牙位</span><span class="v mono">${selectedFdi}</span>
      <span class="k">现有记录</span>
      <span class="v">${rec ? `${esc(rtypeLabel(rec.restoration_type))} · ${esc(needLabel(rec.need_status))} · 来源 ${rec.source === 'human' ? '医生记录' : rec.source === 'upstream_import' ? '上游导入' : rec.source}` : '暂无记录（新记录）'}</span>
      ${rec ? `<span class="k">最近更新</span><span class="v">${esc(rec.updated_at || '—')}</span>` : ''}
    </div>
    <div class="rf-editor">
      <div><label>修复体现状（口腔现状）</label>
        <select id="rfetype">
          ${RESTORATION_TYPES.filter(t => t.key !== 'UNKNOWN').map(t =>
            `<option value="${t.key}">${t.label}</option>`).join('')}
        </select></div>
      <div><label>补牙需求状态（工作流）</label>
        <select id="rfeneed">
          ${NEED_STATES.map(n => `<option value="${n.key}">${n.label}</option>`).join('')}
        </select></div>
      <div><label>修复材料</label><input id="rfmaterial" placeholder="composite / amalgam / ceramic…"></div>
      <div><label>面位（自由文本，可空）</label><input id="rfsurfaces" placeholder="MO / OD / D…"></div>
      <div class="full"><label>备注</label>
        <textarea id="rfnote" rows="2" placeholder="缺损描述 / 临床所见（人工输入）"></textarea></div>
      <div class="full" style="display:flex;gap:8px;align-items:center">
        <button class="btn btn-primary" id="rfsave">保存记录（医生确认）</button>
        <span class="hint-row">保存后生成新版本，牙弓图与历史版本同步更新</span>
      </div>
    </div>`;
  if (rec) {
    $('rfetype').value = rec.restoration_type === 'UNKNOWN' ? 'NATURAL' : rec.restoration_type;
    $('rfeneed').value = rec.need_status;
    $('rfmaterial').value = rec.material || '';
    $('rfsurfaces').value = rec.surfaces || '';
    $('rfnote').value = rec.note || '';
  }
  const editBody = $('reditBody');
  if (!editBody._saveBound) {
    editBody._saveBound = true;
    editBody.addEventListener('click', e => {
      if (e.target.closest('#rfsave')) save();
    });
  }
}

// ── 第四步：版本 / 差异 / 方案单 ────────────────────────────
function renderHistory(history) {
  const el = $('rhistory');
  if (!currentSample) {
    el.innerHTML = '<div class="rf-empty">未选择病例</div>';
    $('rhistoryHint').textContent = '—';
    $('rfplan').disabled = true;
    return;
  }
  historyRows = history || [];
  $('rfplan').disabled = !Object.values(records).some(r =>
    r.need_status === 'CONFIRMED_NEED' || r.need_status === 'TREATED');
  $('rhistoryHint').textContent = historyRows.length ? `共 ${historyRows.length} 个版本` : '暂无版本';
  const select = $('rversion');
  const keep = viewVersion === 'current' ? 'current' : String(viewVersion);
  select.innerHTML = '<option value="current">当前版本（实时）</option>' + historyRows.map(h =>
    `<option value="${h.version}">v${h.version} · ${esc(h.written_at || '')}${h.restored_from ? ` · 恢复自 v${h.restored_from}` : ''}</option>`).join('');
  select.value = [...select.options].some(o => o.value === keep) ? keep : 'current';
  if (select.value !== keep) viewVersion = 'current';

  if (!historyRows.length) {
    el.innerHTML = '<div class="rf-empty">本病例还没有修复记录版本——保存第一条记录后，这里会显示版本历史。</div>';
    return;
  }
  el.innerHTML = historyRows.slice().reverse().map((h, i) => `
    <div class="rf-hist-row ${i === 0 ? 'latest' : ''}">
      <span class="v">v${h.version}</span>
      <span>${esc(h.written_at || '—')}</span>
      <span class="rf-kv">${h.written_by === 'human' ? '医生记录' : esc(h.written_by || '—')}${h.restored_from ? ` · 恢复自 v${h.restored_from}` : ''} · ${h.record_count} 个牙位记录</span>
      ${i === 0 ? '<span class="badge b-success">当前</span>'
        : `<button class="btn btn-sm btn-ghost rf-restore" data-version="${h.version}">恢复到 v${h.version}</button>`}
    </div>`).join('') +
    '<div class="small muted" style="margin-top:6px">恢复会以新版本形式追加（不删除任何历史记录），可在结果包追溯。</div>';
  el.querySelectorAll('.rf-restore').forEach(btn => {
    btn.addEventListener('click', () => restoreVersion(Number(btn.dataset.version)));
  });
}

function renderDiff() {
  const el = $('rdiff');
  if (!el) return;
  if (viewVersion === 'current' || !prevRecords) {
    el.innerHTML = viewVersion === 'current'
      ? '<div class="d-empty-inline">当前版本：切换上方「查看版本」可比对历史快照与本版本的修改前后差异。</div>'
      : '<div class="d-empty-inline">最早版本，没有可比对的前序版本。</div>';
    return;
  }
  const fdis = new Set([...Object.keys(prevRecords), ...Object.keys(viewRecords)].map(Number));
  const rows = [...fdis].sort((a, b) => a - b).map(fdi => {
    const before = prevRecords[String(fdi)] || null;
    const after = viewRecords[String(fdi)] || null;
    const changes = [];
    for (const [field, label] of DIFF_FIELDS) {
      const a = before?.[field] ?? '';
      const b = after?.[field] ?? '';
      if (a !== b) changes.push(`${label}：<span class="d-diff-del">${esc(a || '空')}</span> → <span class="d-diff-add">${esc(b || '空')}</span>`);
    }
    if (!changes.length) return '';
    return `<div class="d-plan-card ${selectedFdi === fdi ? 'is-changed' : ''}" data-fdi="${fdi}">`
      + `<b>FDI ${fdi} · ${esc(fdiName(fdi))}</b><br>${changes.join('<br>')}</div>`;
  }).filter(Boolean).join('');
  el.innerHTML = `<div class="d-block-title">版本差异：v${viewVersion - 1} → v${viewVersion}</div>`
    + (rows || '<div class="d-empty-inline">两个版本没有字段差异</div>');
  el.querySelectorAll('[data-fdi]').forEach(card => {
    card.addEventListener('click', () => selectTooth(Number(card.dataset.fdi)));
  });
}

async function loadVersion(value) {
  if (!currentSample) return;
  if (value === 'current' || value === 'current') {
    viewVersion = 'current';
    viewRecords = records;
    prevRecords = null;
  } else {
    const version = Number(value);
    try {
      const [cur, prev] = await Promise.all([
        api.restorationRecordsAt(currentSample, version),
        version > 1 ? api.restorationRecordsAt(currentSample, version - 1) : Promise.resolve(null),
      ]);
      viewVersion = version;
      viewRecords = cur.records || {};
      prevRecords = prev?.records || null;
    } catch (e) {
      toast(`读取历史版本失败：${errorMessage(e)}`, 'error');
      viewVersion = 'current';
      viewRecords = records;
      prevRecords = null;
      $('rversion').value = 'current';
    }
  }
  renderTeeth();
  renderSingleTooth();
  renderPlanVisual();
  renderEditor();
  renderDiff();
  $('rversionHint').textContent = viewVersion === 'current'
    ? `当前版本 v${recordVersion}`
    : `正在查看 v${viewVersion}（牙弓图与详情均已切换到该快照）`;
}

async function restoreVersion(version) {
  if (!currentSample) return;
  const fromV = recordVersion;
  try {
    const res = await api.restorationRestore(currentSample, version);
    toast(`已恢复到 v${version} 并生成新版本 v${res.version}（原 v${fromV} 保留在历史中）。`, 'success');
    await reloadState();
  } catch (e) {
    toast(`恢复失败：${errorMessage(e)}`, 'error');
  }
}

// ── 数据加载 ────────────────────────────────────────────────
async function reloadState() {
  const sid = currentSample;
  if (!sid) return;
  try {
    const [state, hist, missing] = await Promise.all([
      api.restorationState(sid),
      api.restorationHistory(sid).catch(() => ({ history: [] })),
      api.sampleMissing(sid).catch(() => null),
    ]);
    missingFindings = missing?.report?.findings || [];
    records = state.records || {};
    recordVersion = state.version || 0;
    viewVersion = 'current';
    viewRecords = records;
    prevRecords = null;
    renderTeeth();
    renderSingleTooth();
    renderPlanVisual();
    renderEditor();
    renderHistory(hist.history || []);
    renderDiff();
  } catch (e) {
    toast(`读取修复档案失败：${errorMessage(e)}`, 'error');
  }
}

async function onCaseSelected(c) {
  selectedCase = c;
  currentSample = c.name;
  selectedFdi = null;
  viewVersion = 'current';
  records = {}; viewRecords = {};
  $('rstep1Name').textContent = c.name;
  $('rstep2Hint').textContent = `病例 ${c.name}${c.jaw ? `（${c.jaw === 'upper' ? '上颌' : '下颌'}）` : ''}`;
  setStep(1);
  await reloadState();
  if (Object.keys(records).length) setStep(2);
  $('rfplanOut').innerHTML = '<div class="rf-empty">确认需求后点「生成修复方案记录单」</div>';
}

function selectTooth(fdi) {
  if (!fdi) return;
  selectedFdi = Number(fdi);
  setStep(2);
  renderTeeth();
  renderSingleTooth();
  renderPlanVisual();
  renderEditor();
  const target = $('reditTarget');
  if (target) target.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

// ── 保存（防重复提交 + 明确反馈） ───────────────────────────
async function save() {
  if (saving) { toast('正在保存中，请稍候。', 'info'); return; }
  if (!currentSample) { toast('请先在第一步选择病例。', 'error'); return; }
  if (!selectedFdi) { toast('请先在牙弓图上选择牙位。', 'error'); return; }
  const btn = $('rfsave');
  saving = true;
  setBusy(btn, true, '保存中…');
  try {
    await api.restorationRecord(currentSample, {
      fdi: selectedFdi,
      restoration_type: $('rfetype').value,
      need_status: $('rfeneed').value,
      material: $('rfmaterial').value.trim(),
      surfaces: $('rfsurfaces').value.trim(),
      note: $('rfnote').value.trim(),
    });
    await reloadState();
    setStep(3);
    toast(`牙位 ${selectedFdi} 记录已保存（新版本 v${recordVersion}），牙弓图与结果包已同步。`, 'success');
  } catch (e) {
    toast(`保存失败：${errorMessage(e)}`, 'error');
  } finally {
    saving = false;
    setBusy(btn, false);
  }
}

// ── 方案单 ──────────────────────────────────────────────────
async function genPlan() {
  if (!currentSample) { toast('请先在第一步选择病例。', 'error'); return; }
  const btn = $('rfplan');
  setBusy(btn, true, '生成中…');
  try {
    const res = await api.restorationPlan(currentSample);
    const plan = res.plan || {};
    const items = (plan.plan_items || []).map(p =>
      `<div class="rf-item"><b>FDI ${p.fdi}</b> ${esc(p.action)}｜材料 ${esc(p.material)}｜面位 ${esc(p.surfaces || '—')}` +
      `${p.note ? `｜${esc(p.note)}` : ''}</div>`).join('');
    const checks = (plan.check_items || []).map(p =>
      `<div class="rf-item"><b>FDI ${p.fdi}</b> 建议临床检查${p.note ? `｜${esc(p.note)}` : ''}</div>`).join('');
    $('rfplanOut').innerHTML =
      `<div class="rf-kv">生成时间 ${esc(plan.generated_at)}（记录 v${plan.annotation_version}）— 已自动进入结果包</div>` +
      (items ? `<div class="section-title" style="margin:10px 0 6px;">已确认修复项</div>${items}` : '') +
      (checks ? `<div class="section-title" style="margin-top:12px">待检查项</div>${checks}` : '') +
      '<div class="rf-note-box">方案=确认记录汇编（非 CAD 指令）；牙位图示意不是修复体几何设计。</div>';
    toast('修复方案记录单已生成并进入结果包。', 'success');
    setStep(3);
  } catch (e) {
    const norm = normalizeError(e);
    $('rfplanOut').innerHTML = `<div class="rf-empty">${esc(errorMessage(e))}${String(norm?.message || '').includes('CONFIRMED') ? '——请先在第三步把需要处理的牙位标记为「已确认需要补牙」并保存。' : ''}</div>`;
    toast(`方案单生成失败：${errorMessage(e)}`, 'error');
  } finally {
    setBusy(btn, false);
  }
}

async function saveSnapshot() {
  if (!currentSample) { toast('请先选择病例。', 'error'); return; }
  const btn = $('restoSnapshot');
  setBusy(btn, true, '保存中…');
  try {
    const res = await api.dentalVisualizationSnapshot(currentSample);
    toast(`图形化结果快照 v${res.version} 已登记进结果包（绑定记录 v${res.snapshot?.restoration?.version ?? '—'}）。`, 'success');
  } catch (e) {
    toast(`图形化结果保存失败：${errorMessage(e)}`, 'error');
  } finally {
    setBusy(btn, false);
  }
}

// ── 挂载 ────────────────────────────────────────────────────
export function mountRestorationFeature() {
  injectStyles();
  steps = mountStepsBar($('restorationSteps'),
    ['选择病例', '选择牙位', '查看方案', '版本历史与结果包'], 0);
  chart = mountArch($('archRestoration'), {
    mode: 'restoration', cells: currentCells(),
    title: '修复方案 · 全口牙位图',
    onSelect: (fdi) => selectTooth(fdi),
  });
  d3d = mountDental3DPanel($('d3dRestoration'), {
    mode: 'restoration',
    onFdiSelect: fdi => selectTooth(fdi),
  });
  $('legendRestoration').innerHTML = renderLegend('restoration');
  renderTeeth();
  $('rversion')?.addEventListener('change', e => loadVersion(e.target.value));
  $('restoSnapshot')?.addEventListener('click', saveSnapshot);
  mountCasePicker($('casePickerMount'), { requireManifest: false, onSelect: c => onCaseSelected(c) });
  $('rfplan').addEventListener('click', genPlan);
}
