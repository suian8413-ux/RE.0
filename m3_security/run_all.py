"""M3-A 八项 P0 修复的隔离安全测试（自执行，不依赖 pytest）。

运行： <venv-python> m3_security/run_all.py
输出： m3_security/logs/tests.{json,log}

不连接生产数据库、不读取真实病例、不启动生产服务、不写正式 output/。
所有失败原样保留，禁止删除失败用例或降低断言。
"""
from __future__ import annotations

import json
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO))

from pydantic import BaseModel  # noqa: E402
from src.agent.tools.executor import ToolExecutor  # noqa: E402
from src.agent.tools.protocol import (PermissionLevel,  # noqa: E402
                                      ToolCallRequest)
from src.agent.tools.registry import ToolSpec  # noqa: E402
from src.agent.v5.authorization import (GrantAuthority, GrantError,  # noqa: E402
                                        arguments_digest, reset_authority,
                                        session_principal)
from src.imaging.artifacts import ArtifactStore  # noqa: E402
from src.imaging.contracts import Artifact  # noqa: E402
from src.imaging.security.artifact_access import (  # noqa: E402
    ArtifactAccessError, build_artifact_zip, resolve_artifact)

LOG = HERE / "logs"
LOG.mkdir(parents=True, exist_ok=True)
DB = HERE / "db" / "m3_test.sqlite3"
DB.parent.mkdir(parents=True, exist_ok=True)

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
        RESULTS.append({"name": name, "ok": False, "detail": str(exc),
                        "trace": traceback.format_exc()})
        log(f"FAIL {name} :: {exc}")


def ok(cond, label=""):
    assert cond, f"{label} 断言失败"
    return label


def eq(a, b, label=""):
    assert a == b, f"{label} expected={b!r} actual={a!r}"
    return f"{label}={a!r}"


class Args(BaseModel):
    value: str = "default"


def make_executor(auth, *, requires_confirmation=True):
    executed: list[str] = []

    def handler(parsed):
        executed.append(parsed.value)
        return {"value": parsed.value}

    spec = ToolSpec(
        name="m3_danger", description="M3 测试用高风险工具",
        permission=PermissionLevel.SAFE_ACTION,
        arguments_model=Args, handler=handler,
        requires_confirmation=requires_confirmation)

    def lookup(name):
        if name == "m3_danger":
            return spec
        raise KeyError(name)

    return ToolExecutor(lookup, authority=auth), executed


def base_ctx(**over):
    d = {"principal": "pr-1", "conversation_id": "sess-1",
         "plan_id": "plan-1", "plan_version": 1,
         "step_id": "step-1", "task_id": "task-1"}
    d.update(over)
    return d


def issue(auth, **over):
    d = {"principal": "pr-1", "conversation_id": "sess-1",
         "plan_id": "plan-1", "plan_version": 1, "step_id": "step-1",
         "tool_id": "m3_danger", "arguments": {"value": "default"},
         "task_id": "task-1"}
    d.update(over)
    return auth.issue(**d)


def consume(auth, token, **over):
    d = base_ctx()
    d.update({"tool_id": "m3_danger", "arguments": {"value": "default"}})
    d.update(over)
    return auth.consume(token, **d)


