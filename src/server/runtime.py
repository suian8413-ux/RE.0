# -*- coding: utf-8 -*-
"""进程级单例运行时（从 ``src/server/app.py`` 下沉）。

只承载「有状态、懒加载」的运行时对象，让路由蓝图保持无全局副作用：
  - ChatAgent 会话表（每浏览器 session 一个）
  - 专业助手管道 ``AssistantPipeline``（V4.3.1）
  - 上传文件上下文 ``FileStore``

任务服务 ``TaskService`` 因被测试直接 import 并参与 Character 装配，
仍保留在 ``src/server/app.py``（``_get_task_service``）。
"""
from __future__ import annotations

import os
import threading

from config import settings

__all__ = [
    "get_chat_session_lock", "get_chat_agent",
    "get_v3_pipeline", "get_file_store", "reset_runtime_state",
]

# ── ChatAgent 会话 ─────────────────────────────────────────────
_chat_agents: dict = {}
_chat_locks: dict[str, threading.Lock] = {}
_chat_lock = threading.Lock()          # 只保护上面两个字典
_chat_toolbox = None
_chat_vlm_router = None
_chat_vlm_failed = False
_chat_vlm_error = None

# ── 专业助手管道（V4.3.1）──────────────────────────────────────
_v3_pipeline_lock = threading.Lock()
_v3_pipeline = None

# ── 文件上下文 ─────────────────────────────────────────────────
_context_lock = threading.Lock()
_file_store = None


def _project_root() -> str:
    from utils.paths import ROOT_DIR
    return ROOT_DIR


def get_chat_session_lock(session_id: str) -> threading.Lock:
    with _chat_lock:
        lock = _chat_locks.get(session_id)
        if lock is None:
            lock = threading.Lock()
            _chat_locks[session_id] = lock
        return lock


def get_v3_pipeline():
    global _v3_pipeline
    if _v3_pipeline is None:
        with _v3_pipeline_lock:
            if _v3_pipeline is None:
                import sys
                root = _project_root()
                if root not in sys.path:
                    sys.path.insert(0, root)
                from scripts.agent_pipeline import AssistantPipeline
                _v3_pipeline = AssistantPipeline(enable_vlm=True)
    return _v3_pipeline


def get_file_store():
    global _file_store
    if _file_store is None:
        with _context_lock:
            if _file_store is None:
                from src.agent.context.store import FileStore
                _file_store = FileStore(_project_root())
    return _file_store


def get_chat_agent(session_id: str, agent_mode: str = "rule"):
    """每个浏览器 session 一个 ChatAgent；按请求切换规则/VLM 路由。"""
    global _chat_toolbox, _chat_vlm_router, _chat_vlm_failed, _chat_vlm_error
    from src.agent.chat.agent import ChatAgent
    from src.agent.tools.project_tools import ProjectToolbox

    if _chat_toolbox is None:
        _chat_toolbox = ProjectToolbox()

    agent = _chat_agents.get(session_id)
    if agent is None:
        with _chat_lock:
            agent = _chat_agents.get(session_id)
            if agent is None:
                agent = ChatAgent(toolbox=_chat_toolbox)
                _chat_agents[session_id] = agent

    want_vlm = agent_mode == "vlm" or settings.chat_vlm_enabled
    if want_vlm and _chat_vlm_failed:
        # 服务启动慢导致的首次失败不应永久锁死规则版：探活成功后清除标记。
        service_url = settings.vlm_service_url
        if service_url:
            try:
                from src.agent.vlm.http_client import HttpVLMClient
                HttpVLMClient(service_url).health()
            except Exception:  # noqa: BLE001
                pass
            else:
                _chat_vlm_failed = False
                _chat_vlm_error = ""
                _chat_vlm_router = None
    if want_vlm and not _chat_vlm_failed:
        if _chat_vlm_router is None:
            try:
                from src.agent.vlm.router import VLMRouter
                from src.agent.vlm.cloud import ai_mode, resolve_vlm_client
                service_url = settings.vlm_service_url

                def _local_chat_client():
                    from src.agent.vlm.qwen2vl import Qwen2VLClient
                    return Qwen2VLClient()

                client = resolve_vlm_client(
                    task="chat.reply", local_url=service_url,
                    local_factory=None if service_url else _local_chat_client)
                if ai_mode() in ("auto", "cloud") and \
                        client.__class__.__module__.startswith("src.aiapi"):
                    print("[OK] Chat VLM 使用统一云端 API（供应商中立）")
                elif service_url:
                    print(f"[OK] Chat VLM 使用独立服务: {service_url}")
                else:
                    print("[OK] Chat VLM 使用主进程内加载")
                _chat_vlm_router = VLMRouter(
                    client, _chat_toolbox.registry.specs())
            except Exception as exc:  # noqa: BLE001
                _chat_vlm_failed = True
                _chat_vlm_error = f"{type(exc).__name__}: {exc}"
                print(f"[WARN] Chat VLM 加载失败，使用规则版：{_chat_vlm_error}")
        agent.vlm_router = _chat_vlm_router
    else:
        agent.vlm_router = None
    return agent


def reset_runtime_state() -> None:
    """测试辅助：清空懒加载单例（不触碰生产数据）。"""
    global _v3_pipeline, _file_store, _chat_toolbox
    global _chat_vlm_router, _chat_vlm_failed, _chat_vlm_error
    with _chat_lock:
        _chat_agents.clear()
        _chat_locks.clear()
    _chat_toolbox = None
    _chat_vlm_router = None
    _chat_vlm_failed = False
    _chat_vlm_error = None
    with _context_lock:
        _file_store = None
    _v3_pipeline = None
    _ = os  # 保持 os 导入以兼容历史调试钩子
