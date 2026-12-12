// -*- coding: utf-8 -*-
// 缺牙分析功能模块（RE0-DENTAL-FEATURES-001 · P6 可视化专项整改版）
//
// 步骤式工作流：
//   第一步 选择病例或导入扫描；第二步 确认扫描数据；
//   第三步 **全口牙弓图** + 证据 + 单牙详情（点击牙齿进入详情）；
//   第四步 人工复核（牙列图直接改状态，人工不覆盖 AI 原始结论）。
//
// 图形纪律：牙位颜色只来自 report.findings / annotations 的真实状态；
// 无数据一律显示「未分析」，不画成正常；人工状态用小徽标区分。
import { api, normalizeError } from '/v5/js/api_client.js';
import { mountStepsBar, mountCasePicker, mountImportPanel } from '/v5/js/dental_common.js?v=20261201c';
import { esc, toast, errorMessage, setBusy, jawLabel, registerCleanup } from '/v5/js/ui.js';
import {
  buildCells, renderArchSVG, renderLegend, renderSingleToothSVG,
  mountArch, fdiName, MISSING_STATES,
} from '/v5/js/dental_chart.js?v=20261201p6a';
import { mountDental3DPanel } from '/v5/js/dental_3d_panel.js?v=20261201p7a';

const FEATURE_STYLE_ID = 'missing-feature-style-p6';
const FEATURE_CSS = `
.review-row { display: flex; gap: 8px; align-items: center; margin: 6px 0; flex-wrap: wrap; }
.review-row .fdi-tag { font-weight: 800; min-width: 26px; }
.review-row select, .review-row input { padding: 5px 8px; border: 1px solid var(--line);
                                        border-radius: 8px; font-size: 12.5px; background: var(--surface); }
.review-row input { flex: 1; min-width: 130px; }
.rv-row { cursor: pointer; }
.rv-row:hover { background: var(--surface-2); }
.badge { font-size: 10.5px; font-weight: 800; padding: 1px 8px; border-radius: 999px; }
.b-missing { background: #fbe9e8; color: #b83730; }
.b-suspect { background: #fdf1e2; color: #b46a1c; }
.b-undetermined { background: #eef3f0; color: #475569; }
.b-human { background: #e1f4ee; color: #0a6a59; }
`;

const ZH = Object.fromEntries(MISSING_STATES.map(s => [s.key, s.label]));
const BADGE = { MISSING: 'b-missing', SUSPECTED_MISSING: 'b-suspect', UNDETERMINED: 'b-undetermined' };

let selectedCase = null;
let currentSample = null;
let currentTaskId = null;
let currentReport = { findings: [], jaw: null };
let annotations = {};
let annVersion = 0;
let annTimeline = {};
let steps = null;
let analyzing = false;
let selectedFdi = null;
let viewMode = 'overview';
let chart = null;

// P7 实时化：真实任务事件监听状态（不保存任何推测进度）。
const TASK_STORAGE_KEY = 're0.missing.activeTask';
const PHASE_ZH = {
  load_inputs: '读取分割产物', prepare_slots: '槽位准备', slot_matching: '槽位匹配',
  arch_curve: '弓曲线拟合', bone_evidence: '骨证据', scan_coverage: '扫描覆盖',
  impacted_offset: '阻生偏移', evidence_fusion: '证据构造',
  decision_report: '决策与报告', analysis: '分析汇总', result_package: '结果包登记',
};
const WATCH_EVENTS = ['task_created', 'task_started', 'step_started', 'step_succeeded',
  'step_failed', 'step_skipped', 'task_finished', 'task_failed',
  'task_cancelled', 'task_interrupted'];
let watch = null;
let d3d = null;

const $ = (id) => document.getElementById(id);

function injectStyles() {
  if (document.getElementById(FEATURE_STYLE_ID)) return;
  const st = document.createElement('style');
  st.id = FEATURE_STYLE_ID;
  st.textContent = FEATURE_CSS;
  document.head.appendChild(st);
}

function setStep(idx) { steps?.set(idx); }

function effState(f) {
  const rec = annotations[String(f.fdi)];
  if (rec && rec.source === 'human' && rec.state) return { state: rec.state, human: true };
  return { state: f.state, human: false };
}

