# -*- coding: utf-8 -*-
"""M4-A2 数据模型与索引关系验收测试。

运行： <venv-python> m4a_isolated/tests/test_a2_model.py
输出： m4a_isolated/logs/a2.{log,json}

覆盖（ADR-002 / ADR-003）：
  U1  samples 建/查/改/删
  U2  upsert 保留 created_at、更新其余字段
  U3  分页稳定且可过滤
  U4  非法状态被拒绝
  U5  sample_from_manifest 解析真实 manifest
  U6  manifest 缺失 / 损坏 / 声明失败
  U7  根外输入路径不落库
  U8  task_artifacts 关联、幂等、查询、去重
  U9  缺失任务关联时明确报错
  U10 删除任务级联清除关联
  U11 tasks.sample_id 写入与更新
  U12 索引齐备
  U13 产物维护（refresh / delete）
  U14 会话消息 seq 并发安全（M4：读-算-写必须在写锁内）
"""
from __future__ import annotations

import json
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ISO = HERE.parent
REPO = ISO.parent
sys.path.insert(0, str(REPO))

from src.agent.context.store import TaskStore  # noqa: E402
from src.imaging.artifacts import (  # noqa: E402
    ArtifactStore,
    sample_from_manifest,
)
from src.imaging.contracts import (  # noqa: E402
    SAMPLE_STATUS,
    Artifact,
    SampleRecord,
)

LOGS = ISO / "logs"
LOGS.mkdir(parents=True, exist_ok=True)

PASS = 0
FAIL = 0
RESULTS: list[dict] = []
TMP = Path(tempfile.mkdtemp(prefix="m4a_a2_"))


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


def new_store(name: str) -> ArtifactStore:
    return ArtifactStore(TMP / name / "artifact_registry.sqlite3")


