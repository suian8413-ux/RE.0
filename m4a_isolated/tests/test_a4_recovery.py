# -*- coding: utf-8 -*-
"""M4-A4 启动恢复与实例标识验收测试。

运行： <venv-python> m4a_isolated/tests/test_a4_recovery.py
输出： m4a_isolated/logs/a4.{log,json}

覆盖（ADR-004 / 验收场景 8、9、10）：
  V1   票据格式 `<instance>.<secret>`；instance_of / accepts 解析
  V2   跨实例票据被拒，审计记 instance_mismatch
  V3   执行器返回 ticket_from_other_instance，工具未执行
  V4   重启（新实例 + 新账本）后旧票据必然失效（场景 8）
  V5   不同 Worker 不匹配实例票据，各自账本互不可见（场景 9）
  V6   RE0_INSTANCE_ID 覆盖与非法字符净化
  V7   tasks.issuer_instance_id 落库、可读、可查
  V8   启动恢复五类状态分流（resume / rerun / input / none）
  V9   stale 判定：其他实例签发的任务被标记并告警
  V10  样本索引缺失 / 不完整在报告中显式提示
  V11  启动恢复只读：不改写任务状态、不产生事件
  V12  数据库版本进入报告
  V13  无待恢复任务时的诚实汇报
  V14  needs_confirm_step 从计划快照提取
  V15  reconcile 幂等：连续两次启动不产生重复登记（场景 10）
  V16  样本目录被外部删除后，启动恢复如实报告（而非假装正常）
  V18  跨实例诊断在主链路上可达（M5：不再只是执行器里的死分支）
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ISO = HERE.parent
REPO = ISO.parent
sys.path.insert(0, str(REPO))

from src.agent.context.store import TaskStore  # noqa: E402
from src.agent.v5.authorization import (  # noqa: E402
    GrantAuthority,
    GrantError,
    arguments_digest,
)
from src.agent.v5.recovery import (  # noqa: E402
    ACTION_INPUT,
    ACTION_NONE,
    ACTION_RERUN,
    ACTION_RESUME,
)
from src.agent.v5 import recovery as recovery_mod  # noqa: E402
from src.imaging.adapter import ImagingAdapter  # noqa: E402
from src.imaging.artifacts import ArtifactStore  # noqa: E402

LOGS = ISO / "logs"
LOGS.mkdir(parents=True, exist_ok=True)

PASS = 0
FAIL = 0
RESULTS: list[dict] = []
TMP = Path(tempfile.mkdtemp(prefix="m4a_a4_"))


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


# ══════════════════════════════════════════════════════════════
# 夹具
# ══════════════════════════════════════════════════════════════

def make_root(name: str) -> Path:
    root = TMP / name
    root.mkdir(parents=True, exist_ok=True)
    return root


def make_sample(root: Path, sample_id: str, *, fdi_ids=(31, 32),
                status: str = "success") -> Path:
    sample = root / "output" / sample_id
    sample.mkdir(parents=True, exist_ok=True)
    for fdi in fdi_ids:
        (sample / f"tooth_{fdi}.stl").write_bytes(b"solid\nendsolid\n")
        (sample / f"tooth_{fdi}.glb").write_bytes(b"glTF")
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
    return ImagingAdapter(
        root, root / "artifacts" / "artifact_registry.sqlite3",
        sample_kind="synthetic")


def add_task(root: Path, task_id: str, *, status: str,
             sample_id: str = "", issuer: str = "",
             plan: dict | None = None) -> TaskStore:
    store = TaskStore(root)
    store.create(
        task_id=task_id, conversation_id="c1", file_id="",
        goal=f"目标 {task_id}", kind="segmentation", status=status,
        plan=plan or {"plan_id": f"p_{task_id}", "steps": []},
        plan_version=1, worker_id="w_test",
        sample_id=sample_id, issuer_instance_id=issuer)
    return store


def authority(instance: str, *, ttl: float = 600.0) -> GrantAuthority:
    return GrantAuthority(ttl_s=ttl, instance_id=instance)


def issue(auth: GrantAuthority, *, step: str = "s1",
          arguments: dict | None = None) -> str:
    return auth.issue(
        principal="user_1", conversation_id="c1", plan_id="p1",
        plan_version=1, step_id=step, tool_id="run_segmentation",
        arguments=arguments if arguments is not None
        else {"sample_id": "s_a"},
        task_id="t1").token


def grant_kwargs() -> dict:
    return {
        "principal": "user_1", "conversation_id": "c1", "plan_id": "p1",
        "plan_version": 1, "step_id": "s1", "tool_id": "run_segmentation",
        "arguments": {"sample_id": "s_a"}, "task_id": "t1",
    }


# ══════════════════════════════════════════════════════════════
# V1 票据格式与解析
# ══════════════════════════════════════════════════════════════

def v1_token_format() -> None:
    section("V1 票据格式与实例解析")
    auth = authority("instAAA")
    token = issue(auth)
    eq(auth.instance_id, "instAAA", "V1-1 账本实例标识可注入")
    check("V1-2 票据以实例标识为前缀",
          token.startswith("instAAA."), token[:18])
    parts = token.split(".")
    eq(len(parts), 2, "V1-3 票据恰好两段")
    check("V1-4 密钥部分仍有足够熵", len(parts[1]) >= 40, str(len(parts[1])))
    eq(GrantAuthority.instance_of(token), "instAAA", "V1-5 instance_of 解析")
    check("V1-6 本实例接受自己的票", auth.accepts(token), token[:18])
    check("V1-7 无分隔符串不误判为跨实例",
          auth.accepts("garbage-without-dot"),
          "交给后续「票据不存在」校验")
    eq(GrantAuthority.instance_of("nodot"), None, "V1-8 无点号解析为 None")
    eq(GrantAuthority.instance_of("inst."), None, "V1-9 空密钥解析为 None")
    eq(GrantAuthority.instance_of(""), None, "V1-10 空串解析为 None")
    other = authority("instBBB")
    check("V1-11 别家实例拒绝该票", not other.accepts(token), token[:18])
    # 审计要靠 instance 列体现实例，而不是把 token 前缀加长
    last = auth.audit_log()[-1] if auth.audit_log() else {}
    prefix = last.get("token_prefix", "")
    check("V1-12 审计前缀不超过 6 位",
          len(prefix) <= 6, prefix)
    check("V1-13 审计不含完整票据", token not in str(last), str(last))
    check("V1-14 审计前缀不含密钥全文",
          parts[1] not in prefix, prefix)
    check("V1-15 实例标识单独成列",
          last.get("instance") == "instAAA", str(last.get("instance")))
    # 短伪造票据不得被整条记录（M3-C S7-4c / M3-D R3-10 盯的就是这个）
    short = authority("instShort")
    short.consume("forged-token", **grant_kwargs())
    forged = [e for e in short.audit_log() if e["action"] == "reject"]
    check("V1-16 短伪造票据未被完整记录",
          all(e["token_prefix"] != "forged-token" for e in forged),
          str([e["token_prefix"] for e in forged]))


# ══════════════════════════════════════════════════════════════
# V2 跨实例拒绝
# ══════════════════════════════════════════════════════════════

def v2_cross_instance_reject() -> None:
    section("V2 跨实例票据被拒")
    a = authority("instA")
    b = authority("instB")
    token = issue(a)
    eq(b.consume(token, **grant_kwargs()), None, "V2-1 别家票据消费返回 None")
    actions = [e["action"] for e in b.audit_log()]
    check("V2-2 审计记录 reject", "reject" in actions, str(actions[-3:]))
    detail = next((e["detail"] for e in reversed(b.audit_log())
                   if e["action"] == "reject"), "")
    check("V2-3 审计写明 instance_mismatch",
          "instance_mismatch" in detail and "instA" in detail, detail)
    check("V2-4 审计含双方实例标识",
          "instA" in detail and "instB" in detail, detail)
    # 本实例仍可消费（拒绝别家不等于自毁）
    check("V2-5 原实例票据仍有效",
          a.consume(token, **grant_kwargs()) is not None, "")
    eq(len([e for e in a.audit_log() if e["action"] == "consume"]), 1,
       "V2-6 原实例记录了一次成功消费")


# ══════════════════════════════════════════════════════════════
# V3 执行器返回可诊断错误
# ══════════════════════════════════════════════════════════════

def v3_executor_error_code() -> None:
    section("V3 执行器跨实例错误码")
    from pydantic import BaseModel

    from src.agent.tools.executor import ToolExecutor
    from src.agent.tools.protocol import PermissionLevel
    from src.agent.tools.registry import ToolRegistry, ToolSpec

    class _NoArgs(BaseModel):
        pass

    calls: list[dict] = []

    def handler(args):
        calls.append(args)
        return {"ok": True}

    registry = ToolRegistry()
    registry.register(ToolSpec(
        name="run_segmentation", description="分割",
        permission=PermissionLevel.SAFE_ACTION,
        arguments_model=_NoArgs, handler=handler,
        requires_confirmation=True))

    executor = ToolExecutor(registry._lookup, authority=authority("currentXY"))
    foreign = issue(authority("otherXY"))

    result = executor.execute(
        "run_segmentation", {}, confirm=True,
        confirmation_token=foreign,
        grant_context=grant_kwargs())
    check("V3-1 跨实例票据执行失败", not result.ok, str(result.ok))
    eq(getattr(result.error, "code", None), "ticket_from_other_instance",
       "V3-2 错误码明确")
    message = str(getattr(result.error, "message", "") or "")
    check("V3-3 错误信息含双方实例",
          "otherXY" in message and "currentXY" in message, message[:90])
    eq(len(calls), 0, "V3-4 处理器未被执行")

    # 对照：本实例票据可正常执行
    own = authority("currentXY")
    executor2 = ToolExecutor(registry._lookup, authority=own)
    ok_result = executor2.execute(
        "run_segmentation", {}, confirm=True,
        confirmation_token=issue(own, arguments={}),
        grant_context={**grant_kwargs(), "arguments": {}})
    check("V3-5 本实例票据正常放行", ok_result.ok,
          str(getattr(ok_result.error, "code", "")))
    eq(len(calls), 1, "V3-6 对照路径处理器执行一次")
    # 伪造票据（无法解析实例）不应被误报成跨实例
    bogus = executor.execute(
        "run_segmentation", {}, confirm=True,
        confirmation_token="not-a-real-token",
        grant_context=grant_kwargs())
    eq(getattr(bogus.error, "code", None), "authorization_denied",
       "V3-7 伪造票据报授权失败而非跨实例")


# ══════════════════════════════════════════════════════════════
# V4 重启后旧票据失效（场景 8）
# ══════════════════════════════════════════════════════════════

def v4_restart_invalidates() -> None:
    section("V4 重启后旧票据必然失效（场景 8）")
    before = authority("instOld")
    old_token = issue(before)
    # 模拟重启：新进程、新实例、新账本（票据不落盘，ADR-004）
    after = authority("instNew")
    eq(after.consume(old_token, **grant_kwargs()), None,
       "V4-1 重启后旧票被拒")
    # 即便实例标识相同（sticky 部署），新账本也没有这张票
    same_id_new_ledger = authority("instOld")
    eq(same_id_new_ledger.consume(old_token, **grant_kwargs()), None,
       "V4-2 同实例标识但新账本仍拒绝（票据不落盘）")
    actions = [e["detail"] for e in same_id_new_ledger.audit_log()
               if e["action"] == "reject"]
    check("V4-3 拒绝原因是票据不存在而非跨实例",
          "unknown_token" in actions and
          not any("instance_mismatch" in d for d in actions), str(actions))
    # 重启后重新签票即可继续工作，不需要「复活」旧票
    fresh = issue(same_id_new_ledger)
    check("V4-4 重新签票后立即可用",
          same_id_new_ledger.consume(fresh, **grant_kwargs()) is not None, "")
    check("V4-5 新旧票据不同", fresh != old_token, "")


# ══════════════════════════════════════════════════════════════
# V5 多 Worker 票据隔离（场景 9）
# ══════════════════════════════════════════════════════════════

def v5_multi_worker() -> None:
    section("V5 多 Worker 实例票据隔离（场景 9）")
    workers = {name: authority(name) for name in ("w1AAA", "w2BBB", "w3CCC")}
    tokens = {name: issue(a) for name, a in workers.items()}
    for owner, token in tokens.items():
        for checker_name, checker in workers.items():
            if checker_name == owner:
                continue
            eq(checker.consume(token, **grant_kwargs()), None,
               f"V5 {checker_name} 拒绝 {owner} 的票")
    # 各自的票只能各用一次
    check("V5-7 w1 自己的票生效（首次）",
          workers["w1AAA"].consume(tokens["w1AAA"], **grant_kwargs())
          is not None, "")
    eq(workers["w1AAA"].consume(tokens["w1AAA"], **grant_kwargs()), None,
       "V5-8 w1 自己的票不可重放")
    check("V5-9 w2 的票仍未被动过",
          workers["w2BBB"].consume(tokens["w2BBB"], **grant_kwargs())
          is not None, "")


# ══════════════════════════════════════════════════════════════
# V6 环境变量覆盖与净化
# ══════════════════════════════════════════════════════════════

def v6_env_override() -> None:
    section("V6 RE0_INSTANCE_ID 覆盖与净化")
    import importlib
    from src.agent.v5 import authorization as auth_mod

    old = os.environ.get("RE0_INSTANCE_ID")
    try:
        os.environ["RE0_INSTANCE_ID"] = "worker-01"
        importlib.reload(auth_mod)
        eq(auth_mod.INSTANCE_ID, "worker-01", "V6-1 环境变量生效")
        # 非法字符被移除（票据分隔符 '.' 不得出现在实例标识里）
        os.environ["RE0_INSTANCE_ID"] = "a.b/c d!e"
        importlib.reload(auth_mod)
        check("V6-2 非法字符被净化",
              "." not in auth_mod.INSTANCE_ID
              and "/" not in auth_mod.INSTANCE_ID
              and " " not in auth_mod.INSTANCE_ID,
              auth_mod.INSTANCE_ID)
        check("V6-3 净化后非空", bool(auth_mod.INSTANCE_ID),
              auth_mod.INSTANCE_ID)
        os.environ["RE0_INSTANCE_ID"] = "x" * 64
        importlib.reload(auth_mod)
        check("V6-4 超长被截断到 16",
              len(auth_mod.INSTANCE_ID) <= 16, auth_mod.INSTANCE_ID)
        os.environ["RE0_INSTANCE_ID"] = "!!!"
        importlib.reload(auth_mod)
        check("V6-5 全非法时退回随机 ID",
              auth_mod.INSTANCE_ID.startswith("i")
              and len(auth_mod.INSTANCE_ID) > 1, auth_mod.INSTANCE_ID)
    finally:
        if old is None:
            os.environ.pop("RE0_INSTANCE_ID", None)
        else:
            os.environ["RE0_INSTANCE_ID"] = old
        importlib.reload(auth_mod)


# ══════════════════════════════════════════════════════════════
# V7 issuer_instance_id 落库
# ══════════════════════════════════════════════════════════════

def v7_issuer_persisted() -> None:
    section("V7 issuer_instance_id 落库与可读")
    root = make_root("v7")
    store = add_task(root, "t_issuer", status="WAITING_FOR_CONFIRMATION",
                     issuer="instXYZ")
    task = store.get("t_issuer")
    eq(task.get("issuer_instance_id"), "instXYZ", "V7-1 签发实例已落库")
    eq(task.get("sample_id"), "", "V7-2 未指定样本时为空串")
    # 13 列写入完整性：逐字段核对，防止占位符错位
    eq(task.get("goal"), "目标 t_issuer", "V7-3 goal 未错位")
    eq(task.get("kind"), "segmentation", "V7-4 kind 未错位")
    eq(task.get("status"), "WAITING_FOR_CONFIRMATION", "V7-5 status 未错位")
    eq(task.get("error"), "", "V7-6 error 列为空串")
    eq(task.get("worker_id"), "w_test", "V7-7 worker_id 未错位")
    eq(task.get("plan_version"), 1, "V7-8 plan_version 未错位")
    check("V7-9 plan 快照可解析", isinstance(task.get("plan"), dict),
          str(type(task.get("plan"))))
    check("V7-10 时间戳已写入",
          bool(task.get("created_at")) and bool(task.get("updated_at")),
          str(task.get("created_at")))
    # 带样本的任务
    add_task(root, "t_sample", status="RUNNING", sample_id="s_001",
             issuer="instXYZ")
    eq(store.get("t_sample").get("sample_id"), "s_001", "V7-11 样本 ID 已落库")
    # 列清单核对：不允许悄悄少列
    import sqlite3
    conn = sqlite3.connect(store.db_path)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(tasks)")}
    conn.close()
    check("V7-12 tasks 含 A4 新列",
          "issuer_instance_id" in cols, str(sorted(cols)))


# ══════════════════════════════════════════════════════════════
# V8 启动恢复状态分流
# ══════════════════════════════════════════════════════════════

def v8_status_dispatch() -> None:
    section("V8 启动恢复五类状态分流")
    root = make_root("v8")
    tasks = TaskStore(root)
    art = ArtifactStore(root / "artifacts" / "artifact_registry.sqlite3")
    cases = [
        ("t_confirm", "WAITING_FOR_CONFIRMATION", ACTION_RESUME),
        ("t_running", "RUNNING", ACTION_RERUN),
        ("t_input", "WAITING_FOR_INPUT", ACTION_INPUT),
        ("t_created", "CREATED", ACTION_RERUN),
        ("t_ready", "READY", ACTION_RERUN),
        ("t_done", "COMPLETED", ACTION_NONE),
        ("t_failed", "FAILED", ACTION_NONE),
    ]
    for task_id, status, _ in cases:
        add_task(root, task_id, status=status, issuer="iCur")

    report = recovery_mod.recover_on_startup(
        root, tasks=tasks, artifacts=art,
        instance_id="iCur", run_reconcile=False)
    by_id = {t.task_id: t for t in report.tasks}
    for task_id, status, expected in cases:
        if expected == ACTION_NONE:
            # 终态任务不进入待恢复清单
            check(f"V8 {task_id}({status}) 不进入待恢复清单",
                  task_id not in by_id, str(sorted(by_id)))
            continue
        check(f"V8 {task_id}({status}) 已分类", task_id in by_id,
              str(sorted(by_id)))
        if task_id in by_id:
            eq(by_id[task_id].action, expected, f"V8 {task_id} 动作")
            eq(by_id[task_id].status, status, f"V8 {task_id} 状态透传")
            check(f"V8 {task_id} 有可读说明",
                  bool(by_id[task_id].note), by_id[task_id].note)
    eq(len(report.needs_reconfirmation), 1, "V8-8 待重新确认计数")
    eq(len(report.interrupted), 3, "V8-9 需重跑计数（RUNNING+CREATED+READY）")
    eq(len(report.awaiting_input), 1, "V8-10 等待输入计数")
    check("V8-11 summary 可读", "待重新确认" in report.summary(),
          report.summary())


# ══════════════════════════════════════════════════════════════
# V9 stale 判定
# ══════════════════════════════════════════════════════════════

def v9_stale_detection() -> None:
    section("V9 跨实例任务的 stale 判定")
    root = make_root("v9")
    tasks = TaskStore(root)
    art = ArtifactStore(root / "artifacts" / "artifact_registry.sqlite3")
    add_task(root, "t_mine", status="WAITING_FOR_CONFIRMATION", issuer="iNow")
    add_task(root, "t_old", status="WAITING_FOR_CONFIRMATION", issuer="iPrev")
    add_task(root, "t_blank", status="WAITING_FOR_CONFIRMATION", issuer="")

    report = recovery_mod.recover_on_startup(
        root, tasks=tasks, artifacts=art,
        instance_id="iNow", run_reconcile=False)
    by_id = {t.task_id: t for t in report.tasks}
    check("V9-1 本实例任务非 stale",
          by_id["t_mine"].stale is False, str(by_id["t_mine"].stale))
    check("V9-2 其他实例任务标记 stale",
          by_id["t_old"].stale is True, str(by_id["t_old"].stale))
    check("V9-3 无签发者视为非 stale",
          by_id["t_blank"].stale is False,
          "老数据未记录签发者，不臆断为 stale")
    check("V9-4 stale 汇总告警",
          any("旧票据已失效" in w for w in report.warnings),
          str(report.warnings))
    eq(by_id["t_old"].issuer_instance_id, "iPrev", "V9-5 签发实例透传")


# ══════════════════════════════════════════════════════════════
# V10 样本索引缺失 / 不完整
# ══════════════════════════════════════════════════════════════

def v10_sample_hints() -> None:
    section("V10 样本索引缺失与不完整提示")
    root = make_root("v10")
    tasks = TaskStore(root)
    art = ArtifactStore(root / "artifacts" / "artifact_registry.sqlite3")
    add_task(root, "t_missing", status="RUNNING", sample_id="s_ghost",
             issuer="iX")

    # 真实样本先完整落库，再抽掉一个产物 → reconcile 应判 incomplete。
    # 不直接删文件后 prepare：那会让 prepare 阶段就识别出不一致，
    # 验不到「启动时才被发现」这条路径。
    sample_dir = make_sample(root, "s_partial", fdi_ids=(31, 32))
    adapter = new_adapter(root)
    adapter.persist_result(adapter.prepare_sample("s_partial", str(sample_dir)))
    eq(art.get_sample("s_partial").get("status"), "registered",
       "V10-1 初始状态为 registered")
    (sample_dir / "tooth_32.stl").unlink()
    add_task(root, "t_partial", status="RUNNING", sample_id="s_partial",
             issuer="iX")

    report = recovery_mod.recover_on_startup(
        root, tasks=tasks, artifacts=art, instance_id="iX",
        run_reconcile=True)
    by_id = {t.task_id: t for t in report.tasks}
    check("V10-2 缺失样本被标记",
          by_id["t_missing"].sample_exists is False,
          str(by_id["t_missing"].sample_exists))
    check("V10-3 缺失样本有说明",
          "样本索引缺失" in by_id["t_missing"].note,
          by_id["t_missing"].note)
    check("V10-4 缺失样本进入告警",
          any("在派生库中不存在" in w for w in report.warnings),
          str(report.warnings))
    check("V10-5 不完整样本被标记",
          by_id["t_partial"].sample_status == "incomplete",
          str(by_id["t_partial"].sample_status))
    check("V10-6 不完整样本有说明",
          "不完整" in by_id["t_partial"].note, by_id["t_partial"].note)
    check("V10-7 reconcile 报告了 incomplete",
          "s_partial" in (report.reconcile or {}).get("marked_incomplete", []),
          str((report.reconcile or {}).get("marked_incomplete")))


# ══════════════════════════════════════════════════════════════
# V11 只读性
# ══════════════════════════════════════════════════════════════

def v11_readonly() -> None:
    section("V11 启动恢复只读：不改任务事实")
    root = make_root("v11")
    tasks = TaskStore(root)
    art = ArtifactStore(root / "artifacts" / "artifact_registry.sqlite3")
    add_task(root, "t_ro", status="WAITING_FOR_CONFIRMATION", issuer="iRo")
    before_task = tasks.get("t_ro")
    before_events = tasks.events("t_ro")

    recovery_mod.recover_on_startup(
        root, tasks=tasks, artifacts=art, instance_id="iRo",
        run_reconcile=False)

    after_task = tasks.get("t_ro")
    after_events = tasks.events("t_ro")
    eq(after_task.get("status"), before_task.get("status"),
       "V11-1 状态未被改写")
    eq(after_task.get("updated_at"), before_task.get("updated_at"),
       "V11-2 更新时间未被触碰")
    eq(len(after_events), len(before_events), "V11-3 未产生新事件")
    eq(after_task.get("issuer_instance_id"),
       before_task.get("issuer_instance_id"), "V11-4 签发实例未被改写")


# ══════════════════════════════════════════════════════════════
# V12 数据库版本进入报告
# ══════════════════════════════════════════════════════════════

def v12_database_versions() -> None:
    section("V12 数据库版本进入启动报告")
    root = make_root("v12")
    tasks = TaskStore(root)
    art = ArtifactStore(root / "artifacts" / "artifact_registry.sqlite3")
    report = recovery_mod.recover_on_startup(
        root, tasks=tasks, artifacts=art, instance_id="iV", run_reconcile=False)
    dbs = report.databases
    check("V12-1 事实库版本已报告", "agent_context" in dbs, str(list(dbs)))
    check("V12-2 派生库版本已报告",
          "artifact_registry" in dbs, str(list(dbs)))
    ctx = dbs.get("agent_context") or {}
    artv = dbs.get("artifact_registry") or {}
    eq(ctx.get("user_version"), ctx.get("detected"), "V12-3 事实库版本一致")
    eq(artv.get("user_version"), artv.get("detected"), "V12-4 派生库版本一致")
    check("V12-5 事实库版本 ≥ 6", int(ctx.get("user_version") or 0) >= 6,
          str(ctx.get("user_version")))
    check("V12-6 派生库版本 ≥ 3", int(artv.get("user_version") or 0) >= 3,
          str(artv.get("user_version")))
    check("V12-7 报告整体 ok", report.ok, str(report.warnings))


# ══════════════════════════════════════════════════════════════
# V13 无待恢复任务
# ══════════════════════════════════════════════════════════════

def v13_empty_is_honest() -> None:
    section("V13 无待恢复任务时如实汇报")
    root = make_root("v13")
    tasks = TaskStore(root)
    art = ArtifactStore(root / "artifacts" / "artifact_registry.sqlite3")
    add_task(root, "t_fin", status="COMPLETED", issuer="iE")
    report = recovery_mod.recover_on_startup(
        root, tasks=tasks, artifacts=art, instance_id="iE",
        run_reconcile=False)
    eq(len(report.tasks), 0, "V13-1 无待恢复任务")
    check("V13-2 summary 明确说明无待恢复",
          "无待恢复任务" in report.summary(), report.summary())
    eq((report.to_dict().get("summary") or {}).get("total"), 0,
       "V13-3 汇总总数一致")
    check("V13-4 空环境不算失败", report.ok, str(report.warnings))


# ══════════════════════════════════════════════════════════════
# V14 待确认步骤提取
# ══════════════════════════════════════════════════════════════

def v14_pending_step() -> None:
    section("V14 待确认步骤从计划快照提取")
    root = make_root("v14")
    tasks = TaskStore(root)
    art = ArtifactStore(root / "artifacts" / "artifact_registry.sqlite3")
    plan = {
        "plan_id": "p14", "plan_version": 2,
        "steps": [
            {"step_id": "s1", "action": "run_segmentation",
             "status": "succeeded"},
            {"step_id": "s2", "action": "collect_imaging_result",
             "status": "needs_confirmation"},
        ],
    }
    add_task(root, "t_pend", status="WAITING_FOR_CONFIRMATION",
             issuer="i14", plan=plan)
    report = recovery_mod.recover_on_startup(
        root, tasks=tasks, artifacts=art, instance_id="i14",
        run_reconcile=False)
    by_id = {t.task_id: t for t in report.tasks}
    eq(by_id["t_pend"].needs_confirm_step, "s2", "V14-1 待确认步骤正确")
    eq(by_id["t_pend"].plan_version, 1, "V14-2 计划版本取自任务记录")
    # 无待确认步骤时不臆造
    add_task(root, "t_nostep", status="WAITING_FOR_CONFIRMATION",
             issuer="i14")
    report2 = recovery_mod.recover_on_startup(
        root, tasks=tasks, artifacts=art, instance_id="i14",
        run_reconcile=False)
    by_id2 = {t.task_id: t for t in report2.tasks}
    eq(by_id2["t_nostep"].needs_confirm_step, None,
       "V14-3 无待确认步骤时为 None")


# ══════════════════════════════════════════════════════════════
# V15 reconcile 幂等（场景 10）
# ══════════════════════════════════════════════════════════════

def v15_reconcile_idempotent() -> None:
    section("V15 启动恢复重复执行不产生重复（场景 10）")
    root = make_root("v15")
    make_sample(root, "s_dup", fdi_ids=(31, 32, 33))
    art = ArtifactStore(root / "artifacts" / "artifact_registry.sqlite3")
    tasks = TaskStore(root)

    first = recovery_mod.recover_on_startup(
        root, tasks=tasks, artifacts=art, instance_id="i15")
    n_first = len(art.records())
    check("V15-1 首次 reconcile 有登记",
          (first.reconcile or {}).get("added_artifacts", 0) > 0,
          str(first.reconcile.get("added_artifacts")))

    second = recovery_mod.recover_on_startup(
        root, tasks=tasks, artifacts=art, instance_id="i15")
    n_second = len(art.records())
    eq(n_second, n_first, "V15-2 第二次产物数不变")
    eq((second.reconcile or {}).get("added_artifacts"), 0,
       "V15-3 第二次零新增")
    eq((second.reconcile or {}).get("removed_artifacts"), 0,
       "V15-4 第二次零删除")
    check("V15-5 第二次报告「无需修复」",
          "无需修复" in str((second.reconcile or {}).get("summary", "")),
          str((second.reconcile or {}).get("summary")))
    eq(art.count_samples(), 1, "V15-6 样本数仍为 1（无重复登记）")
    eq(art.get_sample("s_dup").get("tooth_count"), 3, "V15-7 牙位数正确")


# ══════════════════════════════════════════════════════════════
# V16 目录被外部删除
# ══════════════════════════════════════════════════════════════

def v16_directory_gone() -> None:
    section("V16 样本目录被删除后启动恢复如实报告")
    root = make_root("v16")
    sample_dir = make_sample(root, "s_gone", fdi_ids=(31, 32))
    art = ArtifactStore(root / "artifacts" / "artifact_registry.sqlite3")
    adapter = new_adapter(root)
    adapter.persist_result(adapter.prepare_sample("s_gone", str(sample_dir)))
    eq(art.count_samples(), 1, "V16-1 样本已登记")

    shutil.rmtree(sample_dir)
    tasks = TaskStore(root)
    add_task(root, "t_gone", status="RUNNING", sample_id="s_gone",
             issuer="i16")
    report = recovery_mod.recover_on_startup(
        root, tasks=tasks, artifacts=art, instance_id="i16")
    eq(art.count_samples(), 0, "V16-2 目录消失后样本被清除")
    by_id = {t.task_id: t for t in report.tasks}
    check("V16-3 任务报告样本已不存在",
          by_id["t_gone"].sample_exists is False,
          str(by_id["t_gone"].sample_exists))
    check("V16-4 报告不冒充正常",
          any("不存在" in w for w in report.warnings),
          str(report.warnings))


# ══════════════════════════════════════════════════════════════
# V17 启动报告端点可达
# ══════════════════════════════════════════════════════════════

def v17_startup_endpoint() -> None:
    section("V17 /api/v5/startup 端点可达且结构正确")
    try:
        from flask import Flask
    except ImportError:
        check("V17-0 flask 可用", False, "环境缺少 flask，跳过端点检查")
        return
    from src.server import v5_agent_api

    root = make_root("v17")
    add_task(root, "t_ep", status="WAITING_FOR_CONFIRMATION", issuer="iEP")

    app = Flask(__name__)
    v5_agent_api.register_v5_blueprint(app, lambda: None)
    # 把蓝图指向隔离临时目录，避免碰真实 output/
    state = v5_agent_api._v5_state
    state["root_dir"] = str(root)
    state.pop("startup_report", None)
    state.pop("startup_error", None)

    client = app.test_client()
    resp = client.get("/api/v5/startup")
    eq(resp.status_code, 200, "V17-1 端点返回 200")
    payload = resp.get_json() or {}
    check("V17-2 响应 ok", payload.get("ok") is True, str(payload)[:80])
    startup = payload.get("startup") or {}
    check("V17-3 含实例标识", bool(startup.get("instance_id")),
          str(startup.get("instance_id")))
    check("V17-4 含两个库版本",
          {"agent_context", "artifact_registry"} <= set(startup.get("databases") or {}),
          str(list((startup.get("databases") or {}))))
    tasks = startup.get("tasks") or []
    check("V17-5 报告了待确认任务",
          any(t.get("task_id") == "t_ep" for t in tasks),
          str([t.get("task_id") for t in tasks]))
    check("V17-6 提供可读 summary",
          bool(payload.get("startup", {}).get("summary_text")),
          str(payload.get("startup", {}).get("summary_text")))
    # 第二次请求走缓存（不重复扫盘）
    cached = v5_agent_api._startup_report()
    check("V17-7 结果被缓存复用", cached is not None, "")
    # recheck=1 强制重跑
    resp2 = client.get("/api/v5/startup?recheck=1")
    eq(resp2.status_code, 200, "V17-8 recheck 仍返回 200")
    # 环境变量可整体跳过（运维开关）
    os.environ["RE0_SKIP_STARTUP_CHECK"] = "1"
    try:
        resp3 = client.get("/api/v5/startup")
        eq(resp3.status_code, 500, "V17-9 跳过开关生效时明确报 500")
    finally:
        os.environ.pop("RE0_SKIP_STARTUP_CHECK", None)


# ══════════════════════════════════════════════════════════════
# V18 跨实例诊断在主链路上可达（M5 回归）
# ══════════════════════════════════════════════════════════════

def _agent_with(auth: GrantAuthority):
    """构造真实 V5Agent 并换上指定实例的账本。

    不 mock `_prepare_grants`：这条用例要证的正是「主链路」上能不能看到
    跨实例诊断，所以必须走真的 Agent 对象。
    """
    from src.agent.v5.agent_core import V5Agent
    from src.agent.v5.context import WorkspaceContext
    root = TMP / "v18" / "ws"
    root.mkdir(parents=True, exist_ok=True)
    agent = V5Agent(str(root))
    agent._authority = auth
    ctx = WorkspaceContext("c1", str(root))
    ctx.set_plan({
        "plan_id": "p1", "plan_version": 1, "status": "waiting_confirmation",
        "steps": [{"step_id": "s1", "action": "run_segmentation",
                   "args": {}, "status": "needs_confirmation"}],
    })
    return agent, ctx


def v18_foreign_ticket_on_main_path() -> None:
    section("V18 跨实例诊断在主链路上可达（M5）")
    other = authority("instOther")
    token = issue(other)
    me = authority("instSelf")
    agent, ctx = _agent_with(me)

    grants, gctx, err = agent._prepare_grants(ctx, token, "c1")
    eq(grants, {}, "V18-1 跨实例票据不产生任何授权")
    eq(gctx, None, "V18-2 不产生授权上下文")
    check("V18-3 明确报出跨实例", bool(err), str(err))
    eq((err or {}).get("error_code"), "ticket_from_other_instance",
       "V18-4 错误码为 ticket_from_other_instance")
    eq((err or {}).get("issuer"), "instOther", "V18-5 指出签发实例")
    eq((err or {}).get("instance"), "instSelf", "V18-6 指出当前实例")

    # 审计里也要能看见，且 detail 不能把整条票据写进去
    details = [e["detail"] for e in me.audit_log()]
    check("V18-7 审计记下 foreign_instance",
          any("foreign_instance:instOther" in d for d in details),
          str(details[-3:]))
    prefixes = [e["token_prefix"] for e in me.audit_log()]
    check("V18-8 审计只留 6 位前缀", all(len(p) <= 6 for p in prefixes),
          str(prefixes[-3:]))

    # 主链路答复：用户能读懂，且带机器可读错误码
    answer = agent._foreign_ticket_answer(err or {})
    eq(answer["type"], "authorization_denied", "V18-9 答复类型")
    check("V18-10 答复文案点名两个实例",
          "instOther" in answer["text"] and "instSelf" in answer["text"],
          answer["text"][:80])
    eq((answer.get("data") or {}).get("error_code"),
       "ticket_from_other_instance", "V18-11 答复带错误码")

    # 伪造的任意字符串不能被误报成跨实例（应走「票据不存在」）
    grants2, _, err2 = agent._prepare_grants(ctx, "forged-token", "c1")
    eq(err2, None, "V18-12 无实例前缀的伪造票据不算跨实例")
    eq(grants2, {}, "V18-13 伪造票据同样不产生授权")
    details2 = [e["detail"] for e in me.audit_log()]
    check("V18-14 伪造票据走原来的不可绑定路径",
          any("unknown_expired_or_consumed" in d for d in details2),
          str(details2[-3:]))

    # 本实例的票仍然正常绑定（修跨实例不能把正常流程一起拦掉）
    mine = issue(me)
    grants3, gctx3, err3 = agent._prepare_grants(ctx, mine, "c1")
    eq(err3, None, "V18-15 本实例票据无错误")
    eq(grants3, {"s1": mine}, "V18-16 本实例票据正常绑定")
    check("V18-17 授权上下文完整",
          {"principal", "conversation_id"} <= set(gctx3 or {}), str(gctx3))

    # 三个入口都要消费第三个返回值，否则诊断照样看不见
    import inspect as _inspect
    from src.agent.v5 import agent_core as mod
    src = _inspect.getsource(mod)
    call_sites = src.count("self._prepare_grants(")
    guarded = src.count("if auth_error:")
    eq(guarded, call_sites, "V18-18 每个调用点都检查 auth_error")

    # 执行器：跨实例被拒不等于失败（否则一次误用会永久钉死任务）
    import re
    from src.agent.v5.executor_v5 import V5Executor
    esrc = _inspect.getsource(V5Executor)
    match = re.search(
        r'\(result\.error_code or ""\)\.lower\(\) in \(([^)]*)\)', esrc, re.S)
    whitelist = (match.group(1) if match else "")
    check("V18-19 执行器把跨实例算作待确认而非失败",
          "ticket_from_other_instance" in whitelist,
          re.sub(r"\s+", " ", whitelist).strip() or "未找到白名单")


# ══════════════════════════════════════════════════════════════
# 入口
# ══════════════════════════════════════════════════════════════

def main() -> int:
    started = time.time()
    log("M4-A4 启动恢复与实例标识验收")
    log(f"临时目录：{TMP}")

    for fn in (v1_token_format, v2_cross_instance_reject,
               v3_executor_error_code, v4_restart_invalidates,
               v5_multi_worker, v6_env_override, v7_issuer_persisted,
               v8_status_dispatch, v9_stale_detection, v10_sample_hints,
               v11_readonly, v12_database_versions, v13_empty_is_honest,
               v14_pending_step, v15_reconcile_idempotent,
               v16_directory_gone, v17_startup_endpoint,
               v18_foreign_ticket_on_main_path):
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

    (LOGS / "a4.json").write_text(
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
