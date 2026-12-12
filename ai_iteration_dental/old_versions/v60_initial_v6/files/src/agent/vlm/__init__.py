"""VLM 接入：Qwen2-VL / Qwen3-VL（含可选 NF4 量化）+ Router + QC Evaluator。

这里用惰性导入：独立 VLM 服务只需要 `qwen2vl`，不希望在 import
`src.agent.vlm` 时把 router/evaluator 及其依赖一起拖进来。
"""

__all__ = [
    "QCEvaluator",
    "Qwen2VLClient",
    "VLMClient",
    "VLMError",
    "VLMRouter",
    "VLMUnavailable",
    "describe",
    "model_type_of",
    "resolve_model_path",
    "resolve_quantize",
    "weight_bytes_of",
]


def __getattr__(name):
    if name == "Qwen2VLClient":
        from .qwen2vl import Qwen2VLClient
        return Qwen2VLClient
    if name in ("resolve_model_path", "resolve_quantize", "describe",
                "model_type_of", "weight_bytes_of"):
        from . import qwen2vl
        return getattr(qwen2vl, name)
    if name in ("VLMClient", "VLMError", "VLMUnavailable"):
        from . import client
        return getattr(client, name)
    if name == "VLMRouter":
        from .router import VLMRouter
        return VLMRouter
    if name == "QCEvaluator":
        from .evaluator import QCEvaluator
        return QCEvaluator
    raise AttributeError(name)
