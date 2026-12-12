"""VLM 路由：VLM 输出工具调用 JSON，失败时由 ChatAgent 回退规则路由。

选定模型版后不在消息级别做规则抢占：confidence 只做诊断字段，
不参与路由决策；只有模型不可用/输出无法解析时才由 ChatAgent 兜底。
"""

from __future__ import annotations

from typing import Any

from src.agent.chat.router import Route, route_rule
from src.agent.vlm.client import VLMClient, VLMError, VLMUnavailable
from src.agent.vlm.prompts import router_messages
from src.agent.vlm.validators import validate_router_payload

# 模型偶尔会把“我上次没输出合法 JSON”包装成 unsupported 交给上层；
# 这类理由不是真正的业务拒绝，不能原样透传给用户。
_FORMAT_ERROR_MARKERS = ("json", "合法", "解析")
_RESCUE_SYSTEM = (
    "你是 RE.0 的齿科 3D 助手。用一两句自然中文直接回答用户，"
    "不要输出 JSON，不要提格式错误或校验过程。")

def _looks_like_format_error(reason: str) -> bool:
    lowered = reason.lower()
    return any(marker in lowered for marker in _FORMAT_ERROR_MARKERS)


class VLMRouter:
    def __init__(self, client: VLMClient,
                 tool_specs: list[dict[str, Any]],
                 allowed_tools: set[str] | None = None,
                 max_new_tokens: int = 384) -> None:
        self.client = client
        self.tool_specs = list(tool_specs)
        names = {spec.get("name") for spec in tool_specs}
        names.discard("detect_jaw")  # run_segmentation 内部会判颌
        self.allowed_tools = allowed_tools or {name for name in names if name}
        self.max_new_tokens = int(max_new_tokens)

    def route(self, text: str) -> Route:
        # 路径是字面事实：模型会把 D:\scan\foo.obj 判成“没给路径”，
        # 也可能编占位符。带网格路径的分割请求直接按字面提取，
        # 口头的颌位/模式也一并从原文解析。
        rule = route_rule(text)
        if (rule.intent == "run_segmentation"
                and str(rule.arguments.get("input_path", "")).lower()
                .endswith((".obj", ".stl", ".ply"))):
            return rule

        messages = router_messages(text, self.tool_specs)
        try:
            payload = self.client.generate_json(
                messages, max_new_tokens=self.max_new_tokens)
        except VLMUnavailable:
            raise
        except VLMError as exc:
            # 两轮都没吐出 JSON：直接让模型用自然语言回答，
            # 比把格式错误暴露给用户、或退回规则版更合理。
            return self._rescue_answer(text, str(exc))
        # 占位符回答（如 "...`）视为格式失败，直接进入自然语言兜底；
        # 工具名/参数非法仍交给上层回退，避免掩盖结构错误。
        if (payload.get("action") == "answer"
                and not str(payload.get("text", "")).strip(" .。…-—_~")):
            return self._rescue_answer(text, "answer 文本为空或占位符")
        decision = validate_router_payload(payload, self.allowed_tools)
        if (decision["action"] == "unsupported"
                and _looks_like_format_error(decision.get("reason", ""))):
            return self._rescue_answer(text, decision["reason"])
        return self._to_route(decision, text)

    def _rescue_answer(self, text: str, reason: str) -> Route:
        messages = [
            {"role": "system", "content": _RESCUE_SYSTEM},
            {"role": "user", "content": text},
        ]
        answer = self.client.generate(messages, max_new_tokens=160).strip()
        if not answer:
            raise VLMError(f"VLM 兜底回答为空：{reason}")
        return Route("vlm_answer", {"text": answer}, confidence=0.5,
                     reason=f"从格式错误恢复：{reason}", raw_text=text)

    def _to_route(self, decision: dict[str, Any], text: str) -> Route:
        action = decision["action"]
        confidence = float(decision["confidence"])
        reason = decision.get("reason", "")
        if action == "answer":
            return Route("vlm_answer", {"text": decision["text"]},
                         confidence=confidence, reason=reason, raw_text=text)
        if action == "clarify":
            return Route("clarify", {"question": decision["question"]},
                         confidence=confidence, reason=reason, raw_text=text)
        if action == "unsupported":
            return Route("unsupported",
                         {"reason": decision.get("reason", "当前不支持该操作")},
                         confidence=confidence, reason=reason, raw_text=text)

        tool = decision["tool"]
        arguments = decision.get("arguments", {})
        if tool == "list_samples":
            return Route("list_samples",
                         {"limit": int(arguments.get("limit", 10))},
                         confidence=confidence, reason=reason, raw_text=text)
        if tool in ("get_sample_info", "get_metrics", "get_render_summary"):
            sample_id = arguments.get("sample_id")
            if not sample_id:
                raise VLMError(f"{tool} 缺少 sample_id")
            return Route("sample_report", {
                "sample_id": str(sample_id),
                "include_metrics": tool == "get_metrics",
                "include_render": tool == "get_render_summary",
            }, confidence=confidence, reason=reason, raw_text=text)
        if tool == "explain_fdi":
            tooth_id = arguments.get("tooth_id")
            if tooth_id is None:
                raise VLMError("explain_fdi 缺少 tooth_id")
            return Route("explain_fdi", {"tooth_id": int(tooth_id)},
                         confidence=confidence, reason=reason, raw_text=text)
        if tool == "search_docs":
            query = str(arguments.get("query", text)).strip()
            if not query:
                raise VLMError("search_docs query 为空")
            return Route("search_docs", {
                "query": query,
                "top_k": int(arguments.get("top_k", 5)),
            }, confidence=confidence, reason=reason, raw_text=text)
        if tool == "run_segmentation":
            input_path = arguments.get("input_path")
            if not input_path:
                raise VLMError("run_segmentation 缺少 input_path")
            return Route("run_segmentation", {
                "input_path": str(input_path),
                "jaw": arguments.get("jaw", "auto"),
                "mode": arguments.get("mode", "auto"),
                "overwrite": bool(arguments.get("overwrite", False)),
            }, confidence=confidence, reason=reason, raw_text=text)
        if tool == "render_sample":
            sample_id = arguments.get("sample_id")
            if not sample_id:
                raise VLMError("render_sample 缺少 sample_id")
            return Route("render_sample", {
                "sample_id": str(sample_id),
                "force": bool(arguments.get("force", False)),
                "size": int(arguments.get("size", 512)),
            }, confidence=confidence, reason=reason, raw_text=text)
        if tool == "export_report":
            sample_id = arguments.get("sample_id")
            if not sample_id:
                raise VLMError("export_report 缺少 sample_id")
            return Route("export_report", {
                "sample_id": str(sample_id),
                "include_renders": bool(arguments.get("include_renders", False)),
            }, confidence=confidence, reason=reason, raw_text=text)
        if tool == "prepare_report":
            # 语义等价于「生成三视图/指标并分析该病例」；
            # 交给 analyze_sample 处理，它会调 prepare_report 并在模型版看图分析。
            sample_id = arguments.get("sample_id")
            if not sample_id:
                raise VLMError("prepare_report 缺少 sample_id")
            return Route("analyze_sample", {"sample_id": str(sample_id)},
                         confidence=confidence, reason=reason, raw_text=text)
        raise VLMError(f"未映射的工具：{tool}")
