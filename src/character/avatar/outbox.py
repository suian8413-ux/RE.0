# -*- coding: utf-8 -*-
"""命令发件箱 —— 适配层与传输层之间的线程安全队列。

为什么存在：ICharacterAdapter 硬性约束「不得发网络请求 / 不得起线程」
（src/character/interfaces.py 头注释）。因此适配器只把 ACP 命令投进本发件箱；
真正的 HTTP 传输由独立的 BridgeTransport 泵完成（由组合根/测试启动）。

依赖：仅 Python 标准库。
"""
from __future__ import annotations

import threading
import time

__all__ = ["CommandOutbox"]

MAX_OUTBOX = 64  # 超限丢弃最旧（角色渲染是实时流，陈旧命令没有回放价值）


class CommandOutbox:
    def __init__(self, max_size: int = MAX_OUTBOX):
        self._items = []
        self._lock = threading.Lock()
        self._max = max(1, int(max_size))
        self._dropped = 0
        self._seq = 0

    def put(self, command: dict) -> dict:
        """投递一条命令（通常为 ACP dict 或渲染层命令 dict）。返回投递摘要。"""
        with self._lock:
            self._seq += 1
            now = time.time()
            entry = {"seq": self._seq, "enqueued_at": now, "command": command}
            self._items.append(entry)
            while len(self._items) > self._max:
                self._items.pop(0)
                self._dropped += 1
            return {"seq": self._seq, "depth": len(self._items), "dropped_total": self._dropped}

    def drain(self) -> list:
        """取走全部待发命令（FIFO）。"""
        with self._lock:
            items, self._items = self._items, []
            return items

    def depth(self) -> int:
        with self._lock:
            return len(self._items)

    def stats(self) -> dict:
        with self._lock:
            return {"depth": len(self._items), "dropped_total": self._dropped, "seq": self._seq}
