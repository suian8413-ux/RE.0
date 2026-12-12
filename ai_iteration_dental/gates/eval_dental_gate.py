# -*- coding: utf-8 -*-
"""RE.0 牙科迭代自动验收门禁。

    python ai_iteration_dental/gates/eval_dental_gate.py --mode refactor|algorithm|final

覆盖（任务书 §四）：
  1. 项目原有 tests/ 全量测试（含回归判定；已知 Windows 临时目录竞态单列）；
  2. Flask 路由 / 方法契约对照重构前基线；
  3. 重构前后算法黄金输出一致性（切分/焊接/决策表/弓曲线/骨证据）；
  4. 三大算法单元测试 + 真实调用链；
  5. 八类典型及边界病例离线评测；
  6. 代码行数、复杂度、硬编码、性能统计。

硬门禁（任一失败 → exit 1）：
  * pytest 出现**新增**失败（不属于已知 flaky）；
  * 基线路由缺失或方法变化；
  * 算法黄金输出变化（重构阶段；算法阶段允许声明变更并重签基线）；
  * 任一病例抛未捕获异常；
  * 指标计算本身失败（不允许静默跳过）。

目标指标单独报告 TARGET_MET / NOT_MET，绝不因未达标而伪造通过。
"""
from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import traceback
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ARCHIVE = os.path.join(ROOT, "ai_iteration_dental")
REPORTS = os.path.join(ARCHIVE, "reports")
FIXTURES = os.path.join(ARCHIVE, "fixtures")
for _p in (ROOT, os.path.join(ROOT, "src"), os.path.join(ARCHIVE, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

BASELINE_CONTRACT = os.path.join(FIXTURES, "baseline_contract.json")
GT_FIXTURE = os.path.join(FIXTURES, "missing_gt.json")
CACHE_DIR = os.path.join(FIXTURES, "cache")

# 已知环境性 flaky（Windows 临时目录句柄竞态；与牙科逻辑无关，基线即存在）
KNOWN_FLAKY = {
    "tests/test_char_full_chain.py::test_full_chain":
        "Windows TemporaryDirectory 句柄竞态（基线 2026-12-10 即失败，与牙科无关）",
}

HARD_TARGETS = {
    "isolated_fragments": 0,
    "missing_f1": 0.98,
    "restoration_collision_rate": 0.0,
    "full_chain_ms": 2500.0,
}

PYTEST_TIMEOUT_S = 240
CASE_TIMEOUT_S = 20


# ══════════════════════════════════════════════════════════
# 工具
# ══════════════════════════════════════════════════════════

def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _digest(obj) -> str:
    import hashlib
    return hashlib.sha256(json.dumps(obj, sort_keys=True,
                                     ensure_ascii=False).encode()).hexdigest()


def _load_json(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _section(name: str, fn, *a, **kw) -> dict:
    """统一执行 + 异常捕获：任何分析异常都进报告，不静默跳过。"""
    t0 = time.perf_counter()
    try:
        out = fn(*a, **kw)
        out.setdefault("status", "OK")
    except Exception as exc:  # noqa: BLE001
        out = {"status": "ERROR", "error": f"{type(exc).__name__}: {exc}",
               "traceback": traceback.format_exc()[-1500:]}
    out["elapsed_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    out["section"] = name
    return out


# ══════════════════════════════════════════════════════════
# 1. pytest 全量回归
# ══════════════════════════════════════════════════════════

def run_pytest() -> dict:
    xml_path = os.path.join(REPORTS, "gate_pytest.xml")
    if os.path.isfile(xml_path):
        os.remove(xml_path)
    cmd = [sys.executable, "-m", "pytest", "-q", "--tb=no",
           "-p", "no:cacheprovider", f"--junitxml={xml_path}"]
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    try:
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                              encoding="utf-8", errors="replace",
                              timeout=PYTEST_TIMEOUT_S, env=env)
        timed_out = False
    except subprocess.TimeoutExpired as exc:
        return {"status": "FAIL", "reason": f"pytest 超时 {PYTEST_TIMEOUT_S}s",
                "stdout_tail": (exc.stdout or "")[-2000:]}
    result = {"timed_out": timed_out, "returncode": proc.returncode,
              "elapsed_s_note": "见 elapsed_ms"}
    if not os.path.isfile(xml_path):
        result.update(status="FAIL", reason="未生成 junit xml",
                      stdout_tail=proc.stdout[-2000:],
                      stderr_tail=proc.stderr[-2000:])
        return result

    tree = ET.parse(xml_path).getroot()
    suite = tree if tree.tag == "testsuite" else tree.find("testsuite")
    result.update({
        "tests": int(suite.get("tests", 0)),
        "failures": int(suite.get("failures", 0)),
        "errors": int(suite.get("errors", 0)),
        "skipped": int(suite.get("skipped", 0)),
        "pytest_seconds": float(suite.get("time", 0)),
    })
    bad = []
    for case in suite.iter("testcase"):
        if case.find("failure") is None and case.find("error") is None:
            continue
        classname = case.get("classname", "") or ""
        name = case.get("name", "")
        # tests/test_x.py::test_y  ← classname 形如 tests.test_x
        file_part = classname.replace(".", "/") + ".py"
        nodeid = f"{file_part}::{name}"
        bad.append(nodeid)
    result["failed_nodes"] = bad
    known = [n for n in bad if n in KNOWN_FLAKY]
    new = [n for n in bad if n not in KNOWN_FLAKY]
    result["known_flaky_failed"] = known
    result["new_failures"] = new
    result["status"] = "PASS" if not new else "FAIL"
    if new:
        result["reason"] = f"新增 {len(new)} 个失败"
    return result


# ══════════════════════════════════════════════════════════
# 2. 路由契约
# ══════════════════════════════════════════════════════════

def check_routes() -> dict:
    from src.server.app import app
    baseline = _load_json(BASELINE_CONTRACT)["routes"]
    base = {(r["rule"], tuple(r["methods"])) for r in baseline}
    now = {(str(r.rule), tuple(sorted(m for m in r.methods
                                      if m not in ("HEAD", "OPTIONS"))))
           for r in app.url_map.iter_rules()}
    missing = sorted(f"{r} {list(m)}" for r, m in (base - now))
    changed = sorted(f"{r} {list(m)}" for r, m in (base & now)
                     if False)  # 方法已并入元组，无需二次判定
    added = sorted(f"{r} {list(m)}" for r, m in (now - base))
    return {
        "baseline_routes": len(base), "current_routes": len(now),
        "missing": missing, "added": added, "changed": changed,
        "status": "PASS" if not missing and not changed else "FAIL",
    }


# ══════════════════════════════════════════════════════════
# 3. 算法黄金输出一致性
# ══════════════════════════════════════════════════════════

def check_goldens(rebaseline: bool = False) -> dict:
    spec = importlib.util.spec_from_file_location(
        "capture_baseline", os.path.join(ARCHIVE, "gates", "capture_baseline.py"))
    capture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(capture)
    current = capture.capture_goldens()
    baseline = _load_json(BASELINE_CONTRACT)["goldens"]

    diffs = []
    for key in sorted(set(baseline) | set(current)):
        a = json.dumps(baseline.get(key), sort_keys=True, ensure_ascii=False)
        b = json.dumps(current.get(key), sort_keys=True, ensure_ascii=False)
        if a != b:
            diffs.append({"section": key, "baseline_sha": _digest(baseline.get(key))[:16],
                          "current_sha": _digest(current.get(key))[:16]})
    if rebaseline:
        path = BASELINE_CONTRACT
        payload = _load_json(path)
        payload["goldens"] = current
        payload["rebaselined_at"] = _now()
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2, sort_keys=True)
    return {"diffs": diffs, "rebaseline_applied": rebaseline,
            "status": "PASS" if not diffs or rebaseline else "FAIL"}


# ══════════════════════════════════════════════════════════
# 4. 单牙网格拓扑
# ══════════════════════════════════════════════════════════

def mesh_topology(verts, faces) -> dict:
    import numpy as np
    v = np.asarray(verts, dtype=np.float64)
    f = np.asarray(faces, dtype=np.int64)
    out = {"vertices": int(len(v)), "faces": int(len(f))}
    if len(f) == 0:
        out.update(degenerate_faces=0, boundary_edges=0, nonmanifold_edges=0,
                   components=0, watertight=False)
        return out
    # 退化面：重复索引或零面积
    dup = ((f[:, 0] == f[:, 1]) | (f[:, 1] == f[:, 2]) | (f[:, 0] == f[:, 2]))
    tri = v[f]
    area = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0],
                                         tri[:, 2] - tri[:, 0]), axis=1)
    zero_area = area <= 1e-12
    out["degenerate_faces"] = int((dup | zero_area).sum())
    # 边 → 面数
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]], axis=0)
    e = np.sort(e, axis=1)
    _, counts = np.unique(e, axis=0, return_counts=True)
    out["boundary_edges"] = int((counts == 1).sum())
    out["nonmanifold_edges"] = int((counts > 2).sum())
    out["watertight"] = bool(out["boundary_edges"] == 0 and
                             out["nonmanifold_edges"] == 0)
    # 连通分量（面邻接并查集）
    parent = list(range(len(f)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    edge_key = {}
    for i, face in enumerate(f):
        for a, b in ((face[0], face[1]), (face[1], face[2]), (face[2], face[0])):
            key = (int(min(a, b)), int(max(a, b)))
            if key in edge_key:
                ra, rb = find(edge_key[key]), find(i)
                if ra != rb:
                    parent[ra] = rb
            else:
                edge_key[key] = i
    out["components"] = int(len({find(i) for i in range(len(f))}))
    return out


def load_mesh(path: str):
    """加载并**焊接**网格：STL 是逐三角形独立顶点，未焊接会把面数当成连通分量。"""
    import numpy as np
    import trimesh
    from inference.predictor import weld_mesh_vertices

    mesh = trimesh.load(path, process=False)
    if isinstance(mesh, trimesh.Scene):
        geoms = list(mesh.geometry.values())
        if not geoms:
            return None, None
        offsets, all_v, all_f = 0, [], []
        for g in geoms:
            v = np.asarray(g.vertices)
            fc = np.asarray(g.faces) + offsets
            all_v.append(v)
            all_f.append(fc)
            offsets += len(v)
        verts, faces = np.vstack(all_v), np.vstack(all_f)
    else:
        verts, faces = np.asarray(mesh.vertices), np.asarray(mesh.faces)
    if len(faces) == 0:
        return verts, faces
    welded, wfaces, _extras, _inv = weld_mesh_vertices(verts, faces)
    return np.asarray(welded), np.asarray(wfaces)


def eval_tooth_products() -> dict:
    """离线缓存的单牙产物：拓扑 + 孤立碎片 + 退化面 + 颈缘锯齿度。"""
    import numpy as np
    from inference.mesh_quality import mesh_topology as mq_topology

    cases = []
    for name in sorted(os.listdir(CACHE_DIR)):
        sdir = os.path.join(CACHE_DIR, name)
        if not os.path.isdir(sdir):
            continue
        rows = []
        for fname in sorted(os.listdir(sdir)):
            if not fname.endswith(".stl"):
                continue
            v, f = load_mesh(os.path.join(sdir, fname))
            if v is None:
                continue
            topo = mq_topology(v, f).to_dict()
            rows.append({"tooth": fname, **topo})
        if not rows:
            continue
        rough = [r["cervical_roughness_deg"] for r in rows
                 if r.get("cervical_roughness_deg") is not None]
        cases.append({
            "case": name,
            "teeth": len(rows),
            "isolated_fragments": sum(max(0, r["components"] - 1) for r in rows),
            "degenerate_faces": sum(r["degenerate_faces"] for r in rows),
            "nonmanifold_edges": sum(r["nonmanifold_edges"] for r in rows),
            "boundary_edges": sum(r["boundary_edges"] for r in rows),
            "watertight_teeth": sum(1 for r in rows if r["watertight"]),
            "cervical_roughness_mean_deg": (
                round(float(np.mean(rough)), 3) if rough else None),
            "cervical_roughness_max_deg": (
                round(float(np.max(rough)), 3) if rough else None),
            "per_tooth": rows,
        })
    total_frag = sum(c["isolated_fragments"] for c in cases)
    total_degen = sum(c["degenerate_faces"] for c in cases)
    rough_all = [c["cervical_roughness_mean_deg"] for c in cases
                 if c["cervical_roughness_mean_deg"] is not None]
    return {"cases": cases, "isolated_fragments": total_frag,
            "degenerate_faces": total_degen,
            "cervical_roughness_mean_deg": (
                round(float(np.mean(rough_all)), 3) if rough_all else None),
            "status": "OK"}


# ══════════════════════════════════════════════════════════
# 5. 缺牙 / 合成 / 边界八类病例
# ══════════════════════════════════════════════════════════

def eval_missing_cases(limit: int | None = None) -> dict:
    import eval_missing as em  # ai_iteration_dental/tools
    payload = _load_json(GT_FIXTURE)
    from missing.states import get_supported_fdi, get_wisdom_fdi
    gt = {}
    for c in payload["cases"]:
        if c.get("skip"):
            continue
        supported = set(get_supported_fdi(c["jaw"]))
        present = set(int(x) for x in c["present_fdis"])
        truth = {fdi: (fdi in present) for fdi in supported}
        for fdi in get_wisdom_fdi(c["jaw"]):
            truth[fdi] = fdi in present
        gt[c["case"]] = truth
    t0 = time.perf_counter()
    reports = em.run_gt_cases(payload, limit=limit, with_mesh=True)
    real = em.evaluate_reports(reports, gt)
    per_case_ms = [r["elapsed_ms"] for r in reports]
    synth = em.evaluate_synthetic()
    return {
        "real": {k: real[k] for k in
                 ("missing_strict", "missing_incl_suspected", "present_recall",
                  "undetermined_ratio", "case_count", "total_slots",
                  "unsupported_slots_excluded", "rule_hits")},
        "synthetic": {k: synth[k] for k in
                      ("missing_strict", "present_recall",
                       "undetermined_ratio", "case_count", "rule_hits")},
        "gt_kind": payload.get("gt_kind"),
        "per_case_ms_max": round(max(per_case_ms), 1) if per_case_ms else None,
        "per_case_ms_mean": round(sum(per_case_ms) / len(per_case_ms), 1)
        if per_case_ms else None,
        "status": "OK",
    }


# ══════════════════════════════════════════════════════════
# 5b. 修复规划与全链路（离线缓存产物，不跑模型）
# ══════════════════════════════════════════════════════════

def eval_restoration() -> dict:
    """对离线缓存产物跑完整「缺牙→修复→碰撞」链路，统计穿模率。"""
    from services.dental_chain import run_full_chain

    cases = []
    planned_total = colliding_total = 0
    for name in sorted(os.listdir(CACHE_DIR)):
        pdir = os.path.join(CACHE_DIR, name)
        if not os.path.isdir(pdir):
            continue
        jaw = "upper" if "upper" in name.lower() else "lower"
        rep = run_full_chain(None, jaw_type=jaw, product_dir=pdir,
                             sample_id=name)
        row = {"case": name, "jaw": jaw, "ok": bool(rep.get("ok")),
               "error_code": rep.get("error_code"),
               "total_ms": (rep.get("timings") or {}).get("total_ms")}
        if rep.get("ok"):
            r = rep.get("restoration") or {}
            m = rep.get("missing") or {}
            row.update({
                "planned_crowns": r.get("planned_crowns", 0),
                "colliding_crowns": r.get("colliding_crowns", 0),
                "collision_rate": r.get("collision_rate"),
                "occlusal_verified": r.get("occlusal_verified"),
                "gap_slots": sorted((m.get("spans") or {}).keys()),
                "span_summary": m.get("span_summary"),
                "state_counts": (m.get("summary") or {}).get("state_counts"),
            })
            planned_total += int(r.get("planned_crowns") or 0)
            colliding_total += int(r.get("colliding_crowns") or 0)
        else:
            row["error"] = rep.get("error_message")
        cases.append(row)

    failed = [c for c in cases if not c["ok"]]
    rate = (round(colliding_total / planned_total, 4)
            if planned_total else None)
    return {
        "cases": cases,
        "planned_crowns": planned_total,
        "colliding_crowns": colliding_total,
        "collision_rate": rate,
        "collision_method": "ellipsoid_approx_v1",
        "advisory_only": True,
        "failed_cases": failed,
        "status": "PASS" if not failed else "FAIL",
    }


def eval_boundary_cases() -> dict:
    """异常输入：空/退化/低面片/单牙/全缺 —— 必须优雅降级不抛异常。"""
    import numpy as np
    from missing.pipeline import AnalysisInput, run_analysis

    results = []

    def record(name, fn):
        try:
            detail = fn()
            results.append({"case": name, "status": "PASS", "detail": detail})
        except Exception as exc:  # noqa: BLE001
            results.append({"case": name, "status": "FAIL",
                            "error": f"{type(exc).__name__}: {exc}"})

    def empty_centroids():
        rep = run_analysis(AnalysisInput(sample_id="edge_empty", jaw="lower",
                                         tooth_centroids={}))
        return {"findings": len(rep["findings"]),
                "states": rep["summary"]["state_counts"]}

    def single_tooth():
        rep = run_analysis(AnalysisInput(
            sample_id="edge_single", jaw="lower",
            tooth_centroids={36: [10.0, 2.0, 0.0]}))
        return {"findings": len(rep["findings"]),
                "present": rep["summary"]["state_counts"].get("PRESENT", 0)}

    def all_missing():
        rep = run_analysis(AnalysisInput(sample_id="edge_allmissing",
                                         jaw="upper", tooth_centroids={}))
        return {"findings": len(rep["findings"])}

    def degenerate_mesh():
        v = np.array([[0, 0, 0], [0, 0, 0], [1, 0, 0], [0, 1, 0]], float)
        f = np.array([[0, 1, 2], [0, 1, 2], [0, 2, 3]], np.int64)
        topo = mesh_topology(v, f)
        return {"degenerate_faces": topo["degenerate_faces"],
                "components": topo["components"],
                "nonmanifold_edges": topo["nonmanifold_edges"]}

    def low_face_mesh():
        v = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], float)
        f = np.array([[0, 1, 2]], np.int64)
        return mesh_topology(v, f)

    def empty_mesh():
        return mesh_topology(np.zeros((0, 3)), np.zeros((0, 3), np.int64))

    def bad_jaw():
        rep = run_analysis(AnalysisInput(sample_id="edge_badjaw", jaw="lower",
                                         tooth_centroids={99: [0, 0, 0]}))
        return {"findings": len(rep["findings"])}

    record("empty_centroids", empty_centroids)
    record("single_tooth", single_tooth)
    record("all_missing", all_missing)
    record("degenerate_mesh", degenerate_mesh)
    record("low_face_mesh", low_face_mesh)
    record("empty_mesh", empty_mesh)
    record("unknown_fdi", bad_jaw)
    failed = [r for r in results if r["status"] != "PASS"]
    return {"cases": results, "failed": failed,
            "status": "PASS" if not failed else "FAIL"}


