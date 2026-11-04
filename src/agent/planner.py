# -*- coding: utf-8 -*-
"""V3.0 阶段三：任务规划器（Task Planner）。

设计原则（任务书 §方向一 + §七）：
  - 4B 不做自由多步规划（不可靠）；由确定性意图模板生成计划，
    模型负责理解意图与向用户解释，执行由受控工具完成；
  - 计划是结构化 TaskPlan（Schema 可落盘），每步带状态，
    支持依赖检查、SAFE_ACTION 确认、失败即停并标记后续步 skipped；
  - 缺关键参数时诚实返回 needs_input + 缺参清单，绝不虚构执行成功；
  - 计划落盘 output/agent/plans/<plan_id>.json，作为任务生命周期（阶段五）起点。

意图模板：
  segment_and_check : 分割 + 检查/质检   → 判颌 → 分割 → 指标 → 渲染摘要
  report_and_export : 报告 + 打包/导出   → prepare_report → export_report
"""
from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

_SAMPLE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{4,}")


@dataclass
class PlanStep:
    step_id: str
    action: str
    args: dict[str, Any] = field(default_factory=dict)
    description: str = ""
    depends_on: list[str] = field(default_factory=list)
    status: str = "pending"          # pending/running/succeeded/failed/skipped
    result: Any = None
    error: str = ""


@dataclass
class TaskPlan:
    plan_id: str
    goal: str
    kind: str
    steps: list[PlanStep] = field(default_factory=list)
    status: str = "pending"          # pending/needs_input/running/completed/failed
    missing_inputs: list[str] = field(default_factory=list)
    created_at: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _find_sample_id(query: str, root: Path) -> str | None:
    out_root = root / "output"
    if not out_root.is_dir():
        return None
    for token in sorted(set(_SAMPLE_RE.findall(query)), key=len):
        token = token.strip(".,!?;:，。？")
        if len(token) < 5 or token.lower() in ("output", "agent"):
            continue
        if (out_root / token).is_dir():
            return token
    return None


def build_plan(query: str, root_dir: str | Path,
               file_path: str | None = None) -> TaskPlan | None:
    """意图模板命中则返回 TaskPlan；单步意图返回 None（走原 Skill 路径）。

    file_path：上传文件的服务器路径（V4.2）——显式注入计划步骤，
    不拼接进用户文本，杜绝路径注入。"""
    root = Path(root_dir)
    text = (query or "").lower()
    plan_id = f"plan_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"

    def _has_input_file(q: str) -> str | None:
        m = re.search(r"([\w./\\-]+\.(?:obj|stl|ply))", q, re.IGNORECASE)
        return m.group(1) if m else None

    # ── 模板 1：分割 + 检查 ──────────────────────────────
    if ("分割" in text or "切分" in text) and any(
            k in text for k in ("检查", "质检", "结果", "质量")):
        # V4.2：上传文件优先于用户口述路径（显式参数，杜绝路径注入）
        input_path = file_path or _has_input_file(query)
        sample_id = _find_sample_id(query, root)
        steps: list[PlanStep] = []
        if sample_id and not input_path:
            # 已有病例的"分割并检查"→ 检查现有产物
            steps = [
                PlanStep("s1", "get_sample_info", {"sample_id": sample_id},
                         "读取病例信息"),
                PlanStep("s2", "get_metrics", {"sample_id": sample_id},
                         "读取质检指标", depends_on=["s1"]),
                PlanStep("s3", "get_render_summary",
                         {"sample_id": sample_id}, "读取问题牙摘要",
                         depends_on=["s1"]),
            ]
        else:
            steps = [
                PlanStep("s1", "detect_jaw", {}, "判颌（如需）",
                         depends_on=[]),
                PlanStep("s2", "run_segmentation", {},
                         "执行分割", depends_on=["s1"]),
                PlanStep("s3", "get_metrics", {}, "读取质检指标",
                         depends_on=["s2"]),
                PlanStep("s4", "get_render_summary", {}, "读取问题牙摘要",
                         depends_on=["s2"]),
            ]
        plan = TaskPlan(plan_id=plan_id, goal=query, kind="segment_and_check",
                        steps=steps,
                        created_at=time.strftime("%Y-%m-%d %H:%M:%S"))
        if input_path:
            for s in steps:
                if s.action in ("detect_jaw", "run_segmentation"):
                    s.args["input_path"] = input_path
        missing = []
        if not input_path and not sample_id:
            missing.append("input_path（待分割网格文件路径，.obj/.stl/.ply）")
        plan.missing_inputs = missing
        plan.status = "needs_input" if missing else "pending"
        return plan

    # ── 模板 2：报告 + 打包 ──────────────────────────────
    if any(k in text for k in ("报告", "总览")) and any(
            k in text for k in ("打包", "zip", "导出")):
        sample_id = _find_sample_id(query, root)
        steps = [
            PlanStep("s1", "prepare_report", {}, "生成三视图报告"),
            PlanStep("s2", "export_report", {"include_renders": True},
                     "打包 zip", depends_on=["s1"]),
        ]
        plan = TaskPlan(plan_id=plan_id, goal=query, kind="report_and_export",
                        steps=steps,
                        created_at=time.strftime("%Y-%m-%d %H:%M:%S"))
        if sample_id:
            for s in steps:
                s.args["sample_id"] = sample_id
        else:
            plan.missing_inputs = ["sample_id（病例 ID）"]
        plan.status = "needs_input" if plan.missing_inputs else "pending"
        return plan

    # ── 模板 3：单步渲染动作（SAFE_ACTION 确认流） ────────
    if "渲染" in text and any(k in text for k in (
            "一下", "这个", "帮我", "重新", "一套", "出来")):
        sample_id = _find_sample_id(query, root)
        steps = [PlanStep("s1", "render_sample", {}, "渲染病例多视图与拼图")]
        plan = TaskPlan(plan_id=plan_id, goal=query, kind="render_only",
                        steps=steps,
                        created_at=time.strftime("%Y-%m-%d %H:%M:%S"))
        if sample_id:
            steps[0].args["sample_id"] = sample_id
        else:
            plan.missing_inputs = ["sample_id（病例 ID）"]
        plan.status = "needs_input" if plan.missing_inputs else "pending"
        return plan

    return None


