# -*- coding: utf-8 -*-
"""V3.0 任务规划器 + V4.3.1 执行链路增强。

V4.3.1 变更（仅执行链路，不做动态重规划）：
  - 上传文件显式注入计划步骤，并补全单步"分割这个文件"模板；
  - 执行时把 detect_jaw 结果回填 run_segmentation.jaw；
  - run_segmentation 前生成唯一 output_dir，绝不覆盖既有结果；
  - run_segmentation 成功后回填 sample_id 给核验/QC 步骤；
  - 支持 resume（确认后从 needs_confirmation 步骤继续）；
  - 支持 on_event / should_cancel，为任务事件流与取消预留接口。

仍保留的边界：计划是确定性模板，本阶段不做自由规划与运行中改计划。
"""
from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

# fusion 线成果（测试数据隔离）：产物输出根经 RE0_DATA_ROOT 重定向
from src.utils.paths import effective_data_root

_SAMPLE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{4,}")


@dataclass
class PlanStep:
    step_id: str
    action: str
    args: dict[str, Any] = field(default_factory=dict)
    description: str = ""
    depends_on: list[str] = field(default_factory=list)
    status: str = "pending"   # pending/running/succeeded/failed/skipped/needs_confirmation
    result: Any = None
    error: str = ""
    optional: bool = False    # 工具未注册时可跳过（如 QC 插件式能力）

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "PlanStep":
        return cls(
            step_id=str(payload.get("step_id", "")),
            action=str(payload.get("action", "")),
            args=dict(payload.get("args") or {}),
            description=str(payload.get("description", "")),
            depends_on=list(payload.get("depends_on") or []),
            status=str(payload.get("status", "pending")),
            result=payload.get("result"),
            error=str(payload.get("error", "")),
            optional=bool(payload.get("optional", False)),
        )


@dataclass
class TaskPlan:
    plan_id: str
    goal: str
    kind: str
    steps: list[PlanStep] = field(default_factory=list)
    status: str = "pending"   # pending/needs_input/running/needs_confirmation/
                              # completed/failed/cancelled
    missing_inputs: list[str] = field(default_factory=list)
    created_at: str = ""
    file_id: str = ""
    plan_version: int = 1

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "TaskPlan":
        return cls(
            plan_id=str(payload.get("plan_id", "")),
            goal=str(payload.get("goal", "")),
            kind=str(payload.get("kind", "")),
            steps=[PlanStep.from_dict(item)
                   for item in payload.get("steps", [])],
            status=str(payload.get("status", "pending")),
            missing_inputs=list(payload.get("missing_inputs") or []),
            created_at=str(payload.get("created_at", "")),
            file_id=str(payload.get("file_id", "")),
            plan_version=int(payload.get("plan_version", 1) or 1),
        )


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


def _has_input_file(query: str) -> str | None:
    match = re.search(r"([\w./\\-]+\.(?:obj|stl|ply))", query,
                      re.IGNORECASE)
    return match.group(1) if match else None


def unique_output_dir(input_path: str | Path,
                      root_dir: str | Path) -> str:
    """为聊天/Agent 分割生成唯一目录，绝不覆盖 output/<sample_id>。"""
    base = Path(input_path).stem
    for suffix in ("_lower", "_upper"):
        if base.endswith(suffix):
            base = base[: -len(suffix)]
    stamp = time.strftime("%Y%m%d_%H%M%S")
    out_root = Path(effective_data_root(root_dir)) / "output"
    candidate = out_root / f"{base}_v431_{stamp}"
    index = 1
    while candidate.exists():
        candidate = out_root / f"{base}_v431_{stamp}_{index}"
        index += 1
    return str(candidate)


def _new_plan(goal: str, kind: str, steps: list[PlanStep],
              created_at: str | None = None) -> TaskPlan:
    return TaskPlan(
        plan_id=f"plan_{time.strftime('%Y%m%d_%H%M%S')}_"
                f"{uuid.uuid4().hex[:6]}",
        goal=goal, kind=kind, steps=steps,
        created_at=created_at or time.strftime("%Y-%m-%d %H:%M:%S"))


