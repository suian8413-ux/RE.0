# -*- coding: utf-8 -*-
"""统一 API 配置：provider/model 注册表、任务路由、按任务选模型。

安全纪律：
- 配置只引用**环境变量名**（`api_key_env`），不存密钥值；
- 配置文件默认不入库（configs/ai_models.json，见 .gitignore），
  仓库内只放无密钥的示例 configs/ai_models.example.json；
- 可用环境变量 `RE0_AI_CONFIG` 指定外部配置文件绝对路径；
- provider/model 可独立 enabled 启停。
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .errors import AIConfigError

_DEFAULT_CONFIG_PATH = "configs/ai_models.json"


@dataclass(frozen=True)
class ProviderSpec:
    """一个云端供应商接入点。"""
    name: str
    kind: str                     # openai_compatible | anthropic
    base_url: str
    api_key_env: str              # 环境变量名，不是密钥值
    key_id: str = ""              # 加密 key store 的键（默认回退到 provider name）
    enabled: bool = True
    timeout_s: float = 60.0
    max_retries: int = 2
    extra_headers: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ModelSpec:
    """一个可调用模型（挂在某 provider 下）。"""
    name: str                     # 逻辑名，路由用
    provider: str
    model_id: str                 # 供应商侧模型 ID
    enabled: bool = True
    max_new_tokens: int = 1024
    price_in_per_mtok: float | None = None    # 可选单价（USD /百万输入 token）
    price_out_per_mtok: float | None = None   # 用于成本统计；未知则记 None，不编造


@dataclass(frozen=True)
class AIConfig:
    providers: dict[str, ProviderSpec]
    models: dict[str, ModelSpec]
    routes: dict[str, tuple[str, ...]]   # task -> 候选模型逻辑名（按顺序故障切换）
    allow_external_patient_images: bool = False
    key_resolver: Any = None             # (env_name|key_id) -> str|None；由 store 注入

    def route_for(self, task: str) -> tuple[str, ...]:
        if task in self.routes:
            return self.routes[task]
        return self.routes.get("default", ())

    def api_key(self, provider_name: str) -> str | None:
        provider = self.providers.get(provider_name)
        if provider is None:
            return None
        env_value = os.environ.get(provider.api_key_env)
        if env_value:
            return env_value
        if self.key_resolver is not None:
            try:
                return self.key_resolver(provider.key_id or provider_name) or None
            except Exception:  # noqa: BLE001
                return None
        return None


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise AIConfigError(f"API 配置文件不存在: {path}") from exc
    except json.JSONDecodeError as exc:
        raise AIConfigError(f"API 配置不是合法 JSON: {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise AIConfigError(f"API 配置根节点必须是对象: {path}")
    return data


def load_config(root: str | Path | None = None,
                path: str | Path | None = None) -> AIConfig:
    """加载配置；找不到文件时返回空配置（云端未启用，非错误）。"""
    base = Path(root) if root else Path(__file__).resolve().parents[2]
    cfg_path = Path(path or os.environ.get("RE0_AI_CONFIG") or (base / _DEFAULT_CONFIG_PATH))
    if not cfg_path.is_absolute():
        cfg_path = base / cfg_path
    if not cfg_path.exists():
        return AIConfig(providers={}, models={}, routes={},
                        allow_external_patient_images=False)

    raw = _read_json(cfg_path)
    providers: dict[str, ProviderSpec] = {}
    for name, item in (raw.get("providers") or {}).items():
        if not isinstance(item, dict):
            raise AIConfigError(f"provider {name} 配置必须是对象")
        key_env = str(item.get("api_key_env") or "").strip()
        if not key_env or not key_env.isidentifier():
            raise AIConfigError(f"provider {name} 的 api_key_env 无效: {key_env!r}")
        providers[str(name)] = ProviderSpec(
            name=str(name),
            kind=str(item.get("kind") or "openai_compatible"),
            base_url=str(item.get("base_url") or "").rstrip("/"),
            api_key_env=key_env,
            key_id=str(item.get("key_id") or name),
            enabled=bool(item.get("enabled", True)),
            timeout_s=float(item.get("timeout_s", 60.0)),
            max_retries=max(0, int(item.get("max_retries", 2))),
            extra_headers={str(k): str(v) for k, v in
                           (item.get("extra_headers") or {}).items()},
        )

    models: dict[str, ModelSpec] = {}
    for name, item in (raw.get("models") or {}).items():
        if not isinstance(item, dict):
            raise AIConfigError(f"model {name} 配置必须是对象")
        models[str(name)] = ModelSpec(
            name=str(name),
            provider=str(item.get("provider") or ""),
            model_id=str(item.get("model_id") or ""),
            enabled=bool(item.get("enabled", True)),
            max_new_tokens=int(item.get("max_new_tokens", 1024)),
            price_in_per_mtok=_opt_float(item.get("price_in_per_mtok")),
            price_out_per_mtok=_opt_float(item.get("price_out_per_mtok")),
        )

    routes = {
        str(task): tuple(str(m) for m in (members or []))
        for task, members in (raw.get("routes") or {}).items()
    }
    allow_images = bool(raw.get("allow_external_patient_images", False))
    # 显式环境变量可覆盖；默认始终关闭（外发需主动授权）
    env_images = os.environ.get("RE0_AI_ALLOW_EXTERNAL_IMAGES")
    if env_images is not None:
        allow_images = env_images.strip().lower() in ("1", "true", "yes", "on")

    return AIConfig(providers=providers, models=models, routes=routes,
                    allow_external_patient_images=allow_images)


def _opt_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
