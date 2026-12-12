# -*- coding: utf-8 -*-
"""七态缺牙识别独立评测（test fold 90 例真实病例）。

评测目的（任务书 §三.4）：
  - 七态分类准确率 / 各状态精确率召回率 / 混淆矩阵
  - 置信度校准、UNDETERMINED 占比、典型误判病例

两层评测口径（互为补充，均为真实病例，不使用合成 fixture）：
  - Layer A（决策层）：GT 质心（人工逐顶点标注导出）直接驱动引擎——
    度量"多证据融合决策"本身的分类质量，不含分割噪声；
  - Layer B（端到端）：真实分割产物（tooth_*.stl + manifest）驱动全管线——
    度量含分割噪声的系统行为（test fold 此前无产物，产物需先跑分割）。

Ground Truth 口径（对标注协议的诚实声明）：
  - PRESENT   = 该 FDI 顶点标注数 ≥ GT_MIN_VERTICES（人工标注只标真实可见牙）；
  - UNSUPPORTED = 智齿（本体系外）；
  - 其余（无标注）：按 GT 弓曲线（由 GT 在位牙拟合）测该槽位到原始网格
    最近顶点距离 > COVERAGE_MM → OUT_OF_SCAN，否则 MISSING。
    注意：该覆盖口径与引擎 E6 同几何口径（对 E6 是弱独立性），但
    MISSING vs PRESENT、漏检混淆仍完全有效；报告中如实声明。

用法：
  python scripts/eval_missing_seven_state.py \
      --data-root D:/RE.0 --fold test --out evals/missing_eval
（data-root 只读；报告写入 --out 指定目录）
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.missing.arch import slot_table  # noqa: E402
from src.missing.pipeline import AnalysisInput, run_analysis  # noqa: E402
from src.missing.states import (  # noqa: E402
    get_supported_fdi,
    get_wisdom_fdi,
)

GT_MIN_VERTICES = 50      # 低于此顶点数视为未标注该牙（防孤立噪点）
COVERAGE_MM = 12.0        # 与 pipeline.GAP_COVER_MM 同口径（声明见 docstring）
STATES = ["PRESENT", "MISSING", "SUSPECTED_MISSING", "UNDETERMINED",
          "OUT_OF_SCAN", "IMPACTED_OR_UNERUPTED", "UNSUPPORTED"]


def load_obj_vertices(path: Path) -> np.ndarray:
    import trimesh
    mesh = trimesh.load(str(path), process=False)
    return np.asarray(mesh.vertices, dtype=float)


def gt_for_jaw(jaw: str, vertices: np.ndarray, labels: list[int],
               ) -> tuple[dict[int, str], dict[int, list[float]], str | None]:
    """构造某颌 GT 状态 + GT 质心。返回 (gt_states, gt_centroids, curve_fail)。"""
    supported = get_supported_fdi(jaw)
    wisdom = get_wisdom_fdi(jaw)
    by_fdi: dict[int, list[int]] = defaultdict(list)
    for i, lab in enumerate(labels):
        if lab:
            by_fdi[int(lab)].append(i)
    gt_states: dict[int, str] = {}
    gt_centroids: dict[int, list[float]] = {}
    for fdi in wisdom:
        gt_states[fdi] = "UNSUPPORTED"
    present: dict[int, list[float]] = {}
    for fdi in supported:
        idx = by_fdi.get(fdi) or []
        if len(idx) >= GT_MIN_VERTICES:
            pts = vertices[idx]
            present[fdi] = pts.mean(axis=0).tolist()
            gt_states[fdi] = "PRESENT"
        else:
            gt_states[fdi] = ""          # 待覆盖判定
    # GT 弓曲线：由 GT 在位牙质心 + 槽位模板拟合（覆盖判定基座）
    slots = slot_table(jaw)
    curve = None
    if len(present) >= 4:
        from src.missing.pipeline import curve_point as _cp
        ts = np.array([slots[f] for f in sorted(present)])
        pts = np.array([present[f] for f in sorted(present)])
        A = np.stack([ts ** 2, ts, np.ones_like(ts)], axis=1)
        coef, *_ = np.linalg.lstsq(A, pts, rcond=None)
        # 存储布局与 pipeline.fit_arch_curve_3d 一致（行=基函数），取点
        # 复用 pipeline.curve_point——单一求值实现，避免两侧公式漂移
        curve = {"coef": {"x": coef[0].tolist(), "y": coef[1].tolist(),
                          "z": coef[2].tolist()}}
        _curve_point = _cp
    if curve is not None:
        try:
            from scipy.spatial import cKDTree
            step = max(1, len(vertices) // 30000)
            tree = cKDTree(vertices[::step])
            for fdi in supported:
                if gt_states[fdi] != "":
                    continue
                pt = _curve_point(curve, slots[fdi])
                dist, _ = tree.query(np.asarray(pt, dtype=float))
                gt_states[fdi] = ("OUT_OF_SCAN" if float(dist) > COVERAGE_MM
                                  else "MISSING")
        except Exception:                 # noqa: BLE001 — 无 scipy 时按 MISSING 处理
            for fdi in supported:
                if gt_states[fdi] == "":
                    gt_states[fdi] = "MISSING"
    else:
        for fdi in supported:
            if gt_states[fdi] == "":
                gt_states[fdi] = "UNDETERMINED"   # GT 无法判定（极少：GT 牙 <4）
    for fdi in present:
        gt_centroids[fdi] = present[fdi]
    return gt_states, gt_centroids, (None if curve is not None else "curve_fit_failed")


def find_products(out_root: Path, sid: str) -> Path | None:
    base = out_root / sid
    if (base / "manifest.json").is_file() and any(base.glob("tooth_*.stl")):
        return base
    for d in sorted(out_root.glob(f"*_{sid}_v431_*")):
        if (d / "manifest.json").is_file() and any(d.glob("tooth_*.stl")):
            return d
    return None


def product_centroids(pdir: Path) -> dict[int, list[float]]:
    from src.missing.pipeline import load_tooth_centroids
    return load_tooth_centroids(str(pdir))


def run_layer(inp: AnalysisInput) -> dict:
    rep = run_analysis(inp)
    return {f["fdi"]: f for f in rep["findings"]}, rep


def confusion(gt: dict[int, str], pred: dict[int, dict]) -> Counter:
    c = Counter()
    for fdi, g in gt.items():
        p = pred.get(fdi)
        ps = p["state"] if p else "NO_FINDING"
        c[(g, ps)] += 1
    return c


def per_class(cm: Counter) -> dict:
    out = {}
    for s in STATES:
        tp = cm.get((s, s), 0)
        fp = sum(v for (g, p), v in cm.items() if p == s and g != s)
        fn = sum(v for (g, p), v in cm.items() if g == s and p != s)
        prec = tp / (tp + fp) if tp + fp else None
        rec = tp / (tp + fn) if tp + fn else None
        f1 = (2 * prec * rec / (prec + rec)
              if prec is not None and rec is not None and prec + rec > 0 else None)
        out[s] = {"tp": tp, "fp": fp, "fn": fn,
                  "precision": round(prec, 4) if prec is not None else None,
                  "recall": round(rec, 4) if rec is not None else None,
                  "f1": round(f1, 4) if f1 is not None else None}
    return out


def calibration(pred_by_case: list[dict]) -> list[dict]:
    """置信度校准分箱：definitive 结论（非 UNDETERMINED）的正确率 vs 置信度。"""
    bins = [(0.5, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1.01)]
    out = []
    for lo, hi in bins:
        n = correct = 0
        for case in pred_by_case:
            for fdi, p in case["pred"].items():
                g = case["gt"].get(fdi)
                if g is None or p["state"] == "UNDETERMINED":
                    continue
                if lo <= p["confidence"] < hi:
                    n += 1
                    correct += int(p["state"] == g)
        out.append({"bin": f"[{lo:.1f},{hi:.1f})", "n": n,
                    "accuracy": round(correct / n, 4) if n else None})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", default="D:/RE.0")
    ap.add_argument("--fold", default="test")
    ap.add_argument("--jaws", default="lower,upper")
    ap.add_argument("--limit", type=int, default=0, help="仅前 N 例（调试）")
    ap.add_argument("--out", default=str(ROOT / "evals" / "missing_eval"))
    args = ap.parse_args()

    data_root = Path(args.data_root)
    ids = [l.strip() for l in
           (data_root / "data" / "splits" / f"base_name_{args.fold}_fold.txt")
           .read_text(encoding="utf-8").splitlines() if l.strip()]
    if args.limit:
        ids = ids[: args.limit]
    jaws = [j.strip() for j in args.jaws.split(",") if j.strip()]

    t0 = time.time()
    cases = []
    for sid in ids:
        for jaw in jaws:
            ann_path = data_root / "data" / "annotations" / jaw / f"{sid}_{jaw}.json"
            obj_path = data_root / "data" / "raw" / "train" / jaw / f"{sid}_{jaw}.obj"
            if not ann_path.is_file() or not obj_path.is_file():
                cases.append({"sample_id": sid, "jaw": jaw, "skipped": "missing_input"})
                continue
            # 每颌独立加载（上下颌 OBJ 顶点数不同，不可共享顶点数组）
            verts = load_obj_vertices(obj_path)
            labels = json.loads(ann_path.read_text(encoding="utf-8"))["labels"]
            if len(labels) != len(verts):
                cases.append({"sample_id": sid, "jaw": jaw,
                              "skipped": f"label_len_mismatch {len(labels)}!={len(verts)}"})
                continue
            gt_states, gt_centroids, curve_fail = gt_for_jaw(jaw, verts, labels)
            raw = str(obj_path)
            # Layer A：GT 质心（决策层）
            pred_a, rep_a = run_layer(AnalysisInput(
                sample_id=sid, jaw=jaw, tooth_centroids=gt_centroids,
                raw_mesh_path=raw))
            # Layer B：真实分割产物（若存在）
            pred_b = None
            pdir = find_products(data_root / "output", sid)
            if pdir is not None:
                try:
                    manifest = json.loads((pdir / "manifest.json")
                                          .read_text(encoding="utf-8"))
                    mjaw = str(manifest.get("jaw") or jaw).lower()
                    if mjaw == jaw:
                        pred_b, _ = run_layer(AnalysisInput(
                            sample_id=sid, jaw=jaw,
                            tooth_centroids=product_centroids(pdir),
                            product_dir=str(pdir),
                            product_manifest_sha=(manifest.get("input") or {})
                            .get("sha256"),
                            raw_mesh_path=raw))
                except Exception as exc:      # noqa: BLE001
                    cases.append({"sample_id": sid, "jaw": jaw,
                                  "layerB_error": f"{type(exc).__name__}: {exc}"})
            cases.append({
                "sample_id": sid, "jaw": jaw,
                "gt": gt_states, "gt_curve_fail": curve_fail,
                "pred_a": {str(k): {"state": v["state"],
                                    "confidence": v["confidence"],
                                    "rule": v.get("rule"),
                                    "evidence_kinds": [e["kind"] for e in v["evidence"]]}
                           for k, v in pred_a.items()},
                "pred_b": ({str(k): {"state": v["state"],
                                     "confidence": v["confidence"],
                                     "rule": v.get("rule")}
                            for k, v in pred_b.items()} if pred_b else None),
                "warnings_a": rep_a.get("warnings") or [],
            })
        print(f"[{time.time()-t0:6.1f}s] {sid} done", flush=True)

    # ── 汇总 ──
    valid = [c for c in cases if "gt" in c]
    cm_a, cm_b = Counter(), Counter()
    for c in valid:
        cm_a += confusion(c["gt"], {int(k): v for k, v in c["pred_a"].items()})
        if c.get("pred_b"):
            cm_b += confusion(c["gt"], {int(k): v for k, v in c["pred_b"].items()})
    undet_a = sum(v for (g, p), v in cm_a.items() if p == "UNDETERMINED")
    total_a = sum(cm_a.values())
    undet_b = sum(v for (g, p), v in cm_b.items() if p == "UNDETERMINED")
    total_b = sum(cm_b.values())

    failures = []
    for c in valid:
        for fdi, g in c["gt"].items():
            p = c["pred_a"].get(str(fdi))
            if p and p["state"] != g:
                failures.append({"sample_id": c["sample_id"], "jaw": c["jaw"],
                                 "fdi": fdi, "gt": g, "pred": p["state"],
                                 "confidence": p["confidence"],
                                 "rule": p.get("rule"),
                                 "evidence_kinds": p.get("evidence_kinds")})

    result = {
        "meta": {
            "fold": args.fold, "jaws": jaws, "cases_requested": len(ids),
            "cases_evaluated": len(valid),
            "skipped": [c for c in cases if "skipped" in c or "layerB_error" in c],
            "gt_protocol": {
                "present_min_vertices": GT_MIN_VERTICES,
                "coverage_mm": COVERAGE_MM,
                "note": "覆盖口径与引擎 E6 同几何口径（弱独立），"
                        "MISSING/OUT_OF_SCAN 之外的混淆完全有效",
            },
            "duration_s": round(time.time() - t0, 1),
        },
        "layer_a": {
            "confusion_matrix": {f"{g}->{p}": v for (g, p), v in sorted(cm_a.items())},
            "per_class": per_class(cm_a),
            "accuracy": round(sum(v for (g, p), v in cm_a.items() if g == p)
                              / total_a, 4) if total_a else None,
            "undetermined_ratio": round(undet_a / total_a, 4) if total_a else None,
        },
        "layer_b": ({"confusion_matrix": {f"{g}->{p}": v for (g, p), v in sorted(cm_b.items())},
                     "per_class": per_class(cm_b),
                     "accuracy": round(sum(v for (g, p), v in cm_b.items() if g == p)
                                       / total_b, 4) if total_b else None,
                     "undetermined_ratio": round(undet_b / total_b, 4) if total_b else None,
                     "note": "端到端（含分割噪声）；产物覆盖有限时仅汇总有产物病例"}
                    if total_b else {"note": "test fold 无分割产物——Layer B 未评测"}),
        "calibration_layer_a": calibration(
            [{"gt": c["gt"], "pred": {int(k): v for k, v in c["pred_a"].items()}}
             for c in valid]),
        "failures_layer_a": failures[:80],
        "failure_counts": {f"{g}->{p}": v
                           for (g, p), v in sorted(
                               Counter((f["gt"], f["pred"])
                                       for f in failures).items())},
        "cases": cases,
    }

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "missing_seven_state_eval.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    # Markdown 摘要
    la = result["layer_a"]
    lines = [
        "# 七态缺牙识别独立评测（fold=" + args.fold + "）",
        "",
        f"- 病例：{la and result['meta']['cases_evaluated']} 例 × {jaws}（真实 test fold，非合成）",
        f"- Layer A（决策层）准确率：**{la['accuracy']}**，UNDETERMINED 占比：**{la['undetermined_ratio']}**",
        f"- Layer B（端到端）：{result['layer_b'].get('note', '')}"
        + (f" 准确率 {result['layer_b']['accuracy']}" if result["layer_b"].get("accuracy") is not None else ""),
        "",
        "## Layer A 每状态 P/R/F1",
        "",
        "| 状态 | TP | FP | FN | P | R | F1 |",
        "|---|---|---|---|---|---|---|",
    ]
    for s, m in la["per_class"].items():
        lines.append(f"| {s} | {m['tp']} | {m['fp']} | {m['fn']} | "
                     f"{m['precision']} | {m['recall']} | {m['f1']} |")
    lines += ["", "## 置信度校准（Layer A）", "",
              "| 分箱 | n | 经验正确率 |", "|---|---|---|"]
    for b in result["calibration_layer_a"]:
        lines.append(f"| {b['bin']} | {b['n']} | {b['accuracy']} |")
    lines += ["", f"## 典型误判（前 20 / 共 {len(failures)}）", ""]
    for f in failures[:20]:
        lines.append(f"- {f['sample_id']}({f['jaw']}) FDI {f['fdi']}: "
                     f"GT={f['gt']} → 预测={f['pred']} conf={f['confidence']} "
                     f"rule={f['rule']} 证据={f['evidence_kinds']}")
    (out_dir / "SUMMARY.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"\nDONE → {out_dir}")
    print(f"Layer A acc={la['accuracy']} undet={la['undetermined_ratio']} "
          f"failures={len(failures)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
