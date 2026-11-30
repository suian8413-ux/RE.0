// -*- coding: utf-8 -*-
// 缺牙分析功能模块(RE0-DENTAL-FEATURES-001 · P4 集成契约版)
//
// 与 UI 主题 AI 的协作契约(见 MAIN_TREE_INTEGRATION_PLAN.md §missing.html):
//   - 页面已有标准挂接 ID(sid / load / teeth / findings / review / positions /
//     caseKv)→ 本模块直接绑定,**不改主题页面结构**;
//   - 页面缺少颌位选择器(#jaw)或「执行七态分析」按钮(#analyze)→ 本模块
//     自行创建并插入查询行(主题侧零改动);
//   - 页面完全没有功能骨架(如未来新壳)→ 本模块自建骨架后挂接;
//   - 功能样式(review-row / human-dot / 七态宫格配色)由本模块运行时注入,
//     不污染主题 CSS 文件;
//   - 挂接入口:`import { mountMissingFeature } from '/v5/js/missing_feature.js'`
//     后调用 mountMissingFeature();页面存在 #teeth 时 import 即自动挂载。
//
// 功能内容(与 RE0-DENTAL-FEATURES-001/MISSING_TOOTH_IMPLEMENTATION_REPORT.md §3.7 一致):
//   执行七态分析(真实 TaskService 任务)→ 七态宫格 + 证据明细 →
//   人工复核回写(annotations 版本链,human 不可被 auto 覆盖)→ 人工标注叠加展示。
import { api, normalizeError } from '/v5/js/api_client.js';

const FEATURE_STYLE_ID = 'missing-feature-style';

const FEATURE_CSS = `
.tooth { position: relative; }
.tooth .human-dot { position: absolute; top: 2px; right: 4px; font-size: 9px;
                    color: #0d9488; font-weight: 800; }
.t-outofscan { background: #eff6ff; border-color: #bfdbfe; } .t-outofscan .st { color: #1d4ed8; }
.t-impacted { background: #faf5ff; border-color: #e9d5ff; } .t-impacted .st { color: #7e22ce; }
.b-human { background: #ccfbf1; color: #0f766e; }
.review-row { display: flex; gap: 8px; align-items: center; margin: 6px 0; flex-wrap: wrap; }
.review-row .fdi-tag { font-weight: 800; min-width: 26px; }
.review-row select, .review-row input { padding: 5px 8px; border: 1px solid var(--line);
                                        border-radius: 8px; font-size: 12.5px; }
.review-row input { flex: 1; min-width: 140px; }
.finding { display: flex; gap: 10px; align-items: baseline; padding: 6px 10px;
           border-radius: 8px; background: var(--surface-2); font-size: 12.5px;
           margin-bottom: 4px; flex-wrap: wrap; }
.finding .fdi { font-weight: 800; }
.badge { font-size: 10.5px; font-weight: 800; padding: 1px 8px; border-radius: 999px; }
.b-missing { background: #fee2e2; color: #b91c1c; }
.b-suspect { background: #fef3c7; color: #92400e; }
.b-undetermined { background: #e2e8f0; color: #475569; }
`;

const STATE_CLS = { PRESENT: 't-present', MISSING: 't-missing', SUSPECTED_MISSING: 't-suspect',
                    UNDETERMINED: 't-undetermined', OUT_OF_SCAN: 't-outofscan',
                    IMPACTED_OR_UNERUPTED: 't-impacted' };
const BADGE = { MISSING: 'b-missing', SUSPECTED_MISSING: 'b-suspect', UNDETERMINED: 'b-undetermined' };
const ZH = { PRESENT: '在位', MISSING: '缺失', SUSPECTED_MISSING: '疑似缺失',
             UNDETERMINED: '证据不足', OUT_OF_SCAN: '视野外',
             IMPACTED_OR_UNERUPTED: '阻生/未萌出', UNSUPPORTED: '不支持评估' };

let currentSample = null;
let currentTaskId = null;
let annotations = {};
let annVersion = 0;

const $ = (id) => document.getElementById(id);

function injectStyles() {
  if (document.getElementById(FEATURE_STYLE_ID)) return;
  const st = document.createElement('style');
  st.id = FEATURE_STYLE_ID;
  st.textContent = FEATURE_CSS;
  document.head.appendChild(st);
}

