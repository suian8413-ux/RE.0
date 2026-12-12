"""M2-B 隔离自动化测试（自执行，不依赖 pytest）。

运行： <venv-python> m2_isolated/tests/run_all.py
输出： m2_isolated/logs/tests.json + tests.log
失败不隐藏：全部断言结果原样写日志，任何失败返回非零退出码。
"""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ISO = HERE.parent
REPO = ISO.parent
sys.path.insert(0, str(REPO))

from src.imaging.paths import IsolationError, is_inside, rel_to, safe_join  # noqa: E402
from src.imaging import fdi, inputs, artifacts, qc_adapter, manifest_adapter  # noqa: E402
from src.imaging.adapter import ImagingAdapter, default_url_builder  # noqa: E402
from src.imaging.contracts import Artifact  # noqa: E402

LOG = ISO / "logs"
LOG.mkdir(parents=True, exist_ok=True)
DB = ISO / "db" / "m2_test.sqlite3"
RESULTS: list[dict] = []
LINES: list[str] = []


def log(msg: str) -> None:
    print(msg)
    LINES.append(msg)


def t(name: str, fn):
    try:
        detail = fn()
        RESULTS.append({"name": name, "ok": True, "detail": str(detail or "")})
        log(f"PASS {name} :: {detail or ''}")
    except Exception as exc:  # noqa: BLE001
        RESULTS.append({"name": name, "ok": False,
                        "detail": f"{exc}", "trace": traceback.format_exc()})
        log(f"FAIL {name} :: {exc}")


def eq(actual, expected, label=""):
    assert actual == expected, f"{label} expected={expected!r} actual={actual!r}"
    return f"{label}={actual!r}"


def ok(cond, label=""):
    assert cond, f"{label} 断言失败"
    return label


# ── 1 隔离证明 ──────────────────────────────────────────────
def isolation():
    reg = json.loads((ISO / "sample_registry.json").read_text(encoding="utf-8"))
    eq(reg["scope"], "m2_isolated_only", "scope")
    artifacts.ArtifactStore(DB)  # 确保独立库在断言前已建立（不连接任何生产库）
    ok(DB.is_file(), "独立 SQLite 已建立")
    ok(str(DB).startswith(str(ISO)), "DB 位于隔离根内")
    ok(not str(DB).startswith(str(REPO / "output")), "DB 不在正式产物目录")
    ok(is_inside(ISO, REPO / "output"), "隔离根不在 output/ 下")
    ok((ISO / "output" / "m2_synthetic_ok" / "manifest.json").is_file(),
       "独立输出目录存在")
    ok("NOT_VERIFIED" in reg["dental_semantics"], "真实牙颌验证状态已登记")
    return "isolated"


# ── 2 路径策略 ──────────────────────────────────────────────
def paths():
    root = ISO
    ok(safe_join(root, "output/m2_synthetic_ok/manifest.json").is_file(), "合法相对路径")
    for bad in ("../RE.0/output/x", "C:/Windows/system32", "output/../../etc/passwd"):
        try:
            safe_join(root, bad)
        except IsolationError:
            continue
        raise AssertionError(f"未拒绝越界路径：{bad}")
    eq(rel_to(root, ISO / "output" / "m2_synthetic_ok" / "manifest.json"),
       "output/m2_synthetic_ok/manifest.json", "rel_to")
    return "path_escape_rejected"


# ── 3 输入解析 ──────────────────────────────────────────────
def input_contracts():
    good = inputs.validate_input("inputs/synthetic_arch.stl", ISO)
    ok(good.ok, "合法 STL 网格")
    ok(good.vertices and good.vertices > 0 and good.faces and good.faces > 0,
       f"顶点/面真实解析 {good.vertices}/{good.faces}")
    ok(len(good.sha256) == 64, "SHA-256 登记")

    obj = inputs.validate_input("inputs/test_mesh.obj", ISO)
    ok(obj.ok, "合法 OBJ 网格")

    for name, code in (("empty_mesh.stl", "mesh_invalid"),
                       ("not_a_mesh.stl", "mesh_invalid"),
                       ("public_head.glb", "unsupported_format")):
        d = inputs.validate_input(f"inputs/{name}", ISO)
        eq(d.error_code, code, f"{name} error_code")
        ok(not d.ok, f"{name} 未通过")

    esc = inputs.validate_input("../../etc/passwd.stl", ISO)
    eq(esc.error_code, "path_escape", "路径穿越")
    return "5 positive/negative input cases"