function currentCells() {
  return buildCells({
    mode: 'missing',
    findings: currentReport.findings || [],
    annotations,
    jaw: currentReport.jaw || selectedCase?.jaw || null,
    selected: selectedFdi,
  });
}

function d3dState() {
  const findings = currentReport.findings || [];
  return {
    sampleId: currentSample,
    fdis: findings.map(f => Number(f.fdi)),
    findings,
    records: {},
    selectedFdi,
  };
}

function syncD3D() { d3d?.update(d3dState()); }

async function loadAnnotations(sid) {
  try {
    const [res, hist] = await Promise.all([
      api.missingSampleAnnotations(sid),
      api.missingAnnotationHistory(sid).catch(() => ({ timeline: {} })),
    ]);
    annotations = res.records || {};
    annVersion = res.version || 0;
    annTimeline = hist.timeline || {};
    // 历史分析结果也要能直接复核：使用磁盘上真实存在的 task_id，
    // 不为复核凭空发起一次新的分析任务。
    if (sid === currentSample && res.task_id) currentTaskId = res.task_id;
  } catch (e) {
    annotations = {}; annVersion = 0; annTimeline = {};
  }
}

// ── 第二步：确认扫描数据 ────────────────────────────────────
function renderStep2() {
  const body = $('step2Body');
  if (!selectedCase) {
    $('step2Name').textContent = '未选择病例';
    body.innerHTML = '<div class="empty-inline">在第一步选择病例后，这里会显示扫描文件与颌位信息</div>';
    return;
  }
  $('step2Name').textContent = selectedCase.name;
  if (!selectedCase.has_manifest) {
    body.innerHTML = `
      <div class="notice" style="margin-bottom:10px"><span class="i">!</span>
        <span>该病例缺少 manifest.json（早期样本），<b>无法执行新的缺牙分析</b>；
        仅可查看历史分析结果（不伪造颌位与扫描信息）。</span></div>
      <div class="kv">
        <span class="k">病例</span><span class="v mono">${esc(selectedCase.name)}</span>
        <span class="k">分割产物</span><span class="v">历史遗留（无 manifest）</span>
        <span class="k">可执行操作</span><span class="v">仅查看下方历史分析结果</span>
      </div>`;
    return;
  }
  const file = selectedCase.input_path
    ? String(selectedCase.input_path).split(/[\\/]/).pop() : '';
  const warns = selectedCase.warnings || [];
  const jawAuto = selectedCase.jaw || '';
  body.innerHTML = `
    <div class="kv">
      <span class="k">病例</span><span class="v mono">${esc(selectedCase.name)}</span>
      <span class="k">扫描文件</span><span class="v mono">${esc(file || '未登记（旧样本）')}</span>
      <span class="k">牙位数量</span><span class="v">${esc(selectedCase.tooth_count)} 颗</span>
      <span class="k">颌位</span><span class="v">${jawAuto ? `${esc(jawLabel(jawAuto))}（系统自动识别）` : '未识别——请手动选择'}</span>
      <span class="k">网格警告</span><span class="v">${warns.length ? esc(warns.slice(0, 3).join('；')) : '无'}</span>
    </div>
    <div class="row" style="margin-top:12px;gap:8px;align-items:center">
      <label class="small muted" for="jaw">分析颌位</label>
      <select id="jaw" style="padding:7px 10px;border:1px solid var(--line);border-radius:8px;font-size:13px">
        <option value="lower" ${jawAuto === 'lower' ? 'selected' : ''}>下颌</option>
        <option value="upper" ${jawAuto === 'upper' ? 'selected' : ''}>上颌</option>
      </select>
      <button class="btn btn-primary" id="analyze">执行缺牙分析</button>
      <span class="hint-row" id="analyzeHint">分析约需数秒，完成后自动展示结果</span>
    </div>
    ${warns.length ? '<div class="notice" style="margin-top:10px"><span class="i">!</span><span>该病例存在网格警告，分析结论中「证据不足」牙位可能增多——请结合人工复核确认。</span></div>' : ''}`;
  const step2Body = $('step2Body');
  if (!step2Body._analyzeBound) {
    step2Body._analyzeBound = true;
    step2Body.addEventListener('click', e => {
      if (e.target.closest('#analyze')) analyze();
    });
  }
}

