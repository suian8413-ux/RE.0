<<<<<<< HEAD
# -*- coding: utf-8 -*-
"""V5.0 Phase 2 Agent 核心测试（模拟数据 + 隔离临时目录，不跑真实分割）。

覆盖总授权书 §Phase 2 验收 12 场景：
  1 普通聊天            2 "你是谁"身份问答     3 项目知识查询
  4 能力查询            5 上传文件上下文识别   6 简单单工具任务
  7 多步骤计划          8 任务执行与结果反馈   9 失败后重新规划
  10 用户修改目标后计划调整（版本递增、成功步骤保留）
  11 用户确认节点       12 任务历史与产物关联
另：意图澄清、不编造（未知能力如实 NOT_IMPLEMENTED）。

运行：
    python tests/test_v5_agent_core.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.agent.v5.agent_core import V5Agent
from src.agent.v5.context import WorkspaceContext
from src.agent.v5.intent import (
    CAPABILITY, CLARIFICATION, EXPORT, IDENTITY, QC, SEGMENTATION,
    classify,
)

# ---------------------------------------------------------------------------
# 隔离测试环境：临时 root + 合成病例 output/00OMSZGW_test
# ---------------------------------------------------------------------------


def _make_root(td: str) -> Path:
    root = Path(td)
    sample = root / "output" / "00OMSZGW_test"
    (sample / "agent").mkdir(parents=True, exist_ok=True)
    (sample / "manifest.json").write_text(json.dumps(
        {"jaw": "lower", "mode": "cut", "teeth": [11, 21, 31]}),
        encoding="utf-8")
    for t in (11, 21, 31):
        (sample / f"tooth_{t}.stl").write_bytes(b"solid test\nendsolid test\n")
    (root / "docs").mkdir(exist_ok=True)
    (root / "docs" / "guide.md").write_text(
        "# 使用指南\nFDI 牙位说明：11 为右上中切牙。\n", encoding="utf-8")
    return root


def _make_agent(root: Path, segmentation_data: dict | None = None,
                qc_data: dict | None = None, fail_tools: set | None = None,
                unavailable: set | None = None):
    """构建带合成工具的 V5Agent（模拟工具返回，不跑真实分割）。"""
    from pydantic import BaseModel
    from src.agent.tools.registry import (
        PermissionLevel, ToolRegistry, ToolSpec, ToolStatus)

    class _SampleArgs(BaseModel):
        sample_id: str

    class _PathArgs(BaseModel):
        input_path: str
        jaw: str = "auto"
        mode: str = "auto"
        output_dir: str | None = None
        overwrite: bool = False

    class _QueryArgs(BaseModel):
        query: str
        limit: int = 5

    class _CollectArgs(BaseModel):
        sample_id: str
        input_path: str | None = None

    fail_tools = fail_tools or set()
    unavailable = unavailable or set()

    def seg_handler(args):
        if "run_segmentation" in fail_tools:
            raise RuntimeError("模拟分割失败")
        data = segmentation_data or {
            "status": "success", "output_dir": args.output_dir,
            "teeth": [11, 21, 31], "tooth_count": 3}
        return dict(data)

    def collect_handler(args):
        """M3-C 分割链第二步：登记产物 + 生成视口 manifest。"""
        if "collect_imaging_result" in fail_tools:
            raise RuntimeError("模拟产物登记失败")
        return {
            "sample_id": args.sample_id,
            "status": "success",
            "sample_kind": "synthetic",
            "jaw": "lower",
            "mode": "auto",
            "artifact_count": 3,
            "artifacts": [
                {"artifact_id": f"art{i}", "kind": "tooth_stl", "fdi_id": fdi,
                 "format": "stl", "size_bytes": 128,
                 "sha256": "0" * 64,
                 "rel_path": f"output/{args.sample_id}/tooth_{fdi}.stl"}
                for i, fdi in enumerate([11, 21, 31])
            ],
            "qc": {"overall": "PASS"},
            "viewport_manifest": {"sample_id": args.sample_id,
                                  "object_count": 3},
            "warnings": [],
        }

    def qc_handler(args):
        if "run_quality_control" in fail_tools:
            raise RuntimeError("模拟 QC 失败")
        return dict(qc_data or {"overall": "PASS", "failures": []})

    reg = ToolRegistry()
    reg.register(ToolSpec(
        "get_sample_info", "病例信息", PermissionLevel.READ, _SampleArgs,
        lambda a: {"sample_id": a.sample_id, "manifest": {"jaw": "lower"},
                   "tooth_count": 3, "sample_dir": str(root / "output" / a.sample_id),
                   "has_metrics": True, "has_renders": False}))
    reg.register(ToolSpec(
        "detect_jaw", "颌位判断", PermissionLevel.READ, _PathArgs,
        lambda a: {"jaw": "lower", "confidence": 0.97}))
    reg.register(ToolSpec(
        "run_segmentation", "分割", PermissionLevel.SAFE_ACTION, _PathArgs,
        seg_handler, requires_confirmation=True))
    reg.register(ToolSpec(
        "run_quality_control", "QC", PermissionLevel.READ, _SampleArgs,
        qc_handler))
    reg.register(ToolSpec(
        "collect_imaging_result", "登记分割产物", PermissionLevel.SAFE_ACTION,
        _CollectArgs, collect_handler, requires_confirmation=True))
    reg.register(ToolSpec(
        "export_report", "导出", PermissionLevel.SAFE_ACTION, _SampleArgs,
        lambda a: {"zip_path": str(root / "output" / (a.sample_id + ".zip")),
                   "status": "success"}))
    reg.register(ToolSpec(
        "search_docs", "文档检索", PermissionLevel.READ, _QueryArgs,
        lambda a: {"hits": [{"path": "docs/guide.md",
                             "heading": "使用指南",
                             "snippet": "FDI 牙位说明：11 为右上中切牙。"}]}))
    for tool in unavailable:
        spec = reg.get(tool)
        spec.status = ToolStatus.UNAVAILABLE
        spec.status_reason = "模拟环境不可用"
    return V5Agent(str(root), registry=reg)


def _confirm_all(agent, ctx, out, max_rounds: int = 5):
    """持服务端签发的票据逐次确认，直到计划不再等待确认。

    M3-A 之后裸 step_id 不是授权：必须出示 handle() 返回的
    confirmation_token，否则会被正确拒绝（authorization_denied）。
    M3-C 起分割链是 segment → collect → qc，含两次独立确认。
    """
    for _ in range(max_rounds):
        if out.get("type") != "waiting_confirmation":
            return out
        token = ((out.get("data") or {}).get("confirmation") or {}).get(
            "confirmation_token")
        assert token, f"等待确认但未签发票据：{out}"
        out = agent.confirm_and_continue(ctx, confirmation_token=token)
    return out


# ---------------------------------------------------------------------------
# 1 / 2：普通聊天与身份问答
# ---------------------------------------------------------------------------


def test_chitchat_and_identity():
    with tempfile.TemporaryDirectory() as td:
        agent = _make_agent(_make_root(td))
        ctx = WorkspaceContext("c1", td)
        out = agent.handle("你好", ctx)
        assert out["type"] == "chitchat", out
        out = agent.handle("你是谁？你能做什么？", ctx)
        assert out["type"] == "identity", out
        assert "RE.0" in out["text"], out["text"]  # 正常回答身份，不报错


# ---------------------------------------------------------------------------
# 3 / 4：知识查询与能力查询
# ---------------------------------------------------------------------------


def test_knowledge_and_capability_query():
    with tempfile.TemporaryDirectory() as td:
        agent = _make_agent(_make_root(td))
        ctx = WorkspaceContext("c1", td)
        out = agent.handle("FDI 牙位是什么意思？", ctx)
        assert out["type"] == "knowledge", out
        assert "FDI" in json.dumps(out["data"], ensure_ascii=False)
        out = agent.handle("你有哪些工具和能力？", ctx)
        assert out["type"] == "capability", out
        caps = out["data"]["capabilities"]
        assert caps and all("status" in c for c in caps)


# ---------------------------------------------------------------------------
# 5：上传文件上下文识别（Context Manager）
# ---------------------------------------------------------------------------


def test_upload_file_context_recognition():
    with tempfile.TemporaryDirectory() as td:
        root = _make_root(td)
        agent = _make_agent(root)
        ctx = WorkspaceContext("c1", td)
        fake_file = root / "docs" / "input.obj"
        fake_file.write_bytes(b"solid\nendsolid\n")
        ctx.attach_file(str(fake_file))
        assert ctx.latest_file().endswith("input.obj")
        # 上下文中的文件被用于任务（不要求用户重复给路径）
        intent = classify("帮我判断这个是上颌还是下颌", root, [str(fake_file)])
        assert intent.kind == "jaw_classify" and intent.input_path, intent
        # 不同会话隔离
        ctx2 = WorkspaceContext("c2", td)
        assert ctx2.latest_file() is None


# ---------------------------------------------------------------------------
# 6：简单单工具任务（QC）
# ---------------------------------------------------------------------------


def test_single_tool_task_qc():
    with tempfile.TemporaryDirectory() as td:
        agent = _make_agent(_make_root(td))
        ctx = WorkspaceContext("c1", td)
        out = agent.handle("检查 00OMSZGW_test 的分割质量", ctx)
        assert out["type"] == "task_result", out
        report = out["data"]["report"]
        assert report["status"] == "completed", report
        tools_used = [s["tool_id"] for s in report["steps"]]
        assert "run_quality_control" in tools_used, tools_used


# ---------------------------------------------------------------------------
# 7 / 8 / 11：多步骤计划 + 执行反馈 + 确认节点
# ---------------------------------------------------------------------------


def test_multi_step_plan_with_confirmation():
    with tempfile.TemporaryDirectory() as td:
        agent = _make_agent(_make_root(td))
        ctx = WorkspaceContext("c1", td)
        fake = Path(td) / "in.obj"
        fake.write_bytes(b"solid\nendsolid\n")
        out = agent.handle(f"分割 {fake}", ctx)
        # run_segmentation 需确认 → 暂停等待用户
        assert out["type"] == "waiting_confirmation", out
        plan = out["data"]["plan"]
        actions = [s["action"] for s in plan["steps"]]
        assert "run_segmentation" in actions and "run_quality_control" in actions
        seg = next(s for s in plan["steps"]
                   if s["action"] == "run_segmentation")
        assert seg["status"] == "needs_confirmation"
        # 11：用户确认后继续（分割与产物登记各需一次确认，均需持票）
        out = _confirm_all(agent, ctx, out)
        assert out["type"] == "task_result", out
        report = out["data"]["report"]
        assert report["status"] == "completed", report
        statuses = {s["step_id"]: s["status"] for s in report["steps"]}
        assert statuses["segment"] == "succeeded"
        assert statuses["collect"] == "succeeded"
        assert statuses["qc"] == "succeeded"


# ---------------------------------------------------------------------------
# 9：失败后重新规划（不谎报成功 + 剔除不可用步骤）
# ---------------------------------------------------------------------------


def test_failure_replan_and_honest_reporting():
    with tempfile.TemporaryDirectory() as td:
        # 场景 A：工具失败 → 如实报告失败，replan_hint 出现
        agent = _make_agent(_make_root(td), fail_tools={"run_quality_control"})
        ctx = WorkspaceContext("c1", td)
        out = agent.handle("检查 00OMSZGW_test 的质量", ctx)
        assert out["type"] == "task_result" and out["data"]["report"]["status"] == "failed"
        assert "QC 未通过" in out["text"] or "失败" in out["text"]

        # 场景 B：能力不可用 → 规划拒绝并说明限制（不编造）
        agent2 = _make_agent(_make_root(td), unavailable={"run_segmentation"})
        ctx2 = WorkspaceContext("c2", td)
        fake = Path(td) / "in2.obj"
        fake.write_bytes(b"solid\nendsolid\n")
        out = agent2.handle(f"分割 {fake}", ctx2)
        assert out["type"] == "plan_rejected", out
        assert "不可用" in out["text"]

        # 场景 C：分割结果无牙 → 评估失败，不谎报成功
        agent3 = _make_agent(_make_root(td),
                             segmentation_data={"status": "success",
                                                "teeth": [], "tooth_count": 0})
        ctx3 = WorkspaceContext("c3", td)
        out = agent3.handle(f"分割 {fake}", ctx3)
        out = _confirm_all(agent3, ctx3, out)
        assert out["data"]["report"]["status"] == "failed"
        assert "未检出牙齿" in out["text"]


# ---------------------------------------------------------------------------
# 10：用户修改目标 → 计划版本递增 + 成功步骤保留
# ---------------------------------------------------------------------------


def test_goal_change_preserves_succeeded_steps():
    with tempfile.TemporaryDirectory() as td:
        agent = _make_agent(_make_root(td))
        ctx = WorkspaceContext("c1", td)
        out = agent.handle("检查 00OMSZGW_test 的质量", ctx)
        assert out["data"]["report"]["status"] == "completed"
        v1 = out["data"]["plan"]
        assert v1["plan_version"] == 1
        # 用户改目标（同一病例追加导出）→ replan 保留已成功 inspect 步骤
        out = agent.replan_and_execute(ctx, new_goal="检查后顺便导出报告")
        plan = out["data"]["plan"]
        assert plan["plan_version"] == 2, plan["plan_version"]
        assert out["data"].get("replanned") is True
        # v1 的历史留存于 context
        assert ctx.plan_history and ctx.plan_history[0]["plan_version"] == 1
        # 已成功步骤未被重复执行（skipped_exec 标记）
        reused = [s for s in out["data"]["report"]["steps"]
                  if s.get("skipped_exec")]
        assert reused, "成功步骤未被保留"


# ---------------------------------------------------------------------------
# 12：任务历史与产物关联（Context Manager 侧）
# ---------------------------------------------------------------------------


def test_task_history_and_artifact_association():
    with tempfile.TemporaryDirectory() as td:
        agent = _make_agent(_make_root(td))
        ctx = WorkspaceContext("c1", td)
        out = agent.handle(f"分割 {Path(td) / 'in.obj'}", ctx)
        out = _confirm_all(agent, ctx, out)
        assert out["type"] == "task_result", out
        # 产物登记进上下文并与计划关联
        assert ctx.artifacts, "产物未登记"
        assert ctx.current_plan["plan_id"]
        assert ctx.results and all(r["ok"] for r in ctx.results)
        joined = json.dumps(ctx.current_plan, ensure_ascii=False)
        assert str(Path(td)) not in ("", "None")


# ---------------------------------------------------------------------------
# 附加：澄清与不编造
# ---------------------------------------------------------------------------


def test_clarification_and_no_fabrication():
    with tempfile.TemporaryDirectory() as td:
        agent = _make_agent(_make_root(td))
        ctx = WorkspaceContext("c1", td)
        out = agent.handle("帮我处理一下", ctx)
        assert out["type"] == "clarification", out  # 信息不足 → 澄清，不编造
        assert ctx.pending_question
        out = agent.handle("把整个城市的牙都换成金的", ctx)
        assert out["type"] in ("clarification", "plan_rejected"), out
        # 缺样本的任务 → 澄清
        out = agent.handle("导出报告", ctx)
        assert out["type"] == "clarification", out


def test_intent_classification_coverage():
    with tempfile.TemporaryDirectory() as td:
        root = _make_root(td)
        cases = [
            ("你是谁", IDENTITY),
            ("查看 00OMSZGW_test 的病例信息", "model_inspect"),
            ("判断 input.obj 是上颌还是下颌", "jaw_classify"),
            ("分割 input.obj", SEGMENTATION),
            ("检查 00OMSZGW_test 的质量", QC),
            ("把 00OMSZGW_test 的报告导出成 zip", EXPORT),
            ("你有什么能力", CAPABILITY),
        ]
        for text, expected in cases:
            intent = classify(text, root)
            assert intent.kind == expected, (text, intent.kind)


# ---------------------------------------------------------------------------
# 项目标准测试入口
# ---------------------------------------------------------------------------


def main():
    tests = [(name, fn) for name, fn in sorted(globals().items())
             if name.startswith("test_") and callable(fn)]
    failed = 0
    print(f"V5 Phase 2 Agent 核心测试：{len(tests)} 项")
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
=======
# -*- coding: utf-8 -*-
"""V5.0 Phase 2 Agent 核心测试（模拟数据 + 隔离临时目录，不跑真实分割）。

