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
    print(f"\n== M3-E pilot: {_PASSED} passed, {_FAILED} failed ==")
    return 0 if _FAILED == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
