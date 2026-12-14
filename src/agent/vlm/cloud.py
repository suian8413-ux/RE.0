# -*- coding: utf-8 -*-
"""VLM 客户端解析：云端 API 优先，未配置时回退现有本地/HTTP 链路。

业务侧（runtime / brain / avatar / cli）统一调用本模块，不再自行判断
`RE0_VLM_URL` 或实例化 Qwen2VLClient，避免绑定供应商与本地模型。

切换策略（RE0_AI_MODE）：
- auto（默认）：有可用云端模型（配置+密钥）→ 云端；否则本地，行为与迁移前一致；
- cloud：强制云端，未配置则抛 AINotConfigured（不静默回退）；
- local：强制本地（旧链路）。
"""
from __future__ import annotations

import os
from typing import Any

from src.aiapi.client import build_client
from src.aiapi.store import ConfigStore


def ai_mode() -> str:
    return (os.environ.get("RE0_AI_MODE") or "auto").strip().lower()


def cloud_available(root: str | None = None) -> bool:
    try:
        config = ConfigStore(root).load()
        return bool(config.route_for("default")) and any(
            name in config.models
            and config.models[name].enabled
            and config.models[name].provider in config.providers
            and config.providers[config.models[name].provider].enabled
            and config.api_key(config.models[name].provider)
            for name in config.route_for("default"))
    except Exception:  # noqa: BLE001
        return False


def cloud_status(root: str | None = None) -> dict[str, Any] | None:
    """云端接入状态（不加载本地模型）；未配置返回 None 由调用方回退。"""
    if not cloud_available(root):
        return None
    try:
        from src.aiapi.client import build_client
        return build_client(task="default", root=root).health()
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:160]}"}


def resolve_vlm_client(*, task: str = "default",
                       local_url: str | None = None,
                       local_factory: Any = None,
                       root: str | None = None) -> Any:
    """返回实现 generate/generate_json/health 的客户端。

    local_factory：无参可调用，返回旧链路客户端（HttpVLMClient 或 Qwen2VLClient）。
    仅当云端不可用且模式非 cloud 时调用。
    """
    mode = ai_mode()
    if mode in ("auto", "cloud"):
        if cloud_available(root):
            return build_client(task=task, root=root)
        if mode == "cloud":
            from src.aiapi.errors import AINotConfigured
            raise AINotConfigured("RE0_AI_MODE=cloud 但未配置可用云端模型/密钥")

    # 本地小模型退出开关：设置后即使未配置云端也不再加载本地小模型，
    # 而是明确报错（不伪造成功、不静默回退）。仅影响 LLM/VLM，不影响医学 U-Net。
    if (os.environ.get("RE0_AI_LOCAL_DISABLE") or "").strip() in ("1", "true", "yes", "on"):
        from src.aiapi.errors import AINotConfigured
        raise AINotConfigured(
            "已设置 RE0_AI_LOCAL_DISABLE=1，且未配置可用云端模型。"
            "请在 AI 配置页填写云端 API，或取消该开关以恢复本地回退。")

    if local_factory is not None:
        return local_factory()
    if local_url:
        from src.agent.vlm.http_client import HttpVLMClient
        return HttpVLMClient(local_url)
    from src.agent.vlm.qwen2vl import Qwen2VLClient
    return Qwen2VLClient()