覆盖总授权书 §Phase 2 验收 12 场景：
  1 普通聊天            2 "你是谁"身份问答     3 项目知识查询
  4 能力查询            5 上传文件上下文识别   6 简单单工具任务
  7 多步骤计划          8 任务执行与结果反馈   9 失败后重新规划
  10 用户修改目标后计划调整（版本递增、成功步骤保留）
  11 用户确认节点       12 任务历史与产物关联
另：意图澄清、不编造（未知能力如实 NOT_IMPLEMENTED）。

运行：
    python tests/test_v5_agent_core.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.agent.v5.agent_core import V5Agent
from src.agent.v5.context import WorkspaceContext
from src.agent.v5.intent import (
    CAPABILITY, CLARIFICATION, EXPORT, IDENTITY, QC, SEGMENTATION,
    classify,
)

# ---------------------------------------------------------------------------
# 隔离测试环境：临时 root + 合成病例 output/00OMSZGW_test
# ---------------------------------------------------------------------------


def _make_root(td: str) -> Path:
    root = Path(td)
    sample = root / "output" / "00OMSZGW_test"
    (sample / "agent").mkdir(parents=True, exist_ok=True)
    (sample / "manifest.json").write_text(json.dumps(
        {"jaw": "lower", "mode": "cut", "teeth": [11, 21, 31]}),
        encoding="utf-8")
    for t in (11, 21, 31):
        (sample / f"tooth_{t}.stl").write_bytes(b"solid test\nendsolid test\n")
    (root / "docs").mkdir(exist_ok=True)
    (root / "docs" / "guide.md").write_text(
        "# 使用指南\nFDI 牙位说明：11 为右上中切牙。\n", encoding="utf-8")
    return root


