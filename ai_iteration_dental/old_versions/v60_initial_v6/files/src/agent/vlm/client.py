"""VLM 客户端协议与异常。"""

from __future__ import annotations

from typing import Any, Protocol


class VLMError(RuntimeError):
    """VLM 调用或输出校验失败。"""


class VLMUnavailable(VLMError):
    """模型权重/依赖/设备不可用。"""


class VLMClient(Protocol):
    def generate(self, messages: list[dict[str, Any]],
                 max_new_tokens: int = 512,
                 max_pixels: int | None = None) -> str:
        ...

    def generate_json(self, messages: list[dict[str, Any]],
                      max_new_tokens: int = 512,
                      max_pixels: int | None = None) -> dict[str, Any]:
        ...