// ── 第三步：牙列图 + 证据 + 单牙详情 ────────────────────────
function renderCounts(findings) {
  const eff = f => effState(f).state;
  const count = s => findings.filter(f => eff(f) === s).length;
  const items = [
    ['分析牙位', findings.length], ['在位', count('PRESENT')], ['缺失', count('MISSING')],
    ['疑似缺失', count('SUSPECTED_MISSING')], ['证据不足', count('UNDETERMINED')],
    ['视野外', count('OUT_OF_SCAN')], ['阻生/未萌出', count('IMPACTED_OR_UNERUPTED')],
  ];
  $('missingCounts').innerHTML = items.map(([label, n]) =>
    `<div class="d-count"><b>${n}</b><span>${label}</span></div>`).join('');
}

function render(sid, report) {
  if (!$('archMissing')) return;
  currentReport = report || { findings: [], jaw: null };
  const findings = [...(currentReport.findings || [])].sort((a, b) => a.fdi - b.fdi);
  if (!findings.some(f => Number(f.fdi) === selectedFdi)) {
    const notable = findings.find(f => effState(f).state !== 'PRESENT');
    selectedFdi = notable ? Number(notable.fdi) : (findings[0] ? Number(findings[0].fdi) : null);
  }
  chart?.update(currentCells());
  syncD3D();
  $('legendMissing').innerHTML = renderLegend('missing');
  renderCounts(findings);
  const jawText = currentReport.jaw ? jawLabel(currentReport.jaw) : '未标注颌位';
  $('missingDataHint').textContent = `${sid || '未选择病例'} · ${jawText} · ${findings.length} 个牙位结论 · 标注 v${annVersion}`;

  const notable = findings.filter(f => effState(f).state !== 'PRESENT' && effState(f).state !== 'UNSUPPORTED');
  $('findingCount').textContent = notable.length ? `${notable.length} 个需关注牙位` : '未发现异常牙位';
  $('findings').innerHTML = (notable.length ? notable : findings.slice(0, 6)).map(f => {
    const eff = effState(f);
    const badge = BADGE[eff.state] ? `<span class="badge ${BADGE[eff.state]}">${ZH[eff.state] || eff.state}</span>`
      : `<span class="badge b-undetermined">${ZH[eff.state] || eff.state}</span>`;
    const human = eff.human ? '<span class="badge b-human">人工确认</span>' : '';
    const ev = (f.evidence || []).map(e => `${e.kind}:${e.value}`).join('、') || '—';
    return `<div class="finding rv-row" data-fdi="${f.fdi}"><span class="fdi">${f.fdi}</span>${badge}${human}` +
      `<span>置信 ${f.confidence ?? '?'}｜证据：${esc(ev)}</span>` +
      `<span style="color:var(--ink-3)">${esc((f.rationale || '').slice(0, 80))}</span></div>`;
  }).join('') || '<div class="empty">无异常牙位</div>';
  $('findings').querySelectorAll('.rv-row').forEach(row => {
    row.addEventListener('click', () => selectTooth(Number(row.dataset.fdi)));
  });

  const gaps = notable.filter(f => ['MISSING', 'SUSPECTED_MISSING'].includes(effState(f).state));
  $('positions').innerHTML = gaps.length ? gaps.map(f => {
    const pe = f.position_estimate || {};
    return `<div class="finding"><span class="fdi">${f.fdi}</span>` +
      `<span>${pe.center_mm != null ? `估计中心 ${esc(JSON.stringify(pe.center_mm))}` : '无空间估计'}` +
      `（${esc(pe.method || '—')}，置信 ${pe.confidence ?? '?'}）</span></div>`;
  }).join('') : `<div class="empty">没有发现缺失或疑似缺失的牙位</div>`;

  renderSelected();
  renderReview(notable);
}

