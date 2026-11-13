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

    def execute(self, plan, context, confirm_step: str | None = None,
                should_cancel: Callable[[], bool] | None = None,
                on_event: Callable[[dict[str, Any]], None] | None = None,
                step_grants: dict[str, str] | None = None,
                grant_context: dict[str, Any] | None = None
                ) -> ExecutionReport:
        """执行计划。

        M3-A：`confirm_step` 只用于兼容「暂停位置」语义，**不再构成授权**。
        需要确认的步骤必须持有服务端签发的 `step_grants[step_id]` 票据；
        票据由统一 ToolExecutor 在执行时校验并一次性消费。

        - needs_confirmation 步骤：无有效票据则暂停等待（2-G 用户控制权）；
        - 已 succeeded 步骤直接跳过（重规划后不重复成功步骤）；
        - 每步结果写入 context（2-B）并评估；
        - on_event：本次调用的局部事件回调（A1：按 task_id 转发落库），
          未提供时回退实例级回调。
        """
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
            grants = step_grants or {}
            has_grant = step.step_id in grants
            if step.status == "needs_confirmation" and not has_grant \
                    and confirm_step != step.step_id:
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
            # M3-A：不再硬编码 confirm=True。票据由服务端签发，
            # 统一 ToolExecutor 校验并一次性消费；无票据的工具调用会被拒绝。
            token = grants.get(step.step_id)
            # 绑定「实际执行」的计划/版本/步骤，防止重规划后复用旧票据
            ctx = dict(grant_context or {})
            ctx["plan_id"] = plan.plan_id
            ctx["plan_version"] = plan.plan_version
            ctx["step_id"] = step.step_id
            result = self._unified.call(ToolCallRequest(
                tool_id=step.action, arguments=dict(step.args),
                task_id=plan.plan_id, caller="v5_executor",
                confirm=False, confirmation_token=token,
                grant_context=ctx))
            duration_ms = (time.perf_counter() - started) * 1000.0

            verdict = self._evaluate(step, result)
            # M3-C：授权未通过 ≠ 任务失败。
            # 票据缺失/无效/过期/已用/被篡改时，工具**没有被执行**，
            # 因此不能把步骤钉死成 failed（那会让一次错误票据永久破坏
            # 合法用户的确认流程，形成拒绝服务）。这里回到「等待确认」，
            # 由上层重新签发绑定当前计划的新票据。
            # M4-A4 补 ticket_from_other_instance：多 worker 部署里拿到别家
            # 实例的票同样属于「没执行」，同上不能钉成 failed。
            if not verdict["ok"] and (result.error_code or "").lower() in (
                    "confirmation_required", "authorization_denied",
                    "ticket_from_other_instance"):
                step.status = "needs_confirmation"
                report.status = "waiting_confirmation"
                report.needs_confirm_step = step.step_id
                report.failures.append({
                    "step_id": step.step_id, "tool_id": step.action,
                    "error_code": result.error_code,
                    "reason": verdict["reason"], "authorization": True})
                report.steps.append({"step_id": step.step_id,
                                     "status": "needs_confirmation",
                                     "error_code": result.error_code,
                                     "reason": verdict["reason"]})
                emit({"type": "step_authorization_denied",
                      "step": step.step_id,
                      "reason": verdict["reason"]})
                return report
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
            # 牙数有三种真实来源，必须都认：
            #   teeth       部分后端直接给列表
            #   tooth_count 统计字段
            #   fdi_ids     SegmentationResult 的真实字段（只有它必然存在）
            # 只认前两个会让**每一次真实分割**都被判成「未检出牙齿」——
            # 产物已经落盘 14 颗，报告却说没牙。M2/M3 没暴露是因为它们
            # 直接调 backend、绕过了本评估器；G3 真实链路一跑就撞上。
            teeth = (data.get("teeth") or data.get("tooth_count")
                     or data.get("fdi_ids") or [])
            count = len(teeth) if isinstance(teeth, list) else teeth
            if not count or int(count) <= 0:
                return {"ok": False, "reason": "分割完成但未检出牙齿"}
            out_dir = data.get("output_dir")
            if out_dir:
                artifacts.append(str(out_dir))
            summary = {"tooth_count": count, "output_dir": out_dir}
            # 判颌结论要带出去：前端要显示「凭什么判成下颌、有多确信」。
            # 之前只留 tooth_count，detected 在评估阶段就被丢掉，
            # 上层只能靠已落盘的 manifest 反查。
            detected = data.get("detected")
            if isinstance(detected, dict) and detected:
                summary["detected"] = detected
                summary["jaw"] = detected.get("jaw")
                summary["jaw_confidence"] = detected.get("jaw_confidence")
                summary["low_confidence"] = detected.get("low_confidence")
            if data.get("fdi_ids"):
                summary["fdi_ids"] = list(data["fdi_ids"])
            return {"ok": True, "summary": summary,
                    "artifacts": artifacts}

        if step.action == "run_quality_control":
            # QC 评估：FAIL 不合格；WARNING 可用但提示
            verdict = data.get("overall") or data.get("verdict")
            if verdict == "FAIL":
                # 必须带出真实失败项；只报「FAIL」等于没有反馈
                fails: list[str] = []
                for rep in data.get("reports") or []:
                    for chk in rep.get("checks") or []:
                        if chk.get("status") != "FAIL":
                            continue
                        detail = str(chk.get("detail") or "").strip()
                        fails.append(f"{rep.get('qc_type')}/{chk.get('name')}"
                                     + (f"：{detail}" if detail else ""))
                reason = ("；".join(fails[:4]) if fails
                          else "四类 QC 报告未给出失败明细")
                return {"ok": False,
                        "reason": f"QC 未通过（FAIL）：{reason}"}
            return {"ok": True, "summary": {"qc": verdict or "PASS"},
                    "artifacts": artifacts}

        # ── M3-C：医学影像工具评估 ──────────────────────────────
        if step.action == "detect_jaw":
            # 颌位判断：必须带回真实结论；无结论不得当成功
            jaw = data.get("jaw")
            if not jaw:
                return {"ok": False, "reason": "颌位判断未返回结论"}
            return {"ok": True,
                    "summary": {"jaw": jaw,
                                "confidence": data.get("confidence")},
                    "artifacts": artifacts}

        if step.action == "validate_imaging_input":
            return {"ok": True,
                    "summary": {"format": data.get("format"),
                                "size_bytes": data.get("size_bytes"),
                                "vertices": data.get("vertices"),
                                "faces": data.get("faces")},
                    "artifacts": artifacts}

        if step.action == "collect_imaging_result":
            count = int(data.get("artifact_count") or 0)
            if count <= 0:
                return {"ok": False,
                        "reason": "后处理完成但没有登记到任何产物"}
            viewport = data.get("viewport_manifest") or {}
            qc = data.get("qc") or {}
            # 这一步的产出正是前端渲染三维视口的全部依据，summary 不能只留
            # 一个 artifact_count：
            #   sample_id   —— 前端拿 manifest / 产物列表的入口
            #   qc.types    —— 四类 QC 的各自结论，只报 overall 会让「哪一类
            #                  没过」无从判断
            #   viewport    —— schema / 对象数 / 契约问题，缺了就等于让前端
            #                  再去猜一次
            # 全部取自工具真实返回值，缺字段就如实缺，不补默认值。
            summary: dict[str, Any] = {
                "sample_id": data.get("sample_id"),
                "artifact_count": count,
                "object_count": viewport.get("object_count", 0),
                "qc": {"overall": qc.get("overall"),
                       "types": dict(qc.get("types") or {})},
                "viewport_manifest": {
                    "schema": viewport.get("schema"),
                    "object_count": viewport.get("object_count", 0),
                    "validation_issues": list(
                        viewport.get("validation_issues") or []),
                    "manifest_rel_path": viewport.get("manifest_rel_path"),
                },
                "jaw": data.get("jaw"),
                "mode": data.get("mode"),
                "warnings": list(data.get("warnings") or []),
            }
            return {"ok": True, "summary": summary, "artifacts": artifacts}

        if step.action == "get_viewport_manifest":
            # 查询类：0 对象是**真实的空结果**，不是伪造成功，也不是任务失败
            return {"ok": True,
                    "summary": {"object_count": int(data.get("object_count") or 0),
                                "schema": data.get("schema")},
                    "artifacts": artifacts}

        if step.action in ("list_artifacts",):
            return {"ok": True,
                    "summary": {"count": int(data.get("count") or 0),
                                "total": int(data.get("total") or 0)},
                    "artifacts": artifacts}

        if step.action == "get_qc_report":
            # 查询类：把真实结论原样带出；FAIL/NOT_EVALUATED 不得被包装成 PASS
            return {"ok": True,
                    "summary": {"qc": data.get("overall"),
                                "count": int(data.get("count") or 0)},
                    "artifacts": artifacts}

        if step.action == "export_artifacts":
            count = int(data.get("count") or 0)
            if count <= 0:
                return {"ok": False, "reason": "导出完成但没有产物被打包"}
            return {"ok": True,
                    "summary": {"count": count,
                                "zip_rel_path": data.get("zip_rel_path"),
                                "size_bytes": data.get("size_bytes")},
                    "artifacts": ([data["zip_rel_path"]]
                                  if data.get("zip_rel_path") else [])}

        if step.action == "query_task_history":
            return {"ok": True,
                    "summary": {"total": int(data.get("total") or 0)},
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
            # 键名用 sample_teeth：这是「已有病例里有几颗牙」，
            # 与 run_segmentation 的「刚刚分割出几颗牙」语义不同，
            # 复用 tooth_count 会让摘要把查询说成新分割（虚构结果）。
            return {"ok": True,
                    "summary": {"sample_teeth": data.get("tooth_count")},
                    "artifacts": artifacts}

        if step.action == "export_report":
            return {"ok": True,
                    "summary": {"report_path": data.get("zip_path")
                                or data.get("report_path")},
                    "artifacts": ([data["zip_path"]]
                                  if data.get("zip_path") else [])}

        # 其他工具：ok 即成功，摘要记录键名
        return {"ok": True,
                "summary": {"keys": sorted(data.keys())[:8]},
                "artifacts": artifacts}
