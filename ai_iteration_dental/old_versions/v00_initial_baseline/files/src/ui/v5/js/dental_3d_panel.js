// -*- coding: utf-8 -*-
// P7 缺牙/补牙三维工作面板：复用 Dental3DView，真实模型 + L1 方案级示意。
import { Dental3DView } from '/v5/js/dental_3d.js?v=20261201p7a';

const esc = s => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

export function mountDental3DPanel(container, { mode = 'missing', onFdiSelect = () => {} } = {}) {
  if (!container) return { update() {}, focus() {}, snapshot() {} };
  const dual = mode === 'restoration';
  container.classList.add('d3d-panel');
  container.innerHTML = `
    <div class="d3d-toolbar">
      <div class="d3d-mode">
        ${dual
          ? '<span class="d3d-tag">补牙前（真实模型）</span><span class="d3d-tag d3d-tag-plan">方案示意预览 · L1</span>'
          : '<span class="d3d-tag">病例真实三维模型</span>'}
      </div>
      <span class="spacer" style="flex:1"></span>
      ${dual ? '' : '<label class="d3d-check"><input type="checkbox" class="d3d-markers" checked> 叠加缺牙标记</label>'}
      ${dual ? '<label class="d3d-check"><input type="checkbox" class="d3d-preview" checked> 显示方案示意</label>' : ''}
      <button class="btn btn-sm btn-quiet d3d-focus">聚焦选中牙位</button>
      <button class="btn btn-sm btn-quiet d3d-fit">全口视图</button>
    </div>
    <div class="d3d-views ${dual ? 'dual' : ''}">
      <div class="d3d-view"><div class="d3d-caption">${dual ? '原始 / 当前牙列（真实网格）' : '原始口扫 + 单牙分割网格'}</div><div class="d3d-stage a"></div></div>
      ${dual ? '<div class="d3d-view"><div class="d3d-caption">方案级示意预览（非 CAD 修复体）</div><div class="d3d-stage b"></div></div>' : ''}
    </div>
    <div class="d3d-status">等待病例模型…</div>
    <div class="d3d-disclaimer">三维网格来自病例真实口扫与单牙分割产物；补牙预览为 L1 方案级示意（非 CAD 修复体，仅高亮/标记），不生成修复体几何，不代表 CAD 设计或临床验证结果。</div>`;

  const stageA = container.querySelector('.d3d-stage.a');
  const stageB = container.querySelector('.d3d-stage.b');
  const viewA = new Dental3DView(stageA, { label: 'A', toothClick: fdi => onFdiSelect(fdi) });
  const viewB = dual ? new Dental3DView(stageB, { label: 'B', toothClick: fdi => onFdiSelect(fdi) }) : null;
  if (dual) viewA.syncWith(viewB);

  let loadedKey = '';
  let lastState = null;
  let rawInfo = null;
  const statusEl = container.querySelector('.d3d-status');

  function applySemantic() {
    if (!lastState) return;
    const { findings = [], records = {}, selectedFdi = null, planRecord = null } = lastState;
    // 双视图必须保留缺牙/待修复标记，否则方案预览失去空间依据。
    const showMarkers = dual ? true : (container.querySelector('.d3d-markers')?.checked ?? false);
    const showPreview = container.querySelector('.d3d-preview')?.checked ?? false;
    const targetViews = dual ? [viewA, viewB] : [viewA];
    targetViews.forEach(v => {
      const marks = v.setFindings(findings, showMarkers);
      v.highlight(selectedFdi);
      if (dual) {
        const rec = v === viewB ? (showPreview ? planRecord : null) : null;
        const result = v.setPlanPreview(rec, !!rec);
        if (v === viewB) v.userPreviewResult = result;   // 关闭预览也要清除旧状态
      }
      v.userMarkers = marks;
    });
    const rawTag = rawInfo
      ? `原始模型 ${rawInfo.format} · SHA256 ${String(rawInfo.sha256 || '').slice(0, 12)}…`
      : '原始模型未登记';
    if (dual) {
      statusEl.textContent = `${lastState.sampleId || '未选择病例'} · 真实网格已加载 · ${rawTag} · `
        + `${viewA.teeth.size} 颗单牙 · 方案预览：${viewB.userPreviewResult?.placed ? 'L1 标记已显示（无修复体几何）' : '无可显示几何，已如实提示'}`;
    } else {
      const placed = (viewA.userMarkers || []).filter(m => m.placed).length;
      const unplaced = (viewA.userMarkers || []).filter(m => !m.placed).length;
      statusEl.textContent = `${lastState.sampleId || '未选择病例'} · 真实网格已加载 · ${rawTag} · `
        + `${viewA.teeth.size} 颗单牙 · 三维缺牙标记 ${placed} 个`
        + (unplaced ? `（${unplaced} 个缺牙位无空间估计，未放置几何）` : '');
    }
  }

  async function update(state) {
    lastState = state || {};
    const sampleId = lastState.sampleId || '';
    if (!sampleId) {
      statusEl.textContent = '未选择病例——不加载任何网格';
      return;
    }
    const fdis = Array.from(new Set([
      ...(lastState.fdis || []),
      ...(lastState.findings || []).map(f => Number(f.fdi)),
      ...Object.keys(lastState.records || {}).map(Number),
      lastState.selectedFdi,
    ].filter(Boolean))).sort((a, b) => a - b);
    const key = `${sampleId}|${fdis.join(',')}`;
    if (key !== loadedKey) {
      statusEl.textContent = `正在加载 ${sampleId} 的真实口扫与单牙网格…`;
      try {
        const info = await fetch(`/api/v5/samples/${encodeURIComponent(sampleId)}/raw-model-info`)
          .then(r => r.json());
        if (!info.ok) throw new Error(info.error || '原始模型信息不可用');
        rawInfo = info;
        const a = await viewA.loadSample(sampleId, { fdis });
        if (dual) await viewB.loadSample(sampleId, { fdis });
        loadedKey = key;
        statusEl.textContent = `${sampleId} · 原始模型 ${info.format} · SHA256 ${String(info.sha256 || '').slice(0, 12)}…`
          + ` · 单牙网格 ${a.teeth} 颗`;
      } catch (e) {
        statusEl.textContent = `真实模型加载失败：${e?.message || e}（未显示任何替代模型）`;
        return;
      }
    }
    applySemantic();
  }

  container.querySelector('.d3d-markers')?.addEventListener('change', applySemantic);
  container.querySelector('.d3d-preview')?.addEventListener('change', applySemantic);
  container.querySelector('.d3d-focus')?.addEventListener('click', () => {
    if (lastState?.selectedFdi) viewA.focusFdi(lastState.selectedFdi);
  });
  container.querySelector('.d3d-fit')?.addEventListener('click', () => {
    viewA.fitAll(); if (dual) viewB.fitAll();
  });

  return {
    update,
    focus(fdi) { viewA.focusFdi(fdi); if (dual) viewB.focusFdi(fdi); },
    snapshot() { return viewA.snapshot(); },
  };
}
