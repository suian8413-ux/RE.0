"""统一 API 层异常类型（调用方据此决定降级/重试/报错）。"""
from __future__ import annotations


class AIAPIError(RuntimeError):
    """统一 API 层基类。"""


class AIConfigError(AIAPIError):
    """配置错误（provider/model 缺失、密钥环境变量名无效等）。"""


class AINotConfigured(AIAPIError):
    """未配置任何启用的云端 provider/model——不是故障，是未启用。"""


class AIUnavailable(AIAPIError):
    """provider 不可达 / 超时 / 服务端错误（可重试）。"""


class AIAllProvidersFailed(AIAPIError):
    """所有候选 provider/model 都失败；携带逐项原因供上层如实报错。"""

    def __init__(self, message: str, attempts: list[str] | None = None) -> None:
        super().__init__(message)
        self.attempts = list(attempts or [])


class AIPrivacyError(AIAPIError):
    """隐私闸门拒绝外发（患者影像/文本未获授权）。"""
