"""通过本地 HTTP 调用独立 VLM 服务（VLM 自己的 venv）。"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from .client import VLMError, VLMUnavailable
from .validators import extract_json

# 目标永远是本机 127.0.0.1 的 VLM 服务。系统全局代理（http_proxy 等）会把
# 本地请求也劫持走，这里显式禁用代理，避免主服务在装有代理的机器上调不通。
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class HttpVLMClient:
    def __init__(self, base_url: str, timeout: float = 180.0) -> None:
        self.base_url = str(base_url).rstrip("/")
        self.timeout = float(timeout)

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        request = urllib.request.Request(
            self.base_url + "/generate",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with _OPENER.open(request, timeout=self.timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            # 服务活着但模型输出/校验失败：这是 VLMError，不是“不可达”。
            body = ""
            try:
                body = exc.read().decode("utf-8", "replace")
            except Exception:  # noqa: BLE001
                pass
            detail = body
            try:
                detail = json.loads(body).get("error") or body
            except Exception:  # noqa: BLE001
                pass
            raise VLMError(
                f"VLM 服务返回 HTTP {exc.code}：{str(detail)[:500]}") from exc
        except urllib.error.URLError as exc:
            raise VLMUnavailable(
                f"VLM 服务不可达（{self.base_url}）：{exc}") from exc
        except Exception as exc:  # noqa: BLE001
            raise VLMError(f"VLM 服务请求失败：{exc}") from exc
        if not data.get("ok"):
            raise VLMError(data.get("error") or "VLM 服务返回失败")
        return data

    def generate(self, messages: list[dict[str, Any]],
                 max_new_tokens: int = 512,
                 do_sample: bool = False,
                 temperature: float | None = None,
                 top_p: float | None = None,
                 max_pixels: int | None = None,
                 repetition_penalty: float | None = None,
                 no_repeat_ngram_size: int | None = None) -> str:
        payload: dict[str, Any] = {
            "messages": messages,
            "max_new_tokens": int(max_new_tokens),
            "json_mode": False,
            "do_sample": bool(do_sample),
            "temperature": temperature,
            "top_p": top_p,
            "max_pixels": max_pixels,
        }
        # 只在显式给出时才带上：老服务端不认识这两个字段也不会受影响，
        # 且不带时请求体与历史逐字一致。
        if repetition_penalty is not None:
            payload["repetition_penalty"] = float(repetition_penalty)
        if no_repeat_ngram_size is not None:
            payload["no_repeat_ngram_size"] = int(no_repeat_ngram_size)
        data = self._post(payload)
        return str(data.get("text", ""))

    def generate_json(self, messages: list[dict[str, Any]],
                      max_new_tokens: int = 512,
                      max_pixels: int | None = None) -> dict[str, Any]:
        data = self._post({
            "messages": messages,
            "max_new_tokens": int(max_new_tokens),
            "json_mode": True,
            "max_pixels": max_pixels,
        })
        payload = data.get("payload")
        if isinstance(payload, dict):
            return payload
        return extract_json(str(data.get("text", "")))

    def health(self) -> dict[str, Any]:
        try:
            with _OPENER.open(
                    self.base_url + "/health", timeout=3) as response:
                return json.loads(response.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            raise VLMUnavailable(f"VLM 服务健康检查失败：{exc}") from exc