function renderSelected() {
  const target = $('singleTooth');
  const detail = $('toothDetail');
  if (!target || !detail) return;
  if (!selectedFdi) {
    $('mdTarget').textContent = '未选择牙位';
    target.innerHTML = '<div class="empty">点击上方牙弓图中的任意牙齿查看证据与复核信息</div>';
    detail.innerHTML = '';
    $('mdReviewRow').hidden = true;
    return;
  }
  const f = (currentReport.findings || []).find(x => Number(x.fdi) === selectedFdi) || null;
  const ann = annotations[String(selectedFdi)] || null;
  const eff = f ? effState(f) : (ann && ann.source === 'human'
    ? { state: ann.state, human: true } : { state: 'NONE', human: false });
  const stateLabel = ZH[eff.state] || (eff.state === 'NONE' ? '未分析（无数据）' : eff.state);
  const timeline = annTimeline[String(selectedFdi)] || [];
  const aiState = f ? f.state : (timeline.find(x => x.source === 'auto')?.state || null);
  $('mdTarget').textContent = `FDI ${selectedFdi} · ${fdiName(selectedFdi)}`;
  target.innerHTML = renderSingleToothSVG({
    mode: 'missing', fdi: selectedFdi, state: eff.state,
    label: stateLabel, human: eff.human, aiState,
  });
  const evidence = (f?.evidence || []).map(e =>
    `<div class="d-evidence"><b>${esc(e.kind)}</b> value=${esc(e.value)} ` +
    `<span class="src">source=${esc(e.source || '—')}</span><br>${esc(e.detail || '')}</div>`).join('')
    || '<div class="d-empty-inline">该牙位没有登记证据（未分析或证据为空）</div>';
  const note = ann?.note || '';
  const history = timeline.length
    ? `<ol class="d-timeline">${timeline.slice().reverse().map(h =>
      `<li>v${h.version} · ${esc(h.state || '—')} · ${h.source === 'human' ? '人工复核' : 'AI 原始'} · ${esc(h.updated_at || h.written_at || '')}${h.note ? ` · ${esc(h.note)}` : ''}</li>`).join('')}</ol>`
    : '<div class="d-empty-inline">暂无标注修改记录</div>';
  detail.innerHTML = `
    <div class="d-detail-grid">
      <span class="k">FDI 编号</span><span class="v">${selectedFdi} · ${esc(fdiName(selectedFdi))}</span>
      <span class="k">当前状态</span><span class="v">${esc(stateLabel)}</span>
      <span class="k">AI 原始判断</span><span class="v">${esc(aiState || '无分析记录')}</span>
      <span class="k">人工复核结果</span><span class="v">${eff.human ? esc(ann?.state || '—') : '未复核（当前展示 AI 结论）'}</span>
      <span class="k">置信度 / 规则</span><span class="v">${f ? `${esc(f.confidence ?? '?')} / ${esc(f.rule || '—')}` : '—'}</span>
      <span class="k">复核备注</span><span class="v">${note ? esc(note) : '—'}</span>
      <span class="k">标注版本</span><span class="v">v${annVersion}${timeline.length ? ` · 该牙 ${timeline.length} 条记录` : ''}</span>
    </div>
    <div class="d-block"><div class="d-block-title">相关证据（来自分析报告）</div>${evidence}</div>
    <div class="d-block"><div class="d-block-title">分析依据</div><div class="d-evidence">${esc(f?.rationale || '该牙位无分析依据记录')}</div></div>
    <div class="d-block"><div class="d-block-title">历史修改记录（标注版本链）</div>${history}</div>
    <div class="d-block"><a class="btn btn-sm btn-quiet" href="/v5/pages/viewer.html?sample=${encodeURIComponent(currentSample || '')}">查看该病例真实三维影像（三维工作站） →</a></div>`;
  $('mdState').innerHTML = Object.keys(ZH).map(s =>
    `<option value="${s}" ${s === eff.state ? 'selected' : ''}>${ZH[s]}</option>`).join('');
  $('mdNote').value = note;
  $('mdReviewRow').dataset.fdi = String(selectedFdi);
  $('mdReviewRow').hidden = false;
}

function setView(mode) {
  viewMode = mode;
  $('missingViewTabs')?.querySelectorAll('button').forEach(b =>
    b.classList.toggle('active', b.dataset.view === mode));
  if ($('missingDetailPanel')) $('missingDetailPanel').hidden = mode !== 'detail';
  if ($('missingListPanel')) $('missingListPanel').hidden = mode === 'detail';
}

function selectTooth(fdi, switchView = true) {
  if (!fdi) return;
  selectedFdi = Number(fdi);
  if (switchView) setView('detail');
  chart?.update(currentCells());
  syncD3D();
  renderSelected();
}