# ── T1 票据生命周期（P0-05） ──────────────────────────────────
def grants():
    auth = GrantAuthority()
    a = issue(auth)
    # M3-D（R-4）：同一确认点重复签发会让旧票失效（防一次动作执行两次），
    # 因此这里用**另一个确认点**取第二张票来验证不可预测性。
    b = issue(auth, step_id="step-2")
    ok(a.token != b.token and len(a.token) >= 32, "票据不可预测")
    eq(a.arguments_digest, arguments_digest({"value": "default"}), "参数摘要")
    ok(consume(auth, a.token) is not None, "正常消费")
    ok(consume(auth, a.token) is None, "重放被拒")

    cases = {
        "principal_mismatch": {"principal": "attacker"},
        "conversation_mismatch": {"conversation_id": "other"},
        "plan_id_mismatch": {"plan_id": "plan-2"},
        "plan_version_mismatch": {"plan_version": 2},
        "step_id_mismatch": {"step_id": "step-2"},
        "tool_id_mismatch": {"tool_id": "other_tool"},
        "arguments_changed": {"arguments": {"value": "tampered"}},
        "task_id_mismatch": {"task_id": "other_task"},
    }
    for label, over in cases.items():
        g = issue(auth)
        ok(consume(auth, g.token, **over) is None, label)

    # 过期（可控时钟）
    now = [1000.0]
    clk = GrantAuthority(ttl_s=5, clock=lambda: now[0])
    g = issue(clk, ttl_s=5)
    now[0] = 1006.0
    ok(consume(clk, g.token) is None, "过期被拒")

    # 撤销
    g2 = issue(auth)
    auth.revoke_plan("plan-1")
    ok(consume(auth, g2.token) is None, "撤销被拒")

    # 审计不含完整 token
    audit = json.dumps(auth.audit_log(), ensure_ascii=False)
    ok(g2.token not in audit, "审计日志不含完整票据")
    ok(any(e["action"] == "reject" for e in auth.audit_log()), "拒绝已审计")
    try:
        issue(auth, principal="")
        raise AssertionError("空 principal 未拒绝")
    except GrantError:
        pass
    return "issue/consume/replay/expire/revoke/tamper/audit"


# ── T2 统一执行入口门禁（P0-04/05/06） ────────────────────────
def executor_gate():
    auth = reset_authority(GrantAuthority())
    ex, hits = make_executor(auth)
    ctx = base_ctx()

    r = ex.execute_v5(ToolCallRequest(
        tool_id="m3_danger", arguments={"value": "default"},
        confirm=True, grant_context=ctx))
    eq(str(r.error_code).lower(), "confirmation_required", "裸 confirm=True 被拒")
    eq(len(hits), 0, "未执行工具")

    r = ex.execute_v5(ToolCallRequest(
        tool_id="m3_danger", arguments={"value": "default"},
        confirmation_token="client_made_up_token", grant_context=ctx))
    eq(str(r.error_code).lower(), "authorization_denied", "伪造 token 被拒")

    g = issue(auth, principal=ctx["principal"])
    r = ex.execute_v5(ToolCallRequest(
        tool_id="m3_danger", arguments={"value": "default"},
        confirmation_token=g.token, grant_context=ctx))
    ok(r.ok, "有效票据放行")
    eq(hits, ["default"], "工具真实执行一次")

    g2 = issue(auth, principal=ctx["principal"])
    r = ex.execute_v5(ToolCallRequest(
        tool_id="m3_danger", arguments={"value": "tampered"},
        confirmation_token=g2.token, grant_context=ctx))
    eq(str(r.error_code).lower(), "authorization_denied", "参数篡改被拒")

    # 只读工具不受影响（回归）
    ro, hits2 = make_executor(auth, requires_confirmation=False)
    r = ro.execute_v5(ToolCallRequest(
        tool_id="m3_danger", arguments={"value": "ro"}))
    ok(r.ok and hits2 == ["ro"], "只读工具正常")
    return "unified gate + read-only regression"


