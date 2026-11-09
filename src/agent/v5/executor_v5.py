# -*- coding: utf-8 -*-
"""V5 Phase 2-E / 2-F：统一执行器与结果评估。

- 全部调用经 Phase 1.2 UnifiedToolService（ToolCallRequest/ToolCallResult，
  统一校验/权限/超时/审计）；
- 每步执行后评估（Evaluator）：分割必须真实成功且牙数>0 才算成功，
  QC FAIL 不算合格，文件不存在不继续依赖；
- 失败处理：能力缺失 → 建议重规划（剔除不可用步骤）；普通失败 →
  标记失败供上层决定重试/重规划/上报；不向用户谎报成功。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from src.agent.tools.protocol import ToolCallRequest, ToolCallResult
from src.agent.tools.unified import UnifiedToolService
from src.agent.v5.planner_v5 import V5Planner


@dataclass
class ExecutionReport:
    plan_id: str
    plan_version: int
    status: str                      # completed/failed/waiting_confirmation
    steps: list[dict[str, Any]] = field(default_factory=list)
    failures: list[dict[str, Any]] = field(default_factory=list)
    needs_confirm_step: str | None = None
    replan_hint: str | None = None   # 建议的重规划原因

    def to_dict(self) -> dict[str, Any]:
        return {
            "plan_id": self.plan_id, "plan_version": self.plan_version,
            "status": self.status, "steps": self.steps,
            "failures": self.failures,
            "needs_confirm_step": self.needs_confirm_step,
            "replan_hint": self.replan_hint,
        }


class V5Executor:
    def __init__(self, unified: UnifiedToolService,
                 on_event: Callable[[dict[str, Any]], None] | None = None
                 ) -> None:
        self._unified = unified
        self._on_event = on_event or (lambda event: None)

    # ------------------------------------------------------------------

    def execute(self, plan, context,
                confirmed_steps: "set[str] | None" = None,
                should_cancel: Callable[[], bool] | None = None,
                on_event: Callable[[dict[str, Any]], None] | None = None
                ) -> ExecutionReport:
        """执行计划。

        - needs_confirmation 步骤：不在 confirmed_steps 集合内则暂停等待
          （2-G 用户控制权；B005-R02：集合由调用方凭服务端 ConfirmationLedger
          消费凭据后构造——一次确认只放行一个步骤，集合内授权即移除）；
        - 已 succeeded 步骤直接跳过（重规划后不重复成功步骤）；
        - 每步结果写入 context（2-B）并评估；
        - on_event：本次调用的局部事件回调（A1：按 task_id 转发落库），
          未提供时回退实例级回调。
        """
        confirmed = set(confirmed_steps or ())
        emit = on_event or self._on_event
        report = ExecutionReport(plan_id=plan.plan_id,
                                 plan_version=plan.plan_version,
                                 status="running")
        for step in plan.steps:
            if should_cancel and should_cancel():
                step.status = "skipped"
                report.status = "cancelled"
                emit({"type": "step_skipped", "step": step.step_id,
                                "reason": "用户取消"})
                break
            if step.status == "succeeded":
                report.steps.append({"step_id": step.step_id,
                                     "status": "succeeded", "skipped_exec": True})
                continue
            if step.status == "needs_confirmation" and step.step_id not in confirmed:
                report.status = "waiting_confirmation"
                report.needs_confirm_step = step.step_id
                emit({"type": "step_needs_confirmation",
                                "step": step.step_id})
                return report
            if step.status == "skipped":
                report.steps.append({"step_id": step.step_id,
                                     "status": "skipped"})
                continue

            # 依赖检查：前置失败则本步跳过
            bad_deps = [d for d in step.depends_on
                        if any(s["step_id"] == d and s["status"] != "succeeded"
                               for s in report.steps)]
            if bad_deps:
                step.status = "skipped"
                step.error = f"依赖未满足：{','.join(bad_deps)}"
                report.steps.append({"step_id": step.step_id,
                                     "status": "skipped",
                                     "reason": step.error})
                continue

            step.status = "running"
            emit({"type": "step_started", "step": step.step_id,
                            "tool": step.action})
            started = time.perf_counter()
            # B005-R02：确认授权逐步骤判定——仅确认集合内的步骤以 confirm=True
            # 调用；授权即从集合移除（单次），未确认步骤 confirm=False，
            # ToolExecutor 的门禁（confirmation_required）兜底拦截。
            step_confirmed = step.step_id in confirmed
            confirmed.discard(step.step_id)
            result = self._unified.call(ToolCallRequest(
                tool_id=step.action, arguments=dict(step.args),
                task_id=plan.plan_id, caller="v5_executor",
                confirm=step_confirmed))
            duration_ms = (time.perf_counter() - started) * 1000.0

            verdict = self._evaluate(step, result)
            if verdict["ok"]:
                step.status = "succeeded"
                step.result = result.data
                report.steps.append({"step_id": step.step_id,
                                     "status": "succeeded",
                                     "tool_id": step.action,
                                     "duration_ms": duration_ms,
                                     "summary": verdict["summary"]})
                emit({"type": "step_succeeded", "step": step.step_id})
            else:
                step.status = "failed"
                step.error = verdict["reason"]
                report.failures.append({"step_id": step.step_id,
                                        "tool_id": step.action,
                                        "error_code": result.error_code,
                                        "reason": verdict["reason"]})
                report.steps.append({"step_id": step.step_id,
                                     "status": "failed",
                                     "error_code": result.error_code,
                                     "reason": verdict["reason"]})
                emit({"type": "step_failed", "step": step.step_id,
                                "reason": verdict["reason"]})
                if verdict.get("replan_hint"):
                    report.replan_hint = verdict["replan_hint"]
                report.status = "failed"
                return report  # 失败即停（后续步骤留待重规划）

            # 分割成功后把真实 sample_id 回填给后续依赖步骤（qc / export）。
            # 旧 planner 有此语义，V5 执行器缺失 → qc 拿到空 sample_id，
            # run_full_qc("") 必然判 FAIL，任务被误判失败。
            if step.action == "run_segmentation":
                self._backfill_sample_id(plan, step, result.data)

            context.note_result(step.step_id, step.action, True,
                                verdict["summary"])
            for ref in verdict.get("artifacts", []):
                context.note_artifact(ref)

        if report.status == "running":
            report.status = "completed"
        return report

    # ------------------------------------------------------------------
    # 分割产物标识回填（qc / export 的 sample_id 真相来自工具结果）
    # ------------------------------------------------------------------

    @staticmethod
    def _backfill_sample_id(plan, current_step, data: Any) -> None:
        """把分割结果的 sample_id 填给尚未执行、声明了 sample_id 的步骤。"""
        data = data if isinstance(data, dict) else {}
        sample_id = str(data.get("sample_id") or "")
        if not sample_id and data.get("output_dir"):
            sample_id = Path(str(data["output_dir"])).name
        if not sample_id:
            return
        for later in plan.steps:
            if later is current_step or later.status == "succeeded":
                continue
            args = getattr(later, "args", None)
            if (isinstance(args, dict) and "sample_id" in args
                    and not args.get("sample_id")):
                args["sample_id"] = sample_id

    # ------------------------------------------------------------------
    # 2-F Evaluator：逐步结果评估（不谎报成功）
    # ------------------------------------------------------------------

    def _evaluate(self, step, result: ToolCallResult) -> dict[str, Any]:
        if not result.ok:
            replan_hint = None
            if result.error_code in ("TOOL_UNAVAILABLE", "TOOL_NOT_FOUND",
                                     "DEPENDENCY_MISSING"):
                replan_hint = f"工具 {result.tool_id} 不可用，建议重规划剔除该步骤"
            return {"ok": False, "reason": (result.error_message
                                            or result.error_code or "执行失败"),
                    "replan_hint": replan_hint}

        data = result.data if isinstance(result.data, dict) else {}
        artifacts: list[str] = []

        if step.action == "run_segmentation":
            # 分割评估：真实成功 + 产物牙数 > 0
            if data.get("status") != "success":
                return {"ok": False,
                        "reason": f"分割未成功：{data.get('status')}"}
            # 契约字段真相：SegmentationResult（src/agent/schemas.py）只有
            # fdi_ids；旧判定只读 teeth/tooth_count，会把 13 颗牙的真实成功
            # 误判为「未检出牙齿」。兼容三种历史形状，避免真实链路被误杀。
            teeth = (data.get("teeth") or data.get("tooth_count")
                     or data.get("fdi_ids") or [])
            count = len(teeth) if isinstance(teeth, list) else teeth
            if not count or int(count) <= 0:
                return {"ok": False, "reason": "分割完成但未检出牙齿"}
            out_dir = data.get("output_dir")
            if out_dir:
                artifacts.append(str(out_dir))
            summary = {"tooth_count": count, "output_dir": out_dir}
            if data.get("fdi_ids"):
                summary["fdi_ids"] = list(data["fdi_ids"])
            return {"ok": True, "summary": summary,
                    "artifacts": artifacts}

        if step.action == "run_quality_control":
            # QC 评估：FAIL 不合格；WARNING 可用但提示
            verdict = data.get("overall") or data.get("verdict")
            if verdict == "FAIL":
                # run_full_qc 只给 overall + reports，没有 failures 字段；
                # 否则会输出「QC 未通过：None」这种无法定位的文案。
                failures = data.get("failures") or [
                    f"{c.get('name')}: {c.get('detail')}"
                    for report in (data.get("reports") or [])
                    for c in (report.get("checks") or [])
                    if c.get("status") == "FAIL"
                ]
                return {"ok": False,
                        "reason": f"QC 未通过：{failures or '存在 FAIL 检查项'}"}
            return {"ok": True, "summary": {"qc": verdict or "PASS"},
                    "artifacts": artifacts}

        if step.action == "get_sample_info":
            if data.get("manifest") is None:
                # manifest 缺失属可解释情况（只读检查），不算失败
                return {"ok": True,
                        "summary": {"manifest": None,
                                    "warnings": data.get("warnings")},
                        "artifacts": artifacts}
            if data.get("sample_dir"):
                artifacts.append(data["sample_dir"])
            return {"ok": True, "summary": {"tooth_count": data.get("tooth_count")},
                    "artifacts": artifacts}

        # 其他工具：ok 即成功，摘要记录键名
        return {"ok": True,
                "summary": {"keys": sorted(data.keys())[:8]},
                "artifacts": artifacts}