function ensureSkeleton() {
  // 缺骨架页面:注入最小功能骨架(主题页通常不会走到这里)
  if (!$('teeth')) {
    document.querySelector('main.page')?.insertAdjacentHTML('beforeend', `
<div class="query">
  <input id="sid" placeholder="输入 sample_id" value="">
  <button class="v5-btn" id="load">加载分析</button>
  <button class="v5-btn v5-btn-ghost" id="askAgent">让助手分析</button>
</div>
<div class="grid"><div><div class="teeth-grid" id="teeth"></div></div>
<div><div id="findings"></div><div class="human-review" id="review"></div>
<div id="positions"></div></div></div>`);
  }
  // 缺颌位选择器/分析按钮 → 自建插入查询行(主题侧零改动)
  const query = $('load')?.closest('.query');
  if (query && !$('jaw')) {
    const sel = document.createElement('select');
    sel.id = 'jaw';
    sel.innerHTML = '<option value="lower">下颌</option><option value="upper">上颌</option>';
    $('load').insertAdjacentElement('beforebegin', sel);
  }
  if (query && !$('analyze')) {
    const btn = document.createElement('button');
    btn.id = 'analyze';
    btn.className = 'v5-btn v5-btn-ghost';
    btn.textContent = '执行七态分析';
    $('load').insertAdjacentElement('afterend', btn);
  }
}

// 人工标注叠加:source=human 的记录覆盖自动结论的展示(数据本体不动)
function effState(f) {
  const rec = annotations[String(f.fdi)];
  if (rec && rec.source === 'human' && rec.state) {
    return { state: rec.state, human: true };
  }
  return { state: f.state, human: false };
}

async function loadAnnotations(sid) {
  try {
    const res = await api.missingSampleAnnotations(sid);
    annotations = res.records || {};
    annVersion = res.version || 0;
  } catch (e) { annotations = {}; annVersion = 0; }
}

function renderEmpty(msg) {
  if (!$('findings')) return;
  $('findings').innerHTML = `<div class="empty">${msg}</div>`;
  if ($('teeth')) $('teeth').innerHTML = `<div class="empty" style="grid-column:1/-1">未加载</div>`;
  if ($('positions')) $('positions').innerHTML = `<div class="empty">未加载</div>`;
  if ($('caseKv')) $('caseKv').innerHTML = `<div class="empty" style="grid-column:1/-1">${msg}</div>`;
  if ($('review')) $('review').innerHTML = `人工复核区：<span class="mark">待分析</span>`;
}

async function load() {
  const sid = $('sid')?.value.trim();
  if (!sid) { renderEmpty('请输入 sample_id'); return; }
  try {
    await loadAnnotations(sid);
    const res = await api.sampleMissing(sid);
    currentSample = sid;
    render(sid, res.report || {});
  } catch (e) {
    const norm = normalizeError(e);
    if (norm && norm.errorCode === 'not_analyzed') {
      renderEmpty(`sample_id=${sid}：尚未执行缺牙分析（空态——不展示任何虚构数据）。` +
        ` 点击「执行七态分析」或在工作台让助手执行。`);
    } else {
      renderEmpty(`加载失败：${(norm && norm.message) || e}`);
    }
  }
}

async function analyze() {
  const sid = $('sid')?.value.trim();
  if (!sid) { renderEmpty('请输入 sample_id'); return; }
  const jaw = $('jaw')?.value || 'lower';
  const btn = $('analyze');
  btn.disabled = true;
  btn.textContent = '分析中…';
  try {
    const res = await api.missingAnalyze(sid, jaw);
    currentSample = sid;
    currentTaskId = res.task_id || null;
    await loadAnnotations(sid);
    render(sid, { findings: res.findings || [], jaw, model_registry: [] });
    $('review').insertAdjacentHTML('afterbegin',
      `<div style="font-size:12px;color:var(--ink-3)">任务 ${res.task_id} 完成，可人工复核。</div>`);
  } catch (e) {
    const norm = normalizeError(e);
    renderEmpty(`分析失败：${(norm && norm.message) || e}（失败如实落库，可在任务历史查证）`);
  } finally {
    btn.disabled = false;
    btn.textContent = '执行七态分析';
  }
}