def execute_plan(plan: TaskPlan, registry: Any,
                 confirm_callback: Callable | None = None,
                 confirm: bool = False) -> TaskPlan:
    """逐步执行计划；失败即停并标记后续步 skipped。

    confirm=False 时 SAFE_ACTION 步骤返回 needs_confirmation（不执行）；
    confirm=True 时直接放行（确认由调用方完成，如前端确认按钮/CLI 交互）。
    """
    plan.status = "running"
    outputs: dict[str, Any] = {}
    aborted = False
    for step in plan.steps:
        if aborted:
            step.status = "skipped"
            step.error = "前置步骤失败，计划中止"
            continue
        deps_ok = all(
            next((s for s in plan.steps if s.step_id == d), None)
            and next(s for s in plan.steps if s.step_id == d).status
            == "succeeded"
            for d in step.depends_on)
        if step.depends_on and not deps_ok:
            step.status = "skipped"
            step.error = "前置步骤未成功"
            continue
        step.status = "running"
        try:
            args = dict(step.args)
            # 仅对需要确认的工具（SAFE_ACTION）走确认回调，READ 工具直通
            spec = None
            if hasattr(registry, "get"):
                try:
                    spec = registry.get(step.action)
                except Exception:
                    spec = None
            needs_confirm = bool(
                spec and getattr(spec, "requires_confirmation", False))
            step_confirm = confirm
            if needs_confirm and not step_confirm \
                    and confirm_callback is not None:
                step_confirm = bool(confirm_callback(step.action, args))
            tr = registry.call(step.action, args, confirm=step_confirm)
            if tr.ok:
                step.status = "succeeded"
                step.result = tr.data
                outputs[step.step_id] = tr.data
                # 数据流：run_segmentation 产出 output_dir → 供后续步骤
                if step.action == "run_segmentation":
                    out_dir = (tr.data or {}).get("output_dir")
                    if out_dir:
                        sid = Path(out_dir).name
                        for s in plan.steps:
                            if s.action in ("get_metrics",
                                            "get_render_summary") \
                                    and not s.args.get("sample_id"):
                                s.args["sample_id"] = sid
            else:
                code = tr.error.code if tr.error else ""
                if code == "confirmation_required":
                    # 确认拒绝 ≠ 执行失败：等待用户确认
                    step.status = "needs_confirmation"
                    step.error = tr.error.message if tr.error else ""
                    plan.status = "needs_confirmation"
                    return plan
                step.status = "failed"
                step.error = (tr.error.message if tr.error
                              else "unknown error")
                plan.status = "failed"
                aborted = True
        except Exception as exc:  # 受控执行，异常入计划记录
            step.status = "failed"
            step.error = str(exc)
            plan.status = "failed"
            aborted = True
    if plan.status != "failed":
        plan.status = ("completed" if all(
            s.status in ("succeeded", "skipped") for s in plan.steps)
            else "failed")
    return plan


def save_plan(plan: TaskPlan, root_dir: str | Path) -> Path:
    out_dir = Path(root_dir) / "output" / "agent" / "plans"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{plan.plan_id}.json"
    path.write_text(json.dumps(plan.to_dict(), ensure_ascii=False,
                               indent=2, default=str), encoding="utf-8")
    return path
