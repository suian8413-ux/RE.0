"""规则版 Chat Agent：路由 → 工具/RAG → Persona 回复 → 记忆。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from src.agent.chat import persona
from src.agent.chat.guardrails import (
    dangerous_reply,
    injection_reply,
    is_dangerous,
    is_prompt_injection,
)
from src.agent.chat.memory import ChatMemory
from src.agent.chat.router import Route, route_rule
from src.agent.tools.project_tools import ProjectToolbox
from src.agent.tools.registry import ToolResult
from src.utils.paths import OUTPUT_DIR


_YES = {"y", "yes", "是", "好", "可以", "执行", "确认", "ok", "嗯"}
_NO = {"n", "no", "否", "不", "取消", "别", "不要"}

_MESH_SUFFIXES = (".obj", ".stl", ".ply")
_SEG_JAWS = {"upper", "lower", "auto"}
_SEG_MODES = {"auto", "cut", "no_cut"}
_SEG_CLARIFY = (
    "要分割的话，请先上传 .obj/.stl/.ply 文件（点输入框左下角的回形针），"
    "或直接给我本地路径；上颌/下颌不说也行，我会自动判颌。")


@dataclass
class ChatReply:
    text: str
    intent: str
    tool_calls: list[str] = field(default_factory=list)
    citations: list[dict[str, Any]] = field(default_factory=list)
    pending_action: dict[str, Any] | None = None
    sample_name: str | None = None
    images: list[dict[str, Any]] = field(default_factory=list)


class ChatAgent:
    def __init__(self, registry=None, toolbox: ProjectToolbox | None = None,
                 memory: ChatMemory | None = None,
                 memory_path: str | Path | None = None,
                 initial_sample: str | None = None,
                 vlm_router=None) -> None:
        if registry is None:
            toolbox = toolbox or ProjectToolbox()
            registry = toolbox.registry
        self.registry = registry
        self.memory_path = Path(memory_path) if memory_path else None
        if memory is None:
            memory = (ChatMemory.load(self.memory_path)
                      if self.memory_path else ChatMemory())
        self.memory = memory
        if initial_sample:
            self.memory.set_sample(initial_sample)
        self.pending_action: dict[str, Any] | None = None
        self.vlm_router = vlm_router
        self.last_vlm_error: str | None = None
        self.last_responder_error: str | None = None
        self.last_preflight_error: str | None = None
        self._responder = None
        self._last_action: dict[str, Any] | None = None

    # ── 主入口 ───────────────────────────────────────────

    def respond(self, user_text: str, file_path: str | None = None,
                file_name: str | None = None) -> ChatReply:
        text = (user_text or "").strip()
        self.last_vlm_error = None
        self.last_responder_error = None
        self._last_action = None
        if not text and not file_path:
            return ChatReply(persona.unknown(), "unknown")

        if is_prompt_injection(text):
            return self._finish(text, ChatReply(injection_reply(), "injection"))
        if is_dangerous(text):
            return self._finish(text, ChatReply(dangerous_reply(), "dangerous"))

        if file_path:
            self.memory.set_file(file_path, file_name)
            try:
                from src.agent.chat.preflight import preflight_file
                self.memory.set_file(
                    file_path, file_name, preflight_file(file_path))
            except Exception as exc:  # noqa: BLE001
                self.memory.set_file(file_path, file_name, None)
                self.last_preflight_error = f"preflight: {exc}"
        active_file = self.memory.current_file_path

        if self.pending_action is not None:
            lowered = text.lower()
            if lowered in _YES:
                # M3-A（P0-03）：自然语言中的「是/好/确认/可以」不得成为危险操作授权。
                # 高危动作只能凭服务端签发的票据，经统一执行入口放行。
                self.pending_action = None
                return self._finish(
                    text, ChatReply(
                        "该操作需要显式安全确认（服务端签发的确认票据）。"
                        "普通回复不能作为授权；请通过工作台确认入口完成，或重新发起任务。",
                        "authorization_required"))
            if lowered in _NO:
                self.pending_action = None
                return self._finish(
                    text, ChatReply(persona.canceled(), "canceled"))
            self.pending_action = None
            return self._finish(
                text, ChatReply("已取消上一次操作。请重新描述你的需求。",
                                "canceled"))

        route = None
        # 记忆相关意图走确定性路由：VLM 路由拿不到 current_sample /
        # current_file，容易被“附件记忆”误判成文件预检。本次带新文件
        # 时仍交给下面的规则路由处理附件预检。
        if file_path is None:
            analysis = route_rule(text, self.memory.current_sample,
                                  file_path=None)
            if analysis.intent in ("analyze_sample", "sample_report",
                                   "render_sample", "export_report"):
                route = analysis
            elif active_file:
                # 2026-11-03 模型版：本会话传过文件后，纯文本仍要能走 VLM
                #（否则“讲个笑话”会被文件预检兜底劫持）；但“分割/看看”
                # 这类文件指令继续用确定性路由，才能带上当前文件。
                file_route = route_rule(text, self.memory.current_sample,
                                        file_path=active_file,
                                        file_is_new=False)
                if (file_route.intent in ("run_segmentation", "view_file")
                        or (file_route.intent == "file_preflight"
                            and file_route.confidence >= 0.90)):
                    route = file_route
        # 新附件交给规则路由更稳；纯文本（含已有文件的后续聊天）让 VLM 路由。
        if route is None and self.vlm_router is not None and not file_path:
            try:
                route = self.vlm_router.route(text)
            except Exception as exc:  # noqa: BLE001
                self.last_vlm_error = f"{type(exc).__name__}: {exc}"
                route = None
        if route is None:
            # 规则版维持原行为（用 active_file 兜底）；模型版在 VLM 失败
            # 时只把“本次新附件”交给规则路由，避免记忆文件再次劫持闲聊。
            fallback_file = active_file if self.vlm_router is None else file_path
            route = route_rule(text, self.memory.current_sample,
                               file_path=fallback_file,
                               file_is_new=file_path is not None)
        reply = self._dispatch(route)

        # 模型版：让 VLM 改写模板回答，增加自然感；事实/数字不变。
        if (self.vlm_router is not None and not self.last_vlm_error
                and self._last_action is not None
                and reply.intent not in (
                    "vlm_answer", "dangerous", "injection", "canceled",
                    "clarify", "unsupported", "file_preflight", "view_file",
                    "search_docs", "analyze_sample")):
            try:
                if self._responder is None:
                    from src.agent.vlm.responder import VLMResponder
                    self._responder = VLMResponder(self.vlm_router.client)
                facts = self._last_action.get("data")
                reply.text = self._responder.respond(
                    text, reply.intent, reply.text, facts,
                    emotion=route.emotion)
            except Exception as exc:  # noqa: BLE001
                # 只是改写失败，模板回答仍然有效；不要把整条路由
                # 标记成“VLM 调用失败”并触发回退提示。
                self.last_responder_error = f"{type(exc).__name__}: {exc}"

        return self._finish(text, reply)

    def close(self) -> None:
        if self.memory_path is not None:
            self.memory.save(self.memory_path)

    def clear_memory(self) -> None:
        self.memory = ChatMemory()

    def set_sample(self, sample_id: str) -> None:
        self.memory.set_sample(sample_id)

    # ── 路由分发 ─────────────────────────────────────────

    def _dispatch(self, route: Route) -> ChatReply:
        intent = route.intent
        args = route.arguments
        prefix = persona.empathize() + " " if route.emotion else ""

        if intent == "dangerous":
            return ChatReply(prefix + dangerous_reply(), intent)
        if intent == "greeting":
            return ChatReply(persona.greeting(), intent)
        if intent in ("thanks", "bye", "help", "emotional_support",
                      "chitchat", "identity"):
            text = {
                "thanks": persona.thanks,
                "bye": persona.goodbye,
                "help": persona.help_text,
                "emotional_support": persona.emotional_support,
                "chitchat": persona.chitchat,
                "identity": persona.identity,
            }[intent]()
            return ChatReply(prefix + text, intent)
        if intent == "clarify":
            return ChatReply(prefix + args.get("question", persona.unknown()),
                             intent)
        if intent == "vlm_answer":
            return ChatReply(prefix + str(args.get("text", persona.unknown())),
                             intent)
        if intent == "unsupported":
            return ChatReply(
                prefix + f"当前不支持：{args.get('reason', '该操作')}。",
                intent)
        if intent == "file_preflight":
            self._last_action = {
                "intent": intent,
                "data": self._facts_for(intent, self.memory.preflight or {}),
                "arguments": args,
            }
            return ChatReply(prefix + self._format_preflight(), intent)
        if intent == "view_file":
            self._last_action = {
                "intent": intent,
                "data": self._facts_for(intent, self.memory.preflight or {}),
                "arguments": args,
            }
            return ChatReply(prefix + self._format_view_file(), intent)
        if intent == "analyze_sample":
            return self._handle_analyze_sample(args, prefix)

        if intent == "run_segmentation":
            # 模型可能编出“病例路径 / jaw_name / 模式”这种占位参数；
            # 没有真实网格路径时先让用户上传，绝不进入确认和执行。
            input_path = str(args.get("input_path") or "").strip().strip("\"'")
            if not input_path.lower().endswith(_MESH_SUFFIXES):
                return ChatReply(prefix + _SEG_CLARIFY, "clarify")
            args = dict(args)
            args["input_path"] = input_path
            if str(args.get("jaw", "auto")).lower() not in _SEG_JAWS:
                args["jaw"] = "auto"
            if str(args.get("mode", "auto")).lower() not in _SEG_MODES:
                args["mode"] = "auto"
            route.arguments = args

        if intent == "run_segmentation" and \
                args.get("input_path") == self.memory.current_file_path:
            adjusted = self._adjust_file_segmentation(args, route)
            if isinstance(adjusted, ChatReply):
                return adjusted
            args = adjusted
            route.arguments = adjusted

        if intent in ("run_segmentation", "render_sample"):
            if self._requires_confirmation(intent):
                self.pending_action = {
                    "tool": intent,
                    "arguments": args,
                    "action_text": self._action_text(intent, args),
                }
                return ChatReply(
                    prefix + persona.clarify_confirmation(
                        self._action_text(intent, args)),
                    intent, pending_action=self.pending_action)
            result = self._call(intent, args, confirm=False)
            return self._format_action_result(intent, result, prefix)

        if intent == "sample_report":
            return self._handle_sample_report(args, prefix)

        if intent in ("list_samples", "explain_fdi",
                      "search_docs", "export_report"):
            result = self._call(intent, args, confirm=False)
            return self._format_action_result(intent, result, prefix, args)

        return ChatReply(persona.unknown(), "unknown")

    def _handle_analyze_sample(self, args: dict[str, Any],
                               prefix: str = "") -> ChatReply:
        sample_id = args.get("sample_id") or self.memory.current_sample
        if not sample_id:
            return ChatReply(
                prefix + "要分析哪个病例？给我 sample_id，或先跑一次分割。",
                "clarify")
        prepared = self._call("prepare_report",
                              {"sample_id": sample_id}, confirm=False)
        tool_calls = ["prepare_report"]
        if not prepared.ok:
            return ChatReply(prefix + self._friendly_error(prepared),
                             "analyze_sample", tool_calls=tool_calls)
        data = prepared.data or {}
        summary = data.get("summary") or {}
        fallback = self._format_sample_overview(sample_id, summary)
        image_path = (data.get("overview") or {}).get("path")
        images = ([{"path": str(image_path), "caption": "三视图总览"}]
                  if image_path else [])

        client = (getattr(self.vlm_router, "client", None)
                  if self.vlm_router is not None else None)
        if client is None:
            return ChatReply(
                prefix + fallback + "\n当前是规则版，只能给指标摘要；"
                "切到模型版我会看图分析。",
                "analyze_sample", tool_calls=tool_calls, images=images)

        from src.agent.vlm.evaluator import QCEvaluator
        try:
            report = QCEvaluator(client).analyze_sample(
                data["sample_dir"], image_path=image_path)
        except Exception as exc:  # noqa: BLE001
            self.last_responder_error = f"{type(exc).__name__}: {exc}"
            return ChatReply(
                prefix + fallback + f"\n（视觉分析失败：{exc}）",
                "analyze_sample", tool_calls=tool_calls, images=images)
        if report.get("image_path"):
            images = [{"path": report["image_path"], "caption": "三视图总览"}]
        self.memory.set_sample(sample_id)
        return ChatReply(
            prefix + self._format_sample_analysis(report),
            "analyze_sample", tool_calls=tool_calls, images=images)

    def _format_sample_overview(self, sample_id: str,
                                summary: dict[str, Any]) -> str:
        metrics = summary.get("metrics") or {}
        overview = summary.get("overview") or {}
        extra = metrics.get("teeth_with_extra_loops") or []
        nonmanifold = metrics.get("teeth_with_non_manifold") or []
        islands = metrics.get("teeth_with_islands") or []
        lines = [
            f"{sample_id} 分割结果：{metrics.get('tooth_count', 0)} 颗牙。",
            f"额外边界环：{extra or '无'}；非流形边：{nonmanifold or '无'}；"
            f"悬空碎块：{islands or '无'}。",
        ]
        if overview.get("tooth_count"):
            lines.append(f"三视图已附在下方（{overview['tooth_count']} 颗牙，"
                         f"不同颜色代表不同牙位）。")
        return "\n".join(lines)

    def _format_sample_analysis(self, report: dict[str, Any]) -> str:
        metrics = report.get("metrics") or {}
        metrics_line = ""
        if metrics:
            extra = metrics.get("teeth_with_extra_loops") or []
            non_manifold = metrics.get("teeth_with_non_manifold") or []
            islands = metrics.get("teeth_with_islands") or []
            missing = metrics.get("missing_fdi_ids") or []
            metrics_line = (
                f"{metrics.get('tooth_count', 0)} 颗牙；"
                f"额外边界环：{extra or '无'}；"
                f"非流形边：{non_manifold or '无'}；"
                f"悬空碎块：{islands or '无'}；"
                f"缺牙：{missing or '无'}。")

        if report.get("fallback") == "plain_text":
            lines = ["模型输出不是合法 JSON，以下是自然语言分析："]
            if metrics_line:
                lines.append(metrics_line)
            if report.get("summary"):
                lines.append(str(report["summary"]))
            limits = report.get("limitations") or []
            if limits:
                lines.append("限制：" + "；".join(str(x) for x in limits[:3]))
            if report.get("patient_text"):
                lines.append(str(report["patient_text"]))
            if report.get("cached"):
                lines.append("（复用上次分析结果，本次未重新调用模型。）")
            return "\n".join(lines)

        overall = report.get("overall") or {}
        status = {"pass": "通过", "warn": "需注意",
                  "fail": "有问题"}.get(str(overall.get("status")), "需注意")
        try:
            score = float(overall.get("score", 0.0))
        except (TypeError, ValueError):
            score = 0.0
        lines = [f"分割效果：{status}（score {score:.2f}）。"]
        if metrics_line:
            lines.append(metrics_line)
        if report.get("summary"):
            lines.append(str(report["summary"]))
        findings = report.get("findings") or []
        if findings:
            lines.append("发现：")
            for item in findings[:6]:
                ids = item.get("tooth_ids") or []
                where = (f"FDI {', '.join(str(x) for x in ids)} "
                         if ids else "")
                evidence = item.get("evidence") or {}
                detail = (item.get("recommendation")
                          or evidence.get("cue") or "")
                lines.append(
                    f"- {where}{item.get('type')}"
                    f"（{item.get('severity')}）：{detail}")
        else:
            lines.append("没有发现指标支持的明确缺陷。")
        limits = report.get("limitations") or []
        if limits:
            lines.append("限制：" + "；".join(str(x) for x in limits[:3]))
        if report.get("patient_text"):
            lines.append(str(report["patient_text"]))
        if report.get("cached"):
            lines.append("（复用上次分析结果，本次未重新调用模型。）")
        return "\n".join(lines)

    def _handle_sample_report(self, args: dict[str, Any],
                              prefix: str = "") -> ChatReply:
        sample_id = args.get("sample_id")
        info = self._call("get_sample_info", {"sample_id": sample_id})
        if not info.ok:
            return ChatReply(prefix + self._friendly_error(info),
                             "sample_report", tool_calls=["get_sample_info"])
        data = dict(info.data or {})
        data["sample_id"] = sample_id
        tool_calls = ["get_sample_info"]

        if args.get("include_metrics"):
            metrics = self._call("get_metrics", {"sample_id": sample_id})
            tool_calls.append("get_metrics")
            data["metrics"] = metrics.data if metrics.ok else {
                "available": False,
                "message": self._friendly_error(metrics),
            }

        if args.get("include_render"):
            render = self._call("get_render_summary",
                                {"sample_id": sample_id})
            tool_calls.append("get_render_summary")
            data["render"] = render.data if render.ok else {
                "available": False,
                "message": self._friendly_error(render),
            }

        self.memory.set_sample(sample_id)
        self._last_action = {
            "intent": "sample_report",
            "data": self._facts_for("sample_report", data),
            "arguments": args,
        }
        return ChatReply(prefix + self._format_sample_report(data),
                         "sample_report", tool_calls=tool_calls)

    def _requires_confirmation(self, tool: str) -> bool:
        try:
            return bool(self.registry.get(tool).requires_confirmation)
        except Exception:  # noqa: BLE001
            return tool in {"run_segmentation", "render_sample"}

    def _call(self, tool: str, arguments: dict[str, Any],
              confirm: bool = False) -> ToolResult:
        return self.registry.call(tool, arguments, confirm=confirm)

    # ── 结果格式化 ───────────────────────────────────────

    def _facts_for(self, intent: str, data: dict[str, Any]) -> dict[str, Any]:
        """给 VLM 改写用的紧凑事实，避免把整份 metrics/manifest 塞进 prompt。"""
        if intent == "list_samples":
            samples = data.get("samples", [])
            return {
                "total": data.get("total", len(samples)),
                "examples": [{
                    "sample_id": item.get("sample_id"),
                    "jaw": self._jaw_label(item.get("jaw")),
                    "tooth_count": item.get("tooth_count"),
                } for item in samples[:5]],
                "must_mention": ["总病例数", "前 3 个病例", "问用户想看哪一个"],
            }
        if intent == "sample_report":
            manifest = data.get("manifest") or {}
            detected = manifest.get("detected") or {}
            metrics_payload = (data.get("metrics") or {}).get("metrics") or {}
            summary = metrics_payload.get("summary") or {}
            facts = {
                "sample_id": data.get("sample_id"),
                "jaw": self._jaw_label(manifest.get("jaw")),
                "mode": manifest.get("mode"),
                "tooth_count": data.get("tooth_count"),
                "detected": {
                    "jaw": self._jaw_label(detected.get("jaw")),
                    "confidence": detected.get("jaw_confidence"),
                    "mode_source": detected.get("mode_source"),
                } if detected else None,
                "warnings": manifest.get("warnings", []),
                "metrics_summary": summary,
                "must_mention": ["sample_id", "颌位", "牙数"],
            }
            if data.get("sample_id"):
                facts["must_keep"] = [str(data["sample_id"])]
            return facts
        if intent in ("file_preflight", "view_file"):
            jaw = self._jaw_label(data.get("jaw"))
            gum = ("疑似带牙龈（启发式，仅供参考）"
                   if data.get("has_gum_hint") else "看起来像牙冠域")
            must_keep = [jaw] if jaw else []
            must_keep.append("牙龈" if data.get("has_gum_hint") else "牙冠")
            return {
                "file_name": data.get("file_name"),
                "jaw": jaw,
                "gum_hint": gum,
                "has_gum_hint": bool(data.get("has_gum_hint")),
                "suggest_mode": data.get("suggest_mode"),
                "must_mention": ["颌位", "牙龈判断"],
                "must_keep": must_keep,
            }
        if intent == "search_docs":
            results = data.get("results", [])
            return {
                "query": data.get("query"),
                "results": [{
                    "path": item.get("path"),
                    "heading": item.get("heading"),
                    "lines": item.get("lines"),
                    "text": (item.get("text") or "")[:300],
                } for item in results[:3]],
                "must_mention": ["至少一条文档结论", "引用路径"],
            }
        if intent == "explain_fdi":
            facts = dict(data)
            if data.get("tooth_id") is not None:
                facts["must_keep"] = [str(data["tooth_id"])]
            return facts
        if intent == "run_segmentation":
            facts = dict(data)
            if data.get("sample_id"):
                facts["must_keep"] = [str(data["sample_id"])]
            return facts
        if intent == "render_sample":
            return {
                "sample_id": data.get("sample_id"),
                "reused": data.get("reused"),
                "metrics": (data.get("summary") or {}).get("metrics", {}),
                "must_keep": [str(data.get("sample_id"))] if data.get("sample_id") else [],
            }
        return data

    def _format_action_result(self, intent: str, result: ToolResult,
                              prefix: str = "",
                              arguments: dict[str, Any] | None = None) -> ChatReply:
        tool_calls = [intent]
        if not result.ok:
            return ChatReply(prefix + self._friendly_error(result), intent,
                             tool_calls=tool_calls)

        data = result.data or {}
        self._last_action = {
            "intent": intent,
            "data": self._facts_for(intent, data),
            "arguments": arguments or {},
        }
        sample_id = data.get("sample_id")
        if intent == "run_segmentation" and data.get("output_dir"):
            # 聊天分割会写到 <base>_chat_<stamp>，后续工具按目录名找病例。
            self.memory.set_sample(Path(data["output_dir"]).name)
        elif sample_id:
            self.memory.set_sample(sample_id)

        if intent == "list_samples":
            return ChatReply(prefix + self._format_samples(data), intent,
                             tool_calls=tool_calls)
        if intent == "sample_report":
            return ChatReply(prefix + self._format_sample_report(data),
                             intent, tool_calls=tool_calls)
        if intent == "explain_fdi":
            return ChatReply(prefix + self._format_fdi(data), intent,
                             tool_calls=tool_calls)
        if intent == "search_docs":
            text, citations = self._format_docs(data)
            return ChatReply(prefix + text, intent, tool_calls=tool_calls,
                             citations=citations)
        if intent == "run_segmentation":
            sample_name = None
            if data.get("output_dir"):
                sample_name = Path(data["output_dir"]).name
            elif data.get("sample_id"):
                sample_name = str(data["sample_id"])
            images = []
            overview = (data.get("report") or {}).get("overview")
            if overview:
                images = [{"path": overview, "caption": "分割结果三视图"}]
            return ChatReply(prefix + self._format_segmentation(data), intent,
                             tool_calls=tool_calls, sample_name=sample_name,
                             images=images)
        if intent == "render_sample":
            return ChatReply(prefix + self._format_render(data), intent,
                             tool_calls=tool_calls)
        if intent == "export_report":
            return ChatReply(prefix + self._format_export(data), intent,
                             tool_calls=tool_calls)
        return ChatReply(prefix + str(data), intent, tool_calls=tool_calls)

    @staticmethod
    def _jaw_label(jaw: str | None) -> str:
        return {"upper": "上颌", "lower": "下颌"}.get(jaw or "", jaw or "颌位未知")

    def _format_preflight(self) -> str:
        pre = self.memory.preflight
        name = self.memory.current_file_name or "这个文件"
        if not pre:
            return (f"收到文件 {name}，但预检失败。"
                    f"你可以说“分割”或“查看”。")
        jaw = self._jaw_label(pre.get("jaw"))
        confidence = float(pre.get("jaw_confidence") or 0.0)
        lines = [f"{pre.get('file_name') or name} 这个文件，我判断是{jaw}"
                 f"（置信度 {confidence:.3f}）。"]
        if pre.get("suggest_mode") == "no_cut":
            lines.append("看起来像牙冠域，没有明显牙龈，可以直接分割。")
        else:
            lines.append("看起来像带牙龈的完整扫描（启发式，仅供参考）。"
                         "没有同名标注的话，当前只能按未切割分割。")
        lines.append("你想让我分割，还是先在右边看看？")
        return "\n".join(lines)

    def _format_view_file(self) -> str:
        pre = self.memory.preflight
        name = self.memory.current_file_name or "文件"
        if not pre:
            return f"{name} 已在右侧查看器加载。"
        jaw = self._jaw_label(pre.get("jaw"))
        gum = ("看起来像牙冠域" if pre.get("suggest_mode") == "no_cut"
               else "看起来像带牙龈（启发式，仅供参考）")
        return (f"{name} 已经放到右边了。我判断它是{jaw}，{gum}。"
                f"你想让我继续分割，还是先自己转着看看？")

    def _adjust_file_segmentation(self, args: dict[str, Any],
                                  route: Route) -> dict[str, Any] | ChatReply:
        pre = self.memory.preflight or {}
        raw = route.raw_text or ""
        requested_cut = (str(args.get("mode")) == "cut"
                         or "切冠" in raw or "切割" in raw)
        if requested_cut and pre.get("suggest_mode") == "no_cut":
            requested_cut = False  # 已经是牙冠域，不需要再切

        jaw = args.get("jaw", "auto")
        if jaw == "auto" and pre.get("jaw"):
            jaw = pre["jaw"]

        annotation = None
        if jaw in ("lower", "upper"):
            from src.utils.paths import find_annotation
            annotation = find_annotation(Path(args["input_path"]).name, jaw)

        if requested_cut and not annotation:
            return ChatReply(
                "检测到疑似带牙龈，但这个文件没有同名标注，无法自动切冠。"
                "可以按未切割分割，或用手动模式的切割预览/提供同名标注。",
                "run_segmentation")

        adjusted = dict(args)
        adjusted["jaw"] = jaw
        adjusted["mode"] = "cut" if (requested_cut and annotation) else "no_cut"
        if not adjusted.get("output_dir"):
            unique_dir = self._unique_chat_output_dir(args["input_path"], jaw)
            if unique_dir:
                adjusted["output_dir"] = unique_dir
        return adjusted

    @staticmethod
    def _unique_chat_output_dir(input_path: str, jaw: str) -> str | None:
        """原输出目录已有结果时，给聊天分割换一个新目录，避免覆盖。"""
        base = Path(input_path).stem
        for suffix in ("_lower", "_upper"):
            base = base.replace(suffix, "")
        if jaw == "upper" and not base.endswith("_upper"):
            base += "_upper"
        canonical = Path(OUTPUT_DIR) / base
        if not canonical.is_dir():
            return None
        try:
            if not any(canonical.iterdir()):
                return None
        except OSError:
            return None
        stamp = datetime.now().strftime("%m%d_%H%M%S")
        candidate = Path(OUTPUT_DIR) / f"{base}_chat_{stamp}"
        index = 1
        while candidate.exists():
            candidate = Path(OUTPUT_DIR) / f"{base}_chat_{stamp}_{index}"
            index += 1
        return str(candidate)

    def _format_samples(self, data: dict[str, Any]) -> str:
        samples = data.get("samples", [])
        if not samples:
            return "目前 output/ 下没有病例。"
        total = data.get("total", len(samples))
        lines = [f"我看了下，最近有 {total} 个病例。"]
        for sample in samples[:3]:
            extras = []
            if sample.get("has_metrics"):
                extras.append("有指标")
            if sample.get("has_renders"):
                extras.append("有渲染")
            suffix = f"（{'、'.join(extras)}）" if extras else ""
            lines.append(
                f"- {sample.get('sample_id')}："
                f"{self._jaw_label(sample.get('jaw'))}，"
                f"{sample.get('tooth_count', 0)} 颗牙{suffix}")
        if total > 3:
            lines.append(f"……还有 {total - 3} 个。")
        lines.append("你想先看哪一个？")
        return "\n".join(lines)

    def _format_sample_report(self, data: dict[str, Any]) -> str:
        sample_id = data.get("sample_id")
        manifest = data.get("manifest")
        if not manifest:
            return (f"{sample_id} 没有 manifest.json（可能是旧结果），"
                    f"只能看到 {data.get('tooth_count', 0)} 颗牙。")
        jaw = manifest.get("jaw")
        mode = manifest.get("mode")
        detected = manifest.get("detected") or {}
        teeth = manifest.get("teeth") or []
        tooth_count = data.get("tooth_count") or len(teeth)
        jaw_label = self._jaw_label(jaw)
        lines = [
            f"{sample_id}：{jaw_label}，{mode}，{tooth_count} 颗牙。"
        ]
        if detected:
            lines.append(
                f"自动判颌：{self._jaw_label(detected.get('jaw'))}，"
                f"confidence={detected.get('jaw_confidence')}，"
                f"mode_source={detected.get('mode_source')}。")
        if manifest.get("warnings"):
            lines.append(f"警告：{'、'.join(manifest['warnings'])}。")

        metrics = data.get("metrics")
        if metrics is not None:
            if metrics.get("available"):
                summary = (metrics.get("metrics") or {}).get("summary", {})
                extra = summary.get("teeth_with_extra_loops", [])
                non_manifold = summary.get("teeth_with_non_manifold", [])
                if extra:
                    lines.append(f"额外边界环（可疑孔洞）：FDI {extra}。")
                if non_manifold:
                    lines.append(f"非流形边：FDI {non_manifold}。")
                if not extra and not non_manifold:
                    lines.append("指标未见额外边界环或非流形边。")
            else:
                lines.append("还没有 agent/metrics.json，可以先渲染生成。")

        render = data.get("render")
        if render is not None:
            if render.get("available"):
                lines.append("已有渲染拼图，可用 get_render_summary 查看路径。")
            else:
                lines.append("还没有渲染结果。")

        return persona.with_medical_suffix("\n".join(lines))

    def _format_fdi(self, data: dict[str, Any]) -> str:
        supported = data.get("supported_by_current_model")
        arch = {"upper": "上颌", "lower": "下颌"}.get(
            data.get("arch"), data.get("arch"))
        side = {"right": "右侧", "left": "左侧"}.get(
            data.get("side"), data.get("side"))
        text = (f"{data.get('tooth_id')} 是{arch}{side}"
                f"{data.get('name')}。")
        if supported:
            text += "当前 14 类分割支持这个牙位。"
        else:
            text += "当前模型不支持这个牙位（18/28/38/48 智齿未分割）。"
        return text

    def _format_docs(self, data: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
        results = data.get("results", [])
        if not results:
            return ("项目文档里没有找到直接相关的说明。"
                    "你可以换个说法，或先补充 docs/project_kb/。"), []
        lines = ["我查了下项目文档："]
        citations = []
        for item in results[:3]:
            snippet = item.get("text", "").strip().replace("\n", " ")
            if len(snippet) > 180:
                snippet = snippet[:180] + "…"
            lines.append(
                f"- {snippet}（{item.get('path')}:{item.get('lines')}）")
            citations.append({
                "path": item.get("path"),
                "heading": item.get("heading"),
                "lines": item.get("lines"),
            })
        return "\n".join(lines), citations

    def _format_segmentation(self, data: dict[str, Any]) -> str:
        detected = data.get("detected") or {}
        mode = {"auto": "自动", "cut": "切冠",
                "no_cut": "不切割"}.get(data.get("mode"), data.get("mode"))
        text = (f"分割完成：{data.get('sample_id')}，"
                f"{self._jaw_label(data.get('jaw'))}，{mode}，"
                f"{len(data.get('fdi_ids', []))} 颗牙。")
        if detected:
            text += (f"\n自动判颌：{self._jaw_label(detected.get('jaw'))}，"
                     f"confidence={detected.get('jaw_confidence')}。")
        if data.get("warnings"):
            text += f"\n警告：{'、'.join(data['warnings'])}。"
        text += f"\n结果已经放到右边了（输出目录：{data.get('output_dir')}）。"
        report = data.get("report") or {}
        if report.get("teeth_with_islands"):
            text += (f"\n检测到悬空碎块：FDI "
                     f"{report['teeth_with_islands']}。")
        if report.get("overview"):
            text += "\n三视图和指标报告已生成，可以说“分析一下分割效果”。"
        elif data.get("report_error"):
            text += f"\n三视图/报告生成失败：{data['report_error']}。"
        return text

    def _format_render(self, data: dict[str, Any]) -> str:
        summary = data.get("summary") or {}
        metrics = summary.get("metrics") or {}
        extra = metrics.get("teeth_with_extra_loops", [])
        islands = metrics.get("teeth_with_islands", [])
        text = (f"{data.get('sample_id')} 渲染完成，"
                f"{metrics.get('tooth_count', 0)} 颗牙。")
        if data.get("reused"):
            text = f"{data.get('sample_id')} 已有渲染结果，直接复用。"
        if extra:
            text += f"\n额外边界环：FDI {extra}。"
        if islands:
            text += f"\n悬空碎块：FDI {islands}。"
        return text

    def _format_export(self, data: dict[str, Any]) -> str:
        return (f"报告已导出：{data.get('zip_path')}，"
                f"共 {data.get('file_count')} 个文件。")

    # ── 确认动作 ─────────────────────────────────────────

    def _action_text(self, tool: str, args: dict[str, Any]) -> str:
        if tool == "run_segmentation":
            filename = Path(args.get("input_path", "")).name or "这个文件"
            jaw = {"upper": "上颌", "lower": "下颌",
                   "auto": "自动判颌"}.get(args.get("jaw"), "自动判颌")
            mode = {"auto": "自动", "cut": "切冠",
                    "no_cut": "不切割"}.get(args.get("mode"), "自动")
            text = f"要我现在分割 {filename}（颌位：{jaw}，模式：{mode}）吗？"
            if (args.get("mode") == "no_cut"
                    and (self.memory.preflight or {}).get("has_gum_hint")):
                text += "（检测到疑似牙龈；没有同名标注，按未切割分割）"
            if args.get("output_dir"):
                text += "（原结果已存在，本次写入新目录）"
            return text
        if tool == "render_sample":
            return f"要我现在渲染 {args.get('sample_id')} 的多视图吗？"
        return f"要我现在执行 {tool} 吗？"

    def _execute_action(self, action: dict[str, Any],
                        confirm: bool = True) -> ChatReply:
        tool = action["tool"]
        arguments = action["arguments"]
        result = self._call(tool, arguments, confirm=confirm)
        reply = self._format_action_result(tool, result, "", arguments)
        reply.pending_action = None
        return reply

    # ── 错误与记忆 ───────────────────────────────────────

    @staticmethod
    def _friendly_error(result: ToolResult) -> str:
        code = result.error.code if result.error else "tool_error"
        message = result.error.message if result.error else "未知错误"
        mapping = {
            "invalid_sample_id": "sample_id 不合法。",
            "sample_not_found": "没有找到这个病例。先用“列出最近的病例”看看。",
            "manifest_missing": "这个病例缺少 manifest.json，可能是旧结果。",
            "input_not_found": "输入文件不存在，请检查路径。",
            "invalid_input_format": "只支持 .obj / .stl / .ply。",
            "output_exists": "输出目录已存在；需要覆盖请明确说明。",
            "render_env_missing": "渲染环境不可用，请检查 RE0_AGENT_PYTHON。",
            "confirmation_required": "这个操作需要确认。",
        }
        return mapping.get(code, f"操作失败：{message}")

    def _finish(self, user_text: str, reply: ChatReply) -> ChatReply:
        self.memory.add_turn(user_text, reply.text)
        return reply
