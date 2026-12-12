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

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from src.agent.tools.protocol import ToolCallRequest, ToolCallResult
from src.agent.tools.unified import UnifiedToolService
from src.agent.v5.authorization import get_authority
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
                 on_event: Callable[[dict[str, Any]], None] | None = None,
                 authority: Any | None = None
                 ) -> None:
        self._unified = unified
        self._on_event = on_event or (lambda event: None)
        # P2-A：可注入授权账本（测试隔离）；生产用进程内单例。
        self._authority = authority if authority is not None else get_authority()

    # ------------------------------------------------------------------
    # P1 迁移适配（2B 一次规划常见「知道要判颌、忘带路径」；对 4B 同样稳健）：
    # detect_jaw 空路径 + 病例已知 → 从该病例 manifest 的 input.path 解析真实
    # 网格路径后再执行真实分类器。只读取已登记病例的既有事实，不做捷径推断，
    # 不改变医学真相链；解析失败则维持原错误路径（fail-closed 语义不变）。
    def _resolve_sample_mesh_input(self, sample_id: str | None) -> str:
        sid = str(sample_id or "").strip()
        if not sid:
            return ""
        manifest = Path("output") / sid / "manifest.json"
        try:
            if not manifest.is_file():
                return ""
            data = json.loads(manifest.read_text(encoding="utf-8"))
            path = str((data.get("input") or {}).get("path") or "").strip()
            return path if path and Path(path).is_file() else ""
        except Exception:  # noqa: BLE001 —— 兜底失败不阻断原调用
            return ""

    # ------------------------------------------------------------------
    # P2-A（一次授权执行到底）：工作流级授权的内部票据派生
    # ------------------------------------------------------------------

    def _derive_workflow_grant(self, plan, step, grants: dict[str, str],
                               grant_context: dict[str, Any] | None,
                               emit: Callable[[dict[str, Any]], None],
                               ) -> str:
        """该计划版本已被用户整体确认时，为当前需确认步骤派生内部票据。

        与用户确认同等绑定：principal/conversation 取自 grant_context
        （_prepare_grants 以 session 派生写入），plan_id/version 取当前
        实际执行的计划，参数摘要绑定派生时刻的 step.args——参数漂移即失效。
        派生失败一律返回 ""（fail-closed → 走原暂停语义等待用户确认）。
        """
        gctx = grant_context or {}
        principal = str(gctx.get("principal") or "")
        conversation_id = str(gctx.get("conversation_id") or "")
        if not principal or not conversation_id:
            return ""
        try:
            if not self._authority.workflow_authorized(
                    principal=principal, conversation_id=conversation_id,
                    plan_id=plan.plan_id, plan_version=plan.plan_version):
                return ""
            grant = self._authority.issue(
                principal=principal, conversation_id=conversation_id,
                plan_id=plan.plan_id, plan_version=plan.plan_version,
                step_id=step.step_id, tool_id=step.action,
                arguments=dict(step.args or {}),
                task_id=str(gctx.get("task_id") or ""))
        except Exception:  # noqa: BLE001 —— 派生故障=暂停等用户
            return ""
        grants[step.step_id] = grant.token
        emit({"type": "step_grant_derived", "step": step.step_id,
              "tool": step.action,
              "note": "同一计划已获用户整体确认，服务端自动派生执行凭据"
                      "（一次授权执行到底）"})
        return grant.token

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
            grants = dict(step_grants or {})
            has_grant = step.step_id in grants
            if step.status == "needs_confirmation" and not has_grant \
                    and confirm_step != step.step_id:
                # P2-A（一次授权执行到底）：用户已对该计划版本整体确认过时，
                # 服务端自动派生后续需确认步骤的内部票据继续执行，不再
                # 重复打扰用户。未授权（或派生失败）则维持原暂停语义。
                if not self._derive_workflow_grant(plan, step, grants,
                                                   grant_context, emit):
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
            # P1/P4 迁移适配：参数真相化护栏（2B 常见两类失误，对 4B 同样稳健）：
            #   ① 空路径；② 占位描述语（如「病例 X 的网格文件路径」）。
            # 病例已知 → 从 manifest 的 input.path 解析真实网格路径后再执行，
            # 让真实工具跑真实数据而不是整计划失败；枚举非法值降级为 auto
            # （让下游真实分类器/模式探测定真相，不伪造医学结论）。
            if step.action in ("detect_jaw", "run_segmentation") \
                    and isinstance(step.args, dict):
                raw_path = str(step.args.get("input_path") or "").strip()
                if raw_path and not Path(raw_path).is_file():
                    raw_path = ""     # 占位描述语 → 走 manifest 解析
                if not raw_path:
                    resolved = self._resolve_sample_mesh_input(
                        getattr(context, "sample_id", None))
                    if resolved:
                        step.args["input_path"] = resolved
                        emit({"type": "step_arg_resolved", "step": step.step_id,
                              "tool": step.action,
                              "note": "input_path 由病例 manifest 解析（空/占位符）"})
                if step.action == "run_segmentation":
                    # 非法枚举（如 jaw="14"、"下颌"）→ 交 auto 让真实分类器定真相
                    if str(step.args.get("jaw") or "").strip() not in (
                            "", "lower", "upper", "auto"):
                        step.args["jaw"] = "auto"
                        emit({"type": "step_arg_resolved", "step": step.step_id,
                              "tool": step.action, "note": "jaw 非法枚举 → auto"})
                    if str(step.args.get("mode") or "").strip() not in (
                            "", "auto", "cut", "no_cut"):
                        step.args["mode"] = "auto"
                        emit({"type": "step_arg_resolved", "step": step.step_id,
                              "tool": step.action, "note": "mode 非法枚举 → auto"})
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

            # 把真实 sample_id 回填给后续依赖步骤（qc / export / 牙科链）。
            # 旧 planner 有此语义，V5 执行器缺失 → qc 拿到空 sample_id，
            # run_full_qc("") 必然判 FAIL，任务被误判失败。
            # M3-E/scale-out：不再只认 run_segmentation——任何返回 sample_id
            # 的真实工具（collect / dental_case_pipeline / missing_analysis）
            # 都可以为后续空 sample_id 步骤提供中间结果。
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
        """把上游工具真实返回的 sample_id 填给尚未执行的空 sample_id 步骤。

        只填空值，绝不覆盖规划期已解析的真实参数；来源是工具返回值本身，
        不是文本猜测。牙科多工具链（pipeline → status → plan）依赖此语义。
        """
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

        # ── M3-E：牙科只读分析评估 ─────────────────────────────────
        # 该工具一次聚合「缺牙 → 跨度 → 修复几何 → 碰撞」四段真实算法。
        # 不能落进文件末尾的兜底分支：那只会得到 {"keys":[...]}，把真实
        # 计数/建议丢掉，等于"成功但什么也没说"。
        if step.action == "dental_case_pipeline":
            sample_id = str(data.get("sample_id") or "")
            if not sample_id:
                return {"ok": False, "reason": "牙科分析未返回 sample_id"}
            try:
                teeth = int(data.get("tooth_count") or 0)
            except (TypeError, ValueError):
                teeth = 0
            if teeth <= 0:
                return {"ok": False,
                        "reason": "牙科分析未读到任何牙齿产物（tooth_count=0）"}
            # 结论必须自带"辅助规划"标记：缺了这个标记说明工具契约变了，
            # 宁可失败也不能把可能被误读为诊断的结论当成功返回。
            if data.get("advisory_only") is not True:
                return {"ok": False,
                        "reason": "牙科分析结果缺少 advisory_only 标记，"
                                  "拒绝按可用结论返回"}
            counts = dict(data.get("missing_summary") or {})
            gaps = list(data.get("gaps") or [])
            plans = list(data.get("restoration_plans") or [])
            summary = {
                "sample_id": sample_id,
                "jaw": data.get("jaw"),
                "jaw_source": data.get("jaw_source"),
                "mode": data.get("mode"),
                "tooth_count": teeth,
                "missing_summary": counts,
                "gap_count": len(gaps),
                "gaps": gaps,
                "restoration_plan_count": len(plans),
                "restoration_plans": plans,
                "collision_rate": data.get("collision_rate"),
                "ui_link": data.get("ui_link"),
                "advisory_only": True,
                "note": data.get("note"),
                "warnings": list(data.get("warnings") or []),
            }
            # G12：逐牙位证据若由工具返回（include_findings=True），必须
            # 原样带到步骤摘要，否则上游只能看到计数、无法解释“哪颗缺”。
            findings = list(data.get("findings") or [])
            if findings:
                summary["findings"] = findings
                summary["findings_count"] = len(findings)
                summary["missing_fdi"] = [
                    int(f["fdi"]) for f in findings
                    if str(f.get("state") or "").upper() == "MISSING"
                    and str(f.get("fdi") or "").isdigit()]
            return {"ok": True, "summary": summary, "artifacts": artifacts}

        # ── M3-E/scale-out：缺牙七态报告 / 修复记录与方案 ───────────
        if step.action == "missing_tooth_analysis":
            sample_id = str(data.get("sample_id") or "")
            if not sample_id:
                return {"ok": False, "reason": "缺牙分析未返回 sample_id"}
            if data.get("advisory_only") is not True:
                return {"ok": False,
                        "reason": "缺牙分析结果缺少 advisory_only 标记，"
                                  "拒绝按可用结论返回"}
            findings = list(data.get("findings") or [])
            if not findings:
                return {"ok": False,
                        "reason": "缺牙分析未返回任何牙位结论（findings 为空）"}
            counts = dict((data.get("summary") or {}).get("state_counts") or {})
            if not counts:
                return {"ok": False, "reason": "缺牙分析缺少七态计数（state_counts）"}
            summary = {
                "missing_analysis": True,
                "sample_id": sample_id,
                "jaw": data.get("jaw"),
                "findings_count": len(findings),
                "state_counts": counts,
                "missing": int(counts.get("MISSING") or 0),
                "suspected_missing": int(counts.get("SUSPECTED_MISSING") or 0),
                "undetermined": int(counts.get("UNDETERMINED") or 0),
                "out_of_scan": int(counts.get("OUT_OF_SCAN") or 0),
                "missing_fdi": [
                    int(f["fdi"]) for f in findings
                    if str(f.get("state") or "").upper() == "MISSING"
                    and str(f.get("fdi") or "").isdigit()],
                "report_path": data.get("report_path"),
                "model_info": data.get("model_info"),
                "advisory_only": True,
                "note": data.get("note"),
                "warnings": list(data.get("warnings") or []),
            }
            return {"ok": True, "summary": summary, "artifacts": artifacts}

        if step.action == "restoration_status":
            sample_id = str(data.get("sample_id") or "")
            if not sample_id:
                return {"ok": False, "reason": "修复现状未返回 sample_id"}
            if data.get("advisory_only") is not True:
                return {"ok": False,
                        "reason": "修复现状结果缺少 advisory_only 标记，"
                                  "拒绝按可用结论返回"}
            records = dict(data.get("records") or {})
            needs = dict(data.get("needs") or {})
            summary = {
                "restoration_status": True,
                "sample_id": sample_id,
                "version": int(data.get("version") or 0),
                "record_count": len(records),
                "needs": needs,
                "capability": dict(data.get("capability") or {}),
                "advisory_only": True,
                "note": data.get("note"),
            }
            return {"ok": True, "summary": summary, "artifacts": artifacts}

        if step.action == "restoration_record":
            sample_id = str(data.get("sample_id") or "")
            fdi = data.get("fdi")
            if not sample_id or fdi is None:
                return {"ok": False,
                        "reason": "修复记录写入未返回 sample_id/fdi"}
            summary = {
                "restoration_record": True,
                "sample_id": sample_id,
                "fdi": int(fdi),
                "restoration_type": data.get("restoration_type"),
                "need_status": data.get("need_status"),
                "version": int(data.get("version") or 0),
                "detector_status": data.get("detector_status"),
                "advisory_only": data.get("advisory_only") is True,
                "note": data.get("note"),
            }
            return {"ok": True, "summary": summary, "artifacts": artifacts}

        if step.action == "restoration_plan":
            sample_id = str(data.get("sample_id") or "")
            plan_items = list(data.get("plan_items") or [])
            if not sample_id:
                return {"ok": False, "reason": "修复方案未返回 sample_id"}
            if not plan_items:
                return {"ok": False,
                        "reason": "修复方案未包含任何已确认牙位（plan_items 为空）"}
            if data.get("advisory_only") is not True:
                return {"ok": False,
                        "reason": "修复方案结果缺少 advisory_only 标记，"
                                  "拒绝按可用结论返回"}
            summary = {
                "restoration_plan": True,
                "sample_id": sample_id,
                "plan_path": data.get("plan_path"),
                "plan_item_count": len(plan_items),
                "plan_items": plan_items,
                "check_item_count": len(data.get("check_items") or []),
                "treated_item_count": len(data.get("treated_items") or []),
                "advisory_only": True,
                "note": data.get("note"),
            }
            return {"ok": True, "summary": summary, "artifacts": artifacts}

        if step.action == "verify_sample_artifacts":
            # G-3A 结果自检评估：工具 ok=false 或 problems 非空都判失败——
            # 自检不通过绝不能被「步骤成功」掩盖。牙数提示不是问题（不判失败）。
            if not data.get("ok"):
                problems = list(data.get("problems") or [])
                reason = ("结果自检未通过："
                          + ("；".join(problems[:4]) if problems
                             else "自检工具未给出原因"))
                return {"ok": False, "reason": reason}
            return {"ok": True,
                    "summary": {
                        "sample_id": data.get("sample_id"),
                        "teeth_in_manifest": data.get("teeth_in_manifest"),
                        "fdi_ids": list(data.get("fdi_ids") or []),
                        "jaw": data.get("jaw"),
                        "consistency_ok": data.get("consistency_ok"),
                        "tooth_count_note": data.get("tooth_count_note"),
                    },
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
