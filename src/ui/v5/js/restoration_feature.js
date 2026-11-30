// -*- coding: utf-8 -*-
// 修复管理功能模块(RE0-DENTAL-FEATURES-001 · P4 集成契约版)
//
// 与 UI 主题 AI 的协作契约(见 MAIN_TREE_INTEGRATION_PLAN.md §restoration.html):
//   - 页面提供 <div id="restorationFeatureMount"></div> → 功能内容渲染进该容器;
//   - 页面未提供挂接点 → 本模块在 main.page 内自建容器再渲染(主题侧零改动);
//   - 功能样式(七类修复体宫格配色/需求角标/记录编辑器)由本模块运行时注入;
//   - 挂接入口:`import { mountRestorationFeature } from '/v5/js/restoration_feature.js'`
//     后调用 mountRestorationFeature();import 即自动挂载。
//
// 能力边界(诚实声明,与 RESTORATION_CAPABILITY_AUDIT.md 一致):
//   A 修复体管理(记录/需求/方案/版本链)= 已实现;
//   B 修复体自动识别 = 无检测器(detection_model/surface_geometry 后端构造层拒绝);
//   C 临床诊断 = 不做(CONFIRMED/TREATED 仅医生确认)。
import { api, normalizeError } from '/v5/js/api_client.js';

const FEATURE_STYLE_ID = 'restoration-feature-style';

const FEATURE_CSS = `
.rf-query { display: flex; gap: 8px; margin-bottom: 16px; flex-wrap: wrap; }
.rf-query input { flex: 1; min-width: 220px; padding: 8px 12px; border: 1px solid var(--line);
                  border-radius: 10px; font-size: 13px; }
.rf-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; align-items: start; }
@media (max-width: 860px) { .rf-grid { grid-template-columns: 1fr; } }
.rf-card { background: var(--surface); border-radius: 14px; box-shadow: var(--shadow-card);
           padding: 16px 18px; }
.rf-card h3 { margin: 0 0 10px; font-size: 15px; }
.teeth-grid { display: grid; grid-template-columns: repeat(8, 1fr); gap: 6px; margin: 8px 0; }
.tooth { text-align: center; font-size: 11.5px; padding: 7px 2px; border-radius: 8px;
         border: 1px solid var(--line); background: var(--surface-2); cursor: pointer;
         position: relative; }
.tooth:hover { border-color: #0d9488; }
.tooth.sel { outline: 2px solid #0d9488; }
.tooth .fdi { font-weight: 800; font-size: 12px; }
.tooth .st { font-size: 9.5px; margin-top: 2px; color: var(--ink-3); }
.tooth.r-filling { background: #fef9c3; border-color: #fde047; }
.tooth.r-crown { background: #e0e7ff; border-color: #c7d2fe; }
.tooth.r-bridge { background: #f3e8ff; border-color: #e9d5ff; }
.tooth.r-implant { background: #cffafe; border-color: #a5f3fc; }
.tooth.r-inlay { background: #ffedd5; border-color: #fed7aa; }
.tooth.r-other { background: #f1f5f9; border-color: #cbd5e1; }
.tooth .need-dot { position: absolute; top: 2px; left: 4px; font-size: 9px; font-weight: 800; }
.need-suspect { color: #d97706; } .need-confirmed { color: #b91c1c; } .need-treated { color: #047857; }
.rf-editor { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; font-size: 13px; }
.rf-editor label { font-size: 12px; color: var(--ink-3); display: block; margin-bottom: 2px; }
.rf-editor select, .rf-editor input { width: 100%; padding: 7px 10px; border: 1px solid var(--line);
                                      border-radius: 8px; font-size: 13px; box-sizing: border-box; }
.rf-editor .full { grid-column: 1/-1; }
.rf-editor textarea { width: 100%; padding: 7px 10px; border: 1px solid var(--line);
                      border-radius: 8px; font-size: 13px; box-sizing: border-box; font-family: inherit; }
.rf-empty { border: 1.5px dashed var(--line); border-radius: 12px; padding: 24px 16px;
            text-align: center; color: var(--ink-3); font-size: 13px; background: var(--surface-2); }
.rf-empty strong { color: var(--ink-2); }
.rf-note-box { font-size: 12.5px; color: #92400e; background: #fffbeb; border: 1px solid #fde68a;
               border-radius: 10px; padding: 8px 12px; margin-top: 12px; }
.rf-item { padding: 6px 10px; border-radius: 8px; background: var(--surface-2);
           font-size: 12.5px; margin-bottom: 4px; }
.rf-item b { font-weight: 800; }
.rf-kv { font-size: 12px; color: var(--ink-3); }
`;