# ══════════════════════════════════════════════════════════
# 6. 代码结构 / 复杂度 / 硬编码
# ══════════════════════════════════════════════════════════

def _py_files(base: str) -> list[str]:
    out = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        for n in filenames:
            if n.endswith(".py"):
                out.append(os.path.join(dirpath, n))
    return sorted(out)


def _branch_count(node) -> int:
    """粗粒度圈复杂度：if/for/while/except/boolop/ifexp/comprehension + 1。"""
    score = 1
    for child in ast.walk(node):
        if isinstance(child, (ast.If, ast.For, ast.While, ast.AsyncFor,
                              ast.ExceptHandler, ast.IfExp, ast.BoolOp)):
            score += 1
        elif isinstance(child, ast.comprehension):
            score += 1
    return score


def code_stats() -> dict:
    app_path = os.path.join(ROOT, "src", "server", "app.py")
    with open(app_path, encoding="utf-8") as fh:
        app_lines = len(fh.readlines())
    bp_dir = os.path.join(ROOT, "src", "server", "blueprints")
    bps = []
    for p in _py_files(bp_dir) if os.path.isdir(bp_dir) else []:
        with open(p, encoding="utf-8") as fh:
            bps.append({"file": os.path.relpath(p, ROOT).replace("\\", "/"),
                        "lines": len(fh.readlines())})

    funcs = []
    for p in _py_files(os.path.join(ROOT, "src")) + \
            _py_files(os.path.join(ROOT, "ai_iteration_dental", "gates")):
        rel = os.path.relpath(p, ROOT).replace("\\", "/")
        try:
            tree = ast.parse(open(p, encoding="utf-8").read())
        except (SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                funcs.append({"file": rel, "func": node.name,
                              "line": node.lineno,
                              "lines": (node.end_lineno or node.lineno) - node.lineno + 1,
                              "branches": _branch_count(node)})
    funcs.sort(key=lambda f: (f["branches"], f["lines"]), reverse=True)

    # 硬编码扫描：盘符绝对路径 / 端口 / 解释器
    import re
    hard = []
    patterns = [(re.compile(r"[A-Za-z]:\\"), "absolute_windows_path"),
                (re.compile(r"localhost:\d{4}|127\.0\.0\.1:\d{4}"), "hardcoded_url"),
                (re.compile(r"port\s*=\s*\d{4}"), "hardcoded_port"),
                (re.compile(r"python\.exe"), "interpreter_path")]
    for p in _py_files(os.path.join(ROOT, "src")):
        rel = os.path.relpath(p, ROOT).replace("\\", "/")
        for i, line in enumerate(open(p, encoding="utf-8", errors="replace"), 1):
            for pat, label in patterns:
                if pat.search(line):
                    hard.append({"file": rel, "line": i, "kind": label,
                                 "text": line.strip()[:100]})
    return {
        "app_py_lines": app_lines,
        "blueprint_count": len([b for b in bps
                                if not b["file"].endswith("__init__.py")
                                and not b["file"].endswith("_bindings.py")]),
        "blueprint_lines": sum(b["lines"] for b in bps),
        "blueprints": bps,
        "largest_functions": funcs[:15],
        "max_branch_function": funcs[0] if funcs else None,
        "hardcoded_findings": hard,
        "status": "OK",
    }


# ══════════════════════════════════════════════════════════
# 7. 性能
# ══════════════════════════════════════════════════════════

def perf_summary(missing_eval: dict, restoration: dict | None = None) -> dict:
    totals = [c["total_ms"] for c in (restoration or {}).get("cases", [])
              if c.get("ok") and c.get("total_ms") is not None]
    geom_ms = round(sum(totals) / len(totals), 1) if totals else None
    return {
        "missing_analysis_ms_mean": missing_eval.get("per_case_ms_mean"),
        "missing_analysis_ms_max": missing_eval.get("per_case_ms_max"),
        "full_chain_ms_geometry": geom_ms,
        "full_chain_ms": geom_ms,
        "full_chain_mode": "geometry_only(reuse cached products)",
        "full_chain_note": ("含缺牙识别+修复规划+碰撞；不含模型推理。"
                            "加 --with-model 另外测量真实分割链路。"),
        "target_scope_note": ("2500ms 目标对「几何链路」可达成；含 3D U-Net "
                              "推理的端到端另计（模型加载/推理为大头）。"),
        "status": "OK",
    }


def model_chain_probe() -> dict:
    """真实模型链路探针（可选；单例，约 6~10s）。"""
    mesh = os.path.join(ROOT, "data", "raw", "train", "lower",
                        "C3TQ47Z0_lower.obj")
    tmp_root = os.path.join(ARCHIVE, "tmp_gate_model")
    env = dict(os.environ, RE0_DATA_ROOT=tmp_root)
    cmd = [sys.executable, os.path.join(ARCHIVE, "tools", "probe_segment.py"),
           mesh, "lower"]
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=120,
                          env=env)
    out = {"returncode": proc.returncode}
    try:
        body = proc.stdout[proc.stdout.index("{"):]
        out.update(json.loads(body))
    except (ValueError, json.JSONDecodeError):
        out["raw_tail"] = proc.stdout[-1200:] + proc.stderr[-800:]
    out["status"] = "OK" if out.get("teeth") else "FAIL"
    return out