# ── 4 FDI ───────────────────────────────────────────────────
def fdi_contracts():
    eq(len(fdi.FDI_MAP_LOWER), 14, "lower 14 类")
    eq(len(fdi.FDI_MAP_UPPER), 14, "upper 14 类")
    eq(set(fdi.FDI_MAP_LOWER.values()), set(range(1, 15)), "类别 id 1..14")
    eq(fdi.class_to_fdi(1, "lower"), 31, "class1->FDI31")
    eq(fdi.class_to_fdi(14, "lower"), 47, "class14->FDI47")
    eq(fdi.class_to_fdi(99, "lower"), None, "未知类别不猜测")
    for x in (18, 28, 38, 48):
        ok(not fdi.is_supported(x), f"智齿 {x} 不支持")
    try:
        fdi.validate_fdi(48)
        raise AssertionError("智齿未被拒绝")
    except fdi.FDIError:
        pass
    try:
        fdi.validate_fdi(99)
        raise AssertionError("非法 FDI 未被拒绝")
    except fdi.FDIError:
        pass
    return "14+14 映射 / 智齿拒绝"


# ── 5 产物登记与双向一致性 ───────────────────────────────────
def artifact_contracts():
    sample = ISO / "output" / "m2_synthetic_ok"
    arts = artifacts.scan_sample(sample, ISO, default_url_builder)
    # 4 FDI × (stl+glb) + manifest = 9
    eq(len(arts), 9, "产物记录数")
    ok(all(a.rel_path.startswith("output/m2_synthetic_ok/") for a in arts),
       "全部 rel_path 在隔离根内")
    ok(all(".." not in a.rel_path for a in arts), "rel_path 无 ..")
    eq(len({a.artifact_id for a in arts}), 9, "artifact_id 唯一")

    store = artifacts.ArtifactStore(DB)
    eq(store.register(arts), 9, "登记条数")
    rep = store.verify_consistency(ISO, "m2_synthetic_ok")
    ok(rep.ok, f"双向一致性 {rep.to_dict()}")

    # 负例：记录指向不存在文件（隔离目录内固定探针库，显式删除文件，
    # 不用 tempfile.TemporaryDirectory —— 本机 shim 会在清理时把 .sqlite3 当目录删）
    tmpdb = ISO / "db" / "probe_consistency.sqlite3"  # 保留为测试证据，不删文件
    s2 = artifacts.ArtifactStore(tmpdb)
    s2.clear()
    fake = Artifact(artifact_id="fake", sample_id="m2_synthetic_ok",
                    kind="tooth_glb", rel_path="output/m2_synthetic_ok/NO_SUCH.glb",
                    format="glb", sha256="0" * 64, size_bytes=1)
    s2.register([fake])
    r2 = s2.verify_consistency(ISO, "m2_synthetic_ok")
    ok(not r2.ok and r2.missing_files, "记录→不存在文件被检出")
    ok(len(r2.unregistered_files) > 0, "未登记文件被检出")
    return "9 artifacts + bidirectional consistency"


# ── 6 QC 适配 ───────────────────────────────────────────────
def qc_contracts():
    recs = qc_adapter.run_all_qc(ISO / "inputs" / "synthetic_arch.stl",
                                 "m2_synthetic_ok", ISO)
    eq(len(recs), 4, "四类 QC")
    eq(sorted(r.qc_type for r in recs), ["input", "output", "result", "task"], "QC 类型")
    ok(all(r.overall in ("PASS", "WARNING", "FAIL", "NOT_EVALUATED") for r in recs),
       "四态合法")
    violations = qc_adapter.assert_no_downgrade(recs)
    eq(violations, [], "WARNING/FAIL 未被降级为 PASS")
    summary = qc_adapter.qc_summary(recs)
    ok(summary["overall"] in ("PASS", "WARNING", "FAIL", "NOT_EVALUATED"),
       f"qc_summary overall={summary['overall']}")
    # 无 manifest 场景：result QC 必须 FAIL 而非伪造 PASS
    bad = qc_adapter.run_all_qc(ISO / "inputs" / "synthetic_arch.stl",
                                "m2_no_manifest", ISO)
    result_qc = next(r for r in bad if r.qc_type == "result")
    eq(result_qc.overall, "FAIL", "缺 manifest 时 result QC")
    eq(qc_adapter.assert_no_downgrade(bad), [], "异常场景仍不降级")
    return f"4 QC types, overall={summary['overall']}"