function setStep3Hint(text) { $('step3Hint').textContent = text; }

// ── 第四步：人工复核 ────────────────────────────────────────
function renderReview(notable) {
  if (!$('review')) return;
  const undet = notable.filter(f => effState(f).state === 'UNDETERMINED').length;
  const head = `人工复核区（标注 v${annVersion}）：<span class="mark">` +
    `${undet ? `${undet} 个「证据不足」牙位待复核` : '本次无需复核项'}</span>——` +
    `可直接点击牙弓图选牙复核；人工确认写入版本链，不会被自动分析覆盖。`;
  const rows = notable.length ? notable.map(f => {
    const eff = effState(f);
    const opts = Object.keys(ZH).map(s =>
      `<option value="${s}" ${s === eff.state ? 'selected' : ''}>${ZH[s]}</option>`).join('');
    const rec = annotations[String(f.fdi)];
    return `<div class="review-row rv-row" data-fdi="${f.fdi}">` +
      `<span class="fdi-tag">${f.fdi}</span>` +
      `<select class="rv-state">${opts}</select>` +
      `<input class="rv-note" placeholder="备注（可空）" value="${esc(rec?.note || '')}">` +
      `<button class="btn btn-sm rv-save">保存复核</button>` +
      (eff.human ? '<span class="badge b-human">人工</span>' : '') + '</div>';
  }).join('') : '';
  $('review').innerHTML = head + rows;
  $('review').querySelectorAll('.rv-row').forEach(row => {
    row.addEventListener('click', e => {
      if (!e.target.closest('.rv-save')) selectTooth(Number(row.dataset.fdi));
    });
  });
  $('review').querySelectorAll('.rv-save').forEach(btn => {
    btn.addEventListener('click', e => {
      e.stopPropagation();
      saveAnnotation(btn.closest('.review-row'));
    });
  });
}

async function saveAnnotation(row) {
  const fdi = Number(row.dataset.fdi);
  if (!fdi) { toast('请先在牙弓图上选择牙位。', 'error'); return; }
  const state = row.querySelector('.rv-state').value;
  const note = row.querySelector('.rv-note').value.trim();
  if (!currentSample) { toast('请先选择病例。', 'error'); return; }
  const btn = row.querySelector('.rv-save');
  setBusy(btn, true, '保存中…');
  try {
    const res = await api.missingAnnotateSample(currentSample, fdi, state, note);
    annVersion = res.version ?? annVersion;
    await loadAnnotations(currentSample);
    const fresh = await api.sampleMissing(currentSample);
    render(currentSample, fresh.report || {});
    chart?.update(currentCells());   // 保存后立即反映到牙弓图
    toast(`FDI ${fdi} 复核已保存（标注 v${annVersion}），牙弓图与结果包已同步。`, 'success');
  } catch (e) {
    toast(`人工标注失败：${errorMessage(e)}`, 'error');
  } finally {
    setBusy(btn, false);
  }
}

// ── P7 实时任务监听（SSE 优先，断线降级任务快照轮询） ──────
function renderRealtime(statusText = '') {
  const panel = $('realtimePanel');
  if (!panel) return;
  if (!watch && !statusText) { panel.hidden = true; return; }
  panel.hidden = false;
  $('realtimeStatus').textContent = statusText || watch?.status || '任务未启动';
  const phases = watch?.phases || {};
  const rows = Object.entries(phases).map(([key, v]) => {
    const cls = v.status === 'done' ? 'done' : v.status === 'failed' ? 'failed' : 'running';
    const glyph = v.status === 'done' ? '✓' : v.status === 'failed' ? '!' : '·';
    return `<span class="d-phase ${cls}" title="${esc(v.detail || '')}"><i></i>${glyph} ${esc(PHASE_ZH[key] || key)}</span>`;
  }).join('');
  $('realtimePhases').innerHTML = rows || '<span class="d-hint">等待真实任务事件…</span>';
}

function stopWatching() {
  if (!watch) return;
  try { watch.es?.close(); } catch (_) { /* 已关闭 */ }
  if (watch.timer) clearInterval(watch.timer);
  if (watch.sampleId === currentSample) sessionStorage.removeItem(TASK_STORAGE_KEY);
  watch = null;
  renderRealtime();
}

