# -*- coding: utf-8 -*-
"""FairGate 优先级排队 + Task Scheduler（RE0-GPU-GOVERNANCE M3）。

FairGate：替代推理服务的"裸全局锁 FIFO 争抢"。同一时刻仍只有一个持锁者
（序列化语义与原 Lock 完全一致），但等待者按优先级放行，并支持等待超时
（超时返回 None → 服务层返回 QUEUE_TIMEOUT 结构化错误，不再无限挂起）。

TaskScheduler：进程内 GPU 任务槽登记（RUNNING/WAITING 计数与最近任务），
供 /metrics 与前端展示。跨进程协调由 VLM 服务内的 FairGate 承担。

线程安全；永不抛异常。
"""
from __future__ import annotations

import heapq
import itertools
import threading
import time
from collections import deque
from typing import Any, Callable

from .config import DEFAULT_PRIORITY, QUEUE_TIMEOUT_S
from .monitor import get_monitor

__all__ = ["FairGate", "TaskScheduler", "get_scheduler"]


class FairGate:
    """优先级感知的互斥门（002-M7：含 Aging 防饿死）。

    用法（服务端）：
        tok = gate.acquire(priority, label, timeout_s)
        if tok is None: return queue_timeout_response()
        try: ...推理...
        finally: gate.release(tok)

    Aging：等待每满 AGING_STEP_S 秒，有效优先级 +1（上限 +10）——
    低优先级任务等待足够久后会越过新到的高优先级任务，不会永久饿死；
    正在执行的任务不受影响（不抢占）。
    """

    AGING_STEP_S = 15.0
    AGING_MAX_BONUS = 25   # 约 6.25 分钟等待后任何优先级可越过 P2 新到者（P0 40 仍不可越）——防永久饿死

    def __init__(self, name: str = "vlm"):
        self.name = str(name)[:32]
        self._cv = threading.Condition()
        self._busy = False
        self._heap: list = []          # (-eff_priority, seq, label, wid)
        self._waiters: dict[int, dict] = {}   # wid -> {priority, label, queued_at}
        self._seq = itertools.count(1)
        # 指标
        self._last_wait_s = 0.0
        self._max_wait_s = 0.0
        self._total_wait_s = 0.0
        self._acquired = 0
        self._timeouts = 0
        self._in_flight = 0
        self._busy_since = 0.0

    def _aged_pri(self, info: dict) -> int:
        waited = time.time() - info["queued_at"]
        return int(info["priority"]) + min(self.AGING_MAX_BONUS,
                                           int(waited / self.AGING_STEP_S))

    def _rebuild_heap(self) -> None:
        """按当前有效优先级（含 aging）重建堆。等待者数量小，重建代价可忽略。"""
        self._heap = [(-self._aged_pri(info), wid, info["label"], wid)
                      for wid, info in self._waiters.items()]
        heapq.heapify(self._heap)

    def acquire(self, priority: int = DEFAULT_PRIORITY, label: str = "",
                timeout_s: float | None = QUEUE_TIMEOUT_S) -> int | None:
        """按有效优先级（base + aging）排队持锁。超时返回 None。永不抛异常。"""
        pri = max(0, min(99, int(priority)))
        lab = str(label or "")[:64]
        try:
            deadline = None if timeout_s is None else time.monotonic() + max(0.5, float(timeout_s))
            with self._cv:
                wid = next(self._seq)
                self._waiters[wid] = {"priority": pri, "label": lab,
                                      "queued_at": time.time()}
                self._rebuild_heap()
                t0 = time.monotonic()
                while True:
                    if not self._busy and self._heap and self._heap[0][3] == wid:
                        heapq.heappop(self._heap)
                        self._waiters.pop(wid, None)
                        self._busy = True
                        self._busy_since = time.time()
                        self._in_flight += 1
                        self._acquired += 1
                        waited = time.monotonic() - t0
                        self._last_wait_s = waited
                        self._total_wait_s += waited
                        self._max_wait_s = max(self._max_wait_s, waited)
                        return wid
                    remain = None if deadline is None else deadline - time.monotonic()
                    if remain is not None and remain <= 0:
                        self._waiters.pop(wid, None)
                        self._rebuild_heap()
                        self._timeouts += 1
                        try:
                            mon = get_monitor()
                            mon.log_event("queue_timeout", {"gate": self.name,
                                                            "label": lab,
                                                            "priority": pri})
                        except Exception:  # noqa: BLE001
                            pass
                        return None
                    self._cv.wait(remain if remain is not None else 1.0)
                    # 醒来后重算 aging（等待越久有效优先级越高）
                    if wid in self._waiters:
                        self._rebuild_heap()
        except Exception:  # noqa: BLE001 —— 门故障时降级为直通（保持业务可用）
            self._busy = True
            self._in_flight += 1
            return -1  # 哨兵：直通令牌（release 时同样处理）

    def release(self, token: int | None) -> None:
        try:
            with self._cv:
                self._busy = False
                self._in_flight = max(0, self._in_flight - 1)
                self._cv.notify_all()
        except Exception:  # noqa: BLE001
            pass

    def stats(self) -> dict:
        with self._cv:
            return {
                "gate": self.name, "busy": self._busy,
                "busy_since_s": round(time.time() - self._busy_since, 1) if self._busy else 0,
                "waiting": len(self._heap),
                "waiters": [dict(v, waited_s=round(time.time() - v["queued_at"], 1))
                            for v in sorted(self._waiters.values(),
                                            key=lambda x: -x["priority"])[:8]],
                "in_flight": self._in_flight,
                "acquired_total": self._acquired,
                "timeout_total": self._timeouts,
                "last_wait_s": round(self._last_wait_s, 2),
                "max_wait_s": round(self._max_wait_s, 2),
                "avg_wait_s": round(self._total_wait_s / self._acquired, 2) if self._acquired else 0.0,
            }


class TaskScheduler:
    """GPU 任务槽登记（运行中/等待计数 + 最近任务窗口）。"""

    def __init__(self, window: int = 50):
        self._lock = threading.Lock()
        self._running: dict[str, dict] = {}
        self._recent: deque = deque(maxlen=max(10, window))

    def begin(self, task_id: str, kind: str, priority: int, label: str = "") -> None:
        with self._lock:
            self._running[str(task_id)[:64]] = {
                "kind": str(kind)[:40], "priority": int(priority),
                "label": str(label or "")[:64], "started_at": round(time.time(), 3)}
            self._recent.append({"task_id": str(task_id)[:64], "kind": str(kind)[:40],
                                 "priority": int(priority), "event": "begin",
                                 "ts": round(time.time(), 3)})

    def end(self, task_id: str, status: str = "done") -> None:
        with self._lock:
            rec = self._running.pop(str(task_id)[:64], None)
            self._recent.append({"task_id": str(task_id)[:64], "event": str(status)[:16],
                                 "dur_s": round(time.time() - rec["started_at"], 2) if rec else None,
                                 "ts": round(time.time(), 3)})

    def snapshot(self) -> dict:
        with self._lock:
            return {"running": list(self._running.values()),
                    "running_count": len(self._running),
                    "recent": list(self._recent)[-20:]}


_scheduler: TaskScheduler | None = None
_sched_lock = threading.Lock()


def get_scheduler() -> TaskScheduler:
    global _scheduler
    with _sched_lock:
        if _scheduler is None:
            _scheduler = TaskScheduler()
        return _scheduler
