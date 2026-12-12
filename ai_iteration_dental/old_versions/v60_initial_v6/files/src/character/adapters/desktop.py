# -*- coding: utf-8 -*-
"""桌面伙伴（桌宠）Adapter：只有能力探测，没有真实连接。

当前环境事实（batch006/06_character/desktop_companion_investigation.md）：
没有可用的桌宠程序、没有 IPC 端点、没有可加载的渲染资源。

因此本 Adapter 的行为被硬性限定为：

  1. `probe()` 在默认环境下**只可能返回 NONE**；
  2. 即使探测目标文件存在，也只返回 **NOT_IMPLEMENTED**（协议未实现），
     **永不返回 AVAILABLE** —— 不伪造连接，不假装能驱动一个不存在的进程；
  3. 其余全部方法 no-op，且**不抛异常**，不建线程、不开 socket、不写文件。

探测是"真探测"而非"硬编码 NONE"：候选目标来自环境变量
`RE0_DESKTOP_COMPANION_PATH`（多个用 os.pathsep 分隔），
本版本不读取桌面进程列表（那需要平台相关 API，超出第一批范围）。
"""
from __future__ import annotations

import os
from pathlib import Path

from ..interfaces import ICharacterAdapter
from ..models import CharacterCapabilities, CharacterProfile, CharacterStatus

__all__ = ["DesktopCompanionAdapter", "ENV_TARGETS"]

ENV_TARGETS = "RE0_DESKTOP_COMPANION_PATH"

_NONE_CAPS = CharacterCapabilities(
    can_render=False,
    can_animate=False,
    can_notify=False,
    can_receive_input=False,
    probe_result="NONE",
)

_NOT_IMPLEMENTED_CAPS = CharacterCapabilities(
    can_render=False,       # 检测到目标也不声明可渲染：协议未实现
    can_animate=False,
    can_notify=False,
    can_receive_input=False,
    probe_result="NOT_IMPLEMENTED",
)


class DesktopCompanionAdapter(ICharacterAdapter):
    """桌宠出口占位实现。所有方法不抛异常。"""

    def __init__(self, targets: list[str] | None = None) -> None:
        self._explicit_targets = [str(t) for t in (targets or []) if str(t).strip()]
        self._profile = CharacterProfile()
        self._status = CharacterStatus()
        self._last_probe = _NONE_CAPS

    # ── 探测 ────────────────────────────────────────────────────
    def _targets(self) -> list[str]:
        if self._explicit_targets:
            return self._explicit_targets
        raw = os.environ.get(ENV_TARGETS, "")
        return [part for part in raw.split(os.pathsep) if part.strip()]

    def probe(self) -> CharacterCapabilities:
        """探测桌宠目标是否存在。永不抛异常，永不返回 AVAILABLE。"""
        try:
            for target in self._targets():
                try:
                    if Path(target).exists():
                        self._last_probe = _NOT_IMPLEMENTED_CAPS
                        return self._last_probe
                except OSError:
                    continue
        except Exception:
            pass
        self._last_probe = _NONE_CAPS
        return self._last_probe

    # ── ICharacterAdapter（全部 no-op）──────────────────────────
    def initialize(self, profile: CharacterProfile) -> CharacterCapabilities:
        try:
            if profile is not None:
                self._profile = profile
        except Exception:
            pass
        return self.probe()

    def update_state(self, status: CharacterStatus) -> None:
        try:
            if isinstance(status, CharacterStatus):
                self._status = status
        except Exception:
            pass

    def notify(self, message: str, level: str = "info") -> None:
        """无桌宠可通知。保留方法签名，不产生副作用。"""
        return None

    def interact(self) -> dict | None:
        """无桌宠输入通道。"""
        return None

    def shutdown(self) -> None:
        return None

    @property
    def available(self) -> bool:
        """桌宠是否真正可用。本版本恒 False（见模块 docstring 第 2 条）。"""
        return self._last_probe.probe_result == "AVAILABLE"