def _make_agent(root: Path, segmentation_data: dict | None = None,
                qc_data: dict | None = None, fail_tools: set | None = None,
                unavailable: set | None = None):
    """构建带合成工具的 V5Agent（模拟工具返回，不跑真实分割）。"""
    from pydantic import BaseModel
    from src.agent.tools.registry import (
        PermissionLevel, ToolRegistry, ToolSpec, ToolStatus)

    class _SampleArgs(BaseModel):
        sample_id: str

    class _PathArgs(BaseModel):
        input_path: str
        jaw: str = "auto"
        mode: str = "auto"
        output_dir: str | None = None
        overwrite: bool = False

    class _QueryArgs(BaseModel):
        query: str
        limit: int = 5

    fail_tools = fail_tools or set()
    unavailable = unavailable or set()

    def seg_handler(args):
        if "run_segmentation" in fail_tools:
            raise RuntimeError("模拟分割失败")
        data = segmentation_data or {
            "status": "success", "output_dir": args.output_dir,
            "teeth": [11, 21, 31], "tooth_count": 3}
        return dict(data)

    def qc_handler(args):
        if "run_quality_control" in fail_tools:
            raise RuntimeError("模拟 QC 失败")
        return dict(qc_data or {"overall": "PASS", "failures": []})

    reg = ToolRegistry()
    reg.register(ToolSpec(
        "get_sample_info", "病例信息", PermissionLevel.READ, _SampleArgs,
        lambda a: {"sample_id": a.sample_id, "manifest": {"jaw": "lower"},
                   "tooth_count": 3, "sample_dir": str(root / "output" / a.sample_id),
                   "has_metrics": True, "has_renders": False}))
    reg.register(ToolSpec(
        "detect_jaw", "颌位判断", PermissionLevel.READ, _PathArgs,
        lambda a: {"jaw": "lower", "confidence": 0.97}))
    reg.register(ToolSpec(
        "run_segmentation", "分割", PermissionLevel.SAFE_ACTION, _PathArgs,
        seg_handler, requires_confirmation=True))
    reg.register(ToolSpec(
        "run_quality_control", "QC", PermissionLevel.READ, _SampleArgs,
        qc_handler))
    reg.register(ToolSpec(
        "export_report", "导出", PermissionLevel.SAFE_ACTION, _SampleArgs,
        lambda a: {"zip_path": str(root / "output" / (a.sample_id + ".zip")),
                   "status": "success"}))
    reg.register(ToolSpec(
        "search_docs", "文档检索", PermissionLevel.READ, _QueryArgs,
        lambda a: {"hits": [{"path": "docs/guide.md",
                             "heading": "使用指南",
                             "snippet": "FDI 牙位说明：11 为右上中切牙。"}]}))
    for tool in unavailable:
        spec = reg.get(tool)
        spec.status = ToolStatus.UNAVAILABLE
        spec.status_reason = "模拟环境不可用"
    return V5Agent(str(root), registry=reg)