const RTYPE_CLS = { FILLING: 'r-filling', CROWN: 'r-crown', BRIDGE: 'r-bridge',
                    IMPLANT: 'r-implant', INLAY_ONLAY: 'r-inlay', OTHER: 'r-other' };
const RTYPE_ZH = { NATURAL: '原生', FILLING: '充填', CROWN: '牙冠', BRIDGE: '桥体',
                   IMPLANT: '种植', INLAY_ONLAY: '嵌体', OTHER: '其他', UNKNOWN: '未知' };
const NEED_ZH = { NONE: '', SUSPECTED_NEED: '疑', CONFIRMED_NEED: '确', TREATED: '治',
                  CANNOT_ASSESS: '?' };
const NEED_CLS = { SUSPECTED_NEED: 'need-suspect', CONFIRMED_NEED: 'need-confirmed',
                   TREATED: 'need-treated' };
const NEED_ZH_FULL = { NONE: '暂无需求证据', SUSPECTED_NEED: '疑似缺损（待检查）',
                       CONFIRMED_NEED: '已确认需要补牙', TREATED: '已完成补牙',
                       CANNOT_ASSESS: '暂时无法判断' };

let currentSample = null;
let records = {};
let selectedFdi = null;

const $ = (id) => document.getElementById(id);

function injectStyles() {
  if (document.getElementById(FEATURE_STYLE_ID)) return;
  const st = document.createElement('style');
  st.id = FEATURE_STYLE_ID;
  st.textContent = FEATURE_CSS;
  document.head.appendChild(st);
}

function ensureMount() {
  let mount = $('restorationFeatureMount');
  if (!mount) {
    mount = document.createElement('div');
    mount.id = 'restorationFeatureMount';
    (document.querySelector('main.page') || document.body).appendChild(mount);
  }
  return mount;
}

