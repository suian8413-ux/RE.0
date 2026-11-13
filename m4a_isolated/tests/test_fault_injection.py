# -*- coding: utf-8 -*-
"""M4-A 十项故障注入验收（用户批复的强制清单）。

运行： <venv-python> m4a_isolated/tests/test_fault_injection.py
输出： m4a_isolated/logs/fault_injection.{log,json}

原则：**用真实崩溃，不用模拟**。场景 1/2 起子进程，在指定点 os._exit(9)，
不做任何清理——这样才能验证「进程被杀之后，重启能不能说清楚」。

清单（用户原文编号）：
  1  文件写完、库未登记前退出
  2  登记中退出（写了一半）
  3  Manifest 有、索引缺
  4  索引有、文件无
  5  迁移中途异常
  6  两任务并发写产物库
  7  启动发现遗留临时文件
  8  重启后旧 Grant 被拒
  9  不同 Worker 不匹配实例票据
  10 reconcile 重复执行不产生重复
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ISO = HERE.parent
REPO = ISO.parent
sys.path.insert(0, str(REPO))

from src.agent.context.store import TaskStore  # noqa: E402
from src.agent.persistence import (  # noqa: E402
    MigrationError,
    detect_context_version,
    raw_connect,
    run_migrations,
)
from src.agent.persistence.migrations import Migration  # noqa: E402
from src.agent.v5.authorization import GrantAuthority  # noqa: E402
from src.agent.v5.recovery import recover_on_startup  # noqa: E402
from src.imaging.adapter import ImagingAdapter  # noqa: E402
from src.imaging.artifacts import ArtifactStore  # noqa: E402
from src.imaging.reconcile import reconcile  # noqa: E402

LOGS = ISO / "logs"
LOGS.mkdir(parents=True, exist_ok=True)

PASS = 0
FAIL = 0
RESULTS: list[dict] = []
TMP = Path(tempfile.mkdtemp(prefix="m4a_fault_"))
PYTHON = sys.executable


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
    log(f"--- {title} " + "-" * max(0, 56 - len(title)))


# ── 夹具 ───────────────────────────────────────────────────

def make_sample(root: Path, sample_id: str, fdi_ids=(31, 32)) -> Path:
    sample = root / "output" / sample_id
    sample.mkdir(parents=True, exist_ok=True)
    for fdi in fdi_ids:
        (sample / f"tooth_{fdi}.stl").write_bytes(b"solid\nendsolid\n")
        (sample / f"tooth_{fdi}.glb").write_bytes(b"glTF")
    payload = {
        "schema_version": "1.0", "sample_id": sample_id,
        "jaw": "lower", "mode": "no_cut", "status": "success",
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


def new_root(name: str) -> Path:
    root = TMP / name
    root.mkdir(parents=True, exist_ok=True)
    return root


def store_of(root: Path) -> ArtifactStore:
    return ArtifactStore(root / "artifacts" / "artifact_registry.sqlite3")


# 崩溃子进程的载荷：在指定点 os._exit，不做清理
CRASH_SCRIPT = r'''
import json, os, sys
sys.path.insert(0, {repo!r})
from pathlib import Path
from src.imaging.adapter import ImagingAdapter
from src.imaging.artifacts import ArtifactStore

root = Path({root!r})
sample_id = {sample!r}
die_at = {die_at!r}
db = root / "artifacts" / "artifact_registry.sqlite3"
store = ArtifactStore(db)
adapter = ImagingAdapter(root, db, sample_kind="synthetic")

result = adapter.prepare_sample(sample_id)

if die_at == "before_manifest":
    os._exit(9)                      # 连 viewport manifest 都没写

# 只写到文件、不写库：模拟「文件写完、库未登记前退出」
sample_dir = root / "output" / sample_id
manifest_path = sample_dir / "agent" / "viewport_manifest.json"
if die_at == "after_manifest":
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(result.viewport_manifest, ensure_ascii=False), encoding="utf-8")
    os._exit(9)

# 登记中退出：写第一件产物就死
if die_at == "mid_register":
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(result.viewport_manifest, ensure_ascii=False), encoding="utf-8")
    first = result.artifacts[:1]
    store.register(first)
    os._exit(9)

raise SystemExit("unknown die_at")
'''


def run_crash(root: Path, sample: str, die_at: str) -> int:
    """起一个子进程跑到指定点直接 _exit(9)，不带任何清理。"""
    script = CRASH_SCRIPT.format(repo=str(REPO), root=str(root),
                                 sample=sample, die_at=die_at)
    path = root / f"_crash_{die_at}.py"
    path.write_text(script, encoding="utf-8")
    done = subprocess.run([PYTHON, str(path)], capture_output=True, text=True)
    if done.returncode not in (0, 9):
        log(f"  子进程 stderr: {done.stderr[-400:]}")
    return done.returncode


# ══════════════════════════════════════════════════════════════
# 场景 1 文件写完、库未登记前退出
# ══════════════════════════════════════════════════════════════

def f1_crash_after_manifest() -> None:
    section("场景 1 文件写完、库未登记前退出")
    root = new_root("f1")
    make_sample(root, "s1", fdi_ids=(31, 32, 33))
    code = run_crash(root, "s1", "after_manifest")
    eq(code, 9, "F1-1 子进程确实崩溃退出（exit 9）")

    # 崩溃后：磁盘有产物 + viewport manifest，库里什么都没有
    manifest = root / "output" / "s1" / "agent" / "viewport_manifest.json"
    check("F1-2 viewport manifest 已落盘", manifest.is_file(), str(manifest))
    store = store_of(root)
    eq(len(store.records()), 0, "F1-3 崩溃点之后库里零产物")
    eq(store.count_samples(), 0, "F1-4 库里零样本")

    # 重启：reconcile 应该把「文件有、库无」补齐
    report = recover_on_startup(root, instance_id="iF1")
    store2 = store_of(root)
    check("F1-5 重启后产物被补登记", len(store2.records()) > 0,
          str(len(store2.records())))
    eq(store2.count_samples(), 1, "F1-6 样本被补登记")
    eq(store2.get_sample("s1").get("status"), "registered",
       "F1-7 补齐后状态为 registered")
    check("F1-8 启动报告记录了这次修复",
          (report.reconcile or {}).get("added_artifacts", 0) > 0,
          str((report.reconcile or {}).get("added_artifacts")))
    check("F1-9 没有遗留错误告警",
          not any("失败" in w for w in report.warnings), str(report.warnings))


# ══════════════════════════════════════════════════════════════
# 场景 2 登记中退出
# ══════════════════════════════════════════════════════════════

def f2_crash_mid_register() -> None:
    section("场景 2 登记中退出（写了一半）")
    root = new_root("f2")
    make_sample(root, "s2", fdi_ids=(31, 32, 33, 34))
    code = run_crash(root, "s2", "mid_register")
    eq(code, 9, "F2-1 子进程崩溃退出")

    store = store_of(root)
    partial = len(store.records())
    total_expected = 2 * 4 + 1        # 4 颗牙 × (stl+glb) + manifest
    check("F2-2 崩溃时只登记了一部分", 0 < partial < total_expected,
          f"已登记 {partial} 件（完整应为 {total_expected} 件）")
    eq(store.count_samples(), 0, "F2-3 样本尚未登记")

    report = recover_on_startup(root, instance_id="iF2")
    store2 = store_of(root)
    eq(len(store2.records()), total_expected, "F2-4 重启后补齐全部产物")
    eq(store2.count_samples(), 1, "F2-5 样本登记完成")
    eq(store2.get_sample("s2").get("status"), "registered",
       "F2-6 样本状态为 registered")
    check("F2-7 没有重复登记",
          len({r["artifact_id"] for r in store2.records()}) == total_expected,
          str(len(store2.records())))
    check("F2-8 报告如实说明补登记数量",
          (report.reconcile or {}).get("added_artifacts") == total_expected - partial,
          f"补 {((report.reconcile or {}).get('added_artifacts'))} 件")


# ══════════════════════════════════════════════════════════════
# 场景 3 Manifest 有、索引缺
# ══════════════════════════════════════════════════════════════

def f3_manifest_without_index() -> None:
    section("场景 3 Manifest 有、索引缺")
    root = new_root("f3")
    make_sample(root, "s3", fdi_ids=(31, 32))
    store = store_of(root)
    eq(len(store.records()), 0, "F3-1 索引为空")

    report = reconcile(store, root)
    eq(len(store.records()), 5, "F3-2 依磁盘补出 5 件（2 牙 stl+glb + manifest）")
    eq(store.count_samples(), 1, "F3-3 补出样本")
    check("F3-4 报告 added_artifacts=5",
          report.added_artifacts == 5, str(report.added_artifacts))
    # 没有 viewport manifest 的样本不应被当成「已核准」
    check("F3-5 缺 viewport manifest 时状态不冒充完整",
          store.get_sample("s3").get("status") in ("registered", "incomplete"),
          str(store.get_sample("s3").get("status")))


# ══════════════════════════════════════════════════════════════
# 场景 4 索引有、文件无
# ══════════════════════════════════════════════════════════════

def f4_index_without_file() -> None:
    section("场景 4 索引有、文件无")
    root = new_root("f4")
    sample_dir = make_sample(root, "s4", fdi_ids=(31, 32))
    store = store_of(root)
    adapter = ImagingAdapter(
        root, root / "artifacts" / "artifact_registry.sqlite3",
        sample_kind="synthetic")
    adapter.persist_result(adapter.prepare_sample("s4"))
    before = len(store.records())
    eq(before, 5, "F4-1 初始登记 5 件（含 manifest）")

    (sample_dir / "tooth_32.stl").unlink()
    report = reconcile(store, root)
    after = len(store.records())
    eq(after, 4, "F4-2 缺失文件的索引被清除")
    eq(report.removed_artifacts, 1, "F4-3 报告清除 1 件")
    eq(store.get_sample("s4").get("status"), "incomplete",
       "F4-4 样本标记 incomplete（不冒充完整）")
    check("F4-5 incomplete 列表含该样本",
          "s4" in report.marked_incomplete, str(report.marked_incomplete))


# ══════════════════════════════════════════════════════════════
# 场景 5 迁移中途异常
# ══════════════════════════════════════════════════════════════

def f5_migration_failure() -> None:
    section("场景 5 迁移中途异常整链回滚")
    from src.agent.persistence.context_schema import CONTEXT_MIGRATIONS

    calls: list[str] = []

    def boom(conn):
        calls.append("boom")
        conn.execute("CREATE TABLE _probe_boom (id INTEGER)")
        raise RuntimeError("注入的迁移失败")

    def never(conn):
        calls.append("never")
        conn.execute("CREATE TABLE _probe_never (id INTEGER)")

    # 在真实链尾追加两条：第一条必须失败，第二条绝不能被调用。
    # 版本号连续是关键——不连续会被 _validate_chain 提前拒绝，
    # 那样就测不到「执行到一半失败」（第一版用例正是踩了这个坑）。
    chain = list(CONTEXT_MIGRATIONS) + [
        Migration(7, "probe_boom", boom),
        Migration(8, "probe_never", never),
    ]

    # ── 5a 全新库：v1..v7 在同一事务里，v7 失败 → 什么都不该留下 ──
    fresh = new_root("f5_fresh") / "output" / "agent" / "agent_context.db"
    try:
        run_migrations(fresh, chain, detector=detect_context_version,
                       label="inject-fresh")
        check("F5-1 新库整链失败必须抛 MigrationError", False, "没有抛")
    except MigrationError as exc:
        check("F5-1 新库整链失败必须抛 MigrationError", True, str(exc)[:60])
    eq(_user_version(fresh), 0, "F5-2 新库 user_version 保持 0")
    tables = _tables(fresh)
    check("F5-3 新库没有留下半套表",
          not ({"tasks", "files", "_probe_boom"} & tables), str(sorted(tables)))
    check("F5-4 失败之后的迁移未执行", "never" not in calls, str(calls))

    # ── 5b 已有 v6 老库 + 业务数据：只有 v7 待跑，失败后老库必须原样 ──
    root = new_root("f5")
    db = root / "output" / "agent" / "agent_context.db"
    store = TaskStore(root)                 # 建出正常 v6 库
    add_task(root, "t_keep", "COMPLETED")
    eq(_user_version(db), 6, "F5-5 老库基线版本为 6")
    before_tasks = store.list(limit=10)
    eq(len(before_tasks), 1, "F5-6 老库有 1 条业务数据")

    calls.clear()
    try:
        run_migrations(db, chain, detector=detect_context_version,
                       label="inject-old", backup_dir=root / "backups")
        check("F5-7 老库升级失败必须抛 MigrationError", False, "没有抛")
    except MigrationError as exc:
        check("F5-7 老库升级失败必须抛 MigrationError", True, str(exc)[:60])

    eq(_user_version(db), 6, "F5-8 老库 user_version 未被推进")
    tables = _tables(db)
    check("F5-9 失败那步建的表被回滚", "_probe_boom" not in tables,
          str(sorted(tables)))
    after_tasks = TaskStore(root).list(limit=10)
    eq(len(after_tasks), 1, "F5-10 老数据一条不少")
    eq(after_tasks[0]["task_id"], "t_keep", "F5-11 老数据内容未变")
    check("F5-12 失败不影响后续正常写入", _can_write(root),
          "回滚后仍可 create/query")
    check("F5-13 备份目录已保留升级前快照",
          any((root / "backups").glob("*")) if (root / "backups").is_dir()
          else False, str(list((root / "backups").glob("*"))[:2]))


def _tables(db: Path) -> set[str]:
    if not db.is_file():
        return set()
    conn = sqlite3.connect(str(db))
    try:
        return {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        conn.close()


def _can_write(root: Path) -> bool:
    try:
        add_task(root, "t_after", "COMPLETED")
        return any(t["task_id"] == "t_after"
                   for t in TaskStore(root).list(limit=20))
    except Exception:  # noqa: BLE001
        return False


def _user_version(db: Path) -> int:
    conn = sqlite3.connect(str(db))
    try:
        return int(conn.execute("PRAGMA user_version").fetchone()[0])
    finally:
        conn.close()


# ══════════════════════════════════════════════════════════════
# 场景 6 两任务并发写产物库
# ══════════════════════════════════════════════════════════════

def f6_concurrent_writes() -> None:
    section("场景 6 两任务并发写产物库")
    root = new_root("f6")
    make_sample(root, "s6a", fdi_ids=(31, 32, 33))
    make_sample(root, "s6b", fdi_ids=(41, 42, 43))
    db = root / "artifacts" / "artifact_registry.sqlite3"

    errors: list[str] = []
    barrier = threading.Barrier(2)

    def worker(sample_id: str) -> None:
        try:
            adapter = ImagingAdapter(root, db, sample_kind="synthetic")
            result = adapter.prepare_sample(sample_id)
            barrier.wait(timeout=10)
            adapter.persist_result(result)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{sample_id}: {type(exc).__name__}: {exc}")

    threads = [threading.Thread(target=worker, args=(s,))
               for s in ("s6a", "s6b")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    check("F6-1 并发写无异常", not errors, str(errors)[:200])

    store = store_of(root)
    eq(store.count_samples(), 2, "F6-2 两个样本都登记成功")
    eq(len(store.records()), 14,
       "F6-3 14 件产物一件不丢（3 牙 7 件 × 2，均含 manifest）")
    # WAL 模式确认（并发写的前提）
    conn = sqlite3.connect(str(db))
    try:
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
    finally:
        conn.close()
    eq(str(mode).lower(), "wal", "F6-4 产物库处于 WAL 模式")
    # 并发后一致性校验仍通过
    check("F6-5 并发后不再需要修复",
          not reconcile(store, root).changed,
          str(reconcile(store, root).to_dict())[:120])


# ══════════════════════════════════════════════════════════════
# 场景 7 启动发现遗留临时文件
# ══════════════════════════════════════════════════════════════

def f7_leftover_temp_files() -> None:
    section("场景 7 启动发现遗留临时文件")
    root = new_root("f7")
    make_sample(root, "s7", fdi_ids=(31, 32))
    leftovers = [
        root / "output" / "s7" / "tooth_31.stl.tmp",
        root / "output" / "s7" / "partial.part",
        root / "output" / "agent" / "write.partial",
    ]
    for path in leftovers:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"half-written")

    report = recover_on_startup(root, instance_id="iF7")
    found = report.leftovers
    eq(len(found), 3, "F7-1 三个遗留文件都被发现")
    check("F7-2 报告给出相对路径",
          all(not os.path.isabs(p) for p in found), str(found))
    check("F7-3 有对应告警",
          any("遗留" in w for w in report.warnings), str(report.warnings))

    # 只报告不删除：这些文件是「上次死在哪」的证据
    check("F7-4 启动检查没有删除它们",
          all(p.is_file() for p in leftovers), "被删了就是错的")
    # 遗留的 .tmp 不会污染产物索引
    store = store_of(root)
    ids = {r["artifact_id"] for r in store.records()}
    check("F7-5 临时文件未被当作产物登记",
          not any("tmp" in i or "part" in i for i in ids), str(sorted(ids))[:120])
    # 正常启动不应因为遗留文件判定为失败
    check("F7-6 遗留文件不阻断启动", report.ok, str(report.warnings))


# ══════════════════════════════════════════════════════════════
# 场景 8 重启后旧 Grant 被拒
# ══════════════════════════════════════════════════════════════

def f8_old_grant_rejected() -> None:
    section("场景 8 重启后旧 Grant 被拒")
    kwargs = dict(principal="u", conversation_id="c", plan_id="p",
                  plan_version=1, step_id="s", tool_id="run_segmentation",
                  arguments={"a": 1}, task_id="t")

    old = GrantAuthority(instance_id="inst_old")
    token = old.issue(**kwargs).token
    eq(old.consume(token, **kwargs) is not None, True, "F8-1 重启前票据可用")

    # 重启：新进程、新实例、新账本（票据不落盘）
    new = GrantAuthority(instance_id="inst_new")
    eq(new.consume(token, **kwargs), None, "F8-2 重启后旧票被拒")
    eq(new.accepts(token), False, "F8-3 实例归属判定为「不是我的票」")
    eq(GrantAuthority.instance_of(token), "inst_old", "F8-4 能指出原签发实例")

    # 旧票据不会因为「重启」变成永久黑洞：重新签票即可继续
    fresh = new.issue(**kwargs).token
    check("F8-5 重新签票后任务可继续",
          new.consume(fresh, **kwargs) is not None, "")
    # 用户视角：重新确认前，任务必须被标成「需重新确认」而不是「已完成」
    root = new_root("f8")
    add_task(root, "t_f8", "WAITING_FOR_CONFIRMATION", issuer="inst_old")
    report = recover_on_startup(root, instance_id="inst_new",
                                run_reconcile=False)
    by_id = {t.task_id: t for t in report.tasks}
    eq(by_id["t_f8"].action, "resume_confirm", "F8-6 任务被标记为需重新确认")
    eq(by_id["t_f8"].stale, True, "F8-7 且被标记为由其他实例签发")


# ══════════════════════════════════════════════════════════════
# 场景 9 不同 Worker 不匹配实例票据
# ══════════════════════════════════════════════════════════════

def f9_worker_mismatch() -> None:
    section("场景 9 不同 Worker 不匹配实例票据")
    kwargs = dict(principal="u", conversation_id="c", plan_id="p",
                  plan_version=1, step_id="s", tool_id="run_segmentation",
                  arguments={}, task_id="t")
    w1 = GrantAuthority(instance_id="w1")
    w2 = GrantAuthority(instance_id="w2")
    t1 = w1.issue(**kwargs).token
    t2 = w2.issue(**kwargs).token

    eq(w2.consume(t1, **kwargs), None, "F9-1 worker2 拒绝 worker1 的票")
    eq(w1.consume(t2, **kwargs), None, "F9-2 worker1 拒绝 worker2 的票")
    # 跨实例被拒不等于票据被消费：原实例仍应能用它。
    # 注意顺序——同一确认点重新签票会让旧票失效（M3-D R-4），
    # 所以这项必须放在任何「重新签发」之前。
    check("F9-3 原实例票据未被跨实例消费掉",
          w1.consume(t1, **kwargs) is not None, "")
    # 各自账本只认自己的票（换一个确认点，避免互相吊销）
    kwargs2 = dict(kwargs, step_id="s2")
    check("F9-4 各自账本只认自己的票",
          w1.consume(w1.issue(**kwargs2).token, **kwargs2) is not None
          and w2.consume(w2.issue(**kwargs2).token, **kwargs2) is not None, "")
    # 跨实例尝试要留审计（可诊断，而不是静默失败）
    again = GrantAuthority(instance_id="w3")
    again.consume(t2, **kwargs)
    details = [e["detail"] for e in again.audit_log()]
    check("F9-5 审计记录 instance_mismatch",
          any("instance_mismatch" in d for d in details), str(details[-1:]))


# ══════════════════════════════════════════════════════════════
# 场景 10 reconcile 重复执行不产生重复
# ══════════════════════════════════════════════════════════════

def f10_reconcile_idempotent() -> None:
    section("场景 10 reconcile 重复执行不产生重复")
    root = new_root("f10")
    make_sample(root, "s10a", fdi_ids=(31, 32, 33))
    make_sample(root, "s10b", fdi_ids=(41, 42))
    store = store_of(root)

    snapshots: list[tuple[int, int, int]] = []
    for index in range(4):
        report = reconcile(store, root)
        snapshots.append((len(store.records()), store.count_samples(),
                          report.added_artifacts))
    first = snapshots[0]
    eq(first[0], 12,
       "F10-1 首轮登记 12 件（3 牙 7 件 + 2 牙 5 件，均含 manifest）")
    eq(first[1], 2, "F10-2 首轮登记 2 个样本")
    for index, snap in enumerate(snapshots[1:], start=2):
        eq(snap[0], first[0], f"F10-{index + 1} 第 {index} 轮产物数不变")
        eq(snap[1], first[1], f"F10-{index + 1} 第 {index} 轮样本数不变")
        eq(snap[2], 0, f"F10-{index + 1} 第 {index} 轮零新增")
    # 加一次完整启动检查（含 reconcile），仍不重复
    recover_on_startup(root, instance_id="iF10")
    eq(len(store.records()), 12, "F10-6 启动恢复后产物数仍为 12")
    eq(store.count_samples(), 2, "F10-7 样本数仍为 2")
    # 产物 ID 唯一
    ids = [r["artifact_id"] for r in store.records()]
    eq(len(ids), len(set(ids)), "F10-8 产物 ID 无重复")


# ══════════════════════════════════════════════════════════════
# 辅助：造任务（放在文件末尾避免打断阅读顺序）
# ══════════════════════════════════════════════════════════════

def add_task(root: Path, task_id: str, status: str, *,
             sample_id: str = "", issuer: str = "") -> None:
    TaskStore(root).create(
        task_id=task_id, conversation_id="c", file_id="", goal="g",
        kind="segmentation", status=status,
        plan={"plan_id": "p", "steps": []}, plan_version=1,
        worker_id="w", sample_id=sample_id, issuer_instance_id=issuer)


# ══════════════════════════════════════════════════════════════
# 入口
# ══════════════════════════════════════════════════════════════

def main() -> int:
    started = time.time()
    log("M4-A 十项故障注入验收")
    log(f"临时目录：{TMP}")
    log(f"解释器：{PYTHON}")

    for fn in (f1_crash_after_manifest, f2_crash_mid_register,
               f3_manifest_without_index, f4_index_without_file,
               f5_migration_failure, f6_concurrent_writes,
               f7_leftover_temp_files, f8_old_grant_rejected,
               f9_worker_mismatch, f10_reconcile_idempotent):
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            check(f"{fn.__name__} 未抛异常", False,
                  f"{type(exc).__name__}: {exc}")

    elapsed = time.time() - started
    log("")
    log(f"=== 合计 PASS={PASS} FAIL={FAIL} 用时 {elapsed:.1f}s ===")

    (LOGS / "fault_injection.json").write_text(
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
