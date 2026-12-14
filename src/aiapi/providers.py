# -*- coding: utf-8 -*-
"""供应商适配器（仅标准库 urllib）。

两种 kind：
- ``openai_compatible``：OpenAI / DeepSeek / Moonshot / 通义兼容模式等
  POST {base_url}/chat/completions，Bearer key；
- ``anthropic``：POST {base_url}/messages，x-api-key + anthropic-version。

内部消息格式与 RE.0 VLMClient 一致：
  {"role":"system"|"user"|"assistant", "content": str | [{"type":"text"|"image",...}]}
转 wire 时：text part 原样转 {"type":"text","text":...}；image part 的
"image" 字段应是 data URL / 公网 URL（由调用方在隐私闸门后转换，本地路径禁止直发）。
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Callable

from .config import ProviderSpec
from .errors import AIAPIError, AIConfigError, AIUnavailable

# 云端请求走系统代理（与本地 127.0.0.1 显式禁代理相反）；
# 可通过 RE0_AI_NO_PROXY=1 强制直连（排障用）。
def _cloud_opener():
    if os.environ.get("RE0_AI_NO_PROXY", "").strip() == "1":
        return urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return urllib.request.build_opener()


class ProviderResponse:
    def __init__(self, text: str, input_tokens: int = 0,
                 output_tokens: int = 0, raw: dict[str, Any] | None = None) -> None:
        self.text = text
        self.input_tokens = max(0, int(input_tokens or 0))
        self.output_tokens = max(0, int(output_tokens or 0))
        self.raw = raw or {}


Transport = Callable[[str, dict[str, Any], dict[str, str], float], dict[str, Any]]


def default_transport(url: str, payload: dict[str, Any],
                      headers: dict[str, str], timeout: float) -> dict[str, Any]:
    request = urllib.request.Request(
        url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers}, method="POST")
    try:
        with _cloud_opener().open(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", "replace")[:600]
        except Exception:  # noqa: BLE001
            pass
        if exc.code in (408, 409, 425, 429) or exc.code >= 500:
            raise AIUnavailable(f"HTTP {exc.code}: {body}") from exc
        raise AIAPIError(f"HTTP {exc.code}: {body}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AIUnavailable(f"网络不可达/超时: {type(exc).__name__}: {exc}") from exc


class BaseProvider:
    def __init__(self, spec: ProviderSpec, api_key: str,
                 transport: Transport | None = None) -> None:
        self.spec = spec
        if not api_key:
            raise AIConfigError(
                f"provider {spec.name} 的密钥环境变量 {spec.api_key_env} 未设置")
        self._api_key = api_key
        self._transport = transport or default_transport

    def chat(self, messages: list[dict[str, Any]], model_id: str,
             *, max_new_tokens: int = 1024, temperature: float | None = None,
             top_p: float | None = None,
             json_mode: bool = False) -> ProviderResponse:
        raise NotImplementedError

    def discover_models(self) -> list[str]:
        """从供应商 GET /models 拉取可用模型 ID（只读，不消耗 token）。"""
        url = self.spec.base_url + "/models"
        request = urllib.request.Request(url, headers=self._auth_headers())
        try:
            with _cloud_opener().open(
                    request, timeout=min(15.0, self.spec.timeout_s)) as r:
                data = json.loads(r.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            raise AIUnavailable(
                f"拉取模型列表失败: {type(exc).__name__}: {str(exc)[:160]}") from exc
        rows = data.get("data") if isinstance(data, dict) else None
        if not isinstance(rows, list):
            return []
        return [str(x.get("id")) for x in rows
                if isinstance(x, dict) and x.get("id")]

    def health(self) -> dict[str, Any]:
        """只读探活：不消耗 token（GET /models）。"""
        url = self.spec.base_url + "/models"
        request = urllib.request.Request(url, headers=self._auth_headers())
        try:
            with _cloud_opener().open(request, timeout=min(10.0, self.spec.timeout_s)) as r:
                data = json.loads(r.read().decode("utf-8"))
            return {"ok": True, "provider": self.spec.name,
                    "models": len(data.get("data", [])) if isinstance(data, dict) else 0}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "provider": self.spec.name,
                    "error": f"{type(exc).__name__}: {str(exc)[:160]}"}

    def _auth_headers(self) -> dict[str, str]:
        return {}

    @staticmethod
    def _to_wire(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for msg in messages or []:
            role = str(msg.get("role", "user"))
            content = msg.get("content")
            if isinstance(content, str):
                out.append({"role": role, "content": content})
            elif isinstance(content, list):
                parts: list[dict[str, Any]] = []
                for part in content:
                    if not isinstance(part, dict):
                        continue
                    kind = str(part.get("type", "text")).lower()
                    if kind == "text":
                        parts.append({"type": "text", "text": str(part.get("text", ""))})
                    elif kind in ("image", "image_url"):
                        image = part.get("image") or part.get("image_url")
                        if isinstance(image, dict):
                            image = image.get("url")
                        parts.append({"type": "image_url",
                                      "image_url": {"url": str(image or "")}})
                out.append({"role": role, "content": parts})
            else:
                out.append({"role": role, "content": str(content or "")})
        return out


class OpenAICompatibleProvider(BaseProvider):
    def _auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._api_key}",
                **self.spec.extra_headers}

    def chat(self, messages, model_id, *, max_new_tokens=1024,
             temperature=None, top_p=None, json_mode=False):
        payload: dict[str, Any] = {
            "model": model_id,
            "messages": self._to_wire(messages),
            "max_tokens": int(max_new_tokens),
        }
        if temperature is not None:
            payload["temperature"] = float(temperature)
        if top_p is not None:
            payload["top_p"] = float(top_p)
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        data = self._transport(self.spec.base_url + "/chat/completions",
                               payload, self._auth_headers(), self.spec.timeout_s)
        choices = data.get("choices") or []
        if not choices:
            raise AIAPIError("供应商响应无 choices")
        text = str((choices[0].get("message") or {}).get("content") or "")
        usage = data.get("usage") or {}
        return ProviderResponse(
            text=text,
            input_tokens=usage.get("prompt_tokens", usage.get("input_tokens", 0)),
            output_tokens=usage.get("completion_tokens", usage.get("output_tokens", 0)),
            raw=data)


class AnthropicProvider(BaseProvider):
    def _auth_headers(self) -> dict[str, str]:
        return {"x-api-key": self._api_key,
                "anthropic-version": "2023-06-01",
                **self.spec.extra_headers}

    def chat(self, messages, model_id, *, max_new_tokens=1024,
             temperature=None, top_p=None, json_mode=False):
        # Anthropic system 单独字段；其余保持 wire 格式
        wire = self._to_wire(messages)
        system_parts = [m["content"] for m in wire if m.get("role") == "system"]
        body_messages = [m for m in wire if m.get("role") != "system"]
        system_text = "\n".join(
            p if isinstance(p, str) else json.dumps(p, ensure_ascii=False)
            for p in system_parts)
        payload: dict[str, Any] = {
            "model": model_id,
            "messages": body_messages,
            "max_tokens": int(max_new_tokens),
        }
        if system_text:
            payload["system"] = system_text
        if temperature is not None:
            payload["temperature"] = float(temperature)
        if top_p is not None:
            payload["top_p"] = float(top_p)
        data = self._transport(self.spec.base_url + "/messages",
                               payload, self._auth_headers(), self.spec.timeout_s)
        blocks = data.get("content") or []
        text = "".join(str(b.get("text", "")) for b in blocks
                       if isinstance(b, dict) and b.get("type") == "text")
        usage = data.get("usage") or {}
        return ProviderResponse(
            text=text,
            input_tokens=usage.get("input_tokens", 0),
            output_tokens=usage.get("output_tokens", 0),
            raw=data)


def make_provider(spec: ProviderSpec, api_key: str,
                  transport: Transport | None = None) -> BaseProvider:
    if spec.kind == "openai_compatible":
        return OpenAICompatibleProvider(spec, api_key, transport)
    if spec.kind == "anthropic":
        return AnthropicProvider(spec, api_key, transport)
    raise AIConfigError(f"未知 provider kind: {spec.kind}")