# ── 7 viewport manifest 契约 ────────────────────────────────
def manifest_contracts():
    m = json.loads((ISO / "output" / "m2_synthetic_ok" / "manifest.json")
                   .read_text(encoding="utf-8"))
    arts = artifacts.scan_sample(ISO / "output" / "m2_synthetic_ok", ISO,
                                 default_url_builder)
    vm = manifest_adapter.build_viewport_manifest(
        m, arts, url_builder=default_url_builder,
        sample_kind="synthetic",
        qc_summary={"overall": "WARNING", "types": {}})
    eq(vm["schema"], "re0.viewport.manifest/v1", "schema")
    eq(len(vm["objects"]), 4, "4 个单牙对象")
    eq([o["fdi"] for o in vm["objects"]], [31, 32, 41, 42], "FDI 顺序")
    ok(all(o["url"].startswith("/m2-assets/") for o in vm["objects"]), "URL 由后端给定")
    eq(manifest_adapter.validate_viewport_manifest(vm), [], "契约有效")
    ok(vm["qc_summary"]["overall"] == "WARNING", "QC WARNING 原样透传")

    # 智齿产物必须被跳过，不得伪造
    arts_bad = artifacts.scan_sample(ISO / "output" / "m2_wisdom_present", ISO,
                                     default_url_builder)
    m_bad = json.loads((ISO / "output" / "m2_wisdom_present" / "manifest.json")
                       .read_text(encoding="utf-8"))
    vm_bad = manifest_adapter.build_viewport_manifest(
        m_bad, arts_bad, url_builder=default_url_builder)
    ok(all(o["fdi"] != 48 for o in vm_bad["objects"]), "智齿不进入 objects")
    ok(any("非法 FDI" in i for i in vm_bad.get("validation_issues", [])),
       "跳过原因已登记")

    # URL 安全
    try:
        manifest_adapter.build_viewport_manifest(
            m, arts, url_builder=lambda rel: "C:/Windows/evil.glb")
        raise AssertionError("未拒绝绝对盘符 URL")
    except manifest_adapter.ManifestAdapterError:
        pass
    return "viewport manifest v1 契约"


# ── 8 适配层编排（5 组预置场景） ─────────────────────────────
def adapter_contracts():
    adapter = ImagingAdapter(ISO, DB)
    adapter.store.clear()  # 只清记录，不删文件，保证可重复执行
    inp = ISO / "inputs" / "synthetic_arch.stl"
    outcomes = {}

    normal = adapter.process_sample("m2_synthetic_ok", inp)
    eq(normal.status, "success", "正常样本 status")
    eq(len(normal.artifacts), 9, "正常样本 artifacts")
    eq(len(normal.qc_reports), 4, "正常样本 QC 报告")
    ok(normal.consistency["ok"], "正常样本一致性")
    ok(normal.viewport_manifest and len(normal.viewport_manifest["objects"]) == 4,
       "正常样本 viewport manifest")
    outcomes["m2_synthetic_ok"] = normal.status

    for sid in ("m2_missing_glb", "m2_wisdom_present",
                "m2_no_manifest", "m2_failed_status"):
        r = adapter.process_sample(sid, inp)
        outcomes[sid] = r.status
        eq(r.status, "failed", f"{sid} 不得记录为成功")
        ok(len(r.diagnostics) > 0, f"{sid} 有可诊断信息")

    mis = adapter.process_sample("m2_missing_glb", inp)
    ok(any("声明 fdi_ids" in d or "一致性" in d or "viewport manifest" in d
           for d in mis.diagnostics), "缺 GLB 场景有明确诊断")

    # QC 记录在独立库中可查询
    qcs = adapter.store.qc_reports("m2_synthetic_ok")
    eq(len(qcs), 4, "QC 报告已持久化")
    ok(all(json.loads(q["payload_json"])["overall"] in
           ("PASS", "WARNING", "FAIL", "NOT_EVALUATED") for q in qcs),
       "持久化四态合法")
    return json.dumps(outcomes, ensure_ascii=False)


def main() -> int:
    log(f"=== M2-B 隔离测试 {REPO} ===")
    for name, fn in (
        ("T1 隔离证明", isolation),
        ("T2 路径策略", paths),
        ("T3 输入解析契约", input_contracts),
        ("T4 FDI 映射", fdi_contracts),
        ("T5 产物登记与双向一致性", artifact_contracts),
        ("T6 QC 适配", qc_contracts),
        ("T7 viewport manifest 契约", manifest_contracts),
        ("T8 适配层编排", adapter_contracts),
    ):
        t(name, fn)

    passed = sum(1 for r in RESULTS if r["ok"])
    failed = len(RESULTS) - passed
    log(f"\nRESULT pass={passed} fail={failed}")
    payload = {"passed": passed, "failed": failed, "results": RESULTS}
    (LOG / "tests.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                                    encoding="utf-8")
    (LOG / "tests.log").write_text("\n".join(LINES) + "\n", encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
