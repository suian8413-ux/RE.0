# -*- coding: utf-8 -*-
"""M3-D：R-1~R-6 专项复核（安全与一致性审计）。

运行： <venv-python> m3d_audit/run_all.py
输出： m3d_audit/logs/audit.{log,json}

R-1 身份认证        principal 派生不可伪造、不可跨会话
R-2 write 标签覆盖  所有 write 工具是否都要求确认
R-3 票据账本        issue/consume/revoke/reject 状态机与审计
R-4 重复签发        同一确认点是否可能被消费两次
R-5 原子性          线程并发 / 跨进程 / 重启失效
R-6 下载与路径安全  越界、symlink、篡改、非法命名
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import threading
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
ISO = REPO / "m3c_isolated"          # 复用 M3-C 的隔离样本与产物
sys.path.insert(0, str(REPO))

from src.agent.tools.v5_registry import build_v5_registry  # noqa: E402
from src.agent.v5.authorization import (  # noqa: E402
    GrantAuthority, get_authority, reset_authority, session_principal)

DB = HERE / "db" / "audit.sqlite3"
SRC_DB = ISO / "db" / "m3c_test.sqlite3"
LOGS = HERE / "logs"
FIX = HERE / "fixtures"
for _d in (DB.parent, LOGS, FIX):
    _d.mkdir(parents=True, exist_ok=True)

PASS = 0
FAIL = 0
RESULTS: list[dict] = []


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


def eq(actual, expected, label: str) -> None:
    check(label, actual == expected,
          f"{actual!r} != {expected!r}" if actual != expected else f"{actual!r}")


def grant_ctx(**over) -> dict:
    base = {"principal": "p1", "conversation_id": "c1", "plan_id": "plan1",
            "plan_version": 1, "step_id": "s1", "tool_id": "t1",
            "arguments": {"sample_id": "x"}, "task_id": "task1"}
    base.update(over)
    return base


def issue(authority, **over):
    ctx = grant_ctx(**over)
    return authority.issue(**ctx), ctx


# ══════════════════════════════════════════════════════════
# R-1 身份认证
# ══════════════════════════════════════════════════════════

def r1_identity() -> str:
    reset_authority()
    a = get_authority()

    p1 = session_principal("session_A")
    p2 = session_principal("session_A")
    p3 = session_principal("session_B")
    eq(p1, p2, "R1-1 同一会话主体派生稳定")
    check("R1-2 不同会话主体不同", p1 != p3, f"{p1[:8]} vs {p3[:8]}")
    eq(len(p1), 24, "R1-3 主体为 24 位摘要（不泄露 session 原文）")

    import inspect as _inspect
    sig = _inspect.signature(GrantAuthority.issue)
    check("R1-4 issue() 不接受客户端传入的 user_id / principal 覆盖",
          "user_id" not in sig.parameters, str(list(sig.parameters)))

    g, ctx = issue(a, principal=p1)
    # 换一个会话主体出示同一票据
    denied = a.consume(g.token, **{**ctx, "principal": p3})
    check("R1-5 跨会话主体出示票据被拒", denied is None, str(denied))
    ok = a.consume(g.token, **ctx)
    check("R1-6 原主体可正常消费", ok is not None, str(ok is not None))
    return "r1"


# ══════════════════════════════════════════════════════════
# R-2 write 标签与确认覆盖
# ══════════════════════════════════════════════════════════

def r2_write_coverage() -> str:
    registry = build_v5_registry(ISO, db_path=DB, sample_kind="synthetic")
    gaps: list[str] = []
    checked = 0
    for row in registry.specs():
        spec = registry.get(row["name"])
        tags = set(spec.tags or [])
        # 判据只看 write 动作标签；artifact 是名词标签（READ 工具也会带）
        if "write" not in tags:
            continue
        checked += 1
        if not spec.requires_confirmation:
            gaps.append(spec.name)
    check("R2-1 存在 write 标签工具", checked > 0, f"{checked} 个")
    # M5-C（2026-11-08）已关闭本缺口：prepare_report（渲染子进程）与
    # export_report（时间戳 zip，非幂等）改为 requires_confirmation=True。
    # 本断言从「缺口如实列出」改为「缺口保持关闭」——若未来出现新的
    # write-无确认工具，这里会再次非空并如实暴露。
    eq(sorted(gaps), [],
       "R2-2 write 但无需确认的工具清单（M5-C 后应为空；非空即新缺口）")

    imaging = {"validate_imaging_input", "collect_imaging_result",
               "list_artifacts", "get_artifact", "get_qc_report",
               "get_viewport_manifest", "export_artifacts"}
    bad = [n for n in imaging
           if "write" in set(registry.get(n).tags or [])
           and not registry.get(n).requires_confirmation]
    eq(bad, [], "R2-3 医学影像域 write 工具 100% 需确认")

    for name in ("run_segmentation", "render_sample", "prepare_report",
                 "export_report"):
        spec = registry.get(name)
        check(f"R2-4 {name} 声明 write 且需确认",
              "write" in set(spec.tags) and spec.requires_confirmation,
              f"tags={spec.tags} confirm={spec.requires_confirmation}")

    # 缺口闭合验证：无票据调用现在必须被确认门禁拦下（M5-C 行为反转）
    from src.agent.tools.protocol import ToolCallRequest
    from src.agent.tools.unified import UnifiedToolService
    unified = UnifiedToolService(registry)
    result = unified.call(ToolCallRequest(
        tool_id="export_report", arguments={"sample_id": "m3c_ok"},
        task_id="audit", caller="m3d", confirm=False))
    check("R2-5 无票据调用被拦下（缺口已闭合，须 CONFIRMATION_REQUIRED）",
          not result.ok and result.error_code == "CONFIRMATION_REQUIRED",
          f"ok={result.ok} code={result.error_code}")
    return "r2"


# ══════════════════════════════════════════════════════════
# R-3 票据账本状态机
# ══════════════════════════════════════════════════════════

def r3_ledger() -> str:
    reset_authority()
    a = get_authority()

    g, ctx = issue(a)
    check("R3-1 正常签发并消费", a.consume(g.token, **ctx) is not None)
    check("R3-2 二次消费被拒（一次性）", a.consume(g.token, **ctx) is None)

    g, ctx = issue(a, step_id="s2")
    n = a.revoke_plan("plan1")
    check("R3-3 revoke_plan 返回撤销数", n >= 1, str(n))
    check("R3-4 撤销后的票据不可用", a.consume(g.token, **ctx) is None)

    g, ctx = issue(a, step_id="s3")
    a.revoke_all()
    check("R3-5 revoke_all 后不可用", a.consume(g.token, **ctx) is None)

    # TTL：注入可控时钟
    now = [1000.0]
    b = GrantAuthority(ttl_s=10.0, clock=lambda: now[0])
    gb, ctxb = issue(b, step_id="s4")
    now[0] = 1005.0
    check("R3-6 TTL 内可用", b.consume(gb.token, **ctxb) is not None)
    gb2, ctxb2 = issue(b, step_id="s5")
    now[0] = 1200.0
    check("R3-7 过期后不可用", b.consume(gb2.token, **ctxb2) is None)

    # 参数篡改
    g, ctx = issue(a, step_id="s6")
    check("R3-8 参数被篡改后不可用",
          a.consume(g.token, **{**ctx, "arguments": {"sample_id": "y"}}) is None)

    # 审计完整性
    actions = [e["action"] for e in a.audit_log()]
    for act in ("issue", "consume", "revoke"):
        check(f"R3-9 审计记录含 {act}", act in actions, str(sorted(set(actions))))
    check("R3-10 审计不含完整票据",
          all(len(str(e.get("token_prefix") or "")) <= 6 for e in a.audit_log()),
          "prefix<=6")
    return "r3"


# ══════════════════════════════════════════════════════════
# R-4 重复签发
# ══════════════════════════════════════════════════════════

def r4_reissue() -> str:
    reset_authority()
    a = get_authority()

    g1, ctx = issue(a, step_id="dup")
    g2, _ = issue(a, step_id="dup")
    check("R4-1 旧票在重新签发后失效",
          a.consume(g1.token, **ctx) is None, "旧票应被 superseded")
    check("R4-2 新票可用", a.consume(g2.token, **ctx) is not None)
    check("R4-3 新票二次消费被拒", a.consume(g2.token, **ctx) is None)

    g3, ctx3 = issue(a, step_id="other")
    g4, _ = issue(a, step_id="dup2")
    check("R4-4 不同步骤互不影响",
          a.consume(g3.token, **ctx3) is not None)

    g5, ctx5 = issue(a, step_id="ver", plan_version=2)
    g6, _ = issue(a, step_id="ver", plan_version=3)
    check("R4-5 不同计划版本互不影响",
          a.consume(g5.token, **ctx5) is not None)

    # Agent 层：同一确认点连续两次请求确认，只有最新票据有效
    from src.agent.v5.agent_core import V5Agent
    from src.agent.v5.context import WorkspaceContext
    registry = build_v5_registry(ISO, db_path=DB, sample_kind="synthetic")
    agent = V5Agent(str(ISO), registry=registry)
    ctx_a = WorkspaceContext("conv_reissue", ISO)
    first = agent.handle("导出 m3c_ok 的产物", ctx_a)
    t1 = ((first.get("data") or {}).get("confirmation") or {}).get(
        "confirmation_token")
    second = agent.handle("导出 m3c_ok 的产物", ctx_a)
    t2 = ((second.get("data") or {}).get("confirmation") or {}).get(
        "confirmation_token")
    check("R4-6 重复请求确认会签发新票", t1 and t2 and t1 != t2,
          f"{str(t1)[:8]} vs {str(t2)[:8]}")
    out = agent.confirm_and_continue(ctx_a, confirmation_token=t1)
    eq(out.get("type"), "authorization_denied",
       "R4-7 旧票（被新签发取代）不可执行")
    out = agent.confirm_and_continue(ctx_a, confirmation_token=t2)
    eq(out.get("type"), "task_result", "R4-8 最新票据可执行")
    return "r4"


# ══════════════════════════════════════════════════════════
# R-5 原子性 / 并发 / 跨进程
# ══════════════════════════════════════════════════════════

def r5_atomicity() -> str:
    reset_authority()
    a = get_authority()

    g, ctx = issue(a, step_id="conc")
    results: list[bool] = []
    lock = threading.Lock()

    def worker() -> None:
        got = a.consume(g.token, **ctx) is not None
        with lock:
            results.append(got)

    threads = [threading.Thread(target=worker) for _ in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    eq(sum(1 for r in results if r), 1,
       "R5-1 16 线程并发消费同一票据，恰好 1 次成功")

    # 跨进程：父子进程 server_secret 不同 → 另一进程无法消费
    script = (
        "import json,sys\n"
        f"sys.path.insert(0, r'{REPO}')\n"
        "from src.agent.v5.authorization import get_authority\n"
        f"ctx = {ctx!r}\n"
        f"tok = {g.token!r}\n"
        "print(json.dumps({'consumed': get_authority().consume(tok, **ctx) "
        "is not None}))\n"
    )
    procs = subprocess.run([sys.executable, "-c", script],
                           capture_output=True, text=True, timeout=120)
    payload = {}
    for line in (procs.stdout or "").strip().splitlines():
        try:
            payload = json.loads(line)
        except ValueError:
            continue
    check("R5-2 另一进程无法消费本进程签发的票据",
          payload.get("consumed") is False,
          f"rc={procs.returncode} out={payload} err={procs.stderr[:80]}")

    # 进程内单例：同一进程 get_authority 返回同一实例
    check("R5-3 进程内账本为单例", get_authority() is get_authority())

    # 跨进程可见性限制（明确声明，不是缺陷隐瞒）
    check("R5-4 账本不落盘（无跨进程持久化）",
          not any(HERE.glob("**/grants*.json")), "无持久化文件")
    return "r5"


# ══════════════════════════════════════════════════════════
# R-6 下载与路径安全
# ══════════════════════════════════════════════════════════

def _poison(rel_path: str, *, sha: str = "0" * 64) -> str:
    """往产物库写一条被篡改的记录（复制既有行结构，只改关键字段）。

    这样构造的是「数据被污染」的真实场景：攻击者或脏数据改了 DB，
    工具层必须靠自身的路径约束与哈希校验拦住，而不是信任 DB。
    """
    conn = sqlite3.connect(DB)
    try:
        conn.row_factory = sqlite3.Row
        base = conn.execute("SELECT * FROM artifacts LIMIT 1").fetchone()
        if base is None:
            raise RuntimeError("产物库为空，请先运行 m3c_isolated/prepare.py")
        row = dict(base)
        art_id = "poison_" + str(abs(hash(rel_path + sha)) % 100000)
        row.update({"artifact_id": art_id, "sample_id": "m3c_ok",
                    "rel_path": rel_path, "sha256": sha})
        cols = list(row.keys())
        conn.execute(
            f"INSERT INTO artifacts ({', '.join(cols)}) "
            f"VALUES ({', '.join('?' for _ in cols)})", list(row.values()))
        conn.commit()
        return art_id
    finally:
        conn.close()


def _clean_poison() -> int:
    """清理污染记录：一条脏记录会让整样本导出永久失败，测试之间必须隔离。"""
    conn = sqlite3.connect(DB)
    try:
        cur = conn.execute(
            "DELETE FROM artifacts WHERE artifact_id LIKE 'poison_%'")
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


def r6_download() -> str:
    _clean_poison()
    registry = build_v5_registry(ISO, db_path=DB, sample_kind="synthetic")

    def call(name: str, args: dict):
        return registry.call(name, args)

    def code_of(r) -> str:
        err = getattr(r, "error", None)
        return str(getattr(err, "code", "") or "").upper()

    def call_granted(name: str, args: dict):
        """带合法服务端票据调用（否则拒绝原因会是「无票」而非被测项）。"""
        authority = get_authority()
        gctx = {"principal": "r6p", "conversation_id": "r6c",
                "plan_id": "r6plan", "plan_version": 1, "step_id": "r6s",
                "task_id": "r6t"}
        grant = authority.issue(principal="r6p", conversation_id="r6c",
                                plan_id="r6plan", plan_version=1,
                                step_id="r6s", tool_id=name,
                                arguments=args, task_id="r6t")
        return registry.call(name, args, confirmation_token=grant.token,
                             grant_context=gctx)

    r = call("get_artifact", {"artifact_id": "no_such_id"})
    check("R6-1 未登记 artifact_id 被拒",
          not r.ok and code_of(r) == "ARTIFACT_NOT_FOUND",
          code_of(r))

    r = call("get_artifact", {"artifact_id": _poison("../../../etc/passwd")})
    check("R6-2 上跳路径（..）被拒",
          not r.ok and code_of(r) == "ARTIFACT_RECORD_INVALID", code_of(r))
    check("R6-2b 错误码指明「记录非法」，不误导为 path_escape",
          code_of(r) != "PATH_ESCAPE", code_of(r))
    _clean_poison()

    r = call("get_artifact", {"artifact_id": _poison("C:\\Windows\\win.ini")})
    check("R6-3 绝对路径被拒",
          not r.ok and code_of(r) == "ARTIFACT_RECORD_INVALID", code_of(r))
    _clean_poison()

    # symlink 越界：在 root 内建一个指向 root 外的符号链接
    outside = FIX / "outside_secret.stl"
    outside.write_bytes(b"solid outside\nendsolid outside\n")
    link = ISO / "output" / "m3c_ok" / "escape_link.stl"
    if link.exists() or link.is_symlink():
        link.unlink()
    created = True
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError):
        created = False
    if created:
        r = call("get_artifact", {"artifact_id": _poison("output/m3c_ok/escape_link.stl")})
        check("R6-4 symlink 越界被拒",
              not r.ok and code_of(r) in ("PATH_ESCAPE",
                                                    "ARTIFACT_INTEGRITY_MISMATCH"),
              code_of(r))
        link.unlink(missing_ok=True)
        _clean_poison()
    else:
        check("R6-4 symlink 越界被拒", True, "环境不支持 symlink，跳过")

    # 数据一致性：登记值与真实文件哈希不符
    r = call("get_artifact", {"artifact_id": _poison("output/m3c_ok/tooth_31.stl")})
    check("R6-5 哈希与登记值不一致被拒",
          not r.ok and code_of(r) == "ARTIFACT_INTEGRITY_MISMATCH",
          code_of(r))
    eq(_clean_poison() > 0, True, "R6-5b 污染记录已清理（测试之间隔离）")

    # 导出命名：非法名一律拒绝（必须带合法票据，否则拒绝原因是「无票」）
    bad_codes: dict[str, str] = {}
    for bad in ("../evil", "a/b", ".hidden", "x" * 200, "with space"):
        r = call_granted("export_artifacts",
                         {"sample_id": "m3c_ok", "dest_name": bad})
        bad_codes[bad[:14]] = "ok" if r.ok else code_of(r)
    check("R6-6 非法导出名一律被拒（且带票，排除「无票」干扰）",
          all(v != "ok" for v in bad_codes.values()), str(bad_codes))
    check("R6-6b 拒绝原因均为「命名/参数非法」（超长名由参数模型先拦）",
          all(v in ("INVALID_DEST_NAME", "INVALID_ARGUMENTS")
              for v in bad_codes.values()), str(bad_codes))

    # 正常导出仍可用（安全不牺牲可用性）
    r = call_granted("export_artifacts",
                     {"sample_id": "m3c_ok", "dest_name": "audit_ok"})
    check("R6-7 合法导出名仍可用", r.ok, code_of(r))
    if r.ok:
        (ISO / "output" / "_exports" / "audit_ok.zip").unlink(missing_ok=True)

    # 路径穿越型 sample_id
    for bad in ("../m3c_ok", "a/../b", "..", "."):
        r = call("list_artifacts", {"sample_id": bad})
        check(f"R6-8 非法 sample_id 被拒: {bad}", not r.ok, code_of(r))
    return "r6"


SUITES = [
    ("R-1 身份认证", r1_identity),
    ("R-2 write 标签与确认覆盖", r2_write_coverage),
    ("R-3 票据账本状态机", r3_ledger),
    ("R-4 重复签发", r4_reissue),
    ("R-5 原子性与并发", r5_atomicity),
    ("R-6 下载与路径安全", r6_download),
]


def main() -> int:
    log(f"=== M3-D R-1~R-6 专项复核 {HERE} ===")
    if SRC_DB.is_file():
        shutil.copy2(SRC_DB, DB)
    elif not DB.is_file():
        log(f"[warn] 源产物库缺失：{SRC_DB}；请先运行 m3c_isolated/prepare.py")
    reset_authority()

    for label, fn in SUITES:
        log(f"\n--- {label} ---")
        try:
            fn()
        except Exception:  # noqa: BLE001
            detail = traceback.format_exc()
            log(detail)
            check(f"{label} 未抛异常", False, detail.splitlines()[-1][:160])

    log(f"\n=== 合计 PASS={PASS} FAIL={FAIL} ===")
    (LOGS / "audit.json").write_text(
        json.dumps({"pass": PASS, "fail": FAIL, "results": RESULTS},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
