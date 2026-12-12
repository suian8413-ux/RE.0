# -*- coding: utf-8 -*-
"""M3-E 试点验收：dental_case_pipeline 接入 V5 Agent（只读工具全链路）。

覆盖（与 `M3E_MEDICAL_TOOL_INTEGRATION_PLAN.md §4.1` 对齐）：

1. 导入独立性：干净 sys.path 的子进程也能导入工具模块（G4）；
2. 意图：牙科分析措辞 → `dental_analysis`，既有 15 类意图不被吞掉（G1）；
3. 规划：有样本 → 单步 `dental_case_pipeline` 且**不需确认**；无样本 → 可操作错误；
4. 执行：`V5Agent.handle`（`RE0_AGENT_BRAIN=off`）→ 真实执行 + 结论汇总；
5. 评估：伪造 `tooth_count=0` / 缺 `advisory_only` → 步骤失败（不谎报成功）（G3）；
6. 颌位：manifest 无 jaw + auto → `jaw_unresolved`；参数与 manifest 冲突 →
   `jaw_conflict`（G9）；
7. 授权零变更：试点计划不含需确认步骤，票据账本待处理数前后一致；
8. 审计：V5 统一服务复用注册表审计器，工具调用落 `audit.jsonl`（G5）。

全部使用**临时目录合成夹具**，不读真实病例、不写仓库产物。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_PASSED = 0
_FAILED = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global _PASSED, _FAILED
    print(f"[{'PASS' if ok else 'FAIL'}] {name}"
          + (f"  <- {detail}" if detail and not ok else ""))
    if ok:
        _PASSED += 1
    else:
        _FAILED += 1


# ── 夹具 ────────────────────────────────────────────────────────────

def _write_tooth_stl(path: Path, centre: tuple[float, float, float]) -> None:
    import trimesh

    mesh = trimesh.creation.icosphere(subdivisions=1, radius=2.0)
    mesh.apply_translation(centre)
    path.parent.mkdir(parents=True, exist_ok=True)
    mesh.export(str(path))


def build_fixture(base: Path, sample_id: str = "synthetic_lower",
                  jaw: str | None = "lower",
                  fdi_ids: list[int] | None = None) -> Path:
    """构造一个「已完成分割」的合成病例目录（manifest + 逐牙 STL）。

    manifest 里的 jaw 传 None 时**不写** jaw 字段，用于颌位 fail-closed 用例。
    """
    from src.missing.arch import SLOT_T

    fdi_ids = fdi_ids or [f for f in sorted(SLOT_T) if f not in (36, 46)]
    sample_dir = base / "output" / sample_id
    sample_dir.mkdir(parents=True, exist_ok=True)
    for fdi in fdi_ids:
        t = SLOT_T[fdi]
        _write_tooth_stl(sample_dir / f"tooth_{fdi}.stl",
                         (t * 40.0, 10.0, 0.0))
    manifest = {
        "sample_id": sample_id,
        "status": "success",
        "mode": "cut",
        "fdi_ids": list(fdi_ids),
        "input": {"path": ""},
    }
    if jaw is not None:
        manifest["jaw"] = jaw
    (sample_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    return sample_dir


def _registry_for(base: Path):
    from src.agent.tools.v5_registry import build_v5_registry

    return build_v5_registry(base)


# ── 1. 导入独立性 ───────────────────────────────────────────────────

def test_import_without_src_on_sys_path() -> None:
    """G4 回归：非 Flask 进程（只有仓库根在 sys.path）也必须能导入工具模块。"""
    code = (
        "import os, sys\n"
        "def _norm(p):\n"
        "    try:\n"
        "        return os.path.abspath(p or '.').replace(os.sep, '/').rstrip('/')\n"
        "    except Exception:\n"
        "        return ''\n"
        "sys.path = [p for p in sys.path if not _norm(p).endswith('/src')]\n"
        "assert not any(_norm(p).endswith('/src') for p in sys.path), sys.path\n"
        "from src.services.dental_chain import run_full_chain\n"
        "from src.agent.tools.chain_tools import DentalChainToolbox\n"
        "print('IMPORT_OK', callable(run_full_chain), "
        "DentalChainToolbox.__name__)\n"
    )
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT),
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=120, env=env)
    out = (proc.stdout or "") + (proc.stderr or "")
    check("子进程（无 src 路径）导入 dental_chain / chain_tools 成功",
          proc.returncode == 0 and "IMPORT_OK True DentalChainToolbox" in out,
          out[-400:])


# ── 2. 意图 ─────────────────────────────────────────────────────────

def test_dental_analysis_intent() -> None:
    from src.agent.v5.intent import DENTAL_ANALYSIS, classify

    cases = [
        "检查这个病例有没有缺牙",
        "病例 01346914_v431_20261117_123012 有没有缺牙",
        "帮我看看这个病例的缺牙和修复方案",
        "跑一遍病例全链路检查",
        "这个病例的可用跨度是多少",
    ]
    for text in cases:
        intent = classify(text, ROOT)
        check(f"牙科措辞 → dental_analysis：{text}",
              intent.kind == DENTAL_ANALYSIS, f"得到 {intent.kind}")

    regressions = [
        ("检查病例 abcdef12 的质量", "qc"),
        ("导出病例 abcdef12 的报告", "export"),
        ("分割这个文件 test_mesh.obj", "segmentation"),
        ("帮我做个牙冠修复设计", "restoration"),
        ("你好", "chitchat"),
    ]
    for text, expect in regressions:
        intent = classify(text, ROOT)
        check(f"既有意图不被吞掉（{expect}）：{text}",
              intent.kind == expect, f"得到 {intent.kind}")


def test_dental_intent_jaw_parsed() -> None:
    from src.agent.v5.intent import classify

    check("指令中的颌位被解析（下颌）",
          classify("病例 synthetic_lower 下颌有没有缺牙", ROOT).jaw == "lower")
    check("指令中的颌位被解析（上颌）",
          classify("病例 synthetic_upper 上颌缺牙分析", ROOT).jaw == "upper")


# ── 3. 规划 ─────────────────────────────────────────────────────────

def test_planner_builds_readonly_step(tmp: Path) -> None:
    from src.agent.v5.capability_resolver import CapabilityResolver
    from src.agent.v5.context import WorkspaceContext
    from src.agent.v5.intent import DENTAL_ANALYSIS, Intent
    from src.agent.v5.planner_v5 import V5Planner

    registry = _registry_for(tmp)
    planner = V5Planner(CapabilityResolver(registry))
    context = WorkspaceContext(conversation_id="t", root_dir=str(tmp))
    context.sample_id = "synthetic_lower"

    plan = planner.build_plan(
        Intent(DENTAL_ANALYSIS, 0.85, goal="缺牙", sample_id="synthetic_lower"),
        context)
    check("牙科意图生成 1 步计划", len(plan.steps) == 1, str(len(plan.steps)))
    step = plan.steps[0]
    check("步骤动作解析为真实工具 dental_case_pipeline",
          step.action == "dental_case_pipeline", step.action)
    check("只读步骤不进入待确认状态（无需票据）",
          step.status == "pending", step.status)
    check("步骤参数带 sample_id", step.args.get("sample_id") == "synthetic_lower",
          str(step.args))


def test_planner_requires_sample(tmp: Path) -> None:
    from src.agent.v5.capability_resolver import CapabilityResolver
    from src.agent.v5.context import WorkspaceContext
    from src.agent.v5.intent import DENTAL_ANALYSIS, Intent
    from src.agent.v5.planner_v5 import PlanningError, V5Planner

    registry = _registry_for(tmp)
    planner = V5Planner(CapabilityResolver(registry))
    context = WorkspaceContext(conversation_id="t", root_dir=str(tmp))
    try:
        planner.build_plan(Intent(DENTAL_ANALYSIS, 0.85, goal="缺牙"), context)
    except PlanningError as exc:
        check("无样本时规划失败并给出可操作提示",
              "sample_id" in str(exc) or "分割" in str(exc), str(exc))
        return
    check("无样本时规划失败并给出可操作提示", False, "没有抛 PlanningError")


# ── 4. 端到端执行 + 汇总 ────────────────────────────────────────────

def test_agent_handle_runs_readonly_tool(tmp: Path) -> None:
    os.environ["RE0_AGENT_BRAIN"] = "off"
    from src.agent.v5.agent_core import V5Agent
    from src.agent.v5.authorization import get_authority
    from src.agent.v5.context import WorkspaceContext

    build_fixture(tmp, "synthetic_lower", jaw="lower")
    agent = V5Agent(root_dir=str(tmp), registry=_registry_for(tmp))
    context = WorkspaceContext(conversation_id="s1", root_dir=str(tmp))
    pending_before = get_authority().pending_count()

    result = agent.handle("检查病例 synthetic_lower 有没有缺牙", context,
                          session_id="s1")
    data = result.get("data") or {}
    plan = data.get("plan") or {}
    report = data.get("report") or {}

    check("handle 返回 task_result", result.get("type") == "task_result",
          str(result.get("type")))
    check("计划执行完成", report.get("status") == "completed",
          str(report.get("status")))
    step = (plan.get("steps") or [{}])[0]
    check("步骤状态 succeeded", step.get("status") == "succeeded",
          str(step.get("status")))
    check("试点计划不含需确认步骤（授权内核零参与）",
          all(s.get("status") != "needs_confirmation"
              for s in (plan.get("steps") or [])))
    check("票据账本待处理数不变",
          get_authority().pending_count() == pending_before)

    summary = ((report.get("steps") or [{}])[0] or {}).get("summary") or {}
    check("评估摘要带真实牙数", summary.get("tooth_count") == 12,
          str(summary.get("tooth_count")))
    counts = summary.get("missing_summary") or {}
    check("评估摘要带七态计数", set(counts) >= {"missing", "suspected_missing",
                                              "undetermined", "out_of_scan",
                                              "present"}, str(counts))
    check("评估摘要带 UI 深链",
          str(summary.get("ui_link") or "").startswith("/v5/pages/pipeline.html"),
          str(summary.get("ui_link")))
    text = str(result.get("text") or "")
    check("答复含真实计数与说明", "12 颗牙" in text and "不构成临床诊断" in text, text[:200])
    check("答复未把分析说成分割", "分割出" not in text, text[:200])


# ── 5. 评估器不许谎报 ───────────────────────────────────────────────

def test_evaluator_rejects_bad_dental_results(tmp: Path) -> None:
    from src.agent.tools.protocol import ToolCallResult
    from src.agent.v5.executor_v5 import V5Executor

    executor = V5Executor.__new__(V5Executor)   # 只测纯函数 _evaluate
    step = SimpleNamespace(action="dental_case_pipeline")
    base = {"sample_id": "s", "tooth_count": 12, "advisory_only": True,
            "missing_summary": {"missing": 1}, "gaps": [], "restoration_plans": []}

    good = executor._evaluate(step, ToolCallResult(ok=True, tool_id="x",
                                                  data=dict(base)))
    check("正常结果判成功", good["ok"] is True, str(good))

    zero = dict(base, tooth_count=0)
    bad_zero = executor._evaluate(step, ToolCallResult(ok=True, tool_id="x",
                                                       data=zero))
    check("tooth_count=0 判失败（不谎报）", bad_zero["ok"] is False, str(bad_zero))

    no_advisory = dict(base)
    no_advisory.pop("advisory_only")
    bad_adv = executor._evaluate(step, ToolCallResult(ok=True, tool_id="x",
                                                      data=no_advisory))
    check("缺 advisory_only 判失败（拒绝当诊断结论）",
          bad_adv["ok"] is False, str(bad_adv))


# ── 6. 颌位 fail-closed ─────────────────────────────────────────────

def test_jaw_fail_closed_and_conflict(tmp: Path) -> None:
    build_fixture(tmp, "no_jaw_case", jaw=None)
    build_fixture(tmp, "lower_case", jaw="lower")
    registry = _registry_for(tmp)

    r1 = registry.call("dental_case_pipeline",
                       {"sample_id": "no_jaw_case", "jaw": "auto"})
    check("manifest 无 jaw + auto → jaw_unresolved",
          (not r1.ok) and (r1.error.code if r1.error else "") == "jaw_unresolved",
          str(r1.error.model_dump() if r1.error else None))

    r2 = registry.call("dental_case_pipeline",
                       {"sample_id": "lower_case", "jaw": "upper"})
    check("参数颌位与 manifest 冲突 → jaw_conflict",
          (not r2.ok) and (r2.error.code if r2.error else "") == "jaw_conflict",
          str(r2.error.model_dump() if r2.error else None))

    r3 = registry.call("dental_case_pipeline",
                       {"sample_id": "lower_case", "jaw": "not_a_jaw"})
    check("非法颌位枚举 → invalid_arguments",
          (not r3.ok) and (r3.error.code if r3.error else "") == "invalid_arguments",
          str(r3.error.model_dump() if r3.error else None))


# ── 7. 审计（G5）────────────────────────────────────────────────────

def test_v5_path_writes_tool_audit(tmp: Path) -> None:
    from src.agent.io.audit import AuditLogger
    from src.agent.tools.protocol import ToolCallRequest
    from src.agent.tools.registry import ToolRegistry
    from src.agent.tools.unified import UnifiedToolService
    from src.agent.tools.chain_tools import register_chain_tools

    build_fixture(tmp, "audit_case", jaw="lower")
    logger = AuditLogger(tmp)
    registry = ToolRegistry(audit_logger=logger)
    register_chain_tools(registry, tmp)
    service = UnifiedToolService(registry)

    result = service.call(ToolCallRequest(
        tool_id="dental_case_pipeline",
        arguments={"sample_id": "audit_case", "jaw": "auto"},
        caller="test"))
    audit_path = tmp / "_agent" / "audit.jsonl"
    check("V5 统一服务调用成功", result.ok is True,
          str(result.error_message))
    check("工具级审计文件已写入", audit_path.is_file())
    if audit_path.is_file():
        lines = [json.loads(x) for x in
                 audit_path.read_text(encoding="utf-8").splitlines() if x]
        check("审计记录含工具名/权限/耗时",
              bool(lines) and lines[-1]["tool"] == "dental_case_pipeline"
              and lines[-1]["permission"] == "READ"
              and isinstance(lines[-1].get("duration_ms"), (int, float)),
              str(lines[-1] if lines else None))


# ── 8. scale-out：七态缺牙分析（写报告，需票据）────────────────────
# 这四条覆盖 r10 新增的三个牙科工具 + 多工具组合。与试点一致：
# 只经 V5Agent.handle / confirm_and_continue（不直调 handler），
# 断言只针对工具真实返回值，不替医学结论兜底。

def _confirm_once(agent, context, first: dict) -> dict:
    """从 waiting_confirmation 里取服务端票据并确认执行。"""
    token = (((first.get("data") or {}).get("confirmation") or {})
             .get("confirmation_token"))
    return agent.confirm_and_continue(context, confirmation_token=token,
                                      session_id=context.conversation_id)


def test_missing_analysis_confirm_flow(tmp: Path) -> None:
    os.environ["RE0_AGENT_BRAIN"] = "off"
    from src.agent.v5.agent_core import V5Agent
    from src.agent.v5.context import WorkspaceContext

    build_fixture(tmp, "missing_case", jaw="lower")
    agent = V5Agent(root_dir=str(tmp), registry=_registry_for(tmp))
    context = WorkspaceContext(conversation_id="s8", root_dir=str(tmp))

    first = agent.handle("对病例 missing_case 做缺牙分析", context,
                         session_id="s8")
    check("七态缺牙分析先暂停等待确认（写报告需票据）",
          first.get("type") == "waiting_confirmation", str(first.get("type")))
    steps = ((first.get("data") or {}).get("plan") or {}).get("steps") or []
    check("计划动作解析为 missing_tooth_analysis",
          [s.get("action") for s in steps] == ["missing_tooth_analysis"],
          str([s.get("action") for s in steps]))

    second = _confirm_once(agent, context, first)
    check("确认后任务完成", (second.get("data") or {}).get("report", {})
          .get("status") == "completed", str(second.get("type")))
    text = str(second.get("text") or "")
    check("答复含七态真实计数", "个牙位" in text and "现存" in text, text[:200])
    check("答复含免责声明", "不构成临床诊断" in text, text[:200])
    summary = (((second.get("data") or {}).get("report") or {})
               .get("steps") or [{}])[0].get("summary") or {}
    check("摘要保留 state_counts（不是只返回 keys）",
          bool(summary.get("state_counts")), str(sorted(summary)))
    report_path = str(summary.get("report_path") or "")
    check("缺牙报告真实落盘", bool(report_path) and Path(report_path).is_file(),
          report_path)


def test_restoration_status_and_record_flow(tmp: Path) -> None:
    os.environ["RE0_AGENT_BRAIN"] = "off"
    from src.agent.v5.agent_core import V5Agent
    from src.agent.v5.context import WorkspaceContext

    build_fixture(tmp, "rest_case", jaw="lower")
    agent = V5Agent(root_dir=str(tmp), registry=_registry_for(tmp))
    context = WorkspaceContext(conversation_id="s9", root_dir=str(tmp))

    status0 = agent.handle("查看病例 rest_case 的修复现状", context,
                           session_id="s9")
    check("修复现状（只读）直接完成，不需确认",
          status0.get("type") == "task_result", str(status0.get("type")))
    check("空记录时如实说明需先录入",
          "尚无人工记录" in str(status0.get("text") or ""),
          str(status0.get("text"))[:160])

    first = agent.handle(
        "记录病例 rest_case 牙位 36 已确认需要补牙，修复类型充填",
        context, session_id="s9")
    check("修复记录写入进入待确认", first.get("type") == "waiting_confirmation",
          str(first.get("type")))
    second = _confirm_once(agent, context, first)
    body = str(second.get("text") or "")
    check("确认后记录写入完成", (second.get("data") or {}).get("report", {})
          .get("status") == "completed", body[:160])
    check("回执含牙位与需求状态", "36" in body and "已确认需要补牙" in body,
          body[:200])

    status1 = agent.handle("查看病例 rest_case 的修复现状", context,
                           session_id="s9")
    text = str(status1.get("text") or "")
    check("再次查询能看到刚写入的记录",
          "已确认需要补牙：36" in text, text[:200])


def test_restoration_plan_requires_confirmed_need(tmp: Path) -> None:
    os.environ["RE0_AGENT_BRAIN"] = "off"
    from src.agent.v5.agent_core import V5Agent
    from src.agent.v5.context import WorkspaceContext

    build_fixture(tmp, "plan_empty", jaw="lower")
    agent = V5Agent(root_dir=str(tmp), registry=_registry_for(tmp))
    context = WorkspaceContext(conversation_id="s10", root_dir=str(tmp))

    first = agent.handle("生成病例 plan_empty 的修复方案记录单", context,
                         session_id="s10")
    check("方案生成进入待确认", first.get("type") == "waiting_confirmation",
          str(first.get("type")))
    second = _confirm_once(agent, context, first)
    report = (second.get("data") or {}).get("report") or {}
    check("无已确认记录时方案生成失败（不自动编造）",
          report.get("status") == "failed", str(report.get("status")))
    reason = str((report.get("failures") or [{}])[0].get("reason") or "")
    check("失败原因指向缺少医生确认记录",
          "确认" in reason or "CONFIRMED" in reason.upper(), reason[:160])


def test_dental_workflow_multi_tool_and_task_events(tmp: Path) -> None:
    os.environ["RE0_AGENT_BRAIN"] = "off"
    from src.agent.runtime.service import TaskService
    from src.agent.v5.agent_core import V5Agent
    from src.agent.v5.context import WorkspaceContext

    build_fixture(tmp, "flow_case", jaw="lower")
    registry = _registry_for(tmp)
    service = TaskService(tmp, registry)
    agent = V5Agent(root_dir=str(tmp), registry=registry,
                    task_service=service)
    context = WorkspaceContext(conversation_id="s11", root_dir=str(tmp))

    first = agent.handle("对病例 flow_case 做缺牙分析并查看修复现状",
                         context, session_id="s11")
    steps = ((first.get("data") or {}).get("plan") or {}).get("steps") or []
    check("多工具组合生成 2 步计划",
          [s.get("action") for s in steps] == ["missing_tooth_analysis",
                                               "restoration_status"],
          str([s.get("action") for s in steps]))
    check("第二步声明对第一步的依赖",
          (steps[1].get("depends_on") or []) == [steps[0].get("step_id")],
          str(steps[1].get("depends_on")))

    second = _confirm_once(agent, context, first)
    report = (second.get("data") or {}).get("report") or {}
    check("两次工具调用都成功", report.get("status") == "completed",
          str(report.get("status")))
    check("两步均 succeeded",
          all(s.get("status") == "succeeded"
              for s in (report.get("steps") or [])),
          str([(s.get("step_id"), s.get("status")) for s in report.get("steps") or []]))

    task_id = context.current_task_id
    events = service.tasks.events(task_id) if task_id else []
    kinds = {e.get("event_type") for e in events}
    check("task_events 记录了步骤开始与成功",
          {"step_started", "step_succeeded"} <= kinds, str(sorted(kinds)))


def test_dental_dependency_skip_on_failure(tmp: Path) -> None:
    os.environ["RE0_AGENT_BRAIN"] = "off"
    from src.agent.v5.agent_core import V5Agent
    from src.agent.v5.context import WorkspaceContext

    # 目录存在但无 manifest：第一步必然 manifest_missing
    (tmp / "output" / "broken_case").mkdir(parents=True, exist_ok=True)
    build_fixture(tmp, "ok_case", jaw="lower")
    agent = V5Agent(root_dir=str(tmp), registry=_registry_for(tmp))
    context = WorkspaceContext(conversation_id="s12", root_dir=str(tmp))

    first = agent.handle("对病例 broken_case 做缺牙分析并查看修复现状",
                         context, session_id="s12")
    second = _confirm_once(agent, context, first)
    report = (second.get("data") or {}).get("report") or {}
    steps = report.get("steps") or []
    check("上游失败导致任务失败", report.get("status") == "failed",
          str(report.get("status")))
    check("第一步失败且带真实错误码",
          steps and steps[0].get("status") == "failed"
          and str(steps[0].get("error_code") or "") != "",
          str(steps[:1]))
    # 真实语义是「失败即停」：后续步骤不会被调用，也不会被记成成功。
    check("失败即停：后续步骤未执行、未记成功",
          len(steps) == 1 and steps[0].get("status") == "failed",
          str([(s.get("step_id"), s.get("status")) for s in steps]))
    check("失败原因是真实的 manifest 缺失",
          str(steps[0].get("error_code") or "").startswith("manifest"),
          str(steps[0].get("error_code")))

    # 状态恢复：剔除失败步骤后重规划，剩余只读步骤可独立完成（v2 计划）。
    replanned = agent.replan_and_execute(context, drop_steps=["missing"],
                                         session_id="s12")
    plan2 = (replanned.get("data") or {}).get("plan") or {}
    report2 = (replanned.get("data") or {}).get("report") or {}
    check("重规划后只剩未失败的步骤",
          [s.get("action") for s in plan2.get("steps") or []]
          == ["restoration_status"],
          str([s.get("action") for s in plan2.get("steps") or []]))
    check("重规划版本号递增", int(plan2.get("plan_version") or 0) >= 2,
          str(plan2.get("plan_version")))
    check("重规划后剩余步骤真实执行成功",
          report2.get("status") == "completed", str(report2.get("status")))


def test_dental_tool_contracts(tmp: Path) -> None:
    """G7/G8：牙科工具必须显式声明状态，需确认工具必须声明输出契约。"""
    registry = _registry_for(tmp)
    ok, problems = registry.dental_contracts_complete()
    check("牙科三域契约自检通过", ok, str(problems))
    dental = {c["tool_id"]: c for c in registry.capability_report()
              if c["tool_id"] in ("dental_case_pipeline", "missing_tooth_analysis",
                                  "restoration_status", "restoration_record",
                                  "restoration_plan")}
    check("五个牙科工具均注册", len(dental) == 5, str(sorted(dental)))
    for tool_id, cap in dental.items():
        check(f"{tool_id} 显式声明状态", bool(cap.get("status")), str(cap))
    for tool_id in ("missing_tooth_analysis", "restoration_record",
                    "restoration_plan"):
        contract = registry.contract_of(tool_id)
        check(f"{tool_id}（需确认）声明了 output_schema",
              bool(contract.get("output_schema")), str(contract.get("status")))
    check("预留 CAD 工具仍为 NOT_IMPLEMENTED",
          registry.contract_of("dental_restoration").get("status")
          == "NOT_IMPLEMENTED")


def test_evaluator_rejects_bad_scaleout_results() -> None:
    """评估器对新增牙科工具同样不许谎报成功。"""
    from src.agent.tools.protocol import ToolCallResult
    from src.agent.v5.executor_v5 import V5Executor

    executor = V5Executor.__new__(V5Executor)

    missing_step = SimpleNamespace(action="missing_tooth_analysis")
    base = {"sample_id": "s", "jaw": "lower", "advisory_only": True,
            "findings": [{"fdi": 36, "state": "MISSING", "confidence": 0.9}],
            "summary": {"state_counts": {"MISSING": 1}}}
    good = executor._evaluate(missing_step,
                              ToolCallResult(ok=True, tool_id="x", data=dict(base)))
    check("缺牙分析正常结果判成功", good["ok"] is True, str(good))
    empty = dict(base, findings=[])
    check("findings 为空判失败（不白报成功）",
          executor._evaluate(missing_step, ToolCallResult(
              ok=True, tool_id="x", data=empty))["ok"] is False)
    no_counts = dict(base, summary={})
    check("缺七态计数判失败",
          executor._evaluate(missing_step, ToolCallResult(
              ok=True, tool_id="x", data=no_counts))["ok"] is False)

    plan_step = SimpleNamespace(action="restoration_plan")
    plan_base = {"sample_id": "s", "advisory_only": True,
                 "plan_items": [{"fdi": 36}]}
    check("修复方案正常结果判成功",
          executor._evaluate(plan_step, ToolCallResult(
              ok=True, tool_id="x", data=plan_base))["ok"] is True)
    check("空方案判失败（不谎报）",
          executor._evaluate(plan_step, ToolCallResult(
              ok=True, tool_id="x", data=dict(plan_base, plan_items=[])))["ok"] is False)


# ── pytest / 脚本双入口 ─────────────────────────────────────────────
# pytest 逐个收集上面的 test_* 函数（`tmp` 夹具来自 tests/conftest.py）；
# `python tests/test_m3e_dental_agent_integration.py` 走 main()。
# 不额外提供「调用 main 的 pytest 包装」——那会让同一批用例在 pytest 里跑两遍。


def main() -> int:
    global _PASSED, _FAILED
    _PASSED = _FAILED = 0
    test_import_without_src_on_sys_path()
    test_dental_analysis_intent()
    test_dental_intent_jaw_parsed()
    test_planner_builds_readonly_step(Path(tempfile.mkdtemp(prefix="m3e_p_")))
    test_planner_requires_sample(Path(tempfile.mkdtemp(prefix="m3e_p_")))
    test_agent_handle_runs_readonly_tool(Path(tempfile.mkdtemp(prefix="m3e_e_")))
    test_evaluator_rejects_bad_dental_results(Path(tempfile.mkdtemp(prefix="m3e_v_")))
    test_jaw_fail_closed_and_conflict(Path(tempfile.mkdtemp(prefix="m3e_j_")))
    test_v5_path_writes_tool_audit(Path(tempfile.mkdtemp(prefix="m3e_a_")))
    # scale-out（r10 新增工具 / 多工具 / 契约）
    test_missing_analysis_confirm_flow(Path(tempfile.mkdtemp(prefix="m3e_m_")))
    test_restoration_status_and_record_flow(
        Path(tempfile.mkdtemp(prefix="m3e_r_")))
    test_restoration_plan_requires_confirmed_need(
        Path(tempfile.mkdtemp(prefix="m3e_rp_")))
    test_dental_workflow_multi_tool_and_task_events(
        Path(tempfile.mkdtemp(prefix="m3e_w_")))
    test_dental_dependency_skip_on_failure(
        Path(tempfile.mkdtemp(prefix="m3e_d_")))
    test_dental_tool_contracts(Path(tempfile.mkdtemp(prefix="m3e_c_")))
    test_evaluator_rejects_bad_scaleout_results()
    print(f"\n== M3-E dental: {_PASSED} passed, {_FAILED} failed ==")
    return 0 if _FAILED == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
