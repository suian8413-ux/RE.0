# -*- coding: utf-8 -*-
"""Character Adapter 接口（ABC）。

6 个方法，与 Batch006 规划 §5.2 C-05 逐项一致：
initialize / update_state / notify / interact / probe / shutdown。

设计意图：Adapter 是"角色状态的外设出口"。不同出口（工作台 JSON、桌面宠物、
未来语音）实现同一组方法，CharacterManager 不关心具体实现。
因此 adapters 可独立替换——`issubclass(X, ICharacterAdapter)` 是可断言的契约。

硬性约束（写进接口文档而非仅靠约定）：
  - 任何方法都**不得抛异常**给调用方（外设不可用是常态，不是错误）；
  - 不得在此层写数据库 / 发网络请求 / 起线程；
  - 不得修改 CharacterStatus 之外的全局状态。
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from .models import CharacterCapabilities, CharacterProfile, CharacterStatus

__all__ = ["ICharacterAdapter"]


class ICharacterAdapter(ABC):
    """角色渲染/交互外设的抽象接口。"""

    @abstractmethod
    def initialize(self, profile: CharacterProfile) -> CharacterCapabilities:
        """加载角色配置并返回能力探测结果。"""

    @abstractmethod
    def update_state(self, status: CharacterStatus) -> None:
        """接收最新角色状态（推模式，Adapter 不主动拉）。"""

    @abstractmethod
    def notify(self, message: str, level: str = "info") -> None:
        """向该外设投递一条通知。level: info / warning / error。"""

    @abstractmethod
    def interact(self) -> dict | None:
        """读取该外设产生的用户输入；无输入时返回 None。"""

    @abstractmethod
    def probe(self) -> CharacterCapabilities:
        """探测外设可用性。必须可重复调用且无副作用。"""

    @abstractmethod
    def shutdown(self) -> None:
        """释放资源。必须可重复调用（幂等）。"""