# ---------------------------------------------------------------------------
# 1 / 2：普通聊天与身份问答
# ---------------------------------------------------------------------------


def test_chitchat_and_identity():
    with tempfile.TemporaryDirectory() as td:
        agent = _make_agent(_make_root(td))
        ctx = WorkspaceContext("c1", td)
        out = agent.handle("你好", ctx)
        assert out["type"] == "chitchat", out
        out = agent.handle("你是谁？你能做什么？", ctx)
        assert out["type"] == "identity", out
        assert "RE.0" in out["text"], out["text"]  # 正常回答身份，不报错


# ---------------------------------------------------------------------------
# 3 / 4：知识查询与能力查询
# ---------------------------------------------------------------------------


def test_knowledge_and_capability_query():
    with tempfile.TemporaryDirectory() as td:
        agent = _make_agent(_make_root(td))
        ctx = WorkspaceContext("c1", td)
        out = agent.handle("FDI 牙位是什么意思？", ctx)
        assert out["type"] == "knowledge", out
        assert "FDI" in json.dumps(out["data"], ensure_ascii=False)
        out = agent.handle("你有哪些工具和能力？", ctx)
        assert out["type"] == "capability", out
        caps = out["data"]["capabilities"]
        assert caps and all("status" in c for c in caps)


# ---------------------------------------------------------------------------
# 5：上传文件上下文识别（Context Manager）
# ---------------------------------------------------------------------------


