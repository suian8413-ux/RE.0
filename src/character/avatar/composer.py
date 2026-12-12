# -*- coding: utf-8 -*-
"""ACP 组装器 —— 把（现有 Character 状态 + 情绪引擎 + 动作调度器）合成一条 ACP 命令。

职责边界（计划 §3.2 / §9.3）：
  - 只做**合成**，不做 I/O、不做渲染：输入都是纯数据，输出是纯 ACP dict；
  - Character 的状态（来自真实任务事件）是权威；avatar 侧的 responding/speaking/interrupted
    覆盖层（对话级信号，M3/M4 经 interact 注入）只在**新鲜期**内生效，过期回落权威状态；
  - 情绪经兼容性钳制（error 状态不配 happy，计划 §6.3）；
  - 表情 = manifest.emotion_map[emotion]；动作 = 调度器当前动作，
    无调度动作时回落 manifest.state_motion_map[state]。

依赖：仅 Python 标准库。
"""
from __future__ import annotations

import time

from .emotions import EmotionEngine
from .manifest import emotion_to_expression, state_to_motion
from .protocol import PRIORITY_STATE, PRIORITY_ATTENTION, PRIORITY_CRITICAL, clamp_emotion_for_state, make_acp
from .scheduler import MotionScheduler

__all__ = ["AvatarComposer", "CHARACTER_STATE_TO_ACP", "OVERRIDE_FRESH_S"]

# 现有 CharacterState（10 态）→ ACP state 词映射。
# PLANNING 归入 thinking（规划是思考的子阶段；phase_hint 通道在 M3 细分）。
# OFFLINE 归入 idle（协议无 offline；渲染端按 speaking=False + 空闲姿态处理）。
CHARACTER_STATE_TO_ACP = {
    "IDLE": "idle",
    "LISTENING": "listening",
    "THINKING": "thinking",
    "PLANNING": "thinking",
    "EXECUTING": "executing",
    "WAITING_CONFIRMATION": "waiting_confirmation",
    "COMPLETED": "success",
    "WARNING": "warning",
    "ERROR": "error",
    "OFFLINE": "idle",
}

# 对话级状态覆盖层：M5 起 chat 生命周期信号（phase_hint）可直接表达 thinking/listening；
# 权威硬状态永远压过覆盖层。过期回落权威状态（防"角色永远在说话"）。
OVERRIDE_SET = ("responding", "speaking", "interrupted", "thinking", "listening")
OVERRIDE_FRESH_S = 20.0


class AvatarComposer:
    """无状态组合器（情绪/调度器引擎由外部持有传入）。所有方法不抛异常。"""

    def __init__(self, manifest: dict):
        self._manifest = manifest

    def compose(
        self,
        status_state: str,
        emotion_engine: EmotionEngine,
        scheduler: MotionScheduler,
        now=None,
        state_override=None,       # dict: {"state": "responding|speaking|interrupted", "at": ts}
        speaking=False,
        speech=None,
        reason="",
        priority=None,
        duration_ms=None,
    ) -> dict:
        """合成一条 ACP。输入全部为纯数据；输出经 protocol.validate_acp 保证合法。"""
        now = time.time() if now is None else now
        # 1) 权威状态（现有 Character 词表）→ ACP 词
        state = CHARACTER_STATE_TO_ACP.get(str(status_state or "IDLE"), "idle")
        # 2) 对话级覆盖层：仅在对话态（idle/listening/thinking）上生效（计划 §6.2 优先级——
        #    等待确认/错误/警告/成功/执行 等权威硬状态永远压过说话类覆盖层）
        ov = None
        if isinstance(state_override, dict) and state in ("idle", "listening", "thinking"):
            ov_state = state_override.get("state")
            ov_at = state_override.get("at") or 0.0
            if ov_state in OVERRIDE_SET and (now - ov_at) <= OVERRIDE_FRESH_S:
                ov = ov_state
        eff_state = ov or state
        # 3) 情绪（可恢复引擎）+ 兼容性钳制
        emotion = (emotion_engine.current(now) or {}).get("emotion", "neutral") if emotion_engine else "neutral"
        emotion = clamp_emotion_for_state(eff_state, emotion)
        # 4) 表情 = 情绪映射（查 manifest，不硬编码角色参数）
        expression = emotion_to_expression(self._manifest, emotion)
        # 5) 动作：调度器当前动作优先；否则状态默认伴随动作（查 manifest）
        motion = None
        motion_pri = PRIORITY_STATE
        cur = scheduler.current(now) if scheduler else None
        if cur is not None:
            motion = cur["motion_id"]
            motion_pri = cur.get("priority", PRIORITY_STATE)
        else:
            motion = state_to_motion(self._manifest, eff_state)
            motion_pri = PRIORITY_ATTENTION if eff_state in ("waiting_confirmation", "error", "warning") else (
                PRIORITY_CRITICAL if eff_state == "interrupted" else PRIORITY_STATE)
        if priority is not None:
            motion_pri = priority
        return make_acp(
            state=eff_state,
            emotion=emotion,
            expression=expression,
            motion=motion,
            speaking=bool(speaking),
            speech=speech,
            priority=motion_pri,
            duration_ms=duration_ms,
            reason=reason or f"compose(state={eff_state},emotion={emotion},motion={motion})",
        )
