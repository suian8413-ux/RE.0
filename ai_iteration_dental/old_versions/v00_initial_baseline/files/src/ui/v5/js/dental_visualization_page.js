// -*- coding: utf-8 -*-
// 图形化结果页（结果包内查看 / 打印导出）：只读，所有内容来自快照 API。
import { api } from '/v5/js/api_client.js';
import { esc, errorMessage } from '/v5/js/ui.js';
import {
  buildCells, renderLegend, mountArch, fdiName,
} from '/v5/js/dental_chart.js?v=20261201p6a';

const params = new URLSearchParams(location.search);
const sampleId = params.get('sample') || '';
const root = document.getElementById('dvRoot');
const head = document.getElementById('dvHead');

function section(title, body) {
  return `<section class="panel"><div class="panel-head"><h3>${esc(title)}</h3></div><div class="panel-body">${body}</div></section>`;
}

function renderMissing(missing) {
  if (!missing?.available) {
    return '<div class="empty-inline">本病例无缺牙分析数据（不生成示意结论）。</div>';
  }
  const findings = missing.findings || [];
  const annotations = missing.annotations || {};
  const notable = findings.filter(f => {
    const a = annotations[String(f.fdi)];
    const st = a?.source === 'human' ? a.state : f.state;
    return st !== 'PRESENT' && st !== 'UNSUPPORTED';
  });
  const rows = notable.map(f => {
    const a = annotations[String(f.fdi)];
    return `<div class="finding"><b>${f.fdi}</b> ${esc(fdiName(f.fdi))} · AI ${esc(f.state)}`
      + ` · ${a?.source === 'human' ? `人工 ${esc(a.state)}` : '未复核'}</div>`;
  }).join('') || '<div class="empty-inline">无异常牙位结论</div>';
  return `<div id="dvArchMissing"></div>${renderLegend('missing')}`
    + `<div class="kv" style="margin-top:10px"><span class="k">报告</span><span class="v mono">${esc(missing.report_path || '—')}</span>`
    + `<span class="k">标注版本</span><span class="v">v${missing.annotation_version}</span>`
    + `<span class="k">颌位</span><span class="v">${esc(missing.jaw || '—')}</span></div>`
    + `<div class="d-block"><div class="d-block-title">需关注牙位（AI 与人工并列）</div>${rows}</div>`;
}

function renderRestoration(resto) {
  if (!resto?.available) {
    return '<div class="empty-inline">本病例无补牙记录或方案（不生成示意方案）。</div>';
  }
  const records = resto.records || {};
  const items = Object.values(records).filter(r =>
    r.need_status === 'CONFIRMED_NEED' || r.need_status === 'TREATED').map(r =>
    `<div class="d-plan-card"><b>FDI ${r.fdi}</b> · ${esc(r.restoration_type)} · ${esc(r.need_status)}`
    + ` · 材料 ${esc(r.material || '—')} · 面位 ${esc(r.surfaces || '未记录')}`
    + `${r.note ? ` · ${esc(r.note)}` : ''}</div>`).join('') || '<div class="empty-inline">无已确认修复项</div>';
  return `<div id="dvArchRestoration"></div>${renderLegend('restoration')}`
    + `<div class="kv" style="margin-top:10px"><span class="k">记录版本</span><span class="v">v${resto.version}</span>`
    + `<span class="k">方案单</span><span class="v mono">${esc(resto.plan_path || '未生成')}</span></div>`
    + `<div class="d-block"><div class="d-block-title">已确认修复项（方案管理，非 CAD）</div>${items}</div>`;
}

async function main() {
  if (!sampleId) {
    root.innerHTML = '<div class="empty">缺少 sample 参数——请从结果包进入图形化结果页。</div>';
    return;
  }
  try {
    const res = await api.dentalVisualization(sampleId);
    const snap = res.snapshot;
    head.textContent = `${sampleId} · 生成于 ${snap.generated_at} · 快照 schema ${snap.schema_version}`;
    root.innerHTML = [
      '<div class="d-notice-soft" style="margin-bottom:14px">图形化结果只引用真实报告、标注版本链与修复记录版本链。'
        + '牙位图为状态示意，不是 CAD 修复体，也不是临床设计结果。</div>',
      section('缺牙 · 全口牙弓图', renderMissing(snap.missing)),
      section('补牙 · 全口牙位图', renderRestoration(snap.restoration)),
      section('三维资产与预览层级', `<div class="kv">`
        + `<span class="k">原始口扫</span><span class="v mono">${esc(snap.three_d?.raw_model?.path || '未登记')}</span>`
        + `<span class="k">单牙网格</span><span class="v">${snap.three_d?.tooth_models?.length || 0} 颗真实分割产物</span>`
        + `<span class="k">预览层级</span><span class="v">${esc(snap.three_d?.preview_level || '无')}</span>`
        + `<span class="k">修复体几何生成</span><span class="v">${snap.three_d?.geometry_generated ? '是' : '否（L1 方案级示意）'}</span></div>`
        + `<div class="d-notice-soft" style="margin-top:10px">${esc(snap.three_d?.cad_claim || '')}</div>`),
      section('数据版本与溯源', `<div class="kv">${snap.provenance.map(p =>
        `<span class="k mono">${esc(p.path)}</span><span class="v mono">${esc(p.sha256.slice(0, 16))}… · ${p.size_bytes} B</span>`).join('')}</div>`
        + `<div class="d-notice-soft" style="margin-top:10px">${esc(snap.bindings.cad_claim)}</div>`),
    ].join('');
    const miss = snap.missing;
    mountArch(document.getElementById('dvArchMissing'), {
      mode: 'missing',
      cells: buildCells({ mode: 'missing', findings: miss.findings || [],
                          annotations: miss.annotations || {}, jaw: miss.jaw }),
      title: '缺牙 · 全口牙弓图（结果包快照）',
    });
    const resto = snap.restoration;
    mountArch(document.getElementById('dvArchRestoration'), {
      mode: 'restoration',
      cells: buildCells({ mode: 'restoration', records: resto.records || {} }),
      title: '补牙 · 全口牙位图（结果包快照）',
    });
    document.getElementById('dvPrint')?.addEventListener('click', () => window.print());
  } catch (e) {
    root.innerHTML = `<div class="empty">图形化结果读取失败：${esc(errorMessage(e))}</div>`;
  }
}

main();
