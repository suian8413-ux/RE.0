# -*- coding: utf-8 -*-
"""Flask 蓝图包：按职责拆分 ``src/server/app.py`` 的路由。

- ``pages``        : 页面与健康检查
- ``segmentation`` : 牙齿分割 / 预览 / 产物列表
- ``agent_chat``   : Agent 对话、文件上下文、身份、VLM 状态
- ``tasks``        : 任务编排、QC、MCP 状态
- ``character``    : Character / Avatar 运行时
- ``downloads``    : 受控产物下载

所有蓝图只做「HTTP 适配」：解析请求 → 调用算法/服务层 → 序列化响应。
"""
from __future__ import annotations

__all__ = ["pages", "segmentation", "agent_chat", "tasks", "character",
           "downloads"]