def test_upload_file_context_recognition():
    with tempfile.TemporaryDirectory() as td:
        root = _make_root(td)
        agent = _make_agent(root)
        ctx = WorkspaceContext("c1", td)
        fake_file = root / "docs" / "input.obj"
        fake_file.write_bytes(b"solid\nendsolid\n")
        ctx.attach_file(str(fake_file))
        assert ctx.latest_file().endswith("input.obj")
        # 上下文中的文件被用于任务（不要求用户重复给路径）
        intent = classify("帮我判断这个是上颌还是下颌", root, [str(fake_file)])
        assert intent.kind == "jaw_classify" and intent.input_path, intent
        # 不同会话隔离
        ctx2 = WorkspaceContext("c2", td)
        assert ctx2.latest_file() is None


# ---------------------------------------------------------------------------
# 6：简单单工具任务（QC）
# ---------------------------------------------------------------------------


def test_single_tool_task_qc():
    with tempfile.TemporaryDirectory() as td:
        agent = _make_agent(_make_root(td))
        ctx = WorkspaceContext("c1", td)
        out = agent.handle("检查 00OMSZGW_test 的分割质量", ctx)
        assert out["type"] == "task_result", out
        report = out["data"]["report"]
        assert report["status"] == "completed", report
        tools_used = [s["tool_id"] for s in report["steps"]]
        assert "run_quality_control" in tools_used, tools_used


