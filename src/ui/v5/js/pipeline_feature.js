// RE.0 V6 · 病例全链路检查
// 职责：把「分割产物 → 缺牙识别 → 修复几何规划 → 碰撞检查」的真实结果
// 以非技术语言呈现给医生；技术细节折叠在「技术详情」。
// 约束：只调用既有后端契约（/api/dental/full-chain），不伪造数据；
// 后端返回 ok:false 时如实展示原因，不隐藏错误。

import { mountCasePicker } from './dental_common.js';
import { emptyState, esc, toast } from './ui.js';

const STATE_LABEL = {
  PRESENT: '在位',
  MISSING: '缺牙',
  SUSPECTED_MISSING: '疑似缺牙',
  UNDETERMINED: '证据不足',
  OUT_OF_SCAN: '视野外',
  IMPACTED_OR_UNERUPTED: '阻生/未萌出',
  UNSUPPORTED: '不评估（智齿）',
};

const STATE_CLASS = {
  PRESENT: 'present',
  MISSING: 'missing',
  SUSPECTED_MISSING: 'suspect',
  UNDETERMINED: 'undetermined',
  OUT_OF_SCAN: 'out',
  IMPACTED_OR_UNERUPTED: 'impacted',
  UNSUPPORTED: 'undetermined',
};

const SPAN_LABEL = {
  NORMAL: '间隙正常',
  COMPRESSED: '间隙偏窄',
  WIDE: '间隙偏宽',
  FREE_END: '游离端',
  UNKNOWN: '未量化',
};

const PROSTHESIS_LABEL = {
  IMPLANT: '种植 / 单冠',
  SINGLE_CROWN: '单冠',
  FIXED_BRIDGE: '固定桥',
  REMOVABLE: '活动义齿',
  ORTHO_THEN_RESTORE: '正畸后修复',
  NONE: '无需修复',
};

const ERROR_HINT = {
  INPUT_NOT_FOUND: '输入文件不存在，请重新导入。',
  NO_TEETH: '没有检测到牙齿。请确认文件是牙颌扫描网格（OBJ/STL/PLY），或先在分割工作区处理。',
  NO_ANNOTATION: '该文件缺少同名标注，无法锚定牙冠域切割。可在分割页勾选「此文件无牙龈」后重试。',
  CROWN_CUT_FAILED: '牙冠域切割失败，请检查标注与网格是否匹配。',
  SAMPLE_NOT_FOUND: '病例不存在或已被移动，请刷新病例列表。',
  INVALID_JAW: '颌位参数不正确。',
  CHAIN_FAILED: '分析流程出现异常，已记录；请稍后重试或联系工程师。',
};

const fmtMs = (v) => {
  if (v === null || v === undefined) return '—';
  const n = Number(v);
  if (!Number.isFinite(n)) return '—';
  return n >= 1000 ? `${(n / 1000).toFixed(2)} s` : `${Math.round(n)} ms`;
};

const fmtMm = (v) => (v === null || v === undefined || !Number.isFinite(Number(v))
  ? '—' : `${Number(v).toFixed(1)} mm`);

const pct = (v) => `${Math.round(Number(v) * 100)}%`;

function backendMessage(body) {
  const code = body?.error_code || '';
  const detail = body?.error_message || '';
  const friendly = ERROR_HINT[code] || '检查未能完成。';
  return { code, detail, friendly };
}

async function postJSON(url, payload) {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const body = await res.json().catch(() => ({}));
  return { status: res.status, body };
}

async function postForm(url, form) {
  const res = await fetch(url, { method: 'POST', body: form });
  const body = await res.json().catch(() => ({}));
  return { status: res.status, body };
}