def make_manifest(root: Path, sample_id: str, *,
                  jaw: str = "lower", mode: str = "no_cut",
                  status: str = "success", fdi_ids=(31, 32),
                  input_path: str | None = None,
                  write_files: bool = True) -> Path:
    """构造一个真实的 output/<sample_id>/ 目录。"""
    sample = root / "output" / sample_id
    sample.mkdir(parents=True, exist_ok=True)
    for fdi in fdi_ids:
        if write_files:
            (sample / f"tooth_{fdi}.stl").write_bytes(b"solid\nendsolid\n")
            (sample / f"tooth_{fdi}.glb").write_bytes(b"glTF")
    payload = {
        "schema_version": "1.0",
        "sample_id": sample_id,
        "jaw": jaw,
        "mode": mode,
        "status": status,
        "input": {"path": input_path or str(root / "inputs" / "a.stl"),
                  "sha256": "input-hash"},
        "model": {"path": "preset", "sha256": "preset"},
        "re0_git": "test",
        "fdi_ids": list(fdi_ids),
        "teeth": [{"fdi_id": f, "stl_path": str(sample / f"tooth_{f}.stl"),
                   "glb_path": str(sample / f"tooth_{f}.glb")}
                  for f in fdi_ids],
        "warnings": [],
    }
    (sample / "manifest.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return sample


# ══════════════════════════════════════════════════════════════
# U1 ~ U4 samples 表
# ══════════════════════════════════════════════════════════════

def u1_samples_crud() -> None:
    section("U1 samples 建/查/改/删")
    store = new_store("u1")
    eq(store.count_samples(), 0, "U1-1 初始为空")

    record = SampleRecord(sample_id="s1", sample_kind="synthetic",
                          jaw="lower", mode="no_cut", tooth_count=3,
                          source_path="inputs/a.stl", manifest_sha="mh1")
    store.upsert_sample(record)
    eq(store.count_samples(), 1, "U1-2 写入一行")

    row = store.get_sample("s1")
    check("U1-3 读回字段完整",
          row is not None and row["jaw"] == "lower"
          and row["mode"] == "no_cut" and row["tooth_count"] == 3
          and row["source_path"] == "inputs/a.stl"
          and row["manifest_sha"] == "mh1", str(row))
    eq(row["status"], "registered", "U1-4 默认状态 registered")

    eq(store.get_sample("nope"), None, "U1-5 不存在的样本返回 None")
    eq(store.get_sample(""), None, "U1-6 空 sample_id 返回 None")

    changed = store.set_sample_status("s1", "incomplete")
    eq(changed, 1, "U1-7 改状态影响一行")
    eq(store.get_sample("s1")["status"], "incomplete", "U1-8 状态已更新")
    eq(store.get_sample("s1")["jaw"], "lower", "U1-9 改状态不动其他字段")

    eq(store.delete_sample("s1"), 1, "U1-10 删除返回影响行数")
    eq(store.count_samples(), 0, "U1-11 删除后为空")


def u2_upsert_semantics() -> None:
    section("U2 upsert 语义")
    store = new_store("u2")
    first = SampleRecord(sample_id="s1", jaw="lower", tooth_count=3,
                         manifest_sha="old")
    store.upsert_sample(first)
    created_at = store.get_sample("s1")["created_at"]

    time.sleep(1.1)   # 让 updated_at 有可见差异
    second = SampleRecord(sample_id="s1", jaw="upper", tooth_count=5,
                          manifest_sha="new", status="incomplete")
    store.upsert_sample(second)
    row = store.get_sample("s1")

    eq(store.count_samples(), 1, "U2-1 upsert 不产生重复行")
    eq(row["created_at"], created_at, "U2-2 created_at 保持不变")
    check("U2-3 updated_at 已刷新", row["updated_at"] != created_at,
          f"{row['updated_at']} vs {created_at}")
    eq(row["jaw"], "upper", "U2-4 字段被更新")
    eq(row["tooth_count"], 5, "U2-5 数值字段被更新")
    eq(row["manifest_sha"], "new", "U2-6 manifest 哈希被更新")
    eq(row["status"], "incomplete", "U2-7 状态被更新")


def u3_list_and_paging() -> None:
    section("U3 分页与过滤")
    store = new_store("u3")
    # 故意按乱序写入，验证排序由 updated_at 决定
    for index, name in enumerate(["s_b", "s_a", "s_d", "s_c"]):
        store.upsert_sample(SampleRecord(sample_id=name, tooth_count=index))
        time.sleep(1.05)   # 保证 updated_at 严格递增

    listed = [r["sample_id"] for r in store.list_samples()]
    eq(listed, ["s_c", "s_d", "s_a", "s_b"], "U3-1 按 updated_at 倒序")

    page1 = [r["sample_id"] for r in store.list_samples(limit=2, offset=0)]
    page2 = [r["sample_id"] for r in store.list_samples(limit=2, offset=2)]
    eq(page1, ["s_c", "s_d"], "U3-2 第一页")
    eq(page2, ["s_a", "s_b"], "U3-3 第二页")
    eq(page1 + page2, listed, "U3-4 分页拼接等于全量（无重无漏）")

    store.set_sample_status("s_a", "incomplete")
    store.set_sample_status("s_b", "failed")
    eq(store.count_samples("incomplete"), 1, "U3-5 按状态计数")
    eq(store.count_samples("registered"), 2, "U3-6 按状态计数（二）")
    eq(store.count_samples(), 4, "U3-7 不传状态计全部")
    names = [r["sample_id"] for r in store.list_samples(status="failed")]
    eq(names, ["s_b"], "U3-8 按状态过滤")


def u4_invalid_status() -> None:
    section("U4 非法状态被拒绝")
    try:
        SampleRecord(sample_id="x", status="whatever")
        check("U4-1 构造期拒绝非法状态", False, "未抛异常")
    except ValueError as exc:
        check("U4-1 构造期拒绝非法状态", True, str(exc)[:60])

    store = new_store("u4")
    try:
        store.set_sample_status("missing", "bogus")
        check("U4-2 改状态时拒绝非法值", False, "未抛异常")
    except ValueError as exc:
        check("U4-2 改状态时拒绝非法值", True, str(exc)[:60])

    check("U4-3 三种合法状态齐备",
          SAMPLE_STATUS == {"registered", "incomplete", "failed"},
          str(sorted(SAMPLE_STATUS)))


# ══════════════════════════════════════════════════════════════
# U5 ~ U7 sample_from_manifest
# ══════════════════════════════════════════════════════════════

def u5_from_manifest() -> None:
    section("U5 从 manifest 构建样本")
    root = TMP / "u5"
    make_manifest(root, "sample_ok", jaw="upper", mode="cut",
                  fdi_ids=(11, 12, 13),
                  input_path=str(root / "inputs" / "a.stl"))

    record = sample_from_manifest(root / "output" / "sample_ok", root,
                                 sample_kind="synthetic")
    check("U5-1 解析成功", record is not None, str(record))
    eq(record.sample_id, "sample_ok", "U5-2 sample_id")
    eq(record.jaw, "upper", "U5-3 jaw")
    eq(record.mode, "cut", "U5-4 mode")
    eq(record.tooth_count, 3, "U5-5 牙数取自 teeth 长度")
    eq(record.sample_kind, "synthetic", "U5-6 sample_kind 由参数指定")
    eq(record.status, "registered", "U5-7 成功 manifest → registered")
    eq(record.source_path, "inputs/a.stl", "U5-8 输入转成项目根相对路径")
    check("U5-9 manifest 哈希已计算", len(record.manifest_sha) == 64,
          record.manifest_sha)


def u6_bad_manifest() -> None:
    section("U6 manifest 缺失 / 损坏 / 声明失败")
    root = TMP / "u6"
    eq(sample_from_manifest(root / "output" / "nope", root), None,
       "U6-1 目录不存在返回 None")

    empty = root / "output" / "empty"
    empty.mkdir(parents=True)
    eq(sample_from_manifest(empty, root), None, "U6-2 无 manifest 返回 None")

    broken = root / "output" / "broken"
    broken.mkdir(parents=True)
    (broken / "manifest.json").write_text("{not json", encoding="utf-8")
    eq(sample_from_manifest(broken, root), None, "U6-3 损坏 JSON 返回 None")

    failed = make_manifest(root, "declared_failed", status="failed")
    record = sample_from_manifest(failed, root)
    check("U6-4 manifest 声明失败 → status=failed",
          record is not None and record.status == "failed",
          str(record.status if record else None))

    # manifest 里没有 sample_id 时退化为目录名
    noid = root / "output" / "dir_named"
    noid.mkdir(parents=True)
    (noid / "manifest.json").write_text(
        json.dumps({"jaw": "lower", "status": "success"}), encoding="utf-8")
    r2 = sample_from_manifest(noid, root)
    eq(r2.sample_id, "dir_named", "U6-5 缺 sample_id 时用目录名")


def u7_outside_path() -> None:
    section("U7 根外输入路径不落库")
    root = TMP / "u7"
    outside = TMP / "elsewhere" / "secret.stl"
    outside.parent.mkdir(parents=True, exist_ok=True)
    outside.write_bytes(b"solid\n")

    sample = make_manifest(root, "outside_sample",
                           input_path=str(outside))
    record = sample_from_manifest(sample, root)
    eq(record.source_path, "", "U7-1 根外路径置空，不泄露绝对路径")


# ══════════════════════════════════════════════════════════════
# U8 ~ U11 task_artifacts
# ══════════════════════════════════════════════════════════════

def u8_task_artifacts() -> None:
    section("U8 任务↔产物关联")
    tasks = TaskStore(TMP / "u8")
    tasks.create(task_id="t1", conversation_id="c1", file_id="f1",
                 goal="分割", kind="segmentation", status="RUNNING",
                 plan={}, sample_id="s1")

    eq(tasks.artifacts_of_task("t1"), [], "U8-1 初始无关联")
    added = tasks.link_artifacts("t1", "s1", ["a1", "a2"], step_id="collect")
    eq(added, 2, "U8-2 关联两条")

    rows = tasks.artifacts_of_task("t1")
    eq([r["artifact_id"] for r in rows], ["a1", "a2"], "U8-3 可读回")
    eq({r["sample_id"] for r in rows}, {"s1"}, "U8-4 sample_id 一致")
    eq({r["step_id"] for r in rows}, {"collect"}, "U8-5 step_id 保留")

    eq(tasks.link_artifacts("t1", "s1", ["a1", "a2"]), 0,
       "U8-6 重复关联不新增")
    eq(len(tasks.artifacts_of_task("t1")), 2, "U8-7 关联总数不变")

    eq(tasks.link_artifacts("t1", "s1", ["a3"]), 1, "U8-8 追加新产物")
    eq(len(tasks.artifacts_of_task("t1")), 3, "U8-9 总数为三")
    eq(tasks.link_artifacts("t1", "s1", []), 0, "U8-10 空列表无动作")

    # 去重：一个任务关联同批多个产物时，sample 视角只算一个任务
    tasks.create(task_id="t2", conversation_id="c1", file_id="f1",
                 goal="二次分割", kind="segmentation", status="RUNNING",
                 plan={}, sample_id="s1")
    tasks.link_artifacts("t2", "s1", ["b1"])
    by_sample = tasks.tasks_of_sample("s1")
    eq(len(by_sample), 2, "U8-11 按样本查任务去重")
    eq({r["task_id"] for r in by_sample}, {"t1", "t2"}, "U8-12 两个任务都在")
    counts = {r["task_id"]: r["artifact_count"] for r in by_sample}
    eq(counts["t1"], 3, "U8-13 每个任务的产物数量正确")


def u9_missing_task() -> None:
    section("U9 关联到不存在的任务")
    tasks = TaskStore(TMP / "u9")
    try:
        tasks.link_artifacts("ghost", "s1", ["a1"])
        check("U9-1 明确报错而非静默失败", False, "未抛异常")
    except LookupError as exc:
        check("U9-1 明确报错而非静默失败", True, str(exc)[:50])
        check("U9-2 错误信息包含任务 ID", "ghost" in str(exc), str(exc))
    except sqlite3.IntegrityError as exc:  # 兜底：不该走到这里
        check("U9-1 明确报错而非静默失败", False, f"裸 IntegrityError: {exc}")


def u10_cascade() -> None:
    section("U10 删除任务级联清除关联")
    root = TMP / "u10"
    tasks = TaskStore(root)
    tasks.create(task_id="t1", conversation_id="c1", file_id="", goal="g",
                 kind="segmentation", status="RUNNING", plan={},
                 sample_id="s1")
    tasks.link_artifacts("t1", "s1", ["a1", "a2", "a3"])

    conn = sqlite3.connect(tasks.db_path)
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("DELETE FROM tasks WHERE task_id='t1'")
    conn.commit()
    left = conn.execute("SELECT COUNT(*) FROM task_artifacts").fetchone()[0]
    conn.close()
    eq(left, 0, "U10-1 外键级联清除关联记录")


def u11_task_sample() -> None:
    section("U11 tasks.sample_id")
    tasks = TaskStore(TMP / "u11")
    tasks.create(task_id="t1", conversation_id="c1", file_id="", goal="g",
                 kind="segmentation", status="RUNNING", plan={},
                 sample_id="s_initial")
    eq(tasks.get("t1")["sample_id"], "s_initial", "U11-1 创建时写入")

    tasks.update("t1", sample_id="s_changed")
    eq(tasks.get("t1")["sample_id"], "s_changed", "U11-2 更新生效")

    tasks.update("t1", status="COMPLETED")
    eq(tasks.get("t1")["sample_id"], "s_changed",
       "U11-3 不传 sample_id 时不覆盖")

    tasks.create(task_id="t2", conversation_id="c1", file_id="", goal="g",
                 kind="chat", status="RUNNING", plan={})
    eq(tasks.get("t2")["sample_id"], "", "U11-4 默认空字符串（老调用兼容）")


# ══════════════════════════════════════════════════════════════
# U12 / U13 索引与产物维护
# ══════════════════════════════════════════════════════════════

def u12_indexes() -> None:
    section("U12 索引齐备")
    store = new_store("u12")
    conn = sqlite3.connect(store.db_path)
    idx = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index'"
        " AND name NOT LIKE 'sqlite_%'")}
    conn.close()

    expected = {
        "idx_artifacts_sample", "idx_qc_sample",
        "idx_artifacts_kind", "idx_artifacts_fdi", "idx_qc_type",
        "idx_samples_status", "idx_samples_created",
    }
    missing = expected - idx
    check("U12-1 派生库索引全部建立", not missing, f"缺 {sorted(missing)}")

    tasks = TaskStore(TMP / "u12")
    conn = sqlite3.connect(tasks.db_path)
    idx2 = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index'"
        " AND name NOT LIKE 'sqlite_%'")}
    conn.close()
    check("U12-2 task_artifacts 有样本索引",
          "idx_task_artifacts_sample" in idx2, str(sorted(idx2)))


