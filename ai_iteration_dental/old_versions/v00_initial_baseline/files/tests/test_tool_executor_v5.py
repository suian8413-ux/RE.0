# -*- coding: utf-8 -*-
"""V5.0 Phase 1.2 统一工具系统测试（不跑真实分割/渲染）。

覆盖（总授权书 §1.2-E）：
  工具注册（重复/危险拒绝）、查询、Schema 校验、确认门禁、超时、
  异常封装、审计记录、ToolResult envelope 兼容、specs() 冻结契约、
  未知工具、不可用工具（UNAVAILABLE/NOT_IMPLEMENTED/DEGRADED）、
  ToolCallResult↔ToolResult 双向映射、V5 统一错误码、
  UnifiedToolService 八工具映射、TD-17/TD-19 核查断言。

运行：
    python tests/test_tool_executor_v5.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pydantic import BaseModel

from src.agent.tools.registry import (
    PermissionLevel,
    ToolExecutionError,
    ToolRegistry,
    ToolResult,
    ToolSpec,
    ToolStatus,
)
from src.agent.tools.executor import ToolExecutor
from src.agent.tools.protocol import (
    ToolCallRequest,
    ToolCallResult,
    map_error_code,
)
from src.agent.tools.unified import UnifiedToolService


class _EchoArgs(BaseModel):
    text: str


class _SleepArgs(BaseModel):
    seconds: float


class _BoomArgs(BaseModel):
    pass


def _build_registry(audit_path: Path | None = None) -> ToolRegistry:
    from src.agent.io.audit import AuditLogger

    audit = AuditLogger(audit_path) if audit_path else None
    reg = ToolRegistry(audit_logger=audit)
    reg.register(ToolSpec(
        "echo", "回显文本", PermissionLevel.READ, _EchoArgs,
        lambda a: {"text": a.text}))
    reg.register(ToolSpec(
        "slow", "慢工具", PermissionLevel.READ, _SleepArgs,
        lambda a: (time.sleep(a.seconds), {"slept": a.seconds})[1],
        timeout_s=0.2))
    reg.register(ToolSpec(
        "boom", "抛异常工具", PermissionLevel.READ, _BoomArgs,
        lambda a: (_ for _ in ()).throw(RuntimeError("boom"))))
    reg.register(ToolSpec(
        "exec_err", "带错误码失败", PermissionLevel.READ, _BoomArgs,
        lambda a: (_ for _ in ()).throw(
            ToolExecutionError("invalid_sample", "样例不存在"))))
    reg.register(ToolSpec(
        "need_confirm", "需确认", PermissionLevel.SAFE_ACTION, _EchoArgs,
        lambda a: {"confirmed": True}, requires_confirmation=True))
    reg.register(ToolSpec(
        "read_file", "读文件", PermissionLevel.READ, _EchoArgs,
        lambda a: open(a.text, encoding="utf-8").read()))
    reg.register(ToolSpec(
        "chown", "权限拒绝", PermissionLevel.READ, _EchoArgs,
        lambda a: (_ for _ in ()).throw(PermissionError("denied"))))
    reg.register(ToolSpec(
        "degraded", "降级工具", PermissionLevel.READ, _EchoArgs,
        lambda a: {"ok": True}, status=ToolStatus.DEGRADED,
        status_reason="测试降级"))
    reg.register(ToolSpec(
        "unavailable", "不可用工具", PermissionLevel.READ, _EchoArgs,
        lambda a: {"ok": True}, status=ToolStatus.UNAVAILABLE,
        status_reason="模型文件缺失"))
    reg.register(ToolSpec(
        "not_impl", "未实现", PermissionLevel.READ, _EchoArgs,
        lambda a: {"ok": True}, status=ToolStatus.NOT_IMPLEMENTED))
    return reg


# ---------------------------------------------------------------------------
# 注册 / 查询 / 权限
# ---------------------------------------------------------------------------


def test_register_and_query():
    reg = _build_registry()
    assert "echo" in reg.names()
    spec = reg.get("echo")
    assert spec.name == "echo"
    assert spec.version == "1.0.0"  # V5 默认版本字段


def test_duplicate_rejected():
    reg = _build_registry()
    try:
        reg.register(ToolSpec("echo", "重复", PermissionLevel.READ,
                              _EchoArgs, lambda a: None))
        raise AssertionError("重复注册未拒绝")
    except ValueError:
        pass


def test_dangerous_rejected():
    reg = _build_registry()
    try:
        reg.register(ToolSpec("danger", "危险", PermissionLevel.DANGEROUS,
                              _EchoArgs, lambda a: None))
        raise AssertionError("危险工具未拒绝")
    except ValueError:
        pass


def test_unknown_tool_clean_error():
    reg = _build_registry()
    result = reg.call("no_such_tool", {})
    assert not result.ok, result
    assert result.error.code == "unknown_tool"
    assert map_error_code("unknown_tool") == "TOOL_NOT_FOUND"


# ---------------------------------------------------------------------------
# Schema / 确认 / 能力状态
# ---------------------------------------------------------------------------


def test_invalid_arguments_rejected():
    reg = _build_registry()
    result = reg.call("echo", {"wrong_field": 1})
    assert not result.ok, result
    assert result.error.code == "invalid_arguments"
    assert map_error_code("invalid_arguments") == "INVALID_ARGUMENT"


def test_confirmation_required():
    """M3-A P0-02 之后的确认门禁：裸 confirm 不再构成授权。

    本用例原先断言「confirm=True 即可放行高风险工具」，那正是 P0-02
    要修掉的旁路。现在的要求更高：必须出示服务端签发并绑定参数的一次性
    票据，且票据被消费后不可重放。
    """
    from src.agent.v5.authorization import get_authority

    reg = _build_registry()
    result = reg.call("need_confirm", {"text": "x"})
    assert not result.ok, result
    assert result.error.code == "confirmation_required"

    # 裸 confirm 布尔仍然被拒（这正是 P0-02 的修复点）
    bare = reg.call("need_confirm", {"text": "x"}, confirm=True)
    assert not bare.ok, bare
    assert bare.error.code == "confirmation_required", bare.error

    # 服务端签票后放行
    authority = get_authority()
    gctx = {"principal": "u_test", "conversation_id": "c_test",
            "plan_id": "p_test", "plan_version": 1, "step_id": "s_test",
            "task_id": "t_test"}
    token = authority.issue(
        principal="u_test", conversation_id="c_test", plan_id="p_test",
        plan_version=1, step_id="s_test", tool_id="need_confirm",
        arguments={"text": "x"}, task_id="t_test").token
    ok = reg.call("need_confirm", {"text": "x"}, confirm=True,
                  confirmation_token=token, grant_context=gctx)
    assert ok.ok, ok.error

    # 票据一次性：同一张票不能再用第二次
    replay = reg.call("need_confirm", {"text": "x"}, confirm=True,
                      confirmation_token=token, grant_context=gctx)
    assert not replay.ok, replay
    assert replay.error.code == "authorization_denied", replay.error

    # 参数被换掉则拒（票据绑定参数摘要）
    other_token = authority.issue(
        principal="u_test", conversation_id="c_test", plan_id="p_test",
        plan_version=1, step_id="s_test", tool_id="need_confirm",
        arguments={"text": "x"}, task_id="t_test").token
    tampered = reg.call("need_confirm", {"text": "y"}, confirm=True,
                        confirmation_token=other_token, grant_context=gctx)
    assert not tampered.ok, tampered
    assert tampered.error.code == "authorization_denied", tampered.error


def test_unavailable_tool_not_executed():
    reg = _build_registry()
    result = reg.call("unavailable", {"text": "x"})
    assert not result.ok, result
    assert result.error.code == "unavailable"
    assert "模型文件缺失" in result.error.message


def test_not_implemented_tool_not_executed():
    reg = _build_registry()
    result = reg.call("not_impl", {"text": "x"})
    assert not result.ok, result
    assert result.error.code == "not_implemented"


def test_degraded_tool_executes_with_warning_v5():
    reg = _build_registry()
    svc = UnifiedToolService(reg)
    out = svc.call(ToolCallRequest(tool_id="degraded",
                                   arguments={"text": "x"}))
    assert out.ok, out
    assert any(w.startswith("TOOL_DEGRADED") for w in out.warnings), out.warnings


# ---------------------------------------------------------------------------
# 超时 / 异常封装
# ---------------------------------------------------------------------------


def test_timeout():
    reg = _build_registry()
    result = reg.call("slow", {"seconds": 1.0})
    assert not result.ok, result
    assert result.error.code == "timeout"
    assert map_error_code("timeout") == "TOOL_TIMEOUT"


def test_generic_exception_wrapped():
    reg = _build_registry()
    result = reg.call("boom", {})
    assert not result.ok, result
    assert result.error.code == "tool_error"
    assert "boom" in result.error.message
    assert map_error_code("tool_error") == "TOOL_EXECUTION_FAILED"


def test_execution_error_code_preserved():
    reg = _build_registry()
    result = reg.call("exec_err", {})
    assert not result.ok, result
    assert result.error.code == "invalid_sample"
    assert map_error_code("invalid_sample") == "invalid_sample"  # 未知码原样保留


def test_file_not_found_wrapped():
    reg = _build_registry()
    result = reg.call("read_file", {"text": "Z:/no/such/file.txt"})
    assert not result.ok, result
    assert result.error.code == "not_found"


def test_permission_error_wrapped():
    reg = _build_registry()
    result = reg.call("chown", {"text": "anything"})
    assert not result.ok, result
    assert result.error.code == "permission_denied"
    assert map_error_code("permission_denied") == "PERMISSION_DENIED"


# ---------------------------------------------------------------------------
# 审计 / envelope / specs 冻结
# ---------------------------------------------------------------------------


def test_audit_written():
    with tempfile.TemporaryDirectory() as td:
        reg = _build_registry(Path(td))  # AuditLogger 接收 output_root
        reg.call("echo", {"text": "hi"})
        audit_file = Path(td) / "_agent" / "audit.jsonl"
        lines = [json.loads(l) for l in
                 audit_file.read_text(encoding="utf-8").splitlines() if l]
        assert lines, "审计未写入"
        rec = lines[-1]
        assert rec["tool"] == "echo"
        assert rec["ok"] is True
        assert rec["audit_id"]


def test_envelope_fields():
    reg = _build_registry()
    result = reg.call("echo", {"text": "hi"})
    assert isinstance(result, ToolResult)
    for field in ("ok", "tool", "data", "warnings", "error", "audit_id"):
        assert hasattr(result, field), field
    assert result.audit_id
    assert result.data == {"text": "hi"}


def test_specs_keys_unchanged():
    legacy_keys = {"name", "description", "permission",
                   "requires_confirmation", "arguments_schema", "tags"}
    reg = _build_registry()
    for spec in reg.specs():
        assert set(spec.keys()) == legacy_keys, \
            f"specs() 字段集合变化：{spec['name']}"


def test_capability_report_is_separate():
    reg = _build_registry()
    report = {c["tool_id"]: c for c in reg.capability_report()}
    assert report["unavailable"]["status"] == "UNAVAILABLE"
    assert report["degraded"]["status_reason"] == "测试降级"
    assert report["echo"]["status"] == "AVAILABLE"
    for spec in reg.specs():  # capability 字段不得泄漏进冻结 specs()
        assert "status" not in spec


# ---------------------------------------------------------------------------
# 协议映射
# ---------------------------------------------------------------------------


def test_protocol_roundtrip_mapping():
    reg = _build_registry()
    bad = reg.call("boom", {})
    v5 = ToolCallResult.from_tool_result(bad, task_id="t1", caller="test")
    assert not v5.ok
    assert v5.tool_id == "boom"
    assert v5.error_code == "TOOL_EXECUTION_FAILED"
    assert v5.task_id == "t1"
    back = v5.to_tool_result()
    assert isinstance(back, ToolResult)
    assert not back.ok
    assert back.error.code == "TOOL_EXECUTION_FAILED"
    assert back.audit_id == bad.audit_id


def test_executor_v5_ok_path():
    reg = _build_registry()
    executor = ToolExecutor(reg.get, None)
    out = executor.execute_v5(ToolCallRequest(
        tool_id="echo", arguments={"text": "v5"}, task_id="t2",
        caller="unit"))
    assert out.ok, out
    assert out.data == {"text": "v5"}
    assert out.duration_ms is not None
    assert out.status == "AVAILABLE"


# ---------------------------------------------------------------------------
# UnifiedToolService
# ---------------------------------------------------------------------------


def test_unified_tool_ids():
    svc = UnifiedToolService(_build_registry())
    ids = svc.tool_ids()
    for expected in ("capability.list", "model.inspect", "jaw.classify",
                     "segmentation.run", "segmentation.qc",
                     "model.export", "artifact.inspect", "project.search"):
        assert expected in ids, expected


def test_unified_unknown_tool_passthrough():
    svc = UnifiedToolService(_build_registry())
    out = svc.call(ToolCallRequest(tool_id="nope", arguments={}))
    assert not out.ok, out
    assert out.error_code == "TOOL_NOT_FOUND"


def test_unified_alias_routes_to_real_validation():
    # 合成注册表补一个带真实 Schema 的 detect_jaw：
    # 传参缺 input_path → 预期 invalid_arguments，证明别名路由到
    # 底层工具并完成真实校验；同时校验结果 tool_id 保持 V5 别名。
    reg = _build_registry()
    reg.register(ToolSpec(
        "detect_jaw", "颌位分类", PermissionLevel.READ, _EchoArgs,
        lambda a: {"jaw": "lower"}))
    svc = UnifiedToolService(reg)
    out = svc.call(ToolCallRequest(tool_id="jaw.classify",
                                   arguments={"wrong": 1}))
    assert not out.ok, out
    assert out.error_code == "INVALID_ARGUMENT", out.error_code
    assert out.tool_id == "jaw.classify", out.tool_id  # 保持 V5 标识
    ok = svc.call(ToolCallRequest(tool_id="jaw.classify",
                                  arguments={"text": "x"}))
    assert ok.ok, ok
    assert ok.data == {"jaw": "lower"}


def test_unified_capability_list():
    reg = _build_registry()
    svc = UnifiedToolService(reg)
    out = svc.call(ToolCallRequest(tool_id="capability.list", arguments={}))
    assert out.ok, out
    assert out.data["total"] == len(reg.names())
    filtered = svc.call(ToolCallRequest(tool_id="capability.list",
                                        arguments={"status": "UNAVAILABLE"}))
    assert filtered.ok
    caps = filtered.data["capabilities"]
    assert caps and all(c["status"] == "UNAVAILABLE" for c in caps)


# ---------------------------------------------------------------------------
# TD-17 / TD-19 核查
# ---------------------------------------------------------------------------


def test_td19_tool_count_is_14():
    from src.agent.tools.project_tools import ProjectToolbox
    with tempfile.TemporaryDirectory() as td:
        tb = ProjectToolbox(root_dir=td)
        assert len(tb.registry.names()) == 14, \
            f"工具注册数变化：{sorted(tb.registry.names())}"


def test_td17_backend_whitelist_unified():
    from src.agent.backends.segmentation import ALLOWED_EXTENSIONS
    assert ALLOWED_EXTENSIONS == {".obj", ".stl", ".ply"}


def test_td17_all_entrypoints_three_formats():
    from src.agent.context.upload import _ALLOWED
    from src.agent.tools.project_tools import _ALLOWED_INPUT_SUFFIXES
    from src.agent.skills.jaw_classification import _ALLOWED_SUFFIXES as _jaw
    from src.agent.skills.segmentation_workflow import _ALLOWED_SUFFIXES as _seg
    expected = {".obj", ".stl", ".ply"}
    assert _ALLOWED == expected
    assert _ALLOWED_INPUT_SUFFIXES == expected
    assert _jaw == expected
    assert _seg == expected


# ---------------------------------------------------------------------------
# 项目标准测试入口
# ---------------------------------------------------------------------------


def main():
    tests = [(name, fn) for name, fn in sorted(globals().items())
             if name.startswith("test_") and callable(fn)]
    failed = 0
    print(f"V5 Phase 1.2 工具系统测试：{len(tests)} 项")
    for name, test in tests:
        try:
            test()
            print(f"  PASS  {name}")
        except AssertionError as exc:
            failed += 1
            print(f"  FAIL  {name}: {exc}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"  ERROR {name}: {type(exc).__name__}: {exc}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