function skeleton() {
  return `
<div class="rf-note-box" style="margin:0 0 14px;">⚠ 能力边界（诚实声明）：充填体自动检测器未研发
（口扫网格无材质信息），证据来源当前仅医生记录与上游导入；修复体 CAD 设计（冠桥嵌体几何设计）不自研，
走商业 CAD 集成路线。检出充填体 ≠ 需要再次补牙——两者独立记录。</div>
<div class="rf-query">
  <input id="rfsid" placeholder="输入 sample_id（如 00OMSZGW）" value="">
  <button class="v5-btn" id="rfload">加载修复档案</button>
</div>
<div class="rf-grid">
  <div>
    <div class="rf-card">
      <h3>口腔现状（FDI 牙位修复状态）</h3>
      <div class="teeth-grid" id="rfteeth"><div class="rf-empty" style="grid-column:1/-1">未加载</div></div>
      <div class="rf-kv" id="rfmeta" style="margin-top:8px;">记录版本：—</div>
    </div>
    <div class="rf-card" style="margin-top:16px;">
      <h3>补牙需求五态视图</h3>
      <div id="rfneeds"><div class="rf-empty">未加载</div></div>
    </div>
  </div>
  <div>
    <div class="rf-card">
      <h3>牙位修复记录 <span id="rfeditTarget" style="color:var(--ink-3);font-size:13px;">（先在左侧选择牙位）</span></h3>
      <div class="rf-editor">
        <div><label>修复体现状（口腔现状）</label>
          <select id="rfetype">
            <option value="NATURAL">原生牙体</option>
            <option value="FILLING">充填体</option>
            <option value="CROWN">牙冠</option>
            <option value="BRIDGE">桥体</option>
            <option value="IMPLANT">种植体</option>
            <option value="INLAY_ONLAY">嵌体/高嵌体</option>
            <option value="OTHER">其他修复体</option>
          </select></div>
        <div><label>补牙需求状态（工作流）</label>
          <select id="rfeneed">
            <option value="NONE">暂无需求证据</option>
            <option value="SUSPECTED_NEED">疑似缺损（待检查）</option>
            <option value="CONFIRMED_NEED">已确认需要补牙</option>
            <option value="TREATED">已完成补牙</option>
            <option value="CANNOT_ASSESS">暂时无法判断</option>
          </select></div>
        <div><label>修复材料</label><input id="rfmaterial" placeholder="composite / amalgam / ceramic…"></div>
        <div><label>面位</label><input id="rfsurfaces" placeholder="MO / OD / D…"></div>
        <div class="full"><label>备注</label>
          <textarea id="rfnote" rows="2" placeholder="缺损描述 / 临床所见（人工输入）"></textarea></div>
        <div class="full" style="display:flex;gap:8px;">
          <button class="v5-btn" id="rfsave" style="flex:1;">保存记录（医生确认）</button>
          <button class="v5-btn v5-btn-ghost" id="rfplan">生成修复方案单</button>
        </div>
      </div>
      <div class="rf-note-box">记录版本化存储（records_v&lt;n&gt;.json）；医生记录不可被自动/上游覆盖；
      CONFIRMED / TREATED 仅来自确认授权。</div>
    </div>
    <div class="rf-card" style="margin-top:16px;">
      <h3>修复方案记录单</h3>
      <div id="rfplanOut"><div class="rf-empty">确认需求后点「生成修复方案单」——落盘 restoration/restoration_plan.json 进入结果包</div></div>
    </div>
    <div class="rf-card" style="margin-top:16px;">
      <h3>三维设计预览区（未接入）</h3>
      <div class="rf-empty"><strong>CAD 设计未接入</strong><br>
        冠桥嵌体几何设计不自研——商业 CAD（Relu API 等）集成落地后此处展示设计对象。</div>
    </div>
  </div>
</div>`;
}

function emptyAll(msg) {
  $('rfteeth').innerHTML = `<div class="rf-empty" style="grid-column:1/-1">${msg}</div>`;
  $('rfneeds').innerHTML = `<div class="rf-empty">${msg}</div>`;
  $('rfmeta').textContent = '记录版本：—';
}

async function load() {
  const sid = $('rfsid').value.trim();
  if (!sid) { emptyAll('请输入 sample_id'); return; }
  try {
    const res = await api.restorationState(sid);
    currentSample = sid;
    records = res.records || {};
    render();
  } catch (e) {
    const norm = normalizeError(e);
    emptyAll(`加载失败：${(norm && norm.message) || e}`);
  }
}

function render() {
  // 全部恒牙位 + 已有记录牙位（个位 1-8 合法），升序展示
  const fdiSet = new Set(Object.keys(records).map(Number));
  for (let t = 11; t <= 26; t++) fdiSet.add(t);
  for (let t = 31; t <= 46; t++) fdiSet.add(t);
  const fdis = [...fdiSet].filter(f => f % 10 >= 1 && f % 10 <= 7).sort((a, b) => a - b);
  $('rfteeth').innerHTML = fdis.map(fdi => {
    const rec = records[String(fdi)];
    const cls = rec ? (RTYPE_CLS[rec.restoration_type] || '') : '';
    const dot = rec && NEED_CLS[rec.need_status]
      ? `<span class="need-dot ${NEED_CLS[rec.need_status]}">${NEED_ZH[rec.need_status]}</span>` : '';
    return `<div class="tooth ${cls} ${selectedFdi === fdi ? 'sel' : ''}" data-fdi="${fdi}" ` +
      `title="${rec ? RTYPE_ZH[rec.restoration_type] + ' / ' + (NEED_ZH_FULL[rec.need_status] || rec.need_status) + (rec.material ? ' / ' + rec.material : '') : '无记录'}">` +
      `<div class="fdi">${fdi}</div><div class="st">${rec ? RTYPE_ZH[rec.restoration_type] : '—'}</div>${dot}</div>`;
  }).join('');
  $('rfteeth').querySelectorAll('.tooth').forEach(el => {
    el.addEventListener('click', () => selectTooth(Number(el.dataset.fdi)));
  });
  const humanCount = Object.values(records).filter(r => r.source === 'human').length;
  $('rfmeta').textContent = `已记录牙位 ${Object.keys(records).length}` +
    `（医生记录 ${humanCount} 条）`;

  const buckets = {};
  for (const [fdi, rec] of Object.entries(records)) {
    (buckets[rec.need_status] ||= []).push(fdi);
  }
  $('rfneeds').innerHTML = Object.keys(NEED_ZH_FULL).map(k => {
    const list = (buckets[k] || []).sort((a, b) => a - b);
    return `<div class="rf-item"><b>${NEED_ZH_FULL[k]}</b>（${list.length}）：` +
      (list.length ? list.join('、') : '—') + `</div>`;
  }).join('');
}

