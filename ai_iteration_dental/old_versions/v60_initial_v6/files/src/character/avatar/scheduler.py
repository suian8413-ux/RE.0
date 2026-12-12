# -*- coding: utf-8 -*-
"""动作调度器 —— 优先级 / 冲突 / 打断 / 去重 / 冷却 / 恢复（计划 §6.4）。

规则（与计划逐条对应）：
  - 动作优先级：PRIORITY_AMBIENT..PRIORITY_CRITICAL（数值越大越优先）；
  - 更高优先级可打断当前动作（被打断者记录进 preempted 计数）；
  - 同优先级：相同动作在去重窗口内被拒绝；不同动作拒绝（busy）——不排队循环抖动；
  - 每个动作有冷却期（同动作冷却期内拒绝）；
  - 动作带 duration（缺省用 manifest 的 typical_ms，由调用方传入）；
  - 到期自动清空（恢复自然待机），无动作时 current() 返回 None；
  - 未知动作**不在此层裁决**：调度器只管时序，合法性由适配层查 manifest（能力协商）；
  - 所有方法不抛异常；时钟可注入。

依赖：仅 Python 标准库。
"""
from __future__ import annotations

import time

from .protocol import PRIORITY_NORMAL

__all__ = ["MotionScheduler"]

DEDUP_WINDOW_S = 0.8     # 同动作去重窗口
DEFAULT_COOLDOWN_S = 1.2  # 同动作冷却期


class MotionScheduler:
    def __init__(self, clock=time.time, cooldown_s: float = DEFAULT_COOLDOWN_S):
        self._clock = clock
        self._cooldown_s = max(0.0, float(cooldown_s))
        self._current = None          # dict: motion_id/priority/started_at/expires_at/source
        self._last_done_at = {}       # motion_id -> 完成时刻（冷却基准）
        self._last_submit_at = {}     # motion_id -> 提交时刻（去重基准）
        self._stats = {"accepted": 0, "rejected-busy": 0, "rejected-dedup": 0,
                       "rejected-cooldown": 0, "rejected-low-priority": 0, "preempted": 0}

    def submit(self, motion_id, priority=PRIORITY_NORMAL, duration_ms=None,
               typical_ms=1200, source="model") -> dict:
        """提交动作。返回 {'accepted': bool, 'reason': str}。不抛异常。"""
        now = self._clock()
        if not isinstance(motion_id, str) or not motion_id:
            return {"accepted": False, "reason": "invalid-motion-id"}
        try:
            priority = int(priority)
        except (TypeError, ValueError):
            return {"accepted": False, "reason": "invalid-priority"}
        if duration_ms is None:
            duration_ms = typical_ms
        try:
            duration_s = max(0.2, float(duration_ms) / 1000.0)
        except (TypeError, ValueError):
            duration_s = max(0.2, typical_ms / 1000.0)

        # 去重窗口：完全相同的动作短间隔重复提交 → 拒绝（防模型重复触发抖动）
        if now - self._last_submit_at.get(motion_id, -1e9) < DEDUP_WINDOW_S:
            self._stats["rejected-dedup"] += 1
            return {"accepted": False, "reason": "dedup-window"}
        # 冷却期
        if now - self._last_done_at.get(motion_id, -1e9) < self._cooldown_s:
            self._stats["rejected-cooldown"] += 1
            return {"accepted": False, "reason": "cooldown"}

        cur = self.current(now)
        if cur is not None:
            if priority > cur["priority"]:
                # 高优先级打断
                self._stats["preempted"] += 1
                self._finish_current(now)
            else:
                # 同/低优先级：busy（同动作已由去重窗口拦截）
                self._stats["rejected-low-priority" if priority < cur["priority"] else "rejected-busy"] += 1
                return {"accepted": False, "reason": "busy",
                        "current": cur["motion_id"], "current_priority": cur["priority"]}

        self._current = {
            "motion_id": motion_id,
            "priority": priority,
            "started_at": now,
            "expires_at": now + duration_s,
            "source": str(source or "model")[:64],
        }
        self._last_submit_at[motion_id] = now
        self._stats["accepted"] += 1
        return {"accepted": True, "reason": "ok", "expires_at": self._current["expires_at"]}

    def current(self, now=None):
        """当前动作；到期自动清空并进入冷却。无动作返回 None。"""
        now = self._clock() if now is None else now
        cur = self._current
        if cur is None:
            return None
        if now >= cur["expires_at"]:
            self._finish_current(now)
            return None
        return dict(cur)

    def clear(self, reason="clear") -> bool:
        """主动清空当前动作（中断/恢复）。"""
        if self._current is None:
            return False
        self._finish_current(self._clock())
        self._clear_reason = str(reason)[:64]
        return True

    def stats(self) -> dict:
        return dict(self._stats)

    def _finish_current(self, now: float) -> None:
        cur = self._current
        if cur is not None:
            self._last_done_at[cur["motion_id"]] = now
            self._current = None