function handleTaskEvent(ev) {
  if (!watch || String(ev.task_id || '') !== String(watch.taskId)) return;
  const seq = Number(ev.event_id || 0);
  if (seq && seq <= watch.lastEventId) return;       // 重复/乱序事件水位
  if (seq) watch.lastEventId = seq;
  const type = String(ev.event_type || '');
  const step = String(ev.step_id || '');
  const detail = String(ev.detail || '');
  if (step && type === 'step_started') watch.phases[step] = { status: 'running', detail };
  if (step && type === 'step_succeeded') watch.phases[step] = { status: 'done', detail };
  if (step && type === 'step_failed') watch.phases[step] = { status: 'failed', detail };
  if (type === 'task_started') watch.status = '任务已提交，等待真实阶段事件';
  if (type === 'task_finished') { finishWatch(true, detail); return; }
  if (type === 'task_failed' || type === 'task_cancelled' || type === 'task_interrupted') {
    finishWatch(false, detail || type); return;
  }
  renderRealtime();
}

async function finishWatch(ok, detail = '') {
  if (!watch || watch.finished) return;
  const taskId = watch.taskId;
  const sampleId = watch.sampleId;
  watch.finished = true;
  watch.status = ok ? '分析完成（真实终态）' : `分析失败：${detail || '未知原因'}`;
  try { watch.es?.close(); } catch (_) { /* noop */ }
  if (watch.timer) clearInterval(watch.timer);
  renderRealtime();
  analyzing = false;
  if (sampleId !== currentSample) return;            // 旧任务不得污染新病例
  sessionStorage.removeItem(TASK_STORAGE_KEY);
  if (!ok) {
    setStep3Hint(`分析失败：${detail || '任务未成功'}`);
    setBusy($('analyze'), false);
    analyzeHintRestore();
    toast(`分析失败：${detail || '任务未成功'}（失败已如实记录）`, 'error');
    return;
  }
  try {
    await loadAnnotations(sampleId);
    const fresh = await api.sampleMissing(sampleId);
    currentReport = fresh.report || { findings: [], jaw: $('jaw')?.value || null };
    render(sampleId, currentReport);
    setStep3Hint(`分析完成（${(currentReport.findings || []).length} 个牙位）`);
    setStep(3);
    toast('分析完成，牙弓图已按真实报告更新。', 'success');
  } catch (e) {
    setStep3Hint('任务完成但报告读取失败');
    toast(`报告读取失败：${errorMessage(e)}`, 'error');
  } finally {
    setBusy($('analyze'), false);
    analyzeHintRestore();
  }
}

function analyzeHintRestore() {
  const el = $('analyzeHint');
  if (el) el.textContent = '分析约需数秒，完成后自动展示结果';
}

function pollTaskSnapshot() {
  if (!watch || watch.finished) return;
  const { taskId } = watch;
  api.task(taskId).then(payload => {
    if (!watch || watch.taskId !== taskId || watch.finished) return;
    const task = payload?.task || payload || {};
    (task.events || []).forEach(handleTaskEvent);
    const status = String(task.status || '');
    if (['COMPLETED', 'FAILED', 'CANCELLED', 'INTERRUPTED'].includes(status)) {
      const fail = status !== 'COMPLETED';
      finishWatch(!fail, fail ? (task.error || status) : '任务已完成');
    } else if (watch.reconnecting) {
      watch.status = `SSE 断开，已通过任务快照恢复（${status}）`;
      renderRealtime();
    }
  }).catch(() => { /* 轮询失败保持上次真实状态，不伪造进度 */ });
}

