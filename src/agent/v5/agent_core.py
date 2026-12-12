# -*- coding: utf-8 -*-
"""V5 Phase 2：Agent 门面（V5Agent）。

流程：意图理解 → 直答（身份/寒暄/能力/知识）或澄清，
或 动态规划 → 统一执行 → 评估 → 重规划（失败/目标变化）。
用户控制权：需确认步骤暂停等待 confirm；全程事件回调可观测。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from src.agent.config.assistant_identity import identity_text
from src.agent.state_vocab import PLAN_TO_TASK_V5
from src.agent.tools.protocol import ToolCallRequest, ToolCallResult
from src.agent.tools.registry import ToolRegistry
from src.agent.tools.unified import UnifiedToolService
from src.agent.v5.capability_resolver import CapabilityResolver
from src.agent.v5.context import WorkspaceContext
from src.agent.v5.executor_v5 import V5Executor
from src.agent.v5.intent import (
    CAPABILITY,
    CHITCHAT,
    CLARIFICATION,
    IDENTITY,
    KNOWLEDGE,
    RESTORATION,
    SEGMENTATION,
    classify,
)
from src.agent.v5.planner_v5 import PlanningError, V5Planner
from src.agent.v5.authorization import GrantError, get_authority, session_principal
from src.agent.state_vocab import PLAN_TO_TASK_V5


class V5Agent:
    def __init__(self, root_dir: str,
                 registry: ToolRegistry | None = None,
                 on_event: Callable[[dict[str, Any]], None] | None = None,
                 search_handler: Callable[[str], Any] | None = None,
                 task_service: Any | None = None) -> None:
        self.root_dir = root_dir
        self._registry = registry or self._default_registry(root_dir)
        self.unified = UnifiedToolService(self._registry)
        self.resolver = CapabilityResolver(self._registry)
        self.planner = V5Planner(self.resolver)
        self.executor = V5Executor(self.unified, on_event)
        self._search = search_handler
        self._on_event = on_event or (lambda event: None)
        # A1：统一任务落库入口（TaskService），None 时保持原内存行为（测试兼容）
        self._service = task_service
        # M3-A：统一服务端确认授权账本（票据签发/消费/撤销）
        self._authority = get_authority()
        # 中央智能决策引擎（4B）：auto 模式下尽力决策、失败回退规则
        from src.agent.v5.brain.engine import V5Brain
        self.brain = V5Brain(root_dir, self._registry, self.resolver)

    @staticmethod
    def _default_registry(root_dir: str) -> ToolRegistry:
        from src.agent.tools.v5_registry import build_v5_registry
        return build_v5_registry(root_dir)

    # ------------------------------------------------------------------
    # 主入口：返回结构化响应（不直接面向 HTTP，供上层适配）
    # ------------------------------------------------------------------

    def _prepare_grants(self, context: WorkspaceContext,
                        token: str | None, session_id: str
                        ) -> tuple[dict[str, str], dict[str, Any] | None,
                                   dict[str, Any] | None]:
        """把服务端签发的票据绑定到「当前等待确认的步骤」。

        M3-C：不再假设「全局只有一个待确认步骤」。分割链要确认两次
        （segment → collect），若仍要求唯一，多确认计划将永远推进不下去。
        现在以**票据自身绑定的 step_id** 为准，只校验该步骤确实处于
        待确认状态；票据无效或绑定步骤不在等待列表时返回空授权，
        由统一 ToolExecutor 判定拒绝（不猜测、不放行）。

        M5：第三个返回值专门报告「票据属于别的实例」。这种票据在本账本里
        根本不存在，`inspect()` 只会说「查不到」，于是主链路给出的是含糊的
        「票据无效」，A4 在 Executor 侧加的 `ticket_from_other_instance`
        诊断永远走不到——多 worker 部署恰恰最需要说清这一种拒绝。
        """
        if not token:
            return {}, None, None
        # `accepts()` 只在**能解析出实例前缀且与本实例不同**时返回 False；
        # 无法解析的伪造字符串会被放行到后面的「票据不存在」路径，
        # 所以这里不会把伪造票据误报成跨实例。
        accepts = getattr(self._authority, "accepts", None)
        if callable(accepts) and not accepts(token):
            issuer = getattr(self._authority, "instance_of",
                             lambda t: None)(token) or "?"
            self._authority.reject(token, f"foreign_instance:{issuer}")
            return {}, None, {
                "error_code": "ticket_from_other_instance",
                "issuer": issuer,
                "instance": getattr(self._authority, "instance_id", "?"),
            }
        cur = context.current_plan or {}
        waiting = {str(s.get("step_id")) for s in (cur.get("steps") or [])
                   if s.get("status") == "needs_confirmation"}
        bound = self._authority.inspect(token) or {}
        step_id = str(bound.get("step_id") or "")
        if not step_id:
            # 票据无效/过期/已消费/已撤销：记审计后拒绝，不猜测绑定目标
            self._authority.reject(token, "unknown_expired_or_consumed")
            return {}, None, None
        if step_id not in waiting:
            self._authority.reject(token, f"step_not_waiting:{step_id}")
            return {}, None, None
        return ({step_id: token}, {
            "principal": session_principal(session_id),
            "conversation_id": session_id,
            "task_id": context.current_task_id or "",
        }, None)

    @staticmethod
    def _foreign_ticket_answer(err: dict[str, Any]) -> dict[str, Any]:
        """跨实例票据的拒绝答复：说清是谁签的，而不是「票据无效」。"""
        issuer = str(err.get("issuer") or "?")
        me = str(err.get("instance") or "?")
        return {
            "type": "authorization_denied",
            "text": (f"该确认票据由实例 {issuer} 签发，当前实例 {me} 无法校验；"
                     "本次没有执行任何操作。多实例部署需启用 sticky session，"
                     "或重新发起确认以取得本实例签发的票据。"),
            "data": {"error_code": "ticket_from_other_instance",
                     "issuer": issuer, "instance": me},
        }

    def handle(self, text: str, context: WorkspaceContext,
               confirm_step: str | None = None,
               should_cancel: Callable[[], bool] | None = None,
               confirmation_token: str | None = None,
               session_id: str = ""
               ) -> dict[str, Any]:
        # M3-C：会话标识只能来自服务端。调用方未显式传入时回落到上下文
        # 自带的 conversation_id（同样是服务端分配的），绝不使用客户端
        # 传入的 user_id 或空串——空会话无法签发可审计票据。
        session_id = session_id or context.conversation_id or ""
        # M3-A：票据只能由服务端签发；这里只把「已签发 token」交给 Executor，
        # 客户端提供的裸 confirm_step 不再是授权。
        grants, gctx, auth_error = self._prepare_grants(
            context, confirmation_token, session_id)
        if auth_error:
            # 跨实例票据：直接拒绝并说清原因。若照常往下走，Executor 只会
            # 报「需要确认」并再签一张票，用户会卡在确认↔票据不认的循环里。
            return self._foreign_ticket_answer(auth_error)
        context.last_instruction = text
        intent = classify(text, self.root_dir,
                          context_files=context.files)

        # ---- 直答类 ----
        if intent.kind == IDENTITY:
            return self._answer("identity", identity_text())
        if intent.kind == CHITCHAT:
            return self._answer("chitchat",
                                "你好！我是 RE.0 智能助手。可以直接提出"
                                "目标，例如“分割这个文件”或“检查病例质量”。")
        if intent.kind == CAPABILITY:
            return self._answer("capability", self.resolver.describe(),
                                data={"capabilities": self.resolver.report()})
        if intent.kind == KNOWLEDGE:
            return self._knowledge(intent, context)
        if intent.kind == RESTORATION:
            # M3-E/G6：能力边界按**当前真实工具状态**表述，不沿用旧文案。
            # 事实（capability_report 实测）：restoration_status / _record /
            # _plan 为 AVAILABLE（人工记录与方案汇编通道）；dental_restoration
            # （CAD 修复体设计）与充填体自动检测器仍 NOT_IMPLEMENTED。
            # M3-E/scale-out：这些通道已由规则规划器真实接线，因此文案同时
            # 给出可照做的指令，而不是只声明“未接入”。
            return self._answer(
                "capability_unavailable",
                "牙齿修复的自动设计与自动识别尚未接入：修复 CAD 走商业集成"
                "路线，充填体检测器未研发（dental_restoration 工具状态 "
                "NOT_IMPLEMENTED），所以我不能生成修复体设计，也不能自动"
                "判定某颗牙要不要补。\n"
                "已经真实可用、且与修复相关的部分（均可直接下达）：\n"
                "· 查看修复现状与补牙需求清单（只读）："
                "「查看病例 <sample_id> 的修复现状」；\n"
                "· 写入牙位修复记录（需您确认）：「记录病例 <sample_id> "
                "牙位 36 已确认需要补牙，修复类型充填」；\n"
                "· 生成修复方案记录单（需您确认；只汇编已确认记录）："
                "「生成病例 <sample_id> 的修复方案记录单」；\n"
                "· 基于已分割产物的缺牙判断与修复几何建议（只读辅助规划）："
                "「检查病例 <sample_id> 有没有缺牙」。\n"
                "以上记录/方案都不构成临床诊断，也不是 CAD 指令；"
                "修复体设计需等模型研发完成，届时按既有工具契约接入。")

        # ---- 中央智能决策（Phase 3）：4B 先行，规则回退 ----
        # 规则分类器不认识的消息同样交给 brain——这正是中央智能的意义。
        brain_plan: Any = None
        brain_notes: list[str] = []
        if self.brain.enabled():
            brain_plan, brain_notes, brain_ask, brain_deliver = \
                self._brain_initial_plan(text, context)
            if brain_ask:
                context.pending_question = brain_ask
                return {"type": "clarification", "text": brain_ask,
                        "intent": "brain_ask"}
            if brain_plan is None and brain_deliver:
                if getattr(intent, "kind", "") == SEGMENTATION:
                    # P4 护栏：分割意图不允许 brain 在未执行任何工具时提前交付
                    brain_notes.append("brain_premature_deliver → 回退规则规划器")
                else:
                    return self._answer("brain_deliver", brain_deliver,
                                        data={"brain_notes": brain_notes})

        # ---- 任务类 ----
        plan = brain_plan
        # P4 计划级护栏：分割意图的核心写动作（run_segmentation）必须出现在
        # brain 计划里，否则退规则规划器（其 segment→collect→qc 链完整且
        # 已支持登记病例 manifest 解析）。实测 2B 一次规划常止步 detect_jaw
        # 就提前交付；护栏对 4B 同样成立，不构成模型特判。
        if plan is not None and getattr(intent, "kind", "") == SEGMENTATION \
                and not any(getattr(s, "action", "") == "run_segmentation"
                            for s in (getattr(plan, "steps", None) or [])):
            brain_notes.append(
                "brain_plan_missing_run_segmentation → 回退规则规划器")
            plan = None
        if intent.is_task:
            # 用户在本次指令里明确点名的病例成为「当前工作样本」，
            # 后续「查看结果 / 再检查一次」不必重复报 sample_id。
            if intent.sample_id:
                context.sample_id = intent.sample_id
            if plan is None and intent.missing:
                context.pending_question = "；".join(intent.missing)
                return self._clarify(context, intent)
            if plan is None:
                # G2：规划期阶段提示（无 planning 事件词，见 state_mapper B006R2-R09）；
                # V5Brain 决策耗时较长（W1），PLANNING 提示让前端有真实反馈。
                self._set_phase_hint(context, "planning")
                try:
                    plan = self.planner.build_plan(intent, context)
                except PlanningError as exc:
                    self._set_phase_hint(context, "")
                    return self._answer("plan_rejected", str(exc),
                                        data={"kind": intent.kind,
                                              "brain_notes": brain_notes})
        elif plan is None:
            # ---- 澄清（brain 未接管时的历史行为不变） ----
            question = ("您想完成什么目标？可以要求：查看病例信息、判断上/下颌、"
                        "牙齿分割、质量检查、导出报告。")
            context.pending_question = question
            return self._clarify(context, intent, question)

        context.set_plan(plan.to_dict())
        report, task_id, brain_notes2 = self._execute_plan_flow(
            plan, context, text, grants, gctx, confirm_step,
            should_cancel)
        brain_notes.extend(brain_notes2)
        data = {"plan": plan.to_dict(), "report": report.to_dict()}
        if brain_notes:
            data["brain_notes"] = brain_notes
        if report.status == "waiting_confirmation":
            return self._await_confirmation(plan, report, task_id,
                                            session_id)
        answer_text = self._summarize(plan, report)
        for note in brain_notes:
            if note.startswith("brain_deliver: "):
                answer_text = note[len("brain_deliver: "):]
                break
            if note.startswith("brain_ask: "):
                answer_text = note[len("brain_ask: "):]
                break
        return self._answer(
            "task_result", answer_text, data=data)

    # ------------------------------------------------------------------
    # 中央智能决策（Phase 3）：4B 决策 + 有界观察循环
    # Runtime 约束：模型只出决策；校验/授权/执行全部走既有链路；
    # 循环有界（max_rounds）；失败不自动重执行。
    # ------------------------------------------------------------------

    def _brain_initial_plan(self, text: str, context: WorkspaceContext,
                            ) -> tuple[Any, list[str], str, str]:
        """4B 初始决策。返回 (plan|None, notes, ask_question, deliver_text)。

        模型不可用/输出无效 → (None, notes, "", "")，调用方回退规则规划器；
        回退原因保留在 notes 中随响应暴露（不静默降级）。
        """
        notes: list[str] = []
        if not self.brain.enabled():
            return None, notes, "", ""
        # RE0-GPU-GOVERNANCE M4：4B 决策前 GPU 准入评估（fail-open 纪律——
        # 治理层任何故障都回退旧行为；显存不足时跳过 4B 直接走规则规划，
        # 对话不阻断，延迟不叠压）。
        # 002-M3：准入升级为**跨进程原子预留**（SQLite 租约，reservations.py）——
        # 多进程（Flask/医学/工具）同时读到"充足"并同时启动 GPU 任务的 TOCTOU 竞态
        # 由 BEGIN IMMEDIATE 事务消除；预留窗口=brain 调用生命周期。
        _res_token = None
        try:
            from src.gpu.reservations import get_reservations
            _res = get_reservations().acquire(
                estimated_mb=300, model_id="qwen2_vl_2b",
                task_id=f"brain:{id(context) % 10000}", priority=20,
                ttl_s=330)
            if not _res.get("granted"):
                notes.append(
                    f"gpu_reservation_deny: {_res.get('reason')} "
                    f"budget={_res.get('budget_mb')}MB active={_res.get('active_sum')}MB")
                return None, notes, "", ""
            _res_token = _res.get("request_id")
        except Exception:  # noqa: BLE001 — 治理层故障 = 旧行为
            _res_token = None
        try:
            outcome = self.brain.decide_initial(text, context)
        except Exception as exc:  # noqa: BLE001 — 决策层故障不阻断主链
            notes.append(f"brain_error: {type(exc).__name__}: {exc}"[:200])
            return None, notes, "", ""
        finally:
            if _res_token:
                try:
                    from src.gpu.reservations import get_reservations, REASON_DONE
                    get_reservations().release(_res_token, REASON_DONE)
                except Exception:  # noqa: BLE001
                    pass
        notes.extend(outcome.notes)
        if not outcome.used or outcome.decision is None:
            return None, notes, "", ""
        d = outcome.decision
        if d.action == "ask_user":
            return None, notes, (d.question_to_user or "请补充更多信息。"), ""
        if d.action in ("deliver", "stop"):
            return None, notes, "", (d.summary_for_user
                                     or "该目标当前无法推进。")
        if d.action not in ("plan", "call_tool") or (
                d.action == "plan" and not d.plan_steps):
            notes.append("brain_no actionable plan → 回退规则规划器")
            return None, notes, "", ""
        return outcome.plan, notes, "", ""

    def _execute_plan_flow(self, plan, context: WorkspaceContext,
                           user_text: str, grants, gctx,
                           confirm_step: str | None,
                           should_cancel) -> tuple[Any, str, list[str]]:
        """执行 + 观察决策循环（有界）。返回 (report, task_id, notes)。"""
        notes: list[str] = []
        report: Any = None
        task_id = ""
        max_rounds = 2  # 任务书 §7.3：限制单次循环次数
        for round_no in range(1, max_rounds + 1):
            task_id = self._ensure_task(
                plan, context,
                reason="plan_created" if round_no == 1 else "brain_followup")
            if plan.status == "pending" and all(
                    s.status != "needs_confirmation" for s in plan.steps):
                plan.status = "running"
            self._set_phase_hint(context, "")  # 此后事件流（EXECUTING 等）接管
            report = self.executor.execute(
                plan, context, confirm_step=confirm_step,
                should_cancel=should_cancel,
                on_event=self._task_event_emitter(task_id),
                step_grants=grants, grant_context=gctx)
            self._sync_plan(plan, report)
            self._sync_context_sample(plan, context, task_id)
            context.current_plan = plan.to_dict()
            self._persist_task_state(task_id, plan)
            if report.status == "waiting_confirmation":
                return report, task_id, notes  # 确认流程交既有链路
            if not self.brain.enabled():
                return report, task_id, notes
            try:
                outcome = self.brain.decide_next(user_text, context,
                                                 report, plan)
            except Exception as exc:  # noqa: BLE001
                notes.append(
                    f"brain_observe_error: {type(exc).__name__}"[:160])
                return report, task_id, notes
            notes.extend(outcome.notes)
            d = outcome.decision
            if d is None or not outcome.used:
                return report, task_id, notes
            if report.status == "completed":
                if (d.action == "plan" and d.plan_steps
                        and round_no < max_rounds):
                    follow = self.brain.followup_plan(d, outcome)
                    if follow is not None:
                        notes.append(
                            f"brain_followup: 观察后继续执行 "
                            f"{len(follow.steps)} 步")
                        plan = follow
                        context.set_plan(plan.to_dict())
                        confirm_step = None
                        continue
                notes.append(self._brain_deliver_note(d))
                return report, task_id, notes
            # failed/cancelled：不自动重执行——恢复建议只作为文本
            rec = self.brain.recovery_note(d)
            if rec:
                notes.append(f"brain_recovery_suggestion: {rec[:400]}")
            return report, task_id, notes
        return report, task_id, notes

    @staticmethod
    def _brain_deliver_note(d) -> str:
        if d.action == "ask_user" and d.question_to_user:
            return f"brain_ask: {d.question_to_user[:500]}"
        if d.summary_for_user:
            return f"brain_deliver: {d.summary_for_user[:800]}"
        return ""

    # ------------------------------------------------------------------
    # 等待确认的统一出口 / 重规划入口（2-F）
    # ------------------------------------------------------------------

    def _await_confirmation(self, plan, report, task_id: str,
                            session_id: str) -> dict[str, Any]:
        """等待确认时的统一出口：由服务端签发一次性票据。

        客户端只能原样出示票据，不能自行构造或猜测 step_id。
        handle / replan_and_execute 共用，保证两条路径票据语义一致。
        """
        step = next((s for s in plan.steps
                     if s.step_id == report.needs_confirm_step), None)
        try:
            grant = self._authority.issue(
                principal=session_principal(session_id),
                conversation_id=session_id,
                plan_id=plan.plan_id,
                plan_version=plan.plan_version,
                step_id=report.needs_confirm_step or "",
                tool_id=step.action if step else "",
                arguments=dict(step.args) if step else {},
                task_id=task_id)
        except GrantError as exc:
            # 没有服务端会话标识就签不出可审计票据：
            # 明确拒绝，而不是抛异常让上层拿到 500。
            return self._answer(
                "authorization_denied",
                f"当前会话缺少服务端授权的会话标识，无法签发"
                f"确认票据（{exc}）；该操作未执行。",
                data={"plan": plan.to_dict(),
                      "report": report.to_dict()})
        return self._answer(
            "waiting_confirmation",
            f"步骤 {report.needs_confirm_step} 需要您确认后执行："
            f"{self._describe_step(plan, report.needs_confirm_step)}"
            "（确认一次后，本计划内的后续需确认步骤将自动执行，无需重复确认）",
            data={"plan": plan.to_dict(), "report": report.to_dict(),
                  "confirmation": grant.public_view()})

    def replan_and_execute(self, context: WorkspaceContext,
                           new_goal: str | None = None,
                           drop_steps: list[str] | None = None,
                           confirm_step: str | None = None,
                           confirmation_token: str | None = None,
                           session_id: str = "") -> dict[str, Any]:
        current = context.current_plan
        if not current:
            return self._answer("plan_rejected", "当前没有可调整的计划")
        session_id = session_id or context.conversation_id or ""
        # M3-A：真正的重规划（改目标/删步骤）使旧计划票据全部失效，
        # 防止旧票据在新计划上重放。
        if new_goal or drop_steps:
            self._authority.revoke_plan(str(current.get("plan_id") or ""))
        grants, gctx, auth_error = self._prepare_grants(
            context, confirmation_token, session_id)
        if auth_error:
            return self._foreign_ticket_answer(auth_error)
        from src.agent.planner import TaskPlan
        prev = TaskPlan.from_dict(current)
        plan = self.planner.replan(prev, new_goal=new_goal,
                                   drop_steps=drop_steps, context=context)
        context.set_plan(plan.to_dict())
        task_id = self._ensure_task(plan, context, reason="plan_revised")
        report = self.executor.execute(
            plan, context, confirm_step=confirm_step,
            on_event=self._task_event_emitter(task_id),
            step_grants=grants, grant_context=gctx)
        self._sync_plan(plan, report)
        self._sync_context_sample(plan, context, task_id)
        context.current_plan = plan.to_dict()  # 执行后状态回写上下文
        self._persist_task_state(task_id, plan)
        if report.status == "waiting_confirmation":
            # 重规划后旧票据已被 revoke，必须重新签发绑定新计划的票据，
            # 否则用户改完参数会卡在「需要确认但拿不到票」的死角。
            out = self._await_confirmation(plan, report, task_id, session_id)
            (out.get("data") or {})["replanned"] = True
            return out
        return self._answer(
            "task_result",
            self._summarize(plan, report),
            data={"plan": plan.to_dict(), "report": report.to_dict(),
                  "replanned": True})

    def confirm_and_continue(self, context: WorkspaceContext,
                             step_id: str = "",
                             confirmation_token: str | None = None,
                             session_id: str = "") -> dict[str, Any]:
        """用户确认后继续执行等待中的计划。

        M3-A：必须出示服务端签发的票据；裸 step_id / 客户端布尔标记都不是授权。
        不经过 replan，保证票据绑定的 plan_id / plan_version 不被改变。
        """
        if not confirmation_token:
            return self._answer(
                "authorization_denied",
                "该操作需要服务端签发的确认票据；请重新发起确认流程")
        session_id = session_id or context.conversation_id or ""
        current = context.current_plan
        if not current:
            return self._answer("plan_rejected", "当前没有等待确认的计划")
        grants, gctx, auth_error = self._prepare_grants(
            context, confirmation_token, session_id)
        if auth_error:
            return self._foreign_ticket_answer(auth_error)
        if not grants:
            return self._answer(
                "authorization_denied",
                "确认票据无效、已失效，或与当前待确认步骤不匹配，已拒绝执行")
        if step_id and step_id not in grants:
            return self._answer(
                "authorization_denied",
                "客户端声明的 step_id 与票据绑定不一致，已拒绝执行")
        from src.agent.planner import TaskPlan
        plan = TaskPlan.from_dict(current)
        task_id = context.current_task_id or ""
        # 审查 P2（取消传播，自 main 移植 · CORE-CONTRACT-FUSION-001 P4/P8）：
        # 任务已终态（取消/失败/中断/完成）时票据不得放行。检查在票据
        # 消费（executor 工具门禁）之前完成——票据保持未消费
        # （未消费=未授权）；重规划恢复流不受影响（重规划会把任务状态
        # 置回 WAITING_FOR_CONFIRMATION 并重签新票）。
        if self._service is not None and task_id:
            try:
                task = self._service.tasks.get(task_id) or {}
                if str(task.get("status") or "") in getattr(
                        self._service.tasks, "TERMINAL", set()):
                    return self._answer(
                        "authorization_denied",
                        "任务已终止，确认票据随之作废，操作未执行；"
                        "如需继续请重新发起或重规划任务。",
                        data={"plan": current})
            except Exception:
                pass    # 状态查询失败不阻断正常确认流（fail open 于查询、fail closed 于授权）
        base_emit = self._task_event_emitter(task_id)
        # 长任务可观测性（fusion 线成果移植）：确认请求会同步等待分割结束。
        # 确认时先推进 RUNNING，并在每个步骤事件后同步计划快照，
        # 让 /api/tasks/<id> 能实时反映 running / succeeded / failed。
        if self._service is not None and task_id:
            try:
                self._service.update_task_plan(
                    task_id, plan.to_dict(), status="RUNNING")
                self._service.record_event(
                    task_id, "task_confirmed",
                    detail="确认票据校验通过，继续执行")
            except Exception:  # noqa: BLE001 — 状态同步失败不阻断执行
                pass

        def _emit_with_progress(event: dict[str, Any]) -> None:
            if base_emit:
                base_emit(event)
            if self._service is not None and task_id:
                try:
                    self._service.update_task_plan(
                        task_id, plan.to_dict(), status="RUNNING")
                except Exception:  # noqa: BLE001 — 事件落库失败不中断执行
                    pass

        report = self.executor.execute(
            plan, context, on_event=_emit_with_progress,
            step_grants=grants, grant_context=gctx)
        self._sync_plan(plan, report)
        self._sync_context_sample(plan, context, task_id)
        context.current_plan = plan.to_dict()
        self._persist_task_state(task_id, plan)
        if report.status == "waiting_confirmation":
            denied = next((f for f in report.failures
                           if f.get("authorization")), {})
            if denied:
                # 票据未通过校验：工具没有执行，计划保持可确认状态。
                return self._answer(
                    "authorization_denied",
                    "确认票据未通过校验，操作未执行："
                    + str(denied.get("reason") or "票据无效或已失效")
                    + "。计划仍保持待确认状态，请重新发起确认。",
                    data={"plan": plan.to_dict(),
                          "report": report.to_dict()})
            # 票据本身有效，但前面还有未确认的步骤（多确认计划，
            # 如分割链 segment → collect）：按执行顺序推进到下一个确认点。
            return self._await_confirmation(plan, report, task_id,
                                            session_id)
        return self._answer(
            "task_result", self._summarize(plan, report),
            data={"plan": plan.to_dict(), "report": report.to_dict(),
                  "confirmed": True})

    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # A1：任务落库辅助（经 TaskService，不绕过统一入口）
    # ------------------------------------------------------------------

    # 状态词表单源：src/agent/state_vocab.py（V5 语义映射，拼写收敛）
    _PLAN_STATUS_TO_TASK = PLAN_TO_TASK_V5

    def _ensure_task(self, plan, context, reason: str = "plan_created"
                     ) -> str:
        """确保计划关联任务记录；返回 task_id（无落库能力时返回空串）。"""
        if self._service is None:
            return ""
        task_id = context.current_task_id
        if task_id:
            self._service.record_event(
                task_id, reason,
                detail=f"{plan.plan_id} v{plan.plan_version}"
                       f"（kept={sum(1 for s in plan.steps if s.status == 'succeeded')}）")
            return task_id
        try:
            payload = self._service.create_task(
                plan, conversation_id=str(context.conversation_id or ""),
                sample_id=str(context.sample_id or ""))
        except Exception:  # noqa: BLE001 — 落库失败不阻断对话主链路
            return ""
        task_id = str(payload.get("task_id") or "")
        context.current_task_id = task_id
        return task_id

    def _set_phase_hint(self, context: WorkspaceContext, phase: str) -> None:
        """把规划等阶段提示写到共享 TaskService（G2，纯展示语义）。"""
        service = getattr(self, "_service", None)
        if service is not None and hasattr(service, "set_phase_hint"):
            try:
                service.set_phase_hint(phase)
            except Exception:  # noqa: BLE001 — 提示失败不影响任务
                pass

    def _task_event_emitter(self, task_id: str):
        """把执行器步骤事件按 task_id 转发落库（无落库时返回 None）。"""
        if self._service is None or not task_id:
            return None

        def _emit(event: dict[str, Any]) -> None:
            try:
                self._service.record_event(
                    task_id, str(event.get("type") or ""),
                    step_id=str(event.get("step") or ""),
                    detail=str(event.get("reason") or event.get("tool") or ""))
            except Exception:  # noqa: BLE001 — 事件缺失不回滚状态
                pass

        return _emit

    def _persist_task_state(self, task_id: str, plan) -> None:
        """执行后同步计划快照与状态（终态时写终态事件）。"""
        if self._service is None or not task_id:
            return
        try:
            status = self._PLAN_STATUS_TO_TASK.get(plan.status, "FAILED")
            error = next((s.error for s in plan.steps if s.status == "failed"),
                         "")
            self._service.update_task_plan(task_id, plan.to_dict(),
                                           status=status, error=error)
            if plan.status in ("completed", "failed", "cancelled",
                               "interrupted"):
                self._service.finish_task(task_id, status, error=error,
                                          plan_dict=plan.to_dict())
        except Exception:  # noqa: BLE001
            pass

    def _knowledge(self, intent, context) -> dict[str, Any]:
        if self._search is None:
            # 经统一工具系统调用 project.search（search_docs）
            result = self.unified.call(ToolCallRequest(
                tool_id="project.search",
                arguments={"query": intent.goal, "limit": 5}))
            if result.ok:
                return self._answer("knowledge",
                                    "以下是项目文档检索结果：",
                                    data={"hits": result.data})
            return self._answer("knowledge",
                                "知识检索当前不可用：" + (result.error_message
                                                        or "未知原因"))
        return self._answer("knowledge", self._search(intent.goal))

    def _clarify(self, context, intent, question: str | None = None) \
            -> dict[str, Any]:
        msg = question or ("信息不足：" + "；".join(intent.missing)
                           + "。请补充后重试。")
        return {"type": "clarification", "text": msg,
                "intent": intent.kind}

    @staticmethod
    def _answer(answer_type: str, text: str,
                data: dict[str, Any] | None = None) -> dict[str, Any]:
        return {"type": answer_type, "text": text, "data": data or {}}

    @staticmethod
    def _sync_plan(plan, report) -> None:
        for step in plan.steps:
            for rec in report.steps:
                if rec["step_id"] == step.step_id:
                    step.status = rec["status"]
                    if rec["status"] == "failed":
                        step.error = rec.get("reason", "")
        if report.status == "completed":
            plan.status = "completed"
        elif report.status == "failed":
            plan.status = "failed"
        elif report.status == "waiting_confirmation":
            plan.status = "needs_confirmation"

    @staticmethod
    def _describe_step(plan, step_id: str) -> str:
        step = next((s for s in plan.steps if s.step_id == step_id), None)
        if step is None:
            return step_id
        text = step.description or step.action
        args = step.args if isinstance(step.args, dict) else {}
        # 牙科写动作的确认提示必须带出真实参数，用户才能判断自己在授权什么。
        if step.action == "restoration_record":
            text += (f"（病例 {args.get('sample_id')}，牙位 {args.get('fdi')}，"
                     f"{args.get('restoration_type')}，"
                     f"{args.get('need_status')}）")
        elif step.action in ("restoration_plan", "missing_tooth_analysis"):
            text += f"（病例 {args.get('sample_id')}）"
        return text

    def _sync_context_sample(self, plan, context, task_id: str = "") -> None:
        """分割成功后把真实产物目录写成当前样本，供后续「查看结果/QC」使用。

        只认 `run_segmentation` 的 succeeded 结果里的 `output_dir`，
        不从用户文本或计划参数猜样本名。

        同时把 sample_id 回写到任务记录（M4-A4）：否则「分割前创建的任务」
        在库里永远没有样本线索，重启后无法判断它产出的东西该和谁对上。
        回写失败不影响主链路——样本索引本身可由 reconcile 从磁盘重建。
        """
        # M4-B：先把「任务↔产物」的边补上。它独立于 sample 回写，
        # 所以放在最前面，避免下面按 run_segmentation 命中后提前 return。
        self._sync_task_artifacts(plan, task_id)
        for step in reversed(plan.steps):
            if step.action == "run_segmentation" and step.status == "succeeded":
                result = step.result if isinstance(step.result, dict) else {}
                out_dir = result.get("output_dir")
                if out_dir:
                    sample = Path(str(out_dir)).name
                    context.sample_id = sample
                    context.note_artifact(sample)
                    if task_id and self._service is not None:
                        try:
                            self._service.set_task_sample(task_id, sample)
                        except Exception:  # noqa: BLE001
                            pass
                return

    def _sync_task_artifacts(self, plan, task_id: str) -> None:
        """把 collect 真实登记的产物关联到任务（M4-A2 的表终于有了写入路径）。

        M4-A2 建了 `task_artifacts` 与 `link_artifacts()`，但**全项目零调用**，
        于是「按 task_id 查产物」在真实链路上永远返回空——表是真的、边是假的。
        单测造边、所以测不出来；G3 真跑一次才暴露：collect 登记 29 件产物，
        任务侧 0 条边。

        artifact_id 从**产物库按 sample_id 查真实登记行**，不从步骤 summary 拼：
        summary 只是线索，登记表才是事实。
        """
        if not task_id or self._service is None:
            return
        collect = None
        for step in plan.steps:
            if (step.action == "collect_imaging_result"
                    and step.status == "succeeded"):
                collect = step
        if collect is None:
            return
        result = collect.result if isinstance(collect.result, dict) else {}
        sample_id = str(result.get("sample_id") or "")
        if not sample_id:
            return
        store = getattr(self._service, "tasks", None)
        if store is None:
            return
        try:
            from src.imaging.artifacts import ArtifactStore
            db = Path(self.root_dir) / "artifacts" / "artifact_registry.sqlite3"
            rows = ArtifactStore(db).records(sample_id)
            ids = [str(r.get("artifact_id")) for r in rows if r.get("artifact_id")]
            if ids:
                store.link_artifacts(task_id, sample_id, ids,
                                     step_id=collect.step_id)
        except Exception:  # noqa: BLE001
            # 关联失败不阻断主链路：产物本身已登记，边可由 reconcile 重建。
            # 这里刻意不重试——写库失败多半是锁竞争，重试只会拖长确认响应。
            pass

    @staticmethod
    def _describe_dental(summary: dict[str, Any]) -> str:
        """牙科只读分析的中文结论（只用工具真实返回值，不补默认值）。

        M3-E：结论里必须同时给出**证据范围**（几颗牙、颌位从哪来）与
        **免责声明**——这一条来自几何证据引擎，不是临床诊断。
        """
        counts = summary.get("missing_summary") or {}
        jaw = str(summary.get("jaw") or "")
        jaw_cn = {"lower": "下颌", "upper": "上颌"}.get(jaw, jaw or "未知")
        source_cn = {"argument": "指令指定", "manifest": "取自 manifest"}.get(
            str(summary.get("jaw_source") or ""), "来源未记录")
        items = "、".join([
            f"缺牙 {int(counts.get('missing') or 0)}",
            f"疑似缺失 {int(counts.get('suspected_missing') or 0)}",
            f"未判定 {int(counts.get('undetermined') or 0)}",
            f"扫描外 {int(counts.get('out_of_scan') or 0)}",
        ])
        text = (f"牙科全链路（{summary.get('tooth_count')} 颗牙，{jaw_cn}，"
                f"颌位{source_cn}）：{items}"
                f"；可用跨度 {int(summary.get('gap_count') or 0)} 处"
                f"；修复几何建议 "
                f"{int(summary.get('restoration_plan_count') or 0)} 条")
        link = summary.get("ui_link")
        if link:
            text += f"；结果页 {link}"
        warnings = list(summary.get("warnings") or [])
        if warnings:
            text += f"；工具提示：{'；'.join(str(w)[:80] for w in warnings[:2])}"
        return text + "。以上为几何辅助分析，不构成临床诊断"

    # 展示层中文标签（只影响措辞，不参与任何判定）。
    _RESTORATION_TYPE_CN = {
        "NATURAL": "原生牙体", "FILLING": "充填体", "CROWN": "牙冠",
        "BRIDGE": "桥体", "IMPLANT": "种植体", "INLAY_ONLAY": "嵌体/高嵌体",
        "OTHER": "其他修复体", "UNKNOWN": "信息不足",
    }
    _NEED_STATUS_CN = {
        "NONE": "暂无修复需求",
        "SUSPECTED_NEED": "疑似需要（待检查）",
        "CONFIRMED_NEED": "已确认需要补牙",
        "TREATED": "已完成补牙",
        "CANNOT_ASSESS": "暂时无法判断",
    }

    @classmethod
    def _describe_missing_analysis(cls, summary: dict[str, Any]) -> str:
        """七态缺牙分析结论：只搬工具真实计数，缺哪个状态就不写哪个。"""
        counts = dict(summary.get("state_counts") or {})
        labels = (("PRESENT", "现存"), ("MISSING", "缺牙"),
                  ("SUSPECTED_MISSING", "疑似缺失"),
                  ("UNDETERMINED", "未判定"), ("OUT_OF_SCAN", "扫描外"),
                  ("IMPACTED_OR_UNERUPTED", "阻生/未萌"),
                  ("UNSUPPORTED", "证据不足"))
        items = "、".join(f"{label} {int(counts[key] or 0)}"
                          for key, label in labels if key in counts)
        jaw = str(summary.get("jaw") or "")
        jaw_cn = {"lower": "下颌", "upper": "上颌"}.get(jaw, jaw or "颌位未记录")
        text = (f"七态缺牙分析（{int(summary.get('findings_count') or 0)} 个牙位，"
                f"{jaw_cn}）"
                + (f"：{items}" if items else ""))
        missing_fdi = [str(int(x)) for x in (summary.get("missing_fdi") or [])]
        if missing_fdi:
            text += f"；判为缺牙的牙位 {'、'.join(missing_fdi)}"
        if summary.get("report_path"):
            text += f"；报告已写入 {summary.get('report_path')}"
        warnings = list(summary.get("warnings") or [])
        if warnings:
            text += f"；工具提示：{'；'.join(str(w)[:80] for w in warnings[:2])}"
        return text + "。结论由几何证据引擎给出，证据不足如实判未判定，不构成临床诊断"

    @classmethod
    def _describe_restoration_status(cls, summary: dict[str, Any]) -> str:
        """修复现状：人工记录版本链 + 需求分组，不推断任何牙位状态。"""
        version = int(summary.get("version") or 0)
        text = (f"修复现状（记录版本 v{version}，"
                f"人工记录 {int(summary.get('record_count') or 0)} 条）")
        needs = dict(summary.get("needs") or {})
        if needs:
            groups = []
            for state in sorted(needs):
                fdis = [str(int(x)) for x in (needs.get(state) or [])]
                label = cls._NEED_STATUS_CN.get(state, state)
                if fdis:
                    groups.append(f"{label}：{'、'.join(fdis)}")
            if groups:
                text += "；" + "；".join(groups)
        else:
            text += "；暂无补牙需求记录"
        if not int(summary.get("record_count") or 0):
            text += "（尚无人工记录，需先录入或导入牙位修复现状）"
        return text + "。记录来自人工标注/上游导入，充填体自动检测器未接入，不构成临床诊断"

    @classmethod
    def _describe_restoration_record(cls, summary: dict[str, Any]) -> str:
        """修复记录写入回执：牙位/类型/需求状态/版本，全部来自工具返回值。"""
        rtype = str(summary.get("restoration_type") or "")
        need = str(summary.get("need_status") or "")
        text = (f"修复记录已写入：牙位 {summary.get('fdi')}，"
                f"{cls._RESTORATION_TYPE_CN.get(rtype, rtype or '类型未记录')}，"
                f"{cls._NEED_STATUS_CN.get(need, need or '需求状态未记录')}"
                f"（记录版本 v{int(summary.get('version') or 0)}）")
        if str(summary.get("detector_status") or "") == "NOT_IMPLEMENTED":
            text += "；该结论来自本次人工确认，非自动检测"
        return text + "。记录可追溯且不被自动覆盖，不构成临床诊断"

    @classmethod
    def _describe_restoration_plan(cls, summary: dict[str, Any]) -> str:
        """修复方案记录单：只汇编已确认记录，绝不宣称 CAD 设计。"""
        text = (f"修复方案记录单已生成：待修复 "
                f"{int(summary.get('plan_item_count') or 0)} 个牙位、"
                f"待检查 {int(summary.get('check_item_count') or 0)} 项、"
                f"已治疗 {int(summary.get('treated_item_count') or 0)} 项")
        if summary.get("plan_path"):
            text += f"；方案文件 {summary.get('plan_path')}"
        return text + "。方案由医生确认记录汇编生成，不是 CAD 指令，不构成临床诊断"

    @staticmethod
    def _summarize(plan, report) -> str:
        ok = [s for s in report.steps if s["status"] == "succeeded"]
        if report.status == "failed":
            reason = report.failures[0]["reason"] if report.failures else ""
            return (f"任务未完成：{reason}"
                    + ("（建议重规划）" if report.replan_hint else ""))
        if report.status != "completed":
            return f"任务状态：{report.status}"

        details: list[str] = []
        for step in report.steps:
            if step["status"] != "succeeded":
                continue
            summary = step.get("summary") or {}
            # M3-E：牙科只读分析的结论必须先于通用 jaw/tooth_count 分支——
            # 它的 summary 里同时带 jaw 与 tooth_count，若落到旧分支会被
            # 说成"颌位判断 + 分割出 N 颗牙"，而这次根本没有分割。
            if "missing_summary" in summary:
                details.append(V5Agent._describe_dental(summary))
                continue
            # M3-E/scale-out：缺牙七态报告与修复记录/方案各自有专属语义，
            # 必须早于通用分支，否则会被说成“颌位判断/分割出 N 颗牙”。
            if summary.get("missing_analysis"):
                details.append(V5Agent._describe_missing_analysis(summary))
                continue
            if summary.get("restoration_status"):
                details.append(V5Agent._describe_restoration_status(summary))
                continue
            if summary.get("restoration_record"):
                details.append(V5Agent._describe_restoration_record(summary))
                continue
            if summary.get("restoration_plan"):
                details.append(V5Agent._describe_restoration_plan(summary))
                continue
            if summary.get("jaw"):
                conf = summary.get("confidence")
                details.append(
                    f"颌位判断：{'下颌' if summary['jaw'] == 'lower' else '上颌'}"
                    + (f"（置信度 {conf:.2f}）" if isinstance(conf, (int, float))
                       else ""))
            if summary.get("tooth_count") is not None:
                details.append(f"分割出 {summary['tooth_count']} 颗牙")
            elif summary.get("sample_teeth") is not None:
                details.append(f"病例含 {summary['sample_teeth']} 颗牙")
            elif summary.get("report_path"):
                details.append(f"报告已导出到 {summary['report_path']}")
            elif "artifact_count" in summary:
                details.append(
                    f"登记产物 {summary['artifact_count']} 个"
                    f"（三维对象 {summary.get('object_count', 0)} 个，"
                    f"QC {summary.get('qc')}）")
            elif "object_count" in summary:
                details.append(f"视口可加载对象 {summary['object_count']} 个")
            elif "zip_rel_path" in summary:
                details.append(
                    f"导出 {summary.get('count')} 个产物到 "
                    f"{summary.get('zip_rel_path')}")
            elif "total" in summary and "count" in summary:
                details.append(f"产物 {summary['count']}/{summary['total']} 条")
            elif summary.get("qc"):
                details.append(f"QC {summary['qc']}")
            elif "teeth_in_manifest" in summary:
                # G-3A 自检结论：如实带出核对结果与牙数提示（不确定性保留）
                note = summary.get("tooth_count_note")
                details.append(
                    "结果自检通过："
                    + (note or f"{summary.get('teeth_in_manifest')} 颗牙"
                       f"产物完整、索引一致"))
            elif "faces" in summary:
                details.append(
                    f"输入校验通过（{summary.get('format')}，"
                    f"{summary.get('vertices')} 顶点 / {summary.get('faces')} 面）")

        head = (f"任务完成（计划 {plan.plan_id} v{plan.plan_version}）："
                f"{len(ok)}/{len(plan.steps)} 步成功。")
        return head + ("　" + "；".join(details) + "。" if details else "")
