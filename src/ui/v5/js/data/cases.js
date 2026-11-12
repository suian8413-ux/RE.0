// 病例（= output/<sample_id> 目录）真实数据层：目录扫描 + manifest 聚合。
// 后端没有患者主数据/病例 CRUD；本层不伪造任何字段。
import { api } from '../api_client.js?v=perf1';

const manifestCache = new Map();
const manifestNegAt = new Map();
const qcCache = new Map();
let samplesCache = { at: 0, rows: [] };

const CACHE_TTL = 20000;

export async function listSamples({ force = false } = {}) {
  if (!force && Date.now() - samplesCache.at < CACHE_TTL) return samplesCache.rows;
  const d = await api.samples();
  const rows = (d.samples || []).map(s => ({ name: s.name, tooth_count: s.tooth_count }));
  samplesCache = { at: Date.now(), rows };
  return rows;
}

// 修复历史缺陷：失败结果曾永久缓存 null（刷新页面前无法恢复）。
// 负缓存只保留 20s（与 samplesCache TTL 一致），到期自动重试。
const NEG_TTL = 20000;

export async function getManifest(sampleId, { force = false } = {}) {
  if (!force && manifestCache.has(sampleId)) {
    const hit = manifestCache.get(sampleId);
    if (hit !== null) return hit;   // 正缓存：manifest 产物不可变，保持原语义
    if (Date.now() - (manifestNegAt.get(sampleId) || 0) < NEG_TTL) return null;   // 负缓存 20s 内直接短路
  }
  try {
    const m = await api.manifest(sampleId);
    manifestCache.set(sampleId, m);
    return m;
  } catch {
    manifestCache.set(sampleId, null);
    manifestNegAt.set(sampleId, Date.now());
    return null;
  }
}

export async function getQc(sampleId, { force = false } = {}) {
  if (!force && qcCache.has(sampleId)) return qcCache.get(sampleId);
  const qc = await api.qc(sampleId);
  qcCache.set(sampleId, qc);
  return qc;
}

export async function getMetrics(sampleId) {
  try { return await api.metrics(sampleId); } catch { return null; }
}

export async function getRenderSummary(sampleId) {
  try { return await api.renderSummary(sampleId); } catch { return null; }
}

export async function enrichSample(sample, { withQc = false } = {}) {
  const manifest = await getManifest(sample.name);
  const meta = {
    ...sample,
    manifest,
    jaw: manifest?.jaw || null,
    mode: manifest?.mode || null,
    status: manifest?.status || null,
    fdi_ids: manifest?.fdi_ids || [],
    warnings: manifest?.warnings || [],
    detected: manifest?.detected || null,
    input_path: manifest?.input?.path || '',
    model_path: manifest?.model?.path || '',
    re0_git: manifest?.re0_git || '',
    teeth: manifest?.teeth || [],
    has_manifest: !!manifest,
  };
  if (withQc) {
    try { meta.qc = await getQc(sample.name); }
    catch (e) { meta.qc = null; meta.qc_error = e?.message || 'QC 不可用'; }
  }
  return meta;
}

// 有限并发，避免几十个案例同时打满目录/IO
export async function listCases({ limit = 60, withQc = false, force = false } = {}) {
  const rows = await listSamples({ force });
  const slice = rows.slice(0, limit);
  const out = [];
  let cursor = 0;
  async function worker() {
    while (cursor < slice.length) {
      const idx = cursor++;
      out[idx] = await enrichSample(slice[idx], { withQc });
    }
  }
  await Promise.all(Array.from({ length: Math.min(6, slice.length) }, worker));
  return out;
}

export function caseTimestamp(name) {
  const m = String(name || '').match(/(20\d{6})_(\d{6})/);
  if (!m) return 0;
  const d = m[1];
  const t = m[2];
  return Number(`${d.slice(0, 4)}${d.slice(4, 6)}${d.slice(6, 8)}${t.slice(0, 2)}${t.slice(2, 4)}${t.slice(4, 6)}`);
}

export function sortCases(cases, order = 'new') {
  return [...cases].sort((a, b) => {
    const ta = caseTimestamp(a.name);
    const tb = caseTimestamp(b.name);
    if (ta !== tb) return order === 'new' ? tb - ta : ta - tb;
    return order === 'new' ? b.name.localeCompare(a.name) : a.name.localeCompare(b.name);
  });
}

// 默认展示优先选择“完整病例”，避免把单牙/冒烟测试样本当成主展示对象。
export function pickPreferred(rows, { minTeeth = 8 } = {}) {
  const sorted = [...rows].sort((a, b) => caseTimestamp(b.name) - caseTimestamp(a.name));
  return sorted.find(r => Number(r.tooth_count) >= minTeeth) || sorted[0] || null;
}

export function artifactsOf(meta) {
  if (!meta?.manifest) return [];
  const sample = meta.name;
  const list = [
    { kind: 'manifest', name: 'manifest.json', url: api.outputUrl(sample, 'manifest.json'), size: null },
  ];
  for (const t of meta.manifest.teeth || []) {
    const fdi = t.fdi_id;
    if (t.stl_path) list.push({ kind: 'stl', name: `tooth_${fdi}.stl`, fdi, url: api.outputUrl(sample, `tooth_${fdi}.stl`) });
    if (t.glb_path) list.push({ kind: 'glb', name: `tooth_${fdi}.glb`, fdi, url: api.outputUrl(sample, `tooth_${fdi}.glb`) });
  }
  return list;
}

export function reportImages(sampleId) {
  const base = `/output/${encodeURIComponent(sampleId)}/agent/renders/overview`;
  return [
    { name: '三视图', url: `${base}/three_view.png` },
    { name: '正面', url: `${base}/overview_front.png` },
    { name: '咬合面', url: `${base}/overview_occlusal.png` },
    { name: '侧面', url: `${base}/overview_side.png` },
  ];
}

export function sampleSearchText(meta) {
  return [meta.name, meta.jaw, meta.mode, meta.status, ...(meta.fdi_ids || [])].join(' ').toLowerCase();
}

// 任务 payload → 真实产物样本。
// 主仓已知缺陷：执行器只认 teeth/tooth_count，run_segmentation 实际成功时
// 任务仍可能被判 FAILED，result 为空。此处仅从 plan.args.output_dir 推导
// 已存在的输出目录名，交给前端做“失败但产物存在，需人工复核”的诚实展示；
// 不修改后端状态语义。
export function sampleFromTask(payload) {
  const result = payload?.result || {};
  if (result.sample_id) return { sampleId: result.sample_id, source: 'result', result, warning: '' };
  const steps = payload?.plan?.steps || [];
  const seg = steps.find(s => s.action === 'run_segmentation');
  const out = seg?.args?.output_dir || seg?.result?.output_dir;
  if (!out) return null;
  const sampleId = String(out).replace(/[\\/]+$/, '').split(/[\\/]/).filter(Boolean).pop();
  if (!sampleId) return null;
  return {
    sampleId,
    source: 'plan_args',
    result: { ...result, sample_id: sampleId },
    warning: '后端将本次任务判定为失败（分割完成但未检出牙齿），但执行器已生成输出目录。产物是否完整需人工复核。',
  };
}