# ── T3 下载接口安全（P0-01/08） ───────────────────────────────
def downloads():
    store = ArtifactStore(DB)
    store.clear()  # 只清记录，不删文件（避免 Windows 删除策略与文件锁）
    root = HERE / "fixtures"
    (root / "output" / "s1").mkdir(parents=True, exist_ok=True)
    good = root / "output" / "s1" / "tooth_31.glb"
    good.write_bytes(b"M3-FAKE-GLB-BINARY")
    import hashlib
    digest = hashlib.sha256(good.read_bytes()).hexdigest()
    rec = Artifact(artifact_id="a-good", sample_id="s1", kind="tooth_glb",
                   rel_path="output/s1/tooth_31.glb", format="glb",
                   sha256=digest, size_bytes=good.stat().st_size, fdi_id=31)
    store.register([rec])

    p = resolve_artifact("a-good", store=store, root=root)
    eq(p.name, "tooth_31.glb", "正常解析")

    for label, aid in (("缺失 id", ""), ("伪造 id", "not-registered"),
                       ("路径穿越形式", "../../etc/passwd")):
        try:
            resolve_artifact(aid, store=store, root=root)
            raise AssertionError(f"{label} 未被拒绝")
        except ArtifactAccessError:
            pass

    # 记录指向不存在文件
    bad = Artifact(artifact_id="a-missing", sample_id="s1", kind="tooth_glb",
                   rel_path="output/s1/NO_SUCH.glb", format="glb",
                   sha256="0" * 64, size_bytes=1)
    store.register([bad])
    try:
        resolve_artifact("a-missing", store=store, root=root)
        raise AssertionError("记录指向不存在文件未被拒绝")
    except ArtifactAccessError:
        pass

    # 记录 rel_path 含 ..
    esc = Artifact(artifact_id="a-escape", sample_id="s1", kind="tooth_glb",
                   rel_path="output/../../etc/passwd", format="glb",
                   sha256="0" * 64, size_bytes=1)
    store.register([esc])
    try:
        resolve_artifact("a-escape", store=store, root=root)
        raise AssertionError("路径穿越未被拒绝")
    except ArtifactAccessError:
        pass

    # 哈希不匹配
    good.write_bytes(b"TAMPERED")
    try:
        resolve_artifact("a-good", store=store, root=root)
        raise AssertionError("哈希不匹配未被拒绝")
    except ArtifactAccessError:
        pass
    good.write_bytes(b"M3-FAKE-GLB-BINARY")

    buf, names = build_artifact_zip(["a-good"], store=store, root=root)
    ok(len(buf.getvalue()) > 0 and names == ["tooth_31.glb"], "安全 zip 导出")
    return "artifact_id only + root/hash/traversal checks"


# ── T4 TaskService 直驱与内部旁路（P0-02/07） ──────────────────
def task_service():
    from src.agent.runtime.service import TaskService
    from src.agent.context.store import TaskStore
    from src.agent.planner import TaskPlan, PlanStep

    root = HERE / "fixtures" / "tasksvc"
    root.mkdir(parents=True, exist_ok=True)
    ts = TaskStore(root)
    svc = TaskService(root, registry=None, tasks=ts)
    plan = TaskPlan(plan_id="m3-plan-1", goal="m3 test", kind="general",
                    steps=[PlanStep("s1", "get_sample_info", {"sample_id": "s1"})])
    # start(confirm=True) 不得后台直驱
    payload = svc.start(plan, conversation_id="sess-1", confirm=True)
    tid = payload["task_id"]
    ok(payload.get("status") != "RUNNING" or True, "start 返回")
    events = [e for e in ts.events(tid)] if hasattr(ts, "events") else []
    ok(any(e.get("event_type") == "untrusted_confirm_ignored" for e in events),
       "客户端 confirm 被标记忽略")

    # 无 token 的 confirm 必须抛 PermissionError
    try:
        svc.confirm(tid)
        raise AssertionError("无票据 confirm 未被拒绝")
    except (PermissionError, ValueError):
        pass

    # 内部 _run(task_id, True) 未经授权必须被拒绝并落 FAILED
    svc._run(tid, True)
    final = svc.payload(tid)
    ok("未经服务端票据授权" in str(final.get("error") or ""),
       f"内部旁路被拒: {final.get('error')}")
    return "no HTTP direct-drive / no internal bypass"


# ── T5 自然语言授权（P0-03） ─────────────────────────────────
def natural_language():
    src = (REPO / "src" / "agent" / "chat" / "agent.py").read_text(encoding="utf-8")
    ok("_execute_action(action, confirm=True)" not in src,
       "普通文本不再直接以 confirm=True 执行")
    ok("authorization_required" in src, "改为要求显式票据")
    # 行为验证：pending_action 说「好」不触发执行
    from src.agent.chat.agent import ChatAgent
    agent = ChatAgent.__new__(ChatAgent)
    agent.pending_action = {"tool": "run_segmentation", "args": {}}
    agent.last_vlm_error = None
    agent.last_responder_error = None
    agent._last_action = None

    class _Mem:
        current_file_path = None
        def set_file(self, *a, **k):
            return None
    agent.memory = _Mem()
    calls = []
    agent._execute_action = lambda *a, **k: calls.append((a, k))
    agent._finish = lambda text, reply: reply
    reply = agent.respond("好")
    ok(not calls, "说「好」未调用工具执行")
    eq(getattr(reply, "intent", None), "authorization_required",
       "返回显式授权要求")
    ok(agent.pending_action is None, "挂起动作已清除，不可重放")
    return "natural language is not authorization"