# ---------------------------------------------------------------------------
# 7 / 8 / 11：多步骤计划 + 执行反馈 + 确认节点
# ---------------------------------------------------------------------------


def test_multi_step_plan_with_confirmation():
    with tempfile.TemporaryDirectory() as td:
        agent = _make_agent(_make_root(td))
        ctx = WorkspaceContext("c1", td)
        fake = Path(td) / "in.obj"
        fake.write_bytes(b"solid\nendsolid\n")
        out = agent.handle(f"分割 {fake}", ctx)
        # run_segmentation 需确认 → 暂停等待用户
        assert out["type"] == "waiting_confirmation", out
        plan = out["data"]["plan"]
        actions = [s["action"] for s in plan["steps"]]
        assert "run_segmentation" in actions and "run_quality_control" in actions
        seg = next(s for s in plan["steps"]
                   if s["action"] == "run_segmentation")
        assert seg["status"] == "needs_confirmation"
        # 11：用户确认后继续（B005-R02：凭据授权）
        token = out["data"]["confirmation"]["token"]
        out = agent.confirm_and_continue(ctx, token)
        assert out["type"] == "task_result", out
        report = out["data"]["report"]
        assert report["status"] == "completed", report
        statuses = {s["step_id"]: s["status"] for s in report["steps"]}
        assert statuses["segment"] == "succeeded"
        assert statuses["qc"] == "succeeded"