def u13_artifact_maintenance() -> None:
    section("U13 产物维护")
    store = new_store("u13")
    art = Artifact(
        artifact_id="a1", sample_id="s1", kind="tooth_stl",
        rel_path="output/s1/tooth_31.stl", format="stl",
        sha256="0" * 64, size_bytes=100, fdi_id=31)
    store.register([art])
    eq(len(store.records("s1")), 1, "U13-1 登记一条")

    store.refresh_artifact("a1", sha256="1" * 64, size_bytes=200)
    row = store.records("s1")[0]
    eq(row["sha256"], "1" * 64, "U13-2 哈希已刷新")
    eq(row["size_bytes"], 200, "U13-3 大小已刷新")

    eq(store.delete_artifact("a1"), 1, "U13-4 删除单条")
    eq(len(store.records("s1")), 0, "U13-5 删除后为空")

    store.register([art, Artifact(
        artifact_id="a2", sample_id="s1", kind="tooth_glb",
        rel_path="output/s1/tooth_31.glb", format="glb",
        sha256="2" * 64, size_bytes=50, fdi_id=31)])
    eq(len(store.records("s1")), 2, "U13-6 重新登记两条")
    eq(store.delete_artifacts_of_sample("s1"), 2, "U13-7 按样本批量删除")
    eq(len(store.records("s1")), 0, "U13-8 批量删除后为空")


