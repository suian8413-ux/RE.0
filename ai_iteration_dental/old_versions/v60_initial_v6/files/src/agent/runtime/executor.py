# -*- coding: utf-8 -*-
"""V4.3.1：任务执行隔离。

设计：
  - 聊天/只读请求不再被全局锁串行；
  - 分割等重任务进入单 worker 队列，避免 GPU/IO 竞争，但不阻塞其他会话；
  - 为后续暂停/恢复/取消预留 should_cancel 与事件回调。
"""
from __future__ import annotations

import threading
import traceback
from concurrent.futures import ThreadPoolExecutor
from typing import Callable


class TaskExecutor:
    def __init__(self, max_workers: int = 1) -> None:
        self._pool = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="re0-task")
        self._lock = threading.Lock()
        self._cancelled: set[str] = set()
        self._running: set[str] = set()

    def submit(self, task_id: str, fn: Callable[[], None]) -> None:
        with self._lock:
            self._cancelled.discard(task_id)
            self._running.add(task_id)

        def _wrapped() -> None:
            try:
                fn()
            except Exception:  # noqa: BLE001 — 任务异常必须落库，不吞掉
                traceback.print_exc()
            finally:
                with self._lock:
                    self._running.discard(task_id)

        self._pool.submit(_wrapped)

    def cancel(self, task_id: str) -> None:
        with self._lock:
            self._cancelled.add(task_id)

    def should_cancel(self, task_id: str) -> bool:
        with self._lock:
            return task_id in self._cancelled

    def is_running(self, task_id: str) -> bool:
        with self._lock:
            return task_id in self._running

    def clear_cancel(self, task_id: str) -> None:
        with self._lock:
            self._cancelled.discard(task_id)

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