# ---------------------------------------------------------------------------
# 9：失败后重新规划（不谎报成功 + 剔除不可用步骤）
# ---------------------------------------------------------------------------


def test_failure_replan_and_honest_reporting():
    with tempfile.TemporaryDirectory() as td:
        # 场景 A：工具失败 → 如实报告失败，replan_hint 出现
        agent = _make_agent(_make_root(td), fail_tools={"run_quality_control"})
        ctx = WorkspaceContext("c1", td)
        out = agent.handle("检查 00OMSZGW_test 的质量", ctx)
        assert out["type"] == "task_result" and out["data"]["report"]["status"] == "failed"
        assert "QC 未通过" in out["text"] or "失败" in out["text"]

        # 场景 B：能力不可用 → 规划拒绝并说明限制（不编造）
        agent2 = _make_agent(_make_root(td), unavailable={"run_segmentation"})
        ctx2 = WorkspaceContext("c2", td)
        fake = Path(td) / "in2.obj"
        fake.write_bytes(b"solid\nendsolid\n")
        out = agent2.handle(f"分割 {fake}", ctx2)
        assert out["type"] == "plan_rejected", out
        assert "不可用" in out["text"]

        # 场景 C：分割结果无牙 → 评估失败，不谎报成功
        agent3 = _make_agent(_make_root(td),
                             segmentation_data={"status": "success",
                                                "teeth": [], "tooth_count": 0})
        ctx3 = WorkspaceContext("c3", td)
        out = agent3.handle(f"分割 {fake}", ctx3)
        out = agent3.confirm_and_continue(
            ctx3, out["data"]["confirmation"]["token"])
        assert out["data"]["report"]["status"] == "failed"
        assert "未检出牙齿" in out["text"]


