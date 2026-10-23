"""规则版 Chat Agent：路由 → 工具/RAG → Persona 回复 → 记忆。"""

from __future__ import annotations

from dataclasses import dataclass, field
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


_YES = {"y", "yes", "是", "好", "可以", "执行", "确认", "ok", "嗯"}
_NO = {"n", "no", "否", "不", "取消", "别", "不要"}


@dataclass
class ChatReply:
    text: str
    intent: str
    tool_calls: list[str] = field(default_factory=list)
    citations: list[dict[str, Any]] = field(default_factory=list)
    pending_action: dict[str, Any] | None = None


class ChatAgent:
    def __init__(self, registry=None, toolbox: ProjectToolbox | None = None,
                 memory: ChatMemory | None = None,
                 memory_path: str | Path | None = None,
                 initial_sample: str | None = None) -> None:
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

    # ── 主入口 ───────────────────────────────────────────

    def respond(self, user_text: str) -> ChatReply:
        text = (user_text or "").strip()
        if not text:
            return ChatReply(persona.unknown(), "unknown")

        if is_prompt_injection(text):
            return self._finish(text, ChatReply(injection_reply(), "injection"))
        if is_dangerous(text):
            return self._finish(text, ChatReply(dangerous_reply(), "dangerous"))

        if self.pending_action is not None:
            lowered = text.lower()
            if lowered in _YES:
                action = self.pending_action
                self.pending_action = None
                return self._finish(
                    text, self._execute_action(action, confirm=True))
            if lowered in _NO:
                self.pending_action = None
                return self._finish(
                    text, ChatReply(persona.canceled(), "canceled"))
            self.pending_action = None
            return self._finish(
                text, ChatReply("已取消上一次操作。请重新描述你的需求。",
                                "canceled"))

        route = route_rule(text, self.memory.current_sample)
        reply = self._dispatch(route)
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
        if intent in ("thanks", "bye", "help", "emotional_support"):
            text = {
                "thanks": persona.thanks,
                "bye": persona.goodbye,
                "help": persona.help_text,
                "emotional_support": persona.emotional_support,
            }[intent]()
            return ChatReply(prefix + text, intent)
        if intent == "clarify":
            return ChatReply(prefix + args.get("question", persona.unknown()),
                             intent)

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

    def _format_action_result(self, intent: str, result: ToolResult,
                              prefix: str = "",
                              arguments: dict[str, Any] | None = None) -> ChatReply:
        tool_calls = [intent]
        if not result.ok:
            return ChatReply(prefix + self._friendly_error(result), intent,
                             tool_calls=tool_calls)

        data = result.data or {}
        sample_id = data.get("sample_id")
        if sample_id:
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
            return ChatReply(prefix + self._format_segmentation(data), intent,
                             tool_calls=tool_calls)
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

    def _format_samples(self, data: dict[str, Any]) -> str:
        samples = data.get("samples", [])
        if not samples:
            return "目前 output/ 下没有病例。"
        lines = [f"共 {data.get('total', len(samples))} 个病例，最近的有："]
        for sample in samples[:8]:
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
        lines = ["根据项目文档："]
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
        text = (f"分割完成：{data.get('sample_id')}，"
                f"{self._jaw_label(data.get('jaw'))}，{data.get('mode')}，"
                f"{len(data.get('fdi_ids', []))} 颗牙。")
        if detected:
            text += (f"\n自动判颌：{self._jaw_label(detected.get('jaw'))}，"
                     f"confidence={detected.get('jaw_confidence')}。")
        if data.get("warnings"):
            text += f"\n警告：{'、'.join(data['warnings'])}。"
        text += f"\n输出目录：{data.get('output_dir')}"
        return text

    def _format_render(self, data: dict[str, Any]) -> str:
        summary = data.get("summary") or {}
        metrics = summary.get("metrics") or {}
        extra = metrics.get("teeth_with_extra_loops", [])
        text = (f"{data.get('sample_id')} 渲染完成，"
                f"{metrics.get('tooth_count', 0)} 颗牙。")
        if data.get("reused"):
            text = f"{data.get('sample_id')} 已有渲染结果，直接复用。"
        if extra:
            text += f"\n额外边界环：FDI {extra}。"
        return text

    def _format_export(self, data: dict[str, Any]) -> str:
        return (f"报告已导出：{data.get('zip_path')}，"
                f"共 {data.get('file_count')} 个文件。")

    # ── 确认动作 ─────────────────────────────────────────

    def _action_text(self, tool: str, args: dict[str, Any]) -> str:
        if tool == "run_segmentation":
            filename = Path(args.get("input_path", "")).name or "这个文件"
            return (f"要我现在分割 {filename}"
                    f"（jaw={args.get('jaw', 'auto')}，"
                    f"mode={args.get('mode', 'auto')}）吗？")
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