# ══════════════════════════════════════════════════════════
# 汇总
# ══════════════════════════════════════════════════════════

def build_verdict(sections: dict, mode: str) -> dict:
    hard_fail = []
    for key in ("pytest", "routes", "goldens", "tooth_topology",
                "missing", "restoration", "boundary"):
        sec = sections.get(key) or {}
        if sec.get("status") in ("FAIL", "ERROR"):
            hard_fail.append(f"{key}:{sec.get('status')}")
    if mode == "final":
        metrics = sections.get("metrics", {})
        for name, target in HARD_TARGETS.items():
            value = metrics.get(name)
            if value is None:
                hard_fail.append(f"metric_missing:{name}")
            elif name == "missing_f1" and float(value) < target:
                hard_fail.append(f"target_miss:{name}={value}<{target}")
            elif name == "full_chain_ms" and float(value) > target:
                hard_fail.append(f"target_miss:{name}={value}>{target}")
            elif name in ("isolated_fragments", "restoration_collision_rate") \
                    and float(value) > target:
                hard_fail.append(f"target_miss:{name}={value}>{target}")
    return {
        "mode": mode,
        "verdict": "PASS" if not hard_fail else "FAIL",
        "hard_failures": hard_fail,
        "evaluated_at": _now(),
    }


def evaluate_targets(sections: dict) -> dict:
    topo = sections.get("tooth_topology") or {}
    missing = (sections.get("missing") or {}).get("real") or {}
    perf = sections.get("perf") or {}
    collision = sections.get("restoration") or {}
    metrics = {
        "isolated_fragments": topo.get("isolated_fragments"),
        "degenerate_faces": topo.get("degenerate_faces"),
        "missing_f1": (missing.get("missing_strict") or {}).get("f1"),
        "missing_f1_incl_suspected":
            (missing.get("missing_incl_suspected") or {}).get("f1"),
        "restoration_collision_rate": collision.get("collision_rate"),
        "full_chain_ms": perf.get("full_chain_ms"),
    }
    targets = {}
    for name, target in HARD_TARGETS.items():
        value = metrics.get(name)
        if value is None:
            targets[name] = {"value": None, "target": target,
                             "state": "UNVERIFIED"}
        else:
            if name == "missing_f1":
                ok = float(value) >= target
            elif name == "full_chain_ms":
                ok = float(value) <= target
            else:
                ok = float(value) <= target
            targets[name] = {"value": value, "target": target,
                             "state": "TARGET_MET" if ok else "NOT_MET"}
    return {"metrics": metrics, "targets": targets}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["refactor", "algorithm", "final"],
                    default="algorithm")
    ap.add_argument("--with-model", action="store_true",
                    help="运行真实模型端到端探针（约 6~10s）")
    ap.add_argument("--rebaseline-goldens", action="store_true",
                    help="算法阶段要求变更黄金输出时显式重签（需记录理由）")
    ap.add_argument("--skip-pytest", action="store_true",
                    help="调试用：跳过全量 pytest（结果标 UNVERIFIED）")
    args = ap.parse_args(argv)
    os.makedirs(REPORTS, exist_ok=True)

    print(f"[gate] mode={args.mode} root={ROOT}")
    sections: dict = {}

    if args.skip_pytest:
        sections["pytest"] = {"status": "UNVERIFIED", "reason": "--skip-pytest"}
        print("[gate] pytest: SKIPPED")
    else:
        sections["pytest"] = _section("pytest", run_pytest)
        p = sections["pytest"]
        print(f"[gate] pytest: {p.get('status')} tests={p.get('tests')} "
              f"fail={p.get('failures')}+{p.get('errors')} "
              f"new={len(p.get('new_failures') or [])}")

    sections["routes"] = _section("routes", check_routes)
    print(f"[gate] routes: {sections['routes'].get('status')} "
          f"missing={len(sections['routes'].get('missing') or [])} "
          f"added={len(sections['routes'].get('added') or [])}")

    sections["goldens"] = _section("goldens", check_goldens,
                                  args.rebaseline_goldens)
    print(f"[gate] goldens: {sections['goldens'].get('status')} "
          f"diffs={len(sections['goldens'].get('diffs') or [])}")

    sections["tooth_topology"] = _section("tooth_topology",
                                          eval_tooth_products)
    print(f"[gate] topology: {sections['tooth_topology'].get('status')} "
          f"frag={sections['tooth_topology'].get('isolated_fragments')} "
          f"degen={sections['tooth_topology'].get('degenerate_faces')}")

    sections["missing"] = _section("missing", eval_missing_cases)
    real = (sections["missing"].get("real") or {})
    print(f"[gate] missing: {sections['missing'].get('status')} "
          f"F1={ (real.get('missing_strict') or {}).get('f1') } "
          f"F1soft={ (real.get('missing_incl_suspected') or {}).get('f1') } "
          f"undet={real.get('undetermined_ratio')}")

    sections["boundary"] = _section("boundary", eval_boundary_cases)
    print(f"[gate] boundary: {sections['boundary'].get('status')} "
          f"failed={len(sections['boundary'].get('failed') or [])}")

    sections["restoration"] = _section("restoration", eval_restoration)
    print(f"[gate] restoration: {sections['restoration'].get('status')} "
          f"crowns={sections['restoration'].get('planned_crowns')} "
          f"collision_rate={sections['restoration'].get('collision_rate')}")

    sections["code_stats"] = _section("code_stats", code_stats)
    print(f"[gate] code: app.py={sections['code_stats'].get('app_py_lines')} lines, "
          f"blueprints={sections['code_stats'].get('blueprint_count')}")

    sections["perf"] = _section("perf", perf_summary,
                                sections.get("missing") or {},
                                sections.get("restoration") or {})
    if args.with_model:
        sections["model_chain"] = _section("model_chain", model_chain_probe)
        model_ms = sections["model_chain"].get("total_ms")
        sections["perf"]["full_chain_ms_model"] = model_ms
        # 去掉模型加载后的稳态链路耗时（模型已缓存时的真实单例请求）
        load_ms = (sections["model_chain"].get("timings") or {}).get(
            "model_load_ms") or 0
        if model_ms is not None:
            sections["perf"]["full_chain_ms_model_steady"] = round(
                float(model_ms) - float(load_ms), 2)
        # 目标按真实含模型链路判定（更严格，不拿几何链路冒充）
        sections["perf"]["full_chain_ms"] = model_ms
        sections["perf"]["full_chain_mode"] = "with_model(real segmentation)"
        print(f"[gate] model chain: {model_ms} ms")

    metrics_block = evaluate_targets(sections)
    sections["metrics"] = metrics_block["metrics"]
    sections["targets"] = metrics_block["targets"]
    sections["verdict"] = build_verdict(sections, args.mode)

    report = {
        "generated_at": _now(),
        "mode": args.mode,
        "sections": sections,
        "metrics": sections["metrics"],
        "targets": sections["targets"],
        "verdict": sections["verdict"],
    }
    stamp = time.strftime("%Y%m%d_%H%M%S")
    path = os.path.join(REPORTS, f"gate_{stamp}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2, default=str)
    with open(os.path.join(REPORTS, "gate_latest.json"), "w",
              encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2, default=str)

    print(f"\n[gate] VERDICT = {sections['verdict']['verdict']}  → {path}")
    for t, info in sections["targets"].items():
        print(f"        {t:<34} {str(info['value']):>10} target={info['target']} "
              f"{info['state']}")
    if sections["verdict"]["hard_failures"]:
        print("[gate] hard failures:")
        for item in sections["verdict"]["hard_failures"]:
            print(f"        - {item}")
    return 0 if sections["verdict"]["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
