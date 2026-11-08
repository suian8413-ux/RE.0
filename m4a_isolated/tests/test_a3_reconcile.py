# -*- coding: utf-8 -*-
"""M4-A3 reconcile 与「文件先于库」写序列验收测试。

运行： <venv-python> m4a_isolated/tests/test_a3_reconcile.py
输出： m4a_isolated/logs/a3.{log,json}

覆盖（ADR-003）：
  R1   prepare_sample 只读：不写文件、不写库
  R2   persist_result 顺序：写 viewport manifest **之前**不得有任何库写入
  R3   process_sample 端到端：产物、样本、QC、viewport 四方一致
  R4   reconcile 从空库补登记
  R5   reconcile 幂等（第二次零变更）
  R6   reconcile 缺文件 → 清除孤儿 + 标 incomplete
  R7   reconcile 内容变化 → 刷新哈希
  R8   reconcile 目录消失 → 移除样本与索引
  R9   reconcile dry_run 只报告不落盘
  R10  reconcile 单样本范围不影响其他样本
  R11  manifest 声明失败 → samples.status=failed，但仍保留索引
  R12  manifest 损坏 → 标记 incomplete，不冒充完整
  R13  以磁盘为准：库里多出来的记录会被清除（工具不信任 DB）
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ISO = HERE.parent
REPO = ISO.parent
sys.path.insert(0, str(REPO))

from src.imaging.adapter import ImagingAdapter  # noqa: E402
from src.imaging.artifacts import ArtifactStore  # noqa: E402
from src.imaging.contracts import VIEWPORT_MANIFEST_REL  # noqa: E402
from src.imaging.reconcile import reconcile  # noqa: E402

LOGS = ISO / "logs"
LOGS.mkdir(parents=True, exist_ok=True)

PASS = 0
FAIL = 0
RESULTS: list[dict] = []
TMP = Path(tempfile.mkdtemp(prefix="m4a_a3_"))


def log(message: str) -> None:
    print(message, flush=True)


def check(name: str, condition: bool, detail: str = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        RESULTS.append({"name": name, "ok": True, "detail": detail})
        log(f"PASS  {name}" + (f"  [{detail}]" if detail else ""))
    else:
        FAIL += 1
        RESULTS.append({"name": name, "ok": False, "detail": detail})
        log(f"FAIL  {name}" + (f"  [{detail}]" if detail else ""))


def eq(actual, expected, name: str) -> None:
    check(name, actual == expected, f"实际={actual!r} 期望={expected!r}")


def section(title: str) -> None:
    log("")
    log(f"--- {title} " + "-" * max(0, 58 - len(title)))


def make_sample(root: Path, sample_id: str, *, fdi_ids=(31, 32),
                status: str = "success", write_files: bool = True,
                write_manifest: bool = True, corrupt: bool = False) -> Path:
    sample = root / "output" / sample_id
    sample.mkdir(parents=True, exist_ok=True)
    if write_files:
        for fdi in fdi_ids:
            (sample / f"tooth_{fdi}.stl").write_bytes(b"solid\nendsolid\n")
            (sample / f"tooth_{fdi}.glb").write_bytes(b"glTF")
    if corrupt:
        (sample / "manifest.json").write_text("{broken", encoding="utf-8")
        return sample
    if write_manifest:
        payload = {
            "schema_version": "1.0", "sample_id": sample_id,
            "jaw": "lower", "mode": "no_cut", "status": status,
            "input": {"path": str(root / "inputs" / "a.stl"),
                      "sha256": "input-hash"},
            "model": {"path": "preset", "sha256": "preset"},
            "re0_git": "test", "fdi_ids": list(fdi_ids),
            "teeth": [
                {"fdi_id": f,
                 "stl_path": str(sample / f"tooth_{f}.stl"),
                 "glb_path": str(sample / f"tooth_{f}.glb")}
                for f in fdi_ids],
            "warnings": [],
        }
        (sample / "manifest.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return sample


def new_adapter(root: Path) -> ImagingAdapter:
    return ImagingAdapter(root, root / "artifacts" / "artifact_registry.sqlite3",
                          sample_kind="synthetic")


# ══════════════════════════════════════════════════════════════
# R1 ~ R3 写序列
# ══════════════════════════════════════════════════════════════

def r1_prepare_is_readonly() -> None:
    section("R1 prepare_sample 只读")
    root = TMP / "r1"
    sample = make_sample(root, "s1")
    adapter = new_adapter(root)

    before_files = sorted(p.name for p in sample.iterdir())
    before_rows = len(adapter.store.records())
    before_samples = adapter.store.count_samples()

    result = adapter.prepare_sample("s1")

    eq(result.status, "success", "R1-1 计算成功")
    eq(adapter.store.count_samples(), before_samples,
       "R1-2 未写入 samples 表")
    eq(len(adapter.store.records()), before_rows, "R1-3 未写入 artifacts 表")
    check("R1-4 未生成 viewport manifest",
          not (sample / VIEWPORT_MANIFEST_REL).exists(),
          str(sample / VIEWPORT_MANIFEST_REL))
    eq(sorted(p.name for p in sample.iterdir()), before_files,
       "R1-5 样本目录无新增文件")
    check("R1-6 计算结果里已带 viewport manifest",
          isinstance(result.viewport_manifest, dict)
          and str(result.viewport_manifest.get("schema", "")).startswith(
              "re0.viewport.manifest/"),
          str((result.viewport_manifest or {}).get("schema")))
    check("R1-7 已扫描到真实产物", len(result.artifacts) == 5,
          f"{len(result.artifacts)} 个")

    # 只读还意味着：可重复执行且结果一致
    again = adapter.prepare_sample("s1")
    eq(len(again.artifacts), len(result.artifacts), "R1-8 重复执行结果一致")
    eq(again.status, result.status, "R1-9 重复执行状态一致")


def r2_persist_order() -> None:
    section("R2 文件先于库")
    root = TMP / "r2"
    sample = make_sample(root, "s1")
    adapter = new_adapter(root)
    result = adapter.prepare_sample("s1")

    manifest_path = sample / VIEWPORT_MANIFEST_REL
    observed: list[dict] = []
    original_register = adapter.store.register
    original_save_qc = adapter.store.save_qc
    original_upsert = adapter.store.upsert_sample

    def watch(name, fn):
        def wrapper(*args, **kwargs):
            observed.append({
                "op": name,
                "manifest_exists": manifest_path.is_file(),
            })
            return fn(*args, **kwargs)
        return wrapper

    adapter.store.register = watch("register", original_register)
    adapter.store.save_qc = watch("save_qc", original_save_qc)
    adapter.store.upsert_sample = watch("upsert_sample", original_upsert)
    try:
        adapter.persist_result(result)
    finally:
        adapter.store.register = original_register
        adapter.store.save_qc = original_save_qc
        adapter.store.upsert_sample = original_upsert

    check("R2-1 落库操作确实发生过", len(observed) >= 2, str(len(observed)))
    check("R2-2 每一次写库时 viewport manifest 都已存在",
          all(item["manifest_exists"] for item in observed),
          str(observed))
    check("R2-3 写库顺序为 产物 → 样本（允许中间夹 QC 落库）",
          ([o["op"] for o in observed].index("register")
           < [o["op"] for o in observed].index("upsert_sample")),
          str([o["op"] for o in observed]))
    check("R2-4 文件确实落盘", manifest_path.is_file(), str(manifest_path))


def r3_end_to_end() -> None:
    section("R3 process_sample 端到端")
    root = TMP / "r3"
    # 下颌牙位区间是 31~37 / 41~47，11/12 属上颌，配 lower 会被判非法 FDI
    sample = make_sample(root, "s1", fdi_ids=(31, 32))
    adapter = new_adapter(root)

    result = adapter.process_sample("s1")
    eq(result.status, "success", "R3-1 处理成功")
    check("R3-2 viewport manifest 已落盘",
          (sample / VIEWPORT_MANIFEST_REL).is_file(),
          VIEWPORT_MANIFEST_REL)

    sample_row = adapter.store.get_sample("s1")
    check("R3-3 samples 表有记录", sample_row is not None, str(sample_row))
    eq(sample_row["status"], "registered", "R3-4 状态为 registered")
    eq(sample_row["tooth_count"], 2, "R3-5 牙数正确")
    eq(sample_row["jaw"], "lower", "R3-6 颌位正确")
    eq(sample_row["mode"], "no_cut", "R3-7 模式正确")

    eq(len(adapter.store.records("s1")), 5, "R3-8 产物索引五条（manifest+2×2）")
    check("R3-9 一致性校验通过", result.consistency.get("ok") is True,
          str(result.consistency.get("ok")))

    # 幂等：再跑一次不应产生重复
    adapter.process_sample("s1")
    eq(len(adapter.store.records("s1")), 5, "R3-10 重复处理不产生重复记录")
    eq(adapter.store.count_samples(), 1, "R3-11 样本不重复")


# ══════════════════════════════════════════════════════════════
# R4 ~ R10 reconcile
# ══════════════════════════════════════════════════════════════

def r4_backfill() -> None:
    section("R4 从空库补登记")
    root = TMP / "r4"
    make_sample(root, "s1", fdi_ids=(31, 32))
    store = ArtifactStore(TMP / "r4" / "art" / "reg.sqlite3")

    eq(len(store.records()), 0, "R4-1 初始库为空")
    report = reconcile(store, root)

    eq(report.checked_samples, 1, "R4-2 检查一个样本")
    eq(report.added_artifacts, 5, "R4-3 补登记五条")
    eq(report.added_samples, 1, "R4-4 新增样本记录")
    eq(len(store.records()), 5, "R4-5 库中已有五条")
    eq(store.get_sample("s1")["status"], "registered", "R4-6 状态正确")
    eq(report.ok, True, "R4-7 报告成功")


def r5_idempotent() -> None:
    section("R5 reconcile 幂等")
    root = TMP / "r5"
    make_sample(root, "s1")
    store = ArtifactStore(TMP / "r5" / "art" / "reg.sqlite3")
    reconcile(store, root)
    snapshot = sorted(
        (r["artifact_id"], r["sha256"], r["size_bytes"])
        for r in store.records())

    second = reconcile(store, root)
    check("R5-1 第二次零变更", not second.changed, second.summary())
    eq(second.added_artifacts, 0, "R5-2 无新增")
    eq(second.removed_artifacts, 0, "R5-3 无删除")
    eq(second.updated_artifacts, 0, "R5-4 无更新")

    third = reconcile(store, root)
    check("R5-5 第三次仍零变更", not third.changed, third.summary())
    eq(sorted((r["artifact_id"], r["sha256"], r["size_bytes"])
              for r in store.records()), snapshot,
       "R5-6 记录内容完全不变")


def r6_missing_file() -> None:
    section("R6 缺文件 → 清除孤儿 + 标 incomplete")
    root = TMP / "r6"
    sample = make_sample(root, "s1", fdi_ids=(31, 32))
    store = ArtifactStore(TMP / "r6" / "art" / "reg.sqlite3")
    adapter = ImagingAdapter(root, store.db_path, sample_kind="synthetic")
    adapter.process_sample("s1")
    eq(store.get_sample("s1")["status"], "registered", "R6-1 初始为完整")

    (sample / "tooth_32.glb").unlink()
    report = reconcile(store, root)

    eq(report.removed_artifacts, 1, "R6-2 清除一条孤儿记录")
    eq(store.get_sample("s1")["status"], "incomplete", "R6-3 标记为不完整")
    check("R6-4 报告列出不完整样本", "s1" in report.marked_incomplete,
          str(report.marked_incomplete))
    eq(len(store.records("s1")), 4, "R6-5 库里只剩四条")

    # 补回文件后应恢复 registered
    (sample / "tooth_32.glb").write_bytes(b"glTF")
    report2 = reconcile(store, root)
    eq(report2.added_artifacts, 1, "R6-6 补登记回来")
    eq(store.get_sample("s1")["status"], "registered", "R6-7 状态恢复")


def r7_hash_change() -> None:
    section("R7 内容变化 → 刷新哈希")
    root = TMP / "r7"
    sample = make_sample(root, "s1")
    store = ArtifactStore(TMP / "r7" / "art" / "reg.sqlite3")
    reconcile(store, root)
    old = {r["rel_path"]: r["sha256"] for r in store.records()}
    target_rel = "output/s1/tooth_31.stl"

    (sample / "tooth_31.stl").write_bytes(b"solid changed\nendsolid\n")
    report = reconcile(store, root)

    eq(report.updated_artifacts, 1, "R7-1 刷新一条")
    new = {r["rel_path"]: r["sha256"] for r in store.records()}
    check("R7-2 哈希已更新", new[target_rel] != old[target_rel],
          f"{old[target_rel][:8]} → {new[target_rel][:8]}")
    eq(new["output/s1/tooth_32.stl"], old["output/s1/tooth_32.stl"],
       "R7-3 其他产物哈希未变")
    eq(len(store.records()), 5, "R7-4 记录数不变")


def r8_directory_gone() -> None:
    section("R8 目录消失 → 移除样本")
    root = TMP / "r8"
    sample = make_sample(root, "s1")
    store = ArtifactStore(TMP / "r8" / "art" / "reg.sqlite3")
    reconcile(store, root)
    eq(store.count_samples(), 1, "R8-1 初始有一个样本")

    shutil.rmtree(sample)
    report = reconcile(store, root)

    eq(report.removed_samples, 1, "R8-2 移除失效样本")
    eq(store.count_samples(), 0, "R8-3 样本表清空")
    eq(len(store.records()), 0, "R8-4 孤儿索引清空")
    check("R8-5 报告列出孤儿样本", "s1" in report.orphan_samples,
          str(report.orphan_samples))


def r9_dry_run() -> None:
    section("R9 dry_run 只报告不落盘")
    root = TMP / "r9"
    make_sample(root, "s1")
    store = ArtifactStore(TMP / "r9" / "art" / "reg.sqlite3")

    report = reconcile(store, root, dry_run=True)
    eq(report.added_artifacts, 5, "R9-1 报告说要补五条")
    eq(len(store.records()), 0, "R9-2 实际未写入产物")
    eq(store.count_samples(), 0, "R9-3 实际未写入样本")
    eq(report.dry_run, True, "R9-4 报告标记 dry_run")

    real = reconcile(store, root)
    eq(real.added_artifacts, 5, "R9-5 真实执行补五条")
    eq(len(store.records()), 5, "R9-6 已落库")


def r10_scoped() -> None:
    section("R10 单样本范围")
    root = TMP / "r10"
    make_sample(root, "keep_me", fdi_ids=(31,))
    make_sample(root, "touch_me", fdi_ids=(41,))
    store = ArtifactStore(TMP / "r10" / "art" / "reg.sqlite3")

    report = reconcile(store, root, sample_id="touch_me")
    eq(report.scope, "touch_me", "R10-1 范围标注正确")
    eq(store.get_sample("touch_me") is not None, True, "R10-2 目标样本已处理")
    eq(store.get_sample("keep_me"), None, "R10-3 其他样本未被扫描")

    reconcile(store, root)
    eq(store.count_samples(), 2, "R10-4 全量扫描后两个样本都在")


# ══════════════════════════════════════════════════════════════
# R11 ~ R13 状态与信任边界
# ══════════════════════════════════════════════════════════════

def r11_declared_failure() -> None:
    section("R11 manifest 声明失败")
    root = TMP / "r11"
    make_sample(root, "bad", status="failed")
    store = ArtifactStore(TMP / "r11" / "art" / "reg.sqlite3")
    report = reconcile(store, root)

    row = store.get_sample("bad")
    eq(row["status"], "failed", "R11-1 样本标记为 failed")
    check("R11-2 报告列出失败样本", "bad" in report.marked_failed,
          str(report.marked_failed))
    check("R11-3 仍保留产物索引（保留失败证据）",
          len(store.records("bad")) == 5, str(len(store.records("bad"))))


def r12_corrupt_manifest() -> None:
    section("R12 manifest 损坏")
    root = TMP / "r12"
    make_sample(root, "s1", corrupt=True)
    store = ArtifactStore(TMP / "r12" / "art" / "reg.sqlite3")

    report = reconcile(store, root)
    check("R12-1 报告给出警告", any("manifest" in w for w in report.warnings),
          str(report.warnings))
    eq(store.count_samples(), 0, "R12-2 不为损坏样本造记录")

    # 已有记录时：应标 incomplete 而非继续声称完整
    adapter = ImagingAdapter(root, store.db_path, sample_kind="synthetic")
    store.upsert_sample(__import__("src.imaging.contracts", fromlist=["SampleRecord"])
                        .SampleRecord(sample_id="s1"))
    reconcile(store, root)
    eq(store.get_sample("s1")["status"], "incomplete",
       "R12-3 已有记录被降级为 incomplete")


def r13_disk_is_truth() -> None:
    section("R13 以磁盘为准")
    root = TMP / "r13"
    sample = make_sample(root, "s1")
    store = ArtifactStore(TMP / "r13" / "art" / "reg.sqlite3")
    reconcile(store, root)

    # 往库里塞一条磁盘上不存在的记录
    from src.imaging.contracts import Artifact
    store.register([Artifact(
        artifact_id="ghost0000000000", sample_id="s1", kind="tooth_stl",
        rel_path="output/s1/tooth_99.stl", format="stl",
        sha256="9" * 64, size_bytes=999, fdi_id=99)])
    eq(len(store.records("s1")), 6, "R13-1 脏记录已写入")

    report = reconcile(store, root)
    eq(report.removed_artifacts, 1, "R13-2 脏记录被清除")
    eq(len(store.records("s1")), 5, "R13-3 恢复到与磁盘一致")
    ids = {r["artifact_id"] for r in store.records("s1")}
    check("R13-4 幽灵记录已不存在", "ghost0000000000" not in ids, str(sorted(ids)))


# ══════════════════════════════════════════════════════════════
# 入口
# ══════════════════════════════════════════════════════════════

def main() -> int:
    started = time.time()
    log("M4-A3 reconcile 与写序列验收")
    log(f"临时目录：{TMP}")

    for fn in (r1_prepare_is_readonly, r2_persist_order, r3_end_to_end,
               r4_backfill, r5_idempotent, r6_missing_file, r7_hash_change,
               r8_directory_gone, r9_dry_run, r10_scoped,
               r11_declared_failure, r12_corrupt_manifest, r13_disk_is_truth):
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            check(f"{fn.__name__} 未抛异常", False, f"{type(exc).__name__}: {exc}")

    elapsed = time.time() - started
    log("")
    log(f"=== 合计 PASS={PASS} FAIL={FAIL} 用时 {elapsed:.1f}s ===")

    (LOGS / "a3.json").write_text(
        json.dumps({"pass": PASS, "fail": FAIL, "elapsed": round(elapsed, 1),
                    "results": RESULTS}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    if FAIL == 0:
        shutil.rmtree(TMP, ignore_errors=True)
    else:
        log(f"失败时保留临时目录：{TMP}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