# ══════════════════════════════════════════════════════════════
# U14 会话消息 seq 并发安全（M4 回归）
# ══════════════════════════════════════════════════════════════

def u14_message_seq_concurrency() -> None:
    """seq 是「读 MAX+1 再插」算出来的，必须整段在写锁内完成。

    旧写法在 Python 默认的延迟事务里「先读后写」：两个并发写入会读到同一
    个 MAX，撞 (conversation_id, seq) 唯一索引抛 IntegrityError；而重试
    白名单只认 OperationalError，于是消息直接丢了（调用方 500，库里没有）。
    """
    section("U14 会话消息 seq 并发安全（M4）")
    import threading
    from src.agent.context.store import ChatStore

    root = TMP / "u14"
    root.mkdir(parents=True, exist_ok=True)
    chat = ChatStore(root)

    # 1) 有人在写时，后到的写入必须等锁，而不是读到旧 MAX
    holder = sqlite3.connect(str(chat.db_path), timeout=30,
                             isolation_level=None)
    try:
        holder.execute("BEGIN IMMEDIATE")
        holder.execute(
            "INSERT INTO chat_messages (message_id, client_msg_id,"
            " conversation_id, seq, role, content, created_at)"
            " VALUES ('m_hold','','c1',1,'user','x','2026-01-01')")
        done: list[float] = []
        started = time.time()

        def _writer() -> None:
            chat.add_message(conversation_id="c1", role="user", content="a")
            done.append(time.time() - started)

        th = threading.Thread(target=_writer)
        th.start()
        time.sleep(0.3)
        blocked = not done
        holder.execute("ROLLBACK")     # 放锁；上面那行随之消失
        th.join(timeout=10)
    finally:
        holder.close()

    check("U14-1 写锁被占用时写入确实等待", blocked,
          f"等待={done[0]:.2f}s" if done else "没等到")
    check("U14-2 放锁后写入成功", len(done) == 1, str(done))
    rows = chat.list_messages("c1")
    eq([r["seq"] for r in rows], [1], "U14-3 拿到 seq=1（未与未提交行冲突）")

    # 2) 并发压测：多线程写入不得丢消息、不得重号
    def _burst(tag: str, n: int) -> None:
        for i in range(n):
            chat.add_message(conversation_id="c2", role="user",
                             content=f"{tag}-{i}")

    threads = [threading.Thread(target=_burst, args=(f"t{k}", 5))
               for k in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    msgs = chat.list_messages("c2", limit=100)
    eq(len(msgs), 20, "U14-4 20 条消息一条不少")
    eq(sorted(m["seq"] for m in msgs), list(range(1, 21)),
       "U14-5 seq 连续且无重号")

    # 3) client_msg_id 幂等：并发撞唯一索引时返回既有行，不丢也不重
    first = chat.add_message(conversation_id="c3", role="user",
                             content="hi", client_msg_id="cm-1")
    second = chat.add_message(conversation_id="c3", role="user",
                              content="hi again", client_msg_id="cm-1")
    eq(second["message_id"], first["message_id"],
       "U14-6 同 client_msg_id 返回同一条")
    eq(len(chat.list_messages("c3")), 1, "U14-7 没有写出重复消息")


# ══════════════════════════════════════════════════════════════
# 入口
# ══════════════════════════════════════════════════════════════

def main() -> int:
    started = time.time()
    log("M4-A2 数据模型与索引关系验收")
    log(f"临时目录：{TMP}")

    for fn in (u1_samples_crud, u2_upsert_semantics, u3_list_and_paging,
               u4_invalid_status, u5_from_manifest, u6_bad_manifest,
               u7_outside_path, u8_task_artifacts, u9_missing_task,
               u10_cascade, u11_task_sample, u12_indexes,
               u13_artifact_maintenance, u14_message_seq_concurrency):
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            check(f"{fn.__name__} 未抛异常", False, f"{type(exc).__name__}: {exc}")

    elapsed = time.time() - started
    log("")
    log(f"=== 合计 PASS={PASS} FAIL={FAIL} 用时 {elapsed:.1f}s ===")

    (LOGS / "a2.json").write_text(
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
