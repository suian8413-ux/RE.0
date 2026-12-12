# -*- coding: utf-8 -*-
"""缺牙识别离线评测（真实标注派生真值 + 合成用例）。

指标口径（诚实声明）：
  * GT 来自人工逐顶点 FDI 标注（``GT_DERIVED_FROM_ANNOTATION``），
    MISSING 为「标注中无该牙位顶点」的**派生**真值，不是独立临床金标准；
  * 阳性类 = 缺牙（``MISSING``；另附 ``MISSING ∪ SUSPECTED_MISSING`` 口径）；
  * 同时报告 UNDETERMINED 比例，避免用「多判不确定」刷高 F1；
  * 未接入骨证据时不臆造结论。

    python ai_iteration_dental/tools/eval_missing.py
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (ROOT, os.path.join(ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import numpy as np


def _prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4),
            "f1": round(f1, 4), "tp": tp, "fp": fp, "fn": fn}


def evaluate_reports(reports: list[dict], gt: dict) -> dict:
    """reports: [{'case','jaw','findings':[...]}]；gt: {case: {fdi: present_bool}}"""
    miss_tp = miss_fp = miss_fn = 0
    soft_tp = soft_fp = soft_fn = 0
    present_tp = present_fn = 0
    undetermined = total_slots = 0
    unsupported = 0
    per_case = []
    rule_hits: dict[str, int] = {}

    for rep in reports:
        name = rep["case"]
        truth = gt.get(name)
        if truth is None:
            continue
        case_m = {"tp": 0, "fp": 0, "fn": 0}
        for f in rep["findings"]:
            fdi = int(f["fdi"])
            if fdi not in truth:
                continue
            state = f["state"]
            if state == "UNSUPPORTED":
                # 智齿位：体系明确不判缺牙（R0），不进入缺牙 F1 分母
                unsupported += 1
                continue
            rule_hits[f.get("rule", "?")] = rule_hits.get(f.get("rule", "?"), 0) + 1
            gt_present = bool(truth[fdi])
            total_slots += 1
            if state == "UNDETERMINED":
                undetermined += 1
            # 缺牙阳性
            pred_missing = state == "MISSING"
            pred_soft = state in ("MISSING", "SUSPECTED_MISSING")
            if gt_present:
                if state == "PRESENT":
                    present_tp += 1
                else:
                    present_fn += 1
            else:
                if pred_missing:
                    miss_tp += 1
                    case_m["tp"] += 1
                else:
                    miss_fn += 1
                    case_m["fn"] += 1
                if pred_soft:
                    soft_tp += 1
                else:
                    soft_fn += 1
            if pred_missing and gt_present:
                miss_fp += 1
                case_m["fp"] += 1
            if pred_soft and gt_present:
                soft_fp += 1
        per_case.append({"case": name, **case_m})

    return {
        "missing_strict": _prf(miss_tp, miss_fp, miss_fn),
        "missing_incl_suspected": _prf(soft_tp, soft_fp, soft_fn),
        "present_recall": round(present_tp / (present_tp + present_fn), 4)
        if present_tp + present_fn else None,
        "undetermined_ratio": round(undetermined / total_slots, 4)
        if total_slots else None,
        "total_slots": total_slots,
        "unsupported_slots_excluded": unsupported,
        "case_count": len(per_case),
        "rule_hits": dict(sorted(rule_hits.items())),
        "per_case": per_case,
    }


def run_gt_cases(gt_payload: dict, limit: int | None = None,
                 with_mesh: bool = False) -> list[dict]:
    from missing.pipeline import AnalysisInput, run_analysis

    reports = []
    cases = [c for c in gt_payload["cases"] if "skip" not in c]
    for case in cases[:limit] if limit else cases:
        raw = None
        if with_mesh:
            cand = os.path.join(ROOT, "data", "raw", "train", case["jaw"],
                                f"{case['case']}.obj")
            raw = cand if os.path.isfile(cand) else None
        inp = AnalysisInput(
            sample_id=case["case"], jaw=case["jaw"],
            tooth_centroids={int(k): v for k, v in case["centroids"].items()},
            raw_mesh_path=raw)
        t0 = time.perf_counter()
        rep = run_analysis(inp)
        rep["_elapsed_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        reports.append({"case": case["case"], "jaw": case["jaw"],
                        "findings": rep["findings"],
                        "elapsed_ms": rep["_elapsed_ms"]})
    return reports


def _synthetic_cases() -> list[dict]:
    """合成牙弓：14 位理想弓，删除指定牙位 → 已知真值。"""
    sys.path.insert(0, os.path.join(ROOT, "src"))
    from missing.arch import slot_table
    slots = slot_table("lower")
    base = {}
    for fdi, t in slots.items():
        base[fdi] = [round(12.0 * float(t) + 0.4 * float(t) ** 3, 4),
                     round(9.0 * (1.0 - float(t) ** 2), 4), 0.0]
    cases = []
    for name, removed in (("synth_full", ()),
                          ("synth_gap_36", (36,)),
                          ("synth_gap_36_46", (36, 46)),
                          ("synth_posterior_free", (37, 47)),
                          ("synth_anterior", (31, 41))):
        centroids = {f: base[f] for f in base if f not in removed}
        cases.append({"case": name,
                      "centroids": centroids,
                      "gt": {f: (f not in removed) for f in base}})
    return cases


def evaluate_synthetic() -> dict:
    from missing.pipeline import AnalysisInput, run_analysis

    reports, gt = [], {}
    for case in _synthetic_cases():
        inp = AnalysisInput(sample_id=case["case"], jaw="lower",
                            tooth_centroids={int(k): v for k, v
                                             in case["centroids"].items()})
        rep = run_analysis(inp)
        reports.append({"case": case["case"], "jaw": "lower",
                        "findings": rep["findings"]})
        gt[case["case"]] = case["gt"]
    out = evaluate_reports(reports, gt)
    out["kind"] = "synthetic_arch"
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gt", default=os.path.join(
        ROOT, "ai_iteration_dental", "fixtures", "missing_gt.json"))
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--with-mesh", action="store_true",
                    help="按生产链路传入原始网格（启用 E2 嵴顶 / E6 覆盖证据）")
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)

    payload = json.load(open(args.gt, encoding="utf-8"))
    from missing.states import get_supported_fdi, get_wisdom_fdi
    gt = {}
    for c in payload["cases"]:
        if "skip" in c:
            continue
        supported = set(get_supported_fdi(c["jaw"]))
        present = set(int(x) for x in c["present_fdis"])
        truth = {fdi: (fdi in present) for fdi in supported}
        for fdi in get_wisdom_fdi(c["jaw"]):
            truth[fdi] = fdi in present
        gt[c["case"]] = truth
    reports = run_gt_cases(payload, limit=args.limit, with_mesh=args.with_mesh)
    real = evaluate_reports(reports, gt)
    real["kind"] = ("real_annotation_centroids+raw_mesh" if args.with_mesh
                    else "real_annotation_centroids")
    synth = evaluate_synthetic()
    out = {"real": real, "synthetic": synth,
           "gt_kind": payload.get("gt_kind"),
           "case_count": len(reports),
           "elapsed_ms_total": round(sum(r["elapsed_ms"] for r in reports), 1)}
    print(json.dumps({k: v for k, v in out.items() if k != "real"} | {
        "real_summary": {k: real[k] for k in
                         ("missing_strict", "missing_incl_suspected",
                          "present_recall", "undetermined_ratio", "case_count")}},
        ensure_ascii=False, indent=2))
    if args.out:
        os.makedirs(os.path.dirname(args.out), exist_ok=True)
        json.dump(out, open(args.out, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