function render(sid, report) {
  if (!$('findings')) return;
  const findings = report.findings || [];
  if ($('caseKv')) {
    const kv = [
      ['sample_id', sid],
      ['牙弓', report.jaw || '?'],
      ['分析牙位数', findings.length],
      ['模型来源', (report.model_registry || [])[0]?.name || '几何证据 v1.1'],
      ['标注版本', `v${annVersion}（人工 ${Object.values(annotations).filter(r => r.source === 'human').length} 条）`],
    ];
    $('caseKv').innerHTML = kv.map(([k, v]) =>
      `<div class="k">${k}</div><div>${String(v)}</div>`).join('');
  }
  const sorted = [...findings].sort((a, b) => a.fdi - b.fdi);
  $('teeth').innerHTML = sorted.map(f => {
    const eff = effState(f);
    const cls = STATE_CLS[eff.state] || 't-unsupported';
    return `<div class="tooth ${cls}"><div class="fdi">${f.fdi}</div>` +
           `<div class="st">${ZH[eff.state] || eff.state}</div>` +
           (eff.human ? `<span class="human-dot" title="人工确认">人</span>` : '') +
           `</div>`;
  }).join('') || `<div class="empty" style="grid-column:1/-1">无牙位结论</div>`;

  const notable = sorted.filter(f => effState(f).state !== 'PRESENT' && effState(f).state !== 'UNSUPPORTED');
  $('findings').innerHTML = (notable.length ? notable : sorted.slice(0, 6)).map(f => {
    const eff = effState(f);
    const badge = BADGE[eff.state] ? `<span class="badge ${BADGE[eff.state]}">${ZH[eff.state]}</span>`
                                 : `<span class="badge b-undetermined">${ZH[eff.state]}</span>`;
    const human = eff.human ? `<span class="badge b-human">人工确认</span>` : '';
    const ev = (f.evidence || []).map(e => `${e.kind}:${e.value}`).join('、') || '—';
    return `<div class="finding"><span class="fdi">${f.fdi}</span>${badge}${human}` +
           `<span>置信 ${f.confidence ?? '?'}｜证据：${ev}</span>` +
           `<span style="color:var(--ink-3)">${(f.rationale || '').slice(0, 80)}</span></div>`;
  }).join('') || `<div class="empty">无异常牙位</div>`;

  const gaps = notable.filter(f => effState(f).state === 'MISSING' || effState(f).state === 'SUSPECTED_MISSING');
  if ($('positions')) {
    $('positions').innerHTML = gaps.length ? gaps.map(f => {
      const pe = f.position_estimate || {};
      return `<div class="finding"><span class="fdi">${f.fdi}</span>` +
        `<span>${pe.center_mm != null ? `估计中心 ${JSON.stringify(pe.center_mm)}` : '无空间估计'}` +
        `（${pe.method || '—'}，置信 ${pe.confidence ?? '?'}）</span></div>`;
    }).join('') : `<div class="empty">无 MISSING / SUSPECTED_MISSING 牙位` +
      `（${notable.filter(f => effState(f).state === 'UNDETERMINED').length} 个 UNDETERMINED 待补充证据）</div>`;
  }
  renderReview(notable);
}

function renderReview(notable) {
  if (!$('review')) return;
  const undet = notable.filter(f => effState(f).state === 'UNDETERMINED').length;
  const head = `人工复核区（标注 v${annVersion}）：<span class="mark">` +
    `${undet ? `${undet} 个 UNDETERMINED 牙位待复核` : '无需复核项'}</span>——` +
    `人工确认写入版本链，不被自动分析覆盖。`;
  const rows = notable.length ? notable.map(f => {
    const eff = effState(f);
    const opts = Object.keys(ZH).map(s =>
      `<option value="${s}" ${s === eff.state ? 'selected' : ''}>${ZH[s]}</option>`).join('');
    const rec = annotations[String(f.fdi)];
    return `<div class="review-row" data-fdi="${f.fdi}">` +
      `<span class="fdi-tag">${f.fdi}</span>` +
      `<select class="rv-state">${opts}</select>` +
      `<input class="rv-note" placeholder="备注（可空）" value="${(rec && rec.note || '').replace(/"/g, '&quot;')}">` +
      `<button class="v5-btn rv-save" style="padding:5px 12px;font-size:12.5px;">保存</button>` +
      (eff.human ? `<span class="badge b-human">人工</span>` : '') +
      `</div>`;
  }).join('') : '';
  $('review').innerHTML = head + rows;
  $('review').querySelectorAll('.rv-save').forEach(btn => {
    btn.addEventListener('click', () => saveAnnotation(btn.closest('.review-row')));
  });
}

async function saveAnnotation(row) {
  const fdi = Number(row.dataset.fdi);
  const state = row.querySelector('.rv-state').value;
  const note = row.querySelector('.rv-note').value.trim();
  if (!currentTaskId) {
    // 未在本页执行过分析:先跑一次获得可回写任务锚点(人工层仍版本化)
    await analyze();
    if (!currentTaskId) return;
  }
  try {
    const res = await api.missingAnnotate(currentTaskId, fdi, state, note);
    annVersion = res.version ?? annVersion;
    await loadAnnotations(currentSample);
    const res2 = await api.sampleMissing(currentSample);
    render(currentSample, res2.report || {});
  } catch (e) {
    const norm = normalizeError(e);
    alert(`人工标注失败：${(norm && norm.message) || e}`);
  }
}

let _mounted = false;

export function mountMissingFeature() {
  // 幂等守卫：import 自动挂载与页面显式调用并存时不得重复绑定
  // （否则「执行七态分析」会连发两次分析任务）
  if (_mounted) return;
  _mounted = true;
  injectStyles();
  ensureSkeleton();
  $('load')?.addEventListener('click', load);
  $('analyze')?.addEventListener('click', analyze);
  $('sid')?.addEventListener('keydown', (e) => { if (e.key === 'Enter') load(); });
  $('askAgent')?.addEventListener('click', () => {
    location.href = '/v5/pages/workbench.html?intent=' +
      encodeURIComponent('分析当前病例有没有缺牙');
  });
}

// 页面存在功能挂接点时,import 即自动挂载(主题侧零改动集成)
if (document.getElementById('teeth')) {
  mountMissingFeature();
}