# ---------------------------------------------------------------------------
# 10：用户修改目标 → 计划版本递增 + 成功步骤保留
# ---------------------------------------------------------------------------


def test_goal_change_preserves_succeeded_steps():
    with tempfile.TemporaryDirectory() as td:
        agent = _make_agent(_make_root(td))
        ctx = WorkspaceContext("c1", td)
        out = agent.handle("检查 00OMSZGW_test 的质量", ctx)
        assert out["data"]["report"]["status"] == "completed"
        v1 = out["data"]["plan"]
        assert v1["plan_version"] == 1
        # 用户改目标（同一病例追加导出）→ replan 保留已成功 inspect 步骤
        out = agent.replan_and_execute(ctx, new_goal="检查后顺便导出报告")
        plan = out["data"]["plan"]
        assert plan["plan_version"] == 2, plan["plan_version"]
        assert out["data"].get("replanned") is True
        # v1 的历史留存于 context
        assert ctx.plan_history and ctx.plan_history[0]["plan_version"] == 1
        # 已成功步骤未被重复执行（skipped_exec 标记）
        reused = [s for s in out["data"]["report"]["steps"]
                  if s.get("skipped_exec")]
        assert reused, "成功步骤未被保留"


# ---------------------------------------------------------------------------
# 12：任务历史与产物关联（Context Manager 侧）
# ---------------------------------------------------------------------------


def test_task_history_and_artifact_association():
    with tempfile.TemporaryDirectory() as td:
        agent = _make_agent(_make_root(td))
        ctx = WorkspaceContext("c1", td)
        out = agent.handle(f"分割 {Path(td) / 'in.obj'}", ctx)
        agent.confirm_and_continue(ctx, out["data"]["confirmation"]["token"])
        # 产物登记进上下文并与计划关联
        assert ctx.artifacts, "产物未登记"
        assert ctx.current_plan["plan_id"]
        assert ctx.results and all(r["ok"] for r in ctx.results)
        joined = json.dumps(ctx.current_plan, ensure_ascii=False)
        assert str(Path(td)) not in ("", "None")


# ---------------------------------------------------------------------------
# 附加：澄清与不编造
# ---------------------------------------------------------------------------


def test_clarification_and_no_fabrication():
    with tempfile.TemporaryDirectory() as td:
        agent = _make_agent(_make_root(td))
        ctx = WorkspaceContext("c1", td)
        out = agent.handle("帮我处理一下", ctx)
        assert out["type"] == "clarification", out  # 信息不足 → 澄清，不编造
        assert ctx.pending_question
        out = agent.handle("把整个城市的牙都换成金的", ctx)
        assert out["type"] in ("clarification", "plan_rejected"), out
        # 缺样本的任务 → 澄清
        out = agent.handle("导出报告", ctx)
        assert out["type"] == "clarification", out


def test_intent_classification_coverage():
    with tempfile.TemporaryDirectory() as td:
        root = _make_root(td)
        cases = [
            ("你是谁", IDENTITY),
            ("查看 00OMSZGW_test 的病例信息", "model_inspect"),
            ("判断 input.obj 是上颌还是下颌", "jaw_classify"),
            ("分割 input.obj", SEGMENTATION),
            ("检查 00OMSZGW_test 的质量", QC),
            ("把 00OMSZGW_test 的报告导出成 zip", EXPORT),
            ("你有什么能力", CAPABILITY),
        ]
        for text, expected in cases:
            intent = classify(text, root)
            assert intent.kind == expected, (text, intent.kind)


# ---------------------------------------------------------------------------
# 项目标准测试入口
# ---------------------------------------------------------------------------


def main():
    tests = [(name, fn) for name, fn in sorted(globals().items())
             if name.startswith("test_") and callable(fn)]
    failed = 0
    print(f"V5 Phase 2 Agent 核心测试：{len(tests)} 项")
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
>>>>>>> main