function beginWatch(taskId, sampleId) {
  stopWatching();
  watch = {
    taskId, sampleId, es: null, timer: null, lastEventId: 0,
    phases: {}, status: '任务已提交，等待真实阶段事件',
    reconnecting: false, finished: false,
  };
  sessionStorage.setItem(TASK_STORAGE_KEY, JSON.stringify({ taskId, sampleId }));
  renderRealtime();
  try {
    const es = api.eventSource(taskId);
    watch.es = es;
    WATCH_EVENTS.forEach(type => es.addEventListener(type, e => {
      try { handleTaskEvent(JSON.parse(e.data)); } catch (_) { /* 忽略非法事件帧 */ }
    }));
    es.onerror = () => {
      if (!watch || watch.taskId !== taskId || watch.finished) return;
      try { es.close(); } catch (_) { /* noop */ }
      watch.reconnecting = true;
      if (!watch.timer) watch.timer = setInterval(pollTaskSnapshot, 2000);
      pollTaskSnapshot();
    };
  } catch (_) {
    watch.reconnecting = true;
    watch.timer = setInterval(pollTaskSnapshot, 2000);
    pollTaskSnapshot();
  }
}

async function resumeWatchIfActive(sampleId) {
  let saved = null;
  try { saved = JSON.parse(sessionStorage.getItem(TASK_STORAGE_KEY) || 'null'); } catch (_) { /* noop */ }
  if (!saved || saved.sampleId !== sampleId) return;
  try {
    const payload = await api.task(saved.taskId);
    const task = payload?.task || payload || {};
    if (['COMPLETED', 'FAILED', 'CANCELLED', 'INTERRUPTED'].includes(String(task.status || ''))) {
      sessionStorage.removeItem(TASK_STORAGE_KEY);
      finishWatch(String(task.status) === 'COMPLETED', task.error || task.status);
      return;
    }
    currentTaskId = saved.taskId;
    beginWatch(saved.taskId, sampleId);
    analyzing = true;
    setBusy($('analyze'), true, '分析中…');
  } catch (_) {
    sessionStorage.removeItem(TASK_STORAGE_KEY);   // 任务不存在，按无任务处理
  }
}

// ── 分析（防重复提交；P7 改为真实异步任务 + SSE） ───────────
async function analyze() {
  if (analyzing) { toast('分析正在进行中，请稍候。', 'info'); return; }
  if (!currentSample) { toast('请先在第一步选择病例。', 'error'); return; }
  if (selectedCase && selectedCase.has_manifest === false) {
    toast('该病例缺少分割产物（manifest），不能执行新分析——仅可查看历史结果。', 'error');
    return;
  }
  const sid = currentSample;
  const jaw = $('jaw')?.value || 'lower';
  const btn = $('analyze');
  analyzing = true;
  setBusy(btn, true, '分析中…');
  $('analyzeHint').textContent = '任务已提交，正在接收真实阶段事件…';
  setStep(2);
  try {
    const res = await api.missingAnalyzeAsync(sid, jaw);
    currentSample = sid;
    currentTaskId = res.task_id || null;
    selectedFdi = null;
    beginWatch(currentTaskId, sid);
    setStep3Hint('分析任务运行中 · 等待真实阶段事件');
    toast('分析任务已提交；牙弓图将在真实报告落盘后一次性更新。', 'info');
  } catch (e) {
    normalizeError(e);
    analyzing = false;
    setBusy(btn, false);
    analyzeHintRestore();
    setStep3Hint('分析提交失败');
    toast(`分析提交失败：${errorMessage(e)}（未伪造任务或结果）`, 'error');
  }
}

// ── 选择病例 → 回读既有分析（刷新恢复） ─────────────────────
async function onCaseSelected(c) {
  stopWatching();
  selectedCase = c;
  currentSample = c.name;
  currentTaskId = null;
  selectedFdi = null;
  setView('overview');
  renderStep2();
  setStep(1);
  setStep3Hint('等待分析');
  try {
    const res = await api.sampleMissing(c.name);
    await loadAnnotations(c.name);
    render(c.name, res.report || {});
    const n = (res.report?.findings || []).length;
    setStep3Hint(c.has_manifest === false
      ? `历史分析结果（${n} 个牙位）——该病例无法重新分析，仅可查看与复核`
      : `已有分析结果（${n} 个牙位）——可直接复核或重新分析`);
    setStep(3);
  } catch (e) {
    const norm = normalizeError(e);
    if (norm && norm.errorCode === 'not_analyzed') {
      currentReport = { findings: [], jaw: c.jaw || null };
      annotations = {}; annVersion = 0; annTimeline = {};
      chart?.update(currentCells());
      syncD3D();
      $('legendMissing').innerHTML = renderLegend('missing');
      renderCounts([]);
      $('missingDataHint').textContent = `${c.name} · 尚未执行缺牙分析（牙位显示为「未分析」，不是正常）`;
      $('findings').innerHTML = '<div class="empty">尚未分析</div>';
      $('positions').innerHTML = '<div class="empty">尚未分析</div>';
      $('review').innerHTML = '人工复核区：<span class="mark">请先完成分析</span>';
      renderSelected();
      setStep3Hint('不可用：尚无分析结果');
    } else {
      toast(`读取既有分析失败：${errorMessage(e)}`, 'error');
    }
  }
  // 刷新/重新选中的病例若有在途任务，从服务端任务快照恢复监听。
  await resumeWatchIfActive(c.name);
}

