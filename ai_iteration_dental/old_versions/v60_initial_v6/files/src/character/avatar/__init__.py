# -*- coding: utf-8 -*-
"""RE.0 AI 角色系统 —— 统一角色控制层（可替换式分层架构）。

模块布局（RE0-AI-AVATAR-SYSTEM-END-TO-END-IMPLEMENTATION-001 §3.2-§3.4）：
  protocol.py   ACP v1.0 统一角色协议（校验/过期/兼容性）
  emotions.py   情绪引擎（与状态正交、可恢复）
  scheduler.py  动作调度器（优先级/打断/去重/冷却）
  composer.py   Character 状态 + 情绪 + 调度 → ACP
  manifest.py   角色能力描述文件（能力协商）
  manifests/    每角色一份 manifest（当前：ruic2d_p01_kujira.json）
  adapter.py    AvatarCharacterAdapter（实现现有 ICharacterAdapter，纯格式化，零 I/O）
  outbox.py     线程安全命令发件箱
  bridge_map.py ACP → RuiC-2D 桥命令（唯一知道 RuiC-2D 实现的渲染映射层）
  transport.py  发件箱 → 桥 的 HTTP 泵（独立线程，由组合根启动）

数据流：
  Agent Runtime 事件 → CharacterManager（现有，权威状态）
                       → AvatarCharacterAdapter.update_state/interact
                       → ACP（本包协议）→ BridgeRenderer 差分
                       → CommandOutbox → BridgeTransport → RuiC-2D lab 桥 → 角色渲染

保护边界：本包为**纯新增**；不修改 src/character 任何既有文件；不反向控制任务状态。
"""
from __future__ import annotations

__all__ = [
    "AvatarCharacterAdapter",
    "AvatarComposer",
    "AvatarBrain",
    "FakeVLM",
    "EmotionEngine",
    "MotionScheduler",
    "CommandOutbox",
    "BridgeRenderer",
    "BridgeTransport",
    "load_manifest",
    "load_bundled_manifest",
    "make_acp",
    "validate_acp",
]

from .adapter import AvatarCharacterAdapter
from .brain import AvatarBrain, FakeVLM
from .bridge_map import BridgeRenderer
from .composer import AvatarComposer
from .emotions import EmotionEngine
from .manifest import load_bundled_manifest, load_manifest
from .outbox import CommandOutbox
from .protocol import make_acp, validate_acp
from .scheduler import MotionScheduler
from .transport import BridgeTransport