function selectTooth(fdi) {
  selectedFdi = fdi;
  $('rfeditTarget').textContent = `（FDI ${fdi}）`;
  const rec = records[String(fdi)];
  if (rec) {
    $('rfetype').value = rec.restoration_type === 'UNKNOWN' ? 'NATURAL' : rec.restoration_type;
    $('rfeneed').value = rec.need_status;
    $('rfmaterial').value = rec.material || '';
    $('rfsurfaces').value = rec.surfaces || '';
    $('rfnote').value = rec.note || '';
  }
  render();
}

async function save() {
  if (!currentSample) { alert('请先加载病例'); return; }
  if (!selectedFdi) { alert('请先在左侧选择牙位'); return; }
  try {
    await api.restorationRecord(currentSample, {
      fdi: selectedFdi,
      restoration_type: $('rfetype').value,
      need_status: $('rfeneed').value,
      material: $('rfmaterial').value.trim(),
      surfaces: $('rfsurfaces').value.trim(),
      note: $('rfnote').value.trim(),
    });
    const res = await api.restorationState(currentSample);
    records = res.records || {};
    render();
  } catch (e) {
    const norm = normalizeError(e);
    alert(`保存失败：${(norm && norm.message) || e}`);
  }
}

async function genPlan() {
  if (!currentSample) { alert('请先加载病例'); return; }
  try {
    const res = await api.restorationPlan(currentSample);
    const plan = res.plan || {};
    const items = (plan.plan_items || []).map(p =>
      `<div class="rf-item"><b>FDI ${p.fdi}</b> ${p.action}｜材料 ${p.material}｜面位 ${p.surfaces || '—'}` +
      `${p.note ? `｜${p.note}` : ''}</div>`).join('');
    const checks = (plan.check_items || []).map(p =>
      `<div class="rf-item"><b>FDI ${p.fdi}</b> 建议临床检查${p.note ? `｜${p.note}` : ''}</div>`).join('');
    $('rfplanOut').innerHTML =
      `<div class="rf-kv">生成时间 ${plan.generated_at}（记录 v${plan.annotation_version}）— ` +
      `<a href="/output/${encodeURIComponent(currentSample)}/restoration/restoration_plan.json" target="_blank">查看 JSON</a></div>` +
      (items ? `<h3 style="margin:10px 0 6px;font-size:13.5px;">已确认修复项</h3>${items}` : '') +
      (checks ? `<h3 style="margin:10px 0 6px;font-size:13.5px;">待检查项</h3>${checks}` : '') +
      `<div class="rf-note-box">方案=确认记录汇编（非 CAD 指令）；CAD 设计走商业集成路线。</div>`;
  } catch (e) {
    const norm = normalizeError(e);
    $('rfplanOut').innerHTML = `<div class="rf-empty">${(norm && norm.message) || e}</div>`;
  }
}

export function mountRestorationFeature() {
  injectStyles();
  ensureMount().innerHTML = skeleton();
  $('rfload').addEventListener('click', load);
  $('rfsid').addEventListener('keydown', (e) => { if (e.key === 'Enter') load(); });
  $('rfsave').addEventListener('click', save);
  $('rfplan').addEventListener('click', genPlan);
}

if (document.getElementById('restorationFeatureMount')) {
  mountRestorationFeature();
}