def build_plan(query: str, root_dir: str | Path,
               file_path: str | None = None,
               action: str | None = None,
               file_id: str = "") -> TaskPlan | None:
    """确定性模板：只覆盖"检查/分割/报告/渲染"四类明确目标。

    file_path / file_id：上传文件的真实上下文，显式注入步骤参数，
    不拼接进用户文本。
    action：前端功能按钮的意图（check / segment / segment_and_check）。
    """
    root = Path(root_dir)
    text = (query or "").lower()
    action = (action or "").strip().lower()
    input_path = file_path or _has_input_file(query)
    sample_id = _find_sample_id(query, root)

    wants_segment = ("分割" in text or "切分" in text or "segment" in text
                     or action in ("segment", "segment_and_check"))
    wants_quality = any(key in text for key in
                        ("检查", "质检", "质量", "结果", "完整性")) \
        or action in ("segment_and_check", "check")
    wants_integrity = ("完整性" in text or "模型检查" in text
                       or action in ("segment_and_check", "check"))

    # ── 模板 0：只做模型完整性检查 ──────────────────────
    if action == "check" or (wants_integrity and not wants_segment):
        steps = [PlanStep("s1", "check_mesh",
                          {"input_path": input_path} if input_path else {},
                          "检查网格可解析性、面片数与尺度")]
        plan = _new_plan(query or "检查模型完整性", "mesh_check", steps)
        plan.file_id = file_id
        if not input_path:
            plan.missing_inputs = [
                "input_path（请先上传 .obj/.stl/.ply 模型文件）"]
            plan.status = "needs_input"
        return plan

    # ── 模板 1：分割（可含检查/QC） ─────────────────────
    if wants_segment:
        if sample_id and not input_path:
            # 已有病例的"分割并检查"→ 检查现有产物（保持 V3.0 行为）
            steps = [
                PlanStep("s1", "get_sample_info", {"sample_id": sample_id},
                         "读取病例信息"),
                PlanStep("s2", "get_metrics", {"sample_id": sample_id},
                         "读取质检指标", depends_on=["s1"]),
                PlanStep("s3", "get_render_summary",
                         {"sample_id": sample_id}, "读取问题牙摘要",
                         depends_on=["s1"]),
            ]
            plan = _new_plan(query, "segment_and_check", steps)
            plan.file_id = file_id
            return plan

        steps: list[PlanStep] = []
        if wants_integrity and input_path:
            steps.append(PlanStep("s0", "check_mesh",
                                  {"input_path": input_path},
                                  "检查网格完整性（可解析/面片/尺度）"))
        steps.append(PlanStep("s1", "detect_jaw",
                              {"input_path": input_path} if input_path else {},
                              "判定上下颌"))
        steps.append(PlanStep("s2", "run_segmentation",
                              {"input_path": input_path} if input_path else {},
                              "执行三维牙齿分割",
                              depends_on=["s1"]))
        steps.append(PlanStep("s3", "get_sample_info", {},
                              "核验 manifest 与单牙产物",
                              depends_on=["s2"]))
        steps.append(PlanStep("s4", "run_quality_control", {},
                              "执行四态质检（结果/输出/任务）",
                              depends_on=["s2"], optional=True))
        kind = "segment_and_check" if wants_quality else "segment_only"
        plan = _new_plan(query, kind, steps)
        plan.file_id = file_id
        if not input_path:
            plan.missing_inputs = [
                "input_path（请先上传 .obj/.stl/.ply 模型文件）"]
            plan.status = "needs_input"
        return plan

    # ── 模板 2：报告 + 打包 ─────────────────────────────
    if any(k in text for k in ("报告", "总览")) and any(
            k in text for k in ("打包", "zip", "导出")):
        steps = [
            PlanStep("s1", "prepare_report", {}, "生成三视图报告"),
            PlanStep("s2", "export_report", {"include_renders": True},
                     "打包 zip", depends_on=["s1"]),
        ]
        plan = _new_plan(query, "report_and_export", steps)
        plan.file_id = file_id
        if sample_id:
            for step in steps:
                step.args["sample_id"] = sample_id
        else:
            plan.missing_inputs = ["sample_id（病例 ID）"]
        plan.status = "needs_input" if plan.missing_inputs else "pending"
        return plan

    # ── 模板 3：单步渲染动作（SAFE_ACTION 确认流） ───────
    if "渲染" in text and any(k in text for k in (
            "一下", "这个", "帮我", "重新", "一套", "出来")):
        steps = [PlanStep("s1", "render_sample", {}, "渲染病例多视图与拼图")]
        plan = _new_plan(query, "render_only", steps)
        plan.file_id = file_id
        if sample_id:
            steps[0].args["sample_id"] = sample_id
        else:
            plan.missing_inputs = ["sample_id（病例 ID）"]
        plan.status = "needs_input" if plan.missing_inputs else "pending"
        return plan

    return None


