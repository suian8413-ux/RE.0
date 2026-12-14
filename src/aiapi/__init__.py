# -*- coding: utf-8 -*-
"""RE.0 统一云端模型 API 接入层。

设计边界
--------
- **供应商中立**：业务/Agent 只依赖本层的 ``CloudModelClient``，不直接绑定某一家。
- **密钥只从环境变量读取**：配置里只写环境变量名，绝不写密钥值；密钥不进前端、日志、Git。
- **隐私闸门**：患者影像/文本外发默认关闭，需显式开关 + 审计（``privacy.py``）。
- **可观测**：按调用记录 token/延迟/费用到 logs/（已 gitignore），不记录正文。
- **可降级**：供应商/模型独立启停；全部不可用时抛明确错误，由调用方回退规则层。

本层*不*使用 Mock 冒充真实验收；单元测试注入假传输仅验证协议与容错，
真实云端验收必须在配置真实 Key 后另行执行。
"""
from __future__ import annotations

from .client import CloudModelClient, build_client
from .config import AIConfig, ModelSpec, ProviderSpec, load_config
from .errors import (
    AIAllProvidersFailed,
    AIAPIError,
    AIConfigError,
    AINotConfigured,
    AIPrivacyError,
    AIUnavailable,
)
from .usage import UsageTracker, get_usage_tracker
from .store import ConfigStore, SecureKeyStore, get_key_store

__all__ = [
    "CloudModelClient",
    "build_client",
    "AIConfig",
    "ModelSpec",
    "ProviderSpec",
    "load_config",
    "AIAPIError",
    "AIConfigError",
    "AINotConfigured",
    "AIUnavailable",
    "AIAllProvidersFailed",
    "AIPrivacyError",
    "UsageTracker",
    "get_usage_tracker",
    "ConfigStore",
    "SecureKeyStore",
    "get_key_store",
]