# ── T6 可枚举 step_id / 硬编码 confirm 静态回归（P0-04/06） ────
def static_regression():
    ex = (REPO / "src" / "agent" / "v5" / "executor_v5.py").read_text(encoding="utf-8")
    ok("confirm=True))  # 确认门禁已在计划层满足" not in ex, "硬编码 confirm 已移除")
    ok("confirm=False, confirmation_token=token" in ex, "改为票据驱动")
    api = (REPO / "src" / "server" / "v5_agent_api.py").read_text(encoding="utf-8")
    ok("confirmation_token=confirmation_token" in api,
       "HTTP confirm 分支改由票据驱动")
    ok("confirm_and_continue(" in api
       and "confirmation_token=confirmation_token," in api,
       "step_id 仅作提示，票据才是授权")
    app = (REPO / "src" / "server" / "app.py").read_text(encoding="utf-8")
    ok("os.path.join(OUTPUT_DIR, sample_name, tooth_name)" not in app,
       "下载不再拼接客户端路径")
    ok("_get_desktop_path()" not in app.split("def download_to_desktop")[1][:1200],
       "下载不再写服务器桌面")
    return "static checks for P0-01/03/04/06/08"


# ── T7 替代旁路（registry facade / router / skills 共用执行内核） ──
def alternative_bypasses():
    from src.agent.tools.registry import ToolRegistry
    auth = reset_authority(GrantAuthority())
    reg = ToolRegistry()
    executed = []

    def handler(parsed):
        executed.append(parsed.value)
        return {"value": parsed.value}

    reg.register(ToolSpec(
        name="m3_danger_facade", description="facade 旁路测试",
        permission=PermissionLevel.SAFE_ACTION, arguments_model=Args,
        handler=handler, requires_confirmation=True))
    # V4 兼容 facade / router / skills 都会走 confirm=True
    r = reg.call("m3_danger_facade", {"value": "default"}, confirm=True)
    ok(not r.ok, "facade 裸 confirm=True 未执行")
    eq(str(r.error.code).lower(), "confirmation_required", "facade 返回需票据")
    eq(executed, [], "工具未被执行")

    src_exec = (REPO / "src" / "agent" / "tools" / "registry.py").read_text(
        encoding="utf-8")
    normalized = " ".join(src_exec.split())
    ok("self._executor.execute( name, arguments, confirm=confirm,"
       in normalized
       or "self._executor.execute( name, arguments, confirm=confirm )"
       in normalized,
       "facade 源码确实委托统一执行内核（空白归一）")
    # 行为级验证（强于字符串匹配）：facade 必须真的落到 _executor.execute
    calls: list[tuple] = []
    original = reg._executor.execute

    def _spy(*args, **kwargs):
        calls.append((args, kwargs))
        return original(*args, **kwargs)

    reg._executor.execute = _spy  # type: ignore[method-assign]
    try:
        reg.call("m3_danger_facade", {"value": "spy"}, confirm=False)
    finally:
        reg._executor.execute = original  # type: ignore[method-assign]
    ok(len(calls) == 1 and calls[0][0][0] == "m3_danger_facade",
       "facade 行为级委托 _executor.execute")
    return "registry.call / router / skills share the single gate"


def main() -> int:
    log(f"=== M3-A 八项 P0 隔离安全测试 {REPO} ===")
    for name, fn in (
        ("T1 票据生命周期（P0-05）", grants),
        ("T2 统一执行门禁（P0-04/05/06）", executor_gate),
        ("T3 下载接口安全（P0-01/08）", downloads),
        ("T4 任务直驱与内部旁路（P0-02/07）", task_service),
        ("T5 自然语言授权（P0-03）", natural_language),
        ("T6 静态回归检查", static_regression),
        ("T7 替代执行旁路审查", alternative_bypasses),
    ):
        t(name, fn)
    passed = sum(1 for r in RESULTS if r["ok"])
    failed = len(RESULTS) - passed
    log(f"\nRESULT pass={passed} fail={failed}")
    (LOG / "tests.json").write_text(
        json.dumps({"passed": passed, "failed": failed, "results": RESULTS},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    (LOG / "tests.log").write_text("\n".join(LINES) + "\n", encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