async function saveSnapshot() {
  if (!currentSample) { toast('请先选择病例。', 'error'); return; }
  const btn = $('missingSnapshot');
  setBusy(btn, true, '保存中…');
  try {
    const res = await api.dentalVisualizationSnapshot(currentSample);
    toast(`图形化结果快照 v${res.version} 已登记进结果包（含缺牙与补牙数据版本）。`, 'success');
  } catch (e) {
    toast(`图形化结果保存失败：${errorMessage(e)}`, 'error');
  } finally {
    setBusy(btn, false);
  }
}

// ── 挂载 ────────────────────────────────────────────────────
let _mounted = false;

export function mountMissingFeature() {
  if (_mounted) return;
  _mounted = true;
  injectStyles();
  registerCleanup(stopWatching);

  steps = mountStepsBar($('missingSteps'),
    ['选择病例', '确认扫描数据', '执行分析', '复核与保存'], 0);

  chart = mountArch($('archMissing'), {
    mode: 'missing',
    cells: currentCells(),
    title: '缺牙分析 · 全口牙弓图',
    onSelect: (fdi) => selectTooth(fdi),
  });
  d3d = mountDental3DPanel($('d3dMissing'), {
    mode: 'missing',
    onFdiSelect: fdi => selectTooth(fdi),
  });
  $('legendMissing').innerHTML = renderLegend('missing');
  renderCounts([]);
  setView('overview');
  $('missingViewTabs')?.addEventListener('click', e => {
    const b = e.target.closest('button[data-view]');
    if (b) setView(b.dataset.view);
  });
  $('mdSave')?.addEventListener('click', e => {
    e.stopPropagation();
    saveAnnotation($('mdReviewRow'));
  });
  $('missingSnapshot')?.addEventListener('click', saveSnapshot);

  const picker = mountCasePicker($('casePickerMount'), {
    requireManifest: true,
    onSelect: c => onCaseSelected(c),
  });

  let importMounted = false;
  let importStartedWithCase = null;
  const tabs = $('srcTabs');
  function switchTab(src) {
    const btn = tabs?.querySelector(`[data-src="${src}"]`);
    if (!btn) return;
    [...tabs.children].forEach(x => x.classList.toggle('active', x === btn));
    const isImport = src === 'import';
    $('importMount').hidden = !isImport;
    $('casePickerMount').hidden = isImport;
    if (isImport && !importMounted) {
      importMounted = true;
      mountImportPanel($('importMount'), {
        onImported: (sampleId, payload) => {
          if (payload?.status !== 'COMPLETED') {
            toast(`病例 ${sampleId} 的分割任务未成功（${payload?.status || '?'}）——请在分割工作区查看原因。`, 'error');
            return;
          }
          if (selectedCase && selectedCase.name !== importStartedWithCase) {
            toast(`分割完成，新病例 ${sampleId} 可用——你正在查看其他病例，已保留当前选择。`, 'info');
            return;
          }
          switchTab('cases');
          picker?.refresh(true).then(() => {
            if (picker?.selectByName(sampleId)) {
              toast(`分割完成，已自动选中新病例 ${sampleId}——确认第二步信息后即可执行缺牙分析。`, 'success');
            } else {
              toast(`分割完成，新病例 ${sampleId} 已生成——请刷新病例列表后选择。`, 'info');
            }
          });
        },
      });
    }
  }
  tabs?.addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.dataset.src === 'import') importStartedWithCase = selectedCase?.name || null;
    switchTab(b.dataset.src);
  });
}

if (document.getElementById('archMissing')) {
  mountMissingFeature();
}
