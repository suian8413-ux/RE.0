# -*- coding: utf-8 -*-
"""V5 Phase 2-D / 2-F：动态规划器与重规划。

- build_plan：按意图与能力状态组合步骤（含依赖与确认节点）；
- replan：目标变化或失败后生成新版本计划，保留已成功步骤
  （不无故重复已完成的动作），plan_version 递增并留历史。

计划结构复用 V4 的 TaskPlan/PlanStep（JSONL 兼容），不做推倒重建。
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any

from src.agent.planner import PlanStep, TaskPlan
from src.agent.v5.capability_resolver import CapabilityResolver
from src.agent.v5.intent import (
    ARTIFACT_QUERY,
    COLLECT,
    DENTAL_ANALYSIS,
    DENTAL_WORKFLOW,
    EXPORT,
    IMAGING_RESULT,
    JAW_CLASSIFY,
    MISSING_ANALYSIS,
    MODEL_INSPECT,
    QC,
    QC_REPORT,
    RESTORATION_PLAN,
    RESTORATION_RECORD,
    RESTORATION_STATUS,
    SEGMENTATION,
    TASK_STATUS,
    VALIDATE_INPUT,
    WORKFLOW,
)


class PlanningError(Exception):
    pass


def _sample_id_from_dir(out_dir: str | None) -> str:
    return Path(out_dir).name if out_dir else ""


def _registered_sample_input(root_dir: str | Path, sample_id: str | None) -> str | None:
    """P4 自主性修复：从已登记病例的 manifest 解析原始网格输入路径。

    规则规划器此前只认「本次会话上传的文件」，用户对已存在病例说
    「帮我把病例 X 的下颌分割出来」会被 fail-closed 拒绝（缺少输入文件）。
    这里读取 output/<sample_id>/manifest.json 的 input.path（登记时的真实
    事实，不推断不伪造），存在且文件在盘上才返回；否则 None 维持原错误。
    """
    sid = str(sample_id or "").strip()
    if not sid:
        return None
    manifest = Path(root_dir).expanduser() / "output" / sid / "manifest.json"
    try:
        if not manifest.is_file():
            return None
        data = json.loads(manifest.read_text(encoding="utf-8"))
        path = str((data.get("input") or {}).get("path") or "").strip()
        return path if path and Path(path).is_file() else None
    except Exception:  # noqa: BLE001 —— 解析失败维持原错误路径
        return None


def _rel_to_root(path: str | None, root_dir: str | Path) -> str | None:
    """把输入路径归一为「相对隔离根」的形式；越界或定位不到则返回 None。

    解析顺序（都不做存在性伪造）：
      1. 已是绝对路径 → 直接尝试相对化；
      2. 相对路径 → 先按 `root_dir/<path>` 解析（用户口语里的路径通常相对工作区）；
      3. 再按仓库根解析（CLI/测试常用 CWD 相对路径）。

    `validate_imaging_input` / `collect_imaging_result` 只接受相对路径
    （`safe_join` 拒绝绝对路径），因此必须在规划期归一，不能把绝对路径
    直接塞进 args —— 否则会被路径守卫正确拒绝，看起来像"工具坏了"。
    """
    if not path:
        return None
    root = Path(root_dir).expanduser().resolve()
    candidate = Path(path).expanduser()
    repo_root = Path(__file__).resolve().parents[3]
    attempts: list[Path] = []
    if candidate.is_absolute():
        attempts.append(candidate)
    else:
        attempts.append(root / candidate)
        attempts.append(repo_root / candidate)
    for item in attempts:
        try:
            return item.resolve().relative_to(root).as_posix()
        except (ValueError, OSError):
            continue
    return None


def _last_segmentation_sample(context) -> str | None:
    """从上下文已完成的步骤结果里取最近一次分割的 sample_id。

    只认真实执行过的 `run_segmentation` succeeded 记录；不做文本猜测，
    也不从 artifacts 里凑一个名字（那可能不是产物目录）。
    """
    for row in reversed(list(getattr(context, "results", None) or [])):
        if row.get("tool_id") == "run_segmentation" and row.get("ok"):
            out_dir = (row.get("summary") or {}).get("output_dir")
            if out_dir:
                return Path(str(out_dir)).name
    return None


def _new_plan(goal: str, kind: str, steps: list[PlanStep],
              version: int = 1) -> TaskPlan:
    return TaskPlan(
        plan_id=f"plan_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}",
        goal=goal, kind=kind, steps=steps, plan_version=version,
        created_at=time.strftime("%Y-%m-%d %H:%M:%S"))


class V5Planner:
    def __init__(self, resolver: CapabilityResolver) -> None:
        self._resolver = resolver

    # ------------------------------------------------------------------
    # 2-D：动态生成计划
    # ------------------------------------------------------------------

    def build_plan(self, intent, context) -> TaskPlan:
        """按意图生成计划；步骤依赖与确认节点由真实工具能力决定。

        - 工具 requires_confirmation=True → 步骤标记 needs_confirmation
          （PlanStep 语义：执行前等待用户确认）；
        - 能力不可用（UNAVAILABLE/NOT_IMPLEMENTED）→ PlanningError，
          由上层转述限制（不编造能力）。
        """
        goal = intent.goal
        kind = intent.kind
        sample = intent.sample_id or context.sample_id
        input_path = intent.input_path or context.latest_file()

        if kind in (SEGMENTATION, WORKFLOW) and not input_path:
            # P4 自主性修复：已登记病例 → 用 manifest 里的原始网格输入，
            # 不再要求用户重复上传（医学事实来自登记 manifest，不推断）。
            input_path = _registered_sample_input(context.root_dir, sample)
            if not input_path and kind == SEGMENTATION:
                raise PlanningError("缺少输入文件（.obj/.stl/.ply）")

        steps: list[PlanStep] = []

        # ── M3-C：影像专用意图（各自独立、最小步骤） ──────────────
        if kind == VALIDATE_INPUT:
            rel = _rel_to_root(input_path, context.root_dir)
            if not rel:
                raise PlanningError(
                    "文件校验需要位于项目根目录内的输入文件；"
                    "请通过上传入口先上传，或提供相对路径")
            steps.append(self._step(
                "validate", "validate", {"path": rel},
                "校验输入文件：格式白名单 / 大小上限 / 网格解析 / SHA-256"))
            return _new_plan(goal, kind, steps)

        if kind == ARTIFACT_QUERY:
            args = {"sample_id": sample} if sample else {}
            steps.append(self._step(
                "artifacts", "artifacts", args,
                "查询已登记的医学影像产物（按样本/FDI）"))
            return _new_plan(goal, kind, steps)

        if kind == IMAGING_RESULT:
            target = sample or _sample_id_from_dir(
                _last_segmentation_sample(context))
            if not target:
                raise PlanningError(
                    "还没有可查看的分割结果。请先执行牙齿分割并登记产物"
                    "（collect），或指定 sample_id。")
            steps.append(self._step(
                "manifest", "manifest", {"sample_id": target},
                "读取后端生成的视口 manifest 并校验契约"))
            steps.append(self._step(
                "artifacts", "artifacts", {"sample_id": target},
                "列出该样本已登记的产物", depends_on=["manifest"]))
            return _new_plan(goal, kind, steps)

        if kind == QC_REPORT:
            target = sample or _sample_id_from_dir(
                _last_segmentation_sample(context))
            if not target:
                raise PlanningError(
                    "还没有可查询的 QC 报告。请先执行分割并登记产物，"
                    "或指定 sample_id。")
            steps.append(self._step(
                "qc_report", "qc_report", {"sample_id": target},
                "查询持久化 QC 报告（input/result/output/task 四类）"))
            return _new_plan(goal, kind, steps)

        if kind == COLLECT:
            # 登记已有分割产物：不重新分割，只做「扫描 → 登记 → QC → manifest」。
            # 有副作用（写产物库与视口 manifest），因此需要确认。
            target = sample or _sample_id_from_dir(
                _last_segmentation_sample(context))
            if not target:
                raise PlanningError(
                    "登记产物需要指定 sample_id（已完成分割的病例目录），"
                    "或先完成一次分割。")
            collect_args: dict[str, Any] = {"sample_id": target}
            rel_input = _rel_to_root(input_path, context.root_dir)
            if rel_input:
                collect_args["input_path"] = rel_input
            steps.append(self._step(
                "collect", "collect", collect_args,
                "登记分割产物并生成三维结果 manifest（需确认）",
                needs_confirm=True))
            return _new_plan(goal, kind, steps)

        # ── M3-E：牙科只读分析（缺牙 / 跨距 / 修复几何建议） ─────────
        # 只读工具，无副作用、无需确认票据；因此这里**不设** needs_confirm。
        # 复用已分割产物（dental_case_pipeline 内部 run_full_chain 的 reuse
        # 模式），不重跑模型、不写记录。
        if kind == DENTAL_ANALYSIS:
            state = self._resolver.resolve_action("dental_analysis")
            if not self._resolver.is_usable("dental_analysis"):
                raise PlanningError(
                    "牙科全链路分析能力当前不可用："
                    + (state.get("reason") or "工具状态非 AVAILABLE"))
            target = sample or _sample_id_from_dir(
                _last_segmentation_sample(context))
            if not target:
                raise PlanningError(
                    "缺牙 / 跨距 / 修复几何分析基于**已完成分割的病例产物**，"
                    "无法直接在原始网格上执行。请先分割该病例，"
                    "或指定一个已有产物的 sample_id。")
            steps.append(self._step(
                "dental", "dental_analysis",
                {"sample_id": target,
                 "jaw": getattr(intent, "jaw", None) or "auto",
                 "include_findings": False},
                "牙科全链路分析（只读）：缺牙判断 + 可用跨度 + 邻牙倾斜 + "
                "修复几何建议（复用已分割产物，不重跑模型）"))
            return _new_plan(goal, kind, steps)

        # ── M3-E/scale-out：缺牙七态报告 + 修复记录/方案 + 多工具组合 ──
        if kind in (MISSING_ANALYSIS, RESTORATION_STATUS, RESTORATION_PLAN,
                    RESTORATION_RECORD, DENTAL_WORKFLOW):
            return self._build_dental_plan(intent, context, goal, kind)

        if kind == TASK_STATUS:
            args: dict[str, Any] = {"limit": 10}
            if sample:
                args["sample_id"] = sample
            steps.append(self._step(
                "tasks", "task_history", args, "查询真实任务历史（不编造）"))
            return _new_plan(goal, kind, steps)

        if kind == EXPORT:
            export_kind = getattr(intent, "export_kind", None) or "report"
            target = sample or _last_segmentation_sample(context)
            if not target:
                raise PlanningError(
                    "导出需要指定 sample_id，或先完成一次分割并登记产物。")
            if export_kind == "artifacts":
                steps.append(self._step(
                    "export_artifacts", "export_artifacts",
                    {"sample_id": target},
                    "打包导出该样本的产物 zip（需确认）",
                    needs_confirm=True))
            else:
                steps.append(self._step(
                    "inspect", "inspect", {"sample_id": target},
                    "读取病例信息与产物概况"))
                steps.append(self._step(
                    "export", "export", {"sample_id": target},
                    "打包导出病例报告", depends_on=["inspect"]))
            return _new_plan(goal, kind, steps)

        # ── 原有链路 ────────────────────────────────────────────
        if kind in (MODEL_INSPECT, WORKFLOW, QC) and sample:
            steps.append(self._step("inspect", "inspect",
                                    {"sample_id": sample},
                                    "读取病例信息与产物概况"))
        if kind in (JAW_CLASSIFY, WORKFLOW) and (input_path or sample):
            steps.append(self._step("jaw", "jaw",
                                    {"input_path": input_path or ""},
                                    "判断上/下颌"))
        if kind in (SEGMENTATION, WORKFLOW):
            if not self._resolver.is_usable("segment"):
                raise PlanningError("分割能力当前不可用："
                                    + (self._resolver.resolve_action("segment")
                                       .get("reason") or ""))
            out_dir = None
            if input_path:
                from src.agent.planner import unique_output_dir
                out_dir = unique_output_dir(input_path, context.root_dir)
            # P4 一致性修复：collect/QC/导出必须指向**本次分割的真实产物目录**
            # （unique_output_dir 的新目录），而不是语义上的旧 sample 名——
            # 否则登记的牙位/产物会挂在旧病例名下，编号与真实产物不一致。
            # executor 的 _backfill_sample_id 仍会在 segment 成功后用结果真值
            # 兜底填空 sample_id（预测与真值不一致时以真值为准）。
            target_sample = _sample_id_from_dir(out_dir) or sample
            steps.append(self._step("segment", "segment",
                                    {"input_path": input_path or "",
                                     "jaw": getattr(intent, "jaw", None) or "auto",
                                     "mode": getattr(intent, "mode", None) or "auto",
                                     "output_dir": out_dir},
                                    "执行牙齿分割（需确认）",
                                    needs_confirm=True))
            # M3-C：分割成功后必须把真实产物登记 + 生成视口 manifest，
            # 否则前端拿不到结果。此步有副作用（写产物库与 manifest），
            # 因此同样需要一次独立确认（不复用 segment 的票据）。
            if target_sample:
                collect_args: dict[str, Any] = {"sample_id": target_sample}
                rel_input = _rel_to_root(input_path, context.root_dir)
                if rel_input:
                    collect_args["input_path"] = rel_input
                steps.append(self._step(
                    "collect", "collect", collect_args,
                    "登记分割产物并生成三维结果 manifest（需确认）",
                    needs_confirm=True, depends_on=["segment"]))
            if target_sample:
                steps.append(self._step("qc", "qc",
                                        {"sample_id": target_sample},
                                        "分割结果质量检查",
                                        depends_on=["collect"]
                                        if any(s.step_id == "collect"
                                               for s in steps) else ["segment"]))
                # G-3B：分割链最后一环 = 磁盘级结果自检（只读）。程序质检 PASS
                # ≠ 产物真实完整：verify 双向核对 manifest FDI ↔ STL/GLB ↔ 登记
                # 库。自检失败会让计划以 failed 收场并如实告知，不谎报成功。
                if self._resolver.is_usable("verify"):
                    steps.append(self._step(
                        "verify", "verify_sample_artifacts",
                        {"sample_id": target_sample},
                        "分割产物自检（FDI/文件成对/一致性）",
                        depends_on=["collect"] if any(
                            s.step_id == "collect" for s in steps)
                        else ["segment"]))
        if kind in (QC,) and sample:
            steps.append(self._step("qc", "qc", {"sample_id": sample},
                                    "质量检查"))
        if kind == QC and not sample:
            # 真实业务约束：QC 检查的是分割产物，不是原始输入文件
            raise PlanningError(
                "质量检查依赖分割产物。当前病例还没有分割结果，"
                "请先要求分割该病例（例如「分割这个病例的牙齿并检查质量」），"
                "分割完成后再执行质量检查。")
        if kind == WORKFLOW and (sample or steps):
            steps.append(self._step("export", "export",
                                    # P4 一致性：分割型工作流导出**新产物**目录
                                    {"sample_id": target_sample or sample or ""},
                                    "打包导出报告",
                                    depends_on=[s.step_id for s in steps[-1:]]))

        if not steps:
            if kind in (MODEL_INSPECT, QC) and input_path and not sample:
                raise PlanningError(
                    "病例检视和质量检查基于已导入系统的病例数据"
                    "（sample_id），暂不支持直接检视原始文件。"
                    "您可以先要求分割该病例（分割完成后会生成可检视的"
                    "病例数据），或使用「导入病例」将文件纳入系统。")
            raise PlanningError("无法为该目标生成可执行步骤")
        return _new_plan(goal, kind, steps)

    # ------------------------------------------------------------------
    # M3-E：牙科工具计划（单一入口，避免每条意图重复接线）
    # ------------------------------------------------------------------

    def _build_dental_plan(self, intent, context, goal: str,
                           kind: str) -> TaskPlan:
        """按牙科动作序列生成步骤；能力不可用/参数不足一律 PlanningError。

        只读动作（pipeline/restoration_status）不设确认；写动作
        （missing_analysis/restoration_record/restoration_plan）由工具自身的
        ``requires_confirmation`` 决定，`_step` 会落成 needs_confirmation。
        """
        target = (intent.sample_id or context.sample_id
                  or _sample_id_from_dir(_last_segmentation_sample(context)))
        if not target:
            raise PlanningError(
                "牙科任务需要指定 sample_id（已完成分割的病例目录），"
                "或先完成一次分割/指定已有产物的病例。")

        ops = list(getattr(intent, "dental_ops", None) or [])
        if not ops:
            ops = {
                MISSING_ANALYSIS: ["missing_analysis"],
                RESTORATION_STATUS: ["restoration_status"],
                RESTORATION_RECORD: ["restoration_record"],
                RESTORATION_PLAN: ["restoration_plan"],
                DENTAL_WORKFLOW: ["pipeline"],
            }.get(kind, [])

        # 修复记录写入参数必须齐备：缺一即拒绝规划，不替用户补医学事实。
        if "restoration_record" in ops:
            lacking = [name for name, value in (
                ("牙位 FDI", getattr(intent, "fdi", None)),
                ("修复体类型", getattr(intent, "restoration_type", None)),
                ("需求状态", getattr(intent, "need_status", None)),
            ) if value is None]
            if lacking:
                raise PlanningError(
                    "修复记录写入缺少必要参数："
                    + "、".join(lacking)
                    + "。请按“记录病例 <sample_id> 牙位 36 已确认需要补牙，"
                      "修复类型充填”这样的形式补充后重试。")

        steps: list[PlanStep] = []
        previous: list[str] = []
        for op in ops:
            if op == "pipeline":
                step = self._dental_step(
                    "dental", "dental_analysis",
                    {"sample_id": target,
                     "jaw": getattr(intent, "jaw", None) or "auto",
                     # G12：带上逐牙位证据，摘要才能解释“哪颗牙缺”。
                     "include_findings": True},
                    "牙科全链路分析（只读）：缺牙 + 跨度 + 邻牙倾斜 + "
                    "修复几何建议（复用已分割产物）",
                    depends_on=previous)
            elif op == "missing_analysis":
                step = self._dental_step(
                    "missing", "missing_analysis",
                    {"sample_id": target,
                     "jaw": getattr(intent, "jaw", None) or "auto",
                     "save_report": True},
                    "七态缺牙分析（写报告，需确认）",
                    depends_on=previous)
            elif op == "restoration_status":
                step = self._dental_step(
                    "restoration_status", "restoration_status",
                    {"sample_id": target},
                    "读取牙位修复现状与补牙需求清单（只读）",
                    depends_on=previous)
            elif op == "restoration_record":
                step = self._dental_step(
                    "restoration_record", "restoration_record",
                    {"sample_id": target,
                     "fdi": int(intent.fdi),
                     "restoration_type": intent.restoration_type,
                     "need_status": intent.need_status},
                    "写入牙位修复记录（需确认）",
                    depends_on=previous)
            elif op == "restoration_plan":
                step = self._dental_step(
                    "restoration_plan", "restoration_plan",
                    {"sample_id": target},
                    "生成修复方案记录单（需确认；仅汇编医生确认记录）",
                    depends_on=previous)
            else:
                raise PlanningError(f"未知的牙科动作：{op}")
            steps.append(step)
            previous = [step.step_id]
        if not steps:
            raise PlanningError("无法为该牙科目标生成可执行步骤")
        return _new_plan(goal, kind, steps)

    def _dental_step(self, step_id: str, action_alias: str,
                     args: dict[str, Any], description: str,
                     depends_on: list[str] | None = None) -> PlanStep:
        """能力门禁 + 真实工具解析；不可用即 PlanningError（不编造）。"""
        state = self._resolver.resolve_action(action_alias)
        if not self._resolver.is_usable(action_alias):
            raise PlanningError(
                f"牙科能力 {action_alias} 当前不可用："
                + (state.get("reason") or "工具状态非 AVAILABLE"))
        return self._step(step_id, action_alias, args, description,
                          depends_on=depends_on)

    # ------------------------------------------------------------------
    # 2-F：重规划（失败 / 用户改目标）
    # ------------------------------------------------------------------

    def replan(self, previous: TaskPlan, new_goal: str | None = None,
               drop_steps: list[str] | None = None,
               context=None) -> TaskPlan:
        """生成下一版本计划：
        - plan_version + 1，plan_id 新分配（历史版本留存在 context）；
        - 已 succeeded 的步骤按 (action, args) 等价保留，不重复执行；
        - drop_steps 中的步骤（如不可用能力）被移除；
        - new_goal 变更目标文本但保留可复用步骤。
        """
        version = (previous.plan_version or 1) + 1
        goal = new_goal or previous.goal

        # M3-C：目标里显式改变了执行参数（如「改成 no_cut 模式」）时，
        # 只改 goal 文本是不够的——旧步骤的 args 还停在旧参数上，执行出来
        # 仍是旧行为。此处按新目标重建计划，再把「参数完全相同且已成功」
        # 的步骤状态并回去，既不重复已完成动作，也不悄悄沿用旧参数。
        if new_goal and context is not None:
            from src.agent.v5.intent import classify
            fresh = classify(new_goal, context.root_dir,
                             context_files=context.files)
            if fresh.kind in (previous.kind, VALIDATE_INPUT) and not fresh.missing:
                try:
                    rebuilt = self.build_plan(fresh, context)
                except PlanningError:
                    rebuilt = None
                if rebuilt is not None and rebuilt.steps:
                    for step in rebuilt.steps:
                        match = next(
                            (p for p in previous.steps
                             if p.action == step.action
                             and p.status == "succeeded"
                             and dict(p.args) == dict(step.args)), None)
                        if match is not None:
                            step.status = "succeeded"
                            step.result = match.result
                    return _new_plan(new_goal, previous.kind, rebuilt.steps,
                                     version=version)

        kept: list[PlanStep] = []
        for step in previous.steps:
            if step.step_id in (drop_steps or []):
                continue
            if step.status == "succeeded":
                retained = PlanStep(
                    step_id=step.step_id, action=step.action,
                    args=dict(step.args),
                    description=step.description,
                    depends_on=list(step.depends_on),
                    status="succeeded", result=step.result,
                    optional=step.optional)
                kept.append(retained)
            elif step.status in ("failed", "skipped"):
                retained = PlanStep(
                    step_id=step.step_id, action=step.action,
                    args=dict(step.args), description=step.description,
                    depends_on=list(step.depends_on), status="pending",
                    optional=step.optional)
                kept.append(retained)
            elif step.status in ("needs_confirmation", "pending", "running"):
                # B005-R02（D3）：重规划不得把需确认步骤降级为 pending 绕过确认——
                # 原需确认步骤（或其工具仍要求确认）在新版本计划中必须重新落
                # needs_confirmation，等待新一轮服务端凭据授权。
                still_needs_confirm = (
                    step.status == "needs_confirmation"
                    or bool(self._resolver.resolve_action(
                        step.action).get("requires_confirmation")))
                retained = PlanStep(
                    step_id=step.step_id, action=step.action,
                    args=dict(step.args), description=step.description,
                    depends_on=list(step.depends_on),
                    status="needs_confirmation" if still_needs_confirm
                    else "pending",
                    optional=step.optional)
                kept.append(retained)
            else:  # 未知状态：保守保留原样
                kept.append(PlanStep.from_dict(step.to_dict()))
        plan = _new_plan(goal, previous.kind, kept, version=version)
        return plan

    # ------------------------------------------------------------------

    def _step(self, step_id: str, action_alias: str, args: dict[str, Any],
              description: str, needs_confirm: bool = False,
              depends_on: list[str] | None = None) -> PlanStep:
        state = self._resolver.resolve_action(action_alias)
        tool_id = state.get("tool_id")
        confirm = needs_confirm or bool(state.get("requires_confirmation"))
        return PlanStep(
            step_id=step_id, action=tool_id or action_alias,
            args=args, description=description,
            depends_on=depends_on or [],
            status="needs_confirmation" if confirm else "pending")