export function mountPipelineFeature({ isAlive = () => true, steps = null,
                                       preloaded = null, preSample = null } = {}) {
  const pickerEl = document.getElementById('pfPicker');
  const selectedEl = document.getElementById('pfSelected');
  const runBtn = document.getElementById('pfRun');
  const statusEl = document.getElementById('pfStatus');
  const resultPanel = document.getElementById('pfResultPanel');
  const resultEl = document.getElementById('pfResult');
  const resultMeta = document.getElementById('pfResultMeta');
  const fileEl = document.getElementById('pfFile');
  const jawEl = document.getElementById('pfJaw');
  const uploadBtn = document.getElementById('pfUploadRun');
  const stepsEl = document.getElementById('pfSteps');

  let current = null;
  let busy = false;
  let lastReport = null;
  // 深链：?sample=<病例>&auto=1 → 自动选中并运行一次（用于会诊转交/回归截图）
  const urlParams = new URLSearchParams(location.search);
  const autoRun = urlParams.get('auto') === '1';
  let autoRan = false;

  // 深链预取结果：直接进入已完成的检查态
  if (preloaded && preloaded.ok) {
    lastReport = preloaded;
    current = {
      name: preloaded.sample_id || preSample,
      jaw: preloaded.jaw || 'lower',
      has_manifest: true,
      tooth_count: (preloaded.teeth || []).length,
    };
    autoRan = true;
  }

  function setBusy(on, text = '') {
    busy = on;
    runBtn.disabled = on || !current;
    uploadBtn.disabled = on;
    statusEl.innerHTML = on
      ? `<span class="pf-spin" aria-hidden="true"></span>${esc(text || '正在检查…')}`
      : '';
  }

  function setStep(idx) {
    if (steps && typeof steps.set === 'function') {
      steps.set(idx);
      return;
    }
    if (stepsEl) {
      stepsEl.querySelectorAll('.dcp-step').forEach((el, i) => {
        el.classList.toggle('active', i === idx);
        el.classList.toggle('done', i < idx);
      });
    }
  }

  const picker = mountCasePicker(pickerEl, {
    autoSelect: !lastReport,
    onSelect: (c) => {
      if (!isAlive()) return;
      current = c;
      selectedEl.textContent = c
        ? `${c.name} · ${c.jaw === 'upper' ? '上颌' : c.jaw === 'lower' ? '下颌' : '颌位未知'} · ${c.tooth_count ?? '—'} 颗`
        : '未选择病例';
      runBtn.disabled = busy || !c;
      runBtn.title = c ? `检查 ${c.name}` : '请先选择病例';
      if (autoRun && c && !autoRan && c.has_manifest) {
        autoRan = true;
        setTimeout(() => { if (isAlive()) runSample(); }, 60);
      }
    },
  });

  async function runSample() {
    if (!current || busy) return;
    setBusy(true, `正在检查 ${current.name}…`);
    setStep(1);
    const t0 = performance.now();
    let resp;
    try {
      resp = await postJSON('/api/dental/full-chain', {
        sample_id: current.name,
        jaw: current.jaw || 'lower',
      });
    } catch (err) {
      setBusy(false);
      renderFailure({ friendly: '网络请求失败，请检查主服务是否运行。', detail: String(err) });
      return;
    }
    if (!isAlive()) return;
    setBusy(false);
    const clientMs = Math.round(performance.now() - t0);
    if (resp.body?.ok) {
      lastReport = { ...resp.body, client_ms: clientMs };
      renderReport(lastReport);
      setStep(2);
    } else {
      renderFailure(backendMessage(resp.body), resp.status);
    }
  }

  async function runUpload() {
    const file = fileEl?.files?.[0];
    if (!file || busy) {
      if (!file) toast('请先选择一个扫描文件', 'warn');
      return;
    }
    const ext = (file.name.split('.').pop() || '').toLowerCase();
    if (!['obj', 'stl', 'ply'].includes(ext)) {
      toast('仅支持 OBJ / STL / PLY 扫描文件', 'warn');
      return;
    }
    setBusy(true, '正在导入并运行真实分割模型，首次可能需要 10–20 秒…');
    setStep(1);
    const fd = new FormData();
    fd.append('file', file, file.name);
    fd.append('jaw_type', jawEl?.value || 'lower');
    const t0 = performance.now();
    let resp;
    try {
      resp = await postForm('/api/dental/full-chain', fd);
    } catch (err) {
      setBusy(false);
      renderFailure({ friendly: '网络请求失败，请检查主服务是否运行。', detail: String(err) });
      return;
    }
    if (!isAlive()) return;
    setBusy(false);
    const clientMs = Math.round(performance.now() - t0);
    if (resp.body?.ok) {
      lastReport = { ...resp.body, client_ms: clientMs };
      renderReport(lastReport);
      setStep(2);
    } else {
      renderFailure(backendMessage(resp.body), resp.status);
    }
  }

  runBtn.addEventListener('click', runSample);
  uploadBtn.addEventListener('click', runUpload);
  // 深链模式：把选择器对齐到已预取的病例（列表尚未加载时由 picker 内部兜底）
  if (lastReport && current?.name) {
    try { picker.selectByName(current.name); } catch { /* 列表未就绪，忽略 */ }
  }

  function renderFailure(info, status = 0) {
    resultPanel.hidden = false;
    resultMeta.textContent = status ? `HTTP ${status}` : '';
    resultEl.innerHTML = `
      <div class="pf-err" role="alert">
        <b>${esc(info.friendly || '检查未能完成')}</b>
        <div>${esc(info.detail || '')}</div>
        <div class="pf-note" style="margin-top:8px">错误码：${esc(info.code || 'UNKNOWN')}</div>
      </div>
      <div class="pf-note" style="margin-top:10px">可以换一份病例重试；技术细节已记录在服务端日志。</div>`;
  }

  function renderReport(rep) {
    resultPanel.hidden = false;
    const missing = rep.missing || {};
    const plans = rep.restoration?.plans || [];
    const counts = (missing.summary || {}).state_counts || {};
    const teeth = (rep.teeth || []).length;
    const gaps = (missing.findings || []).filter((f) => f.span);
    const missingCount = (counts.MISSING || 0) + (counts.SUSPECTED_MISSING || 0);
    const rate = rep.restoration?.collision_rate;
    const totalMs = rep.timings?.total_ms;

    resultMeta.textContent = `${rep.sample_id || ''} · ${rep.jaw === 'upper' ? '上颌' : '下颌'} · ${rep.mode === 'reuse' ? '复用已分割结果' : '含模型真实分割'}`;

    const cards = [
      { k: '总耗时', v: fmtMs(totalMs), s: rep.mode === 'reuse' ? '复用产物，不含模型' : '含模型加载与分割', cls: '' },
      { k: '牙齿数', v: String(teeth), s: '分割产物', cls: '' },
      { k: '缺牙 / 疑似', v: String(missingCount), s: `证据不足 ${counts.UNDETERMINED || 0} 位`, cls: missingCount ? 'warn' : 'ok' },
      {
        k: '修复体穿模',
        v: rate === null || rate === undefined ? '—' : pct(rate),
        s: rate === null || rate === undefined ? '无可规划冠位' : (rate === 0 ? '未发现邻牙穿模' : '存在穿模，需人工复核'),
        cls: rate === null || rate === undefined ? '' : (rate === 0 ? 'ok' : 'bad'),
      },
    ];

    const gapRows = gaps.length ? gaps.map((f) => {
      const sp = f.span || {};
      const cls = STATE_CLASS[f.state] || 'undetermined';
      const tilt = sp.tilt_state === 'UNKNOWN'
        ? '—' : `${Number(sp.neighbor_tilt_deg).toFixed(1)}°`;
      return `<div class="pf-gap-row">
        <b>${esc(String(f.fdi))}</b>
        <span class="pf-tag ${cls}">${esc(STATE_LABEL[f.state] || f.state)}</span>
        <span>可用跨度 ${fmtMm(sp.available_mm)}</span>
        <span class="muted">期望 ${fmtMm(sp.expected_mm)}</span>
        <span>${esc(SPAN_LABEL[sp.state] || sp.state || '—')}</span>
        <span class="muted">邻牙倾斜 ${esc(tilt)}</span>
      </div>`;
    }).join('') : `<div class="pf-note">未发现可量化的缺牙间隙。</div>`;

    const planRows = plans.length ? plans.map((p) => {
      const crownW = p.crown ? (Number(p.crown.axes[0]) * 2).toFixed(1) : '—';
      const clear = p.min_clearance_mm === null || p.min_clearance_mm === undefined
        ? '—' : `${Number(p.min_clearance_mm).toFixed(2)} mm`;
      const occl = p.occlusal_clearance_mm === null || p.occlusal_clearance_mm === undefined
        ? '未校验' : `${Number(p.occlusal_clearance_mm).toFixed(2)} mm`;
      const warn = (p.warnings || []).length
        ? `<div class="pf-note">${(p.warnings || []).map(esc).join('；')}</div>` : '';
      return `<tr>
        <td><b>${esc(String(p.fdi))}</b></td>
        <td>${esc(p.recommendation || PROSTHESIS_LABEL[p.prosthesis_type] || '—')}</td>
        <td class="nowrap">${esc(crownW)} mm</td>
        <td class="nowrap">${esc(clear)}</td>
        <td class="nowrap">${esc(occl)}</td>
        <td>${warn || '<span class="muted">—</span>'}</td>
      </tr>`;
    }).join('') : `<tr><td colspan="6"><div class="pf-note">本病例未生成修复冠位建议。</div></td></tr>`;

    const t = rep.timings || {};
    const timeline = [
      ['模型加载', t.model_load_ms],
      ['牙齿分割', t.segmentation_ms],
      ['缺牙识别', t.missing_ms],
      ['修复规划', t.restoration_ms],
    ].filter(([, v]) => v !== null && v !== undefined && Number(v) > 0);
    const tmax = Math.max(1, ...timeline.map(([, v]) => Number(v)));
    const tl = timeline.map(([name, v]) => `
      <div class="pf-trow">
        <span>${esc(name)}</span>
        <span class="pf-tbar"><i style="width:${Math.max(2, Math.round(Number(v) / tmax * 100))}%"></i></span>
        <span class="pf-tnum">${esc(fmtMs(v))}</span>
      </div>`).join('') || '<div class="pf-note">复用产物模式：无模型阶段耗时。</div>';

    const techFindings = (missing.findings || []).map((f) => ({
      fdi: f.fdi, state: f.state, rule: f.rule, confidence: f.confidence,
      span: f.span || null,
      evidence: (f.evidence || []).map((e) => `${e.kind}=${e.value}`),
    }));

    const viewer = rep.sample_id
      ? `/v5/pages/viewer.html?sample=${encodeURIComponent(rep.sample_id)}`
      : '/v5/pages/viewer.html';

    resultEl.innerHTML = `
      <div class="pf-grid">${cards.map((c) => `
        <div class="pf-card ${c.cls}"><div class="k">${esc(c.k)}</div>
          <div class="v">${esc(c.v)}</div><div class="s">${esc(c.s)}</div></div>`).join('')}
      </div>

      <div class="pf-split" style="margin-top:16px">
        <div>
          <h3 style="font-size:14px;margin:0 0 8px">缺牙间隙与可用空间</h3>
          ${gapRows}
          <div class="pf-note" style="margin-top:8px">跨度与倾斜角为几何测量值，不构成临床诊断依据；证据不足的牙位不会强行判定。</div>
        </div>
        <div>
          <h3 style="font-size:14px;margin:0 0 8px">修复建议</h3>
          <table class="table compact"><thead><tr>
            <th>牙位</th><th>建议术式</th><th>冠宽</th><th>邻牙间隙</th><th>咬合间隙</th><th>提示</th>
          </tr></thead><tbody>${planRows}</tbody></table>
          <div class="pf-note" style="margin-top:8px">修复建议为几何辅助规划，不替代临床诊断；种植骨量、神经管与边缘线设计不在本系统能力范围。</div>
        </div>
      </div>

      <div class="pf-split" style="margin-top:16px">
        <div>
          <h3 style="font-size:14px;margin:0 0 8px">阶段耗时</h3>
          <div class="pf-timeline">${tl}</div>
        </div>
        <div>
          <h3 style="font-size:14px;margin:0 0 8px">下一步</h3>
          <div class="pf-runrow">
            <a class="btn btn-sm" href="${viewer}">在三维工作站查看</a>
            <a class="btn btn-sm btn-quiet" href="/v5/pages/results.html">打开结果包</a>
            <button class="btn btn-sm btn-quiet" id="pfExport">导出本次结果</button>
          </div>
          <div class="pf-note" style="margin-top:8px">导出为 JSON，可用于会诊记录或后续对照。</div>
        </div>
      </div>

      <details class="pf-tech">
        <summary>技术详情（医生通常无需查看）</summary>
        <pre>${esc(JSON.stringify({
          sample_id: rep.sample_id, jaw: rep.jaw, mode: rep.mode,
          timings: rep.timings, missing_state_counts: counts,
          findings: techFindings, collision_rate: rate,
          collision_method: rep.restoration?.collision_method,
        }, null, 2))}</pre>
      </details>`;

    const exportBtn = document.getElementById('pfExport');
    exportBtn?.addEventListener('click', () => {
      const blob = new Blob([JSON.stringify(rep, null, 2)], { type: 'application/json' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = `re0_casecheck_${rep.sample_id || 'case'}.json`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    });
  }

  // 初始态：深链预取结果已就绪则直接呈现，否则显示引导空态
  if (lastReport) {
    selectedEl.textContent = current
      ? `${current.name} · ${current.jaw === 'upper' ? '上颌' : current.jaw === 'lower' ? '下颌' : '颌位未知'} · ${current.tooth_count ?? '—'} 颗`
      : '已载入检查结果';
    runBtn.disabled = false;
    renderReport(lastReport);
    setStep(2);
  } else {
    resultEl.innerHTML = emptyState({
      title: '尚未运行检查',
      desc: '选择病例后点击「开始检查」，这里会显示缺牙、可用间隙与修复建议。',
      iconName: 'folder',
    });
  }
  return { runSample, runUpload };
}