def _emit(callback: Callable | None, step: PlanStep,
          event_type: str, detail: str = "") -> None:
    if callback is None:
        return
    try:
        callback(step, event_type, detail)
    except Exception:  # noqa: BLE001 — 事件回调失败不影响执行
        pass


def _issue_cli_grant(plan: TaskPlan, step: PlanStep,
                     args: dict) -> str | None:
    """CLI 交互确认回调批准 → 服务端一次性票据（M6 CLI 适配）。

    签发失败如实返回 None（门禁随后拒绝，fail closed）；票据由
    GrantAuthority 全量审计。注意：本函数必须只被「人批准时刻」之后
    的代码路径调用（execute_plan 的 confirm_callback 分支）——
    任何未来的 HTTP 接线都应走确认端点签发，不得复用本函数。
    """
    try:
        from src.agent.v5.authorization import get_authority
        grant = get_authority().issue(
            principal="cli", conversation_id="cli",
            plan_id=str(plan.plan_id),
            plan_version=int(getattr(plan, "plan_version", 0) or 0),
            step_id=str(step.step_id), tool_id=str(step.action),
            arguments=dict(args or {}), task_id="")
        return grant.token
    except Exception:  # noqa: BLE001 — 账本不可用时不伪造授权
        return None


def execute_plan(plan: TaskPlan, registry: Any,
                 confirm_callback: Callable | None = None,
                 confirm: bool = False,
                 resume: bool = False,
                 on_event: Callable | None = None,
                 should_cancel: Callable[[], bool] | None = None,
                 root_dir: str | Path | None = None,
                 grant_provider: Callable | None = None,
                 grant_context: dict[str, Any] | None = None) -> TaskPlan:
    """逐步执行计划；失败即停并标记后续 skipped。

    resume=True：跳过已成功步骤，把 needs_confirmation 步骤重置为 pending，
    用于"用户确认后从原任务继续"，不重跑已完成的判颌/检查。

    grant_provider（M4-A）：`(step, args) -> token | None`。M3-A 之后
    `requires_confirmation` 的工具必须持服务端签发的票据，而 V4 旧入口
    原本只有 `confirm=True` 布尔标记，会被统一门禁正确拒绝。这里提供票据
    注入点：在**参数最终确定之后**调用（output_dir 可能被 unique_output_dir
    改写），保证票据绑定的 arguments_digest 与实际执行一致。
    默认 None 时行为与旧版完全一致。

    注意：`grant_provider` 签发的票据必须来自 **ToolExecutor 实际使用的那个
    账本**（默认 `authorization.get_authority()` 全局单例）。自己 new 一个
    `GrantAuthority()` 会得到「签得出、验不到」的假授权。
    """
    plan.status = "running"
    if not plan.plan_version:
        plan.plan_version = 1
    if resume:
        for step in plan.steps:
            if step.status in ("succeeded", "skipped"):
                continue
            if step.status == "needs_confirmation":
                step.status = "pending"
            step.error = ""

    root = Path(root_dir) if root_dir is not None else None
    aborted = False
    for index, step in enumerate(plan.steps):
        if should_cancel is not None and should_cancel():
            for rest in plan.steps[index:]:
                if rest.status in ("pending", "running"):
                    rest.status = "skipped"
                    rest.error = "任务已取消"
            plan.status = "cancelled"
            _emit(on_event, step, "task_cancelled", "用户取消")
            return plan
        if step.status in ("succeeded", "skipped"):
            continue
        if aborted:
            step.status = "skipped"
            step.error = "前置步骤失败，计划中止"
            _emit(on_event, step, "step_skipped", step.error)
            continue
        deps_ok = all(
            next((s for s in plan.steps if s.step_id == dep), None)
            and next(s for s in plan.steps if s.step_id == dep).status
            == "succeeded"
            for dep in step.depends_on)
        if step.depends_on and not deps_ok:
            step.status = "skipped"
            step.error = "前置步骤未成功"
            _emit(on_event, step, "step_skipped", step.error)
            continue

        # 执行前数据流：唯一输出目录（绝不覆盖既有结果）
        if step.action == "run_segmentation":
            args = dict(step.args)
            input_path = str(args.get("input_path") or "")
            if input_path and not args.get("output_dir") and root is not None:
                args["output_dir"] = unique_output_dir(input_path, root)
            step.args = args

        step.status = "running"
        _emit(on_event, step, "step_started", step.description)
        try:
            args = dict(step.args)
            spec = None
            if hasattr(registry, "get"):
                try:
                    spec = registry.get(step.action)
                except Exception:  # noqa: BLE001
                    spec = None
            if step.optional and spec is None:
                step.status = "skipped"
                step.error = "工具未注册，可选步骤跳过"
                _emit(on_event, step, "step_skipped", step.error)
                continue
            needs_confirm = bool(
                spec and getattr(spec, "requires_confirmation", False))
            step_confirm = confirm
            if needs_confirm and not step_confirm \
                    and confirm_callback is not None:
                step_confirm = bool(confirm_callback(step.action, args))
            # M4-A：票据在参数最终确定后签发，保证摘要与真实执行一致
            token = None
            step_grant_ctx = None
            if grant_provider is not None:
                token = grant_provider(step, args)
            # M6 CLI 适配（CORE-CONTRACT-FUSION-001 P4/P6）：交互式确认
            # 回调的批准是「人在场」时刻，等同 Web 确认按钮——就此按
            # 最终参数签发绑定 (plan, version, step, args) 的一次性票据，
            # 走与 Web 完全相同的门禁 consume（审计一致）。纯布尔
            # confirm=True（无回调、无 grant_provider）依旧拿不到票据、
            # 被门禁拒绝——confirm=True 不能绕过服务端授权。
            cli_grant_issued = False
            if token is None and step_confirm and needs_confirm \
                    and confirm_callback is not None:
                token = _issue_cli_grant(plan, step, args)
                cli_grant_issued = token is not None
            if token or grant_context:
                # 与 V5Executor 一致：计划/版本/步骤由执行方补齐，
                # 调用方只需提供 principal / conversation_id / task_id
                step_grant_ctx = dict(grant_context or {})
                if cli_grant_issued:
                    step_grant_ctx.setdefault("principal", "cli")
                    step_grant_ctx.setdefault("conversation_id", "cli")
                step_grant_ctx.setdefault("plan_id", plan.plan_id)
                step_grant_ctx.setdefault("plan_version", plan.plan_version)
                step_grant_ctx["step_id"] = step.step_id
            tool_result = registry.call(step.action, args,
                                        confirm=step_confirm,
                                        confirmation_token=token,
                                        grant_context=step_grant_ctx)
            if tool_result.ok:
                step.status = "succeeded"
                step.result = tool_result.data
                _emit(on_event, step, "step_succeeded", step.description)
                data = tool_result.data if isinstance(
                    tool_result.data, dict) else {}
                if step.action == "detect_jaw" and data.get("jaw"):
                    for later in plan.steps:
                        if later.action == "run_segmentation" and \
                                str(later.args.get("jaw", "auto")) == "auto":
                            later.args["jaw"] = data["jaw"]
                if step.action == "run_segmentation":
                    output_dir = data.get("output_dir")
                    # 自定义输出目录时以真实目录名为准（与 backend 一致）
                    sample_id = (Path(output_dir).name if output_dir
                                 else data.get("sample_id") or "")
                    if sample_id:
                        data["sample_id"] = sample_id
                    for later in plan.steps:
                        if later.action in (
                                "get_sample_info", "run_quality_control",
                                "get_metrics", "get_render_summary",
                                "prepare_report", "export_report") \
                                and not later.args.get("sample_id") \
                                and sample_id:
                            later.args["sample_id"] = sample_id
            else:
                code = tool_result.error.code if tool_result.error else ""
                message = (tool_result.error.message
                           if tool_result.error else "unknown error")
                if code == "confirmation_required":
                    step.status = "needs_confirmation"
                    # 用户可见文案：不暴露工具内部 confirm 参数
                    step.error = "等待你确认后执行"
                    plan.status = "needs_confirmation"
                    _emit(on_event, step, "step_needs_confirmation",
                          "等待用户确认")
                    return plan
                step.status = "failed"
                step.error = message
                plan.status = "failed"
                aborted = True
                _emit(on_event, step, "step_failed", message)
        except Exception as exc:  # noqa: BLE001 — 受控执行，异常入计划记录
            step.status = "failed"
            step.error = str(exc)
            plan.status = "failed"
            aborted = True
            _emit(on_event, step, "step_failed", str(exc))
    if plan.status != "failed":
        plan.status = ("completed" if all(
            s.status in ("succeeded", "skipped") for s in plan.steps)
            else "failed")
    return plan


def save_plan(plan: TaskPlan, root_dir: str | Path) -> Path:
    out_dir = Path(effective_data_root(root_dir)) / "output" / "agent" / "plans"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{plan.plan_id}.json"
    path.write_text(json.dumps(plan.to_dict(), ensure_ascii=False,
                               indent=2, default=str), encoding="utf-8")
    return path
