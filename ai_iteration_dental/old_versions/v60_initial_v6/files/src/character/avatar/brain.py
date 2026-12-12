# -*- coding: utf-8 -*-
"""AvatarBrain —— RE.0 真实 4B 多模态模型驱动的角色决策大脑（M3）。

设计来源：RE0-AI-AVATAR-SYSTEM-END-TO-END-IMPLEMENTATION-001 §7。
铁律（与 V5Brain 同源，逐条落实）：
  - 必须调用 RE.0 当前真实模型服务（HttpVLMClient 复用，不建第二套大脑）；
  - 禁止用固定 JSON 冒充模型输出 / 关键词 if-else 代替决策 / 随机数生成情绪；
  - 模型只产生决策，本模块做结构校验 + manifest 能力协商，非法输出不执行、
    记录错误、安全默认（neutral）、不影响正常对话；
  - 状态跃迁由真实事件驱动（C1）：模型输出的 responding/speaking/interrupted
    仅进入 20s 新鲜期覆盖层，权威状态永远来自 CharacterManager；
  - 事件触发、合并去重（§7.3）：不做每 token 调用；决策在制时不重入，
    最新事件进单槽 pending（高频事件合并）；
  - 测试模式与真实模式明确区分：单元测试注入 FakeVLM（固定 JSON，计划 §7.1 允许），
    实链路一律 HttpVLMClient(127.0.0.1:8010)。

依赖：仅 Python 标准库 + 本包 + src/agent.vlm.http_client（只读复用）。
"""
from __future__ import annotations

import json
import threading
import time
from collections import deque

from .emotions import EmotionEngine
from .manifest import known_motions
from .protocol import ACP_EMOTIONS

__all__ = ["AvatarBrain", "FakeVLM", "validate_avatar_decision"]

# 角色决策允许模型输出的状态：仅对话级覆盖层三态（权威状态来自真实事件，C1）
OVERRIDE_STATES = ("responding", "speaking", "interrupted", "thinking", "listening")
DURATION_RANGE_MS = (500, 10000)
PRIORITY_RANGE = (0, 4)
MAX_REASON = 200


def validate_avatar_decision(payload, manifest=None) -> tuple[bool, list, dict]:
    """校验并规范化 4B 的角色决策输出。返回 (ok, errors, normalized)。

    normalized 结构：{state?, emotion, motion?, priority, duration_ms, reason}
    永不抛异常；非法项逐条记录。
    宽容解析：模型偶发把 JSON null 写成字符串 "null"/"none"（Qwen json_mode 常见瑕疵），
    视为 null 而非非法值。
    """

    def _lenient(v):
        if isinstance(v, str) and v.strip().lower() in ("null", "none", ""):
            return None
        return v
    errors: list = []
    if not isinstance(payload, dict):
        return False, ["decision-not-a-dict"], {}
    state = _lenient(payload.get("state"))
    if state not in (None,) + OVERRIDE_STATES:
        errors.append("invalid-state:" + str(state))
        state = None
    raw_emotion = _lenient(payload.get("emotion"))
    emotion = raw_emotion if raw_emotion in ACP_EMOTIONS else None
    if raw_emotion is not None and emotion is None:
        errors.append("invalid-emotion:" + str(raw_emotion))
    motion = _lenient(payload.get("motion"))
    if motion not in (None, "") and manifest is not None:
        if motion not in known_motions(manifest):
            errors.append("motion-not-in-manifest:" + str(motion))
            motion = None
    try:
        priority = int(payload.get("priority", 1))
        priority = max(PRIORITY_RANGE[0], min(PRIORITY_RANGE[1], priority))
    except (TypeError, ValueError):
        errors.append("invalid-priority")
        priority = 1
    try:
        duration_ms = int(payload.get("duration_ms", 1200))
        duration_ms = max(DURATION_RANGE_MS[0], min(DURATION_RANGE_MS[1], duration_ms))
    except (TypeError, ValueError):
        errors.append("invalid-duration")
        duration_ms = 1200
    reason = str(payload.get("reason", ""))[:MAX_REASON]
    if emotion is None and motion is None and state is None:
        errors.append("no-actionable-field")
        emotion = "neutral"
    normalized = {"state": state, "emotion": emotion or "neutral", "motion": motion or None,
                  "priority": priority, "duration_ms": duration_ms, "reason": reason}
    return (len(errors) == 0), errors, normalized


def build_decision_messages(trigger: str, context: dict, manifest) -> list:
    """构造角色决策提示词（§7.2：从真实对话/Agent 状态提取信息，不建独立聊天机器人）。"""
    motions = sorted(known_motions(manifest))
    sys = (
        "你是 RE.0 医学影像工作站的 AI 助手角色导演。大模型负责工作站的回答，"
        "你只负责决定 AI 助手的虚拟形象此刻的表现。只输出一个 JSON 对象，不输出任何其他文字。\n"
        "字段与取值：\n"
        '- "state": 仅当对话本身处于以下情况时输出，否则 null：'
        '"responding"(正在回答用户) / "speaking"(正在语音播报) / "interrupted"(用户打断)。'
        '注意：interrupted 只能在触发事件明确是用户打断时输出；'
        '任务执行/等待确认/出错时一律输出 null（这些状态由工作流事件决定，不由你决定）\n'
        f'- "emotion": 从这些里选一个：{", ".join(ACP_EMOTIONS)}\n'
        f'- "motion": 从这些里选一个或 null：{", ".join(motions)}\n'
        '- "priority": 0-4 整数（0 待机装饰 / 1 常规 / 2 状态伴随 / 3 需要用户注意 / 4 错误中断）\n'
        '- "duration_ms": 该表现的持续时间毫秒（500-10000）\n'
        '- "reason": 一句话中文理由（不超过 60 字）\n'
        "规则：state=error/warning 场景不要选 happy；动作要克制，不要频繁大动作；"
        "医学任务执行中保持认真（serious/concerned），成功可用 happy+nod，失败用 sad/concerned。"
    )
    user = (
        "触发事件：" + str(trigger)[:80] + "\n"
        "当前上下文：\n"
        + json.dumps(context, ensure_ascii=False)[:1200]
    )
    return [{"role": "system", "content": sys}, {"role": "user", "content": user}]


class AvatarBrain:
    """4B 角色决策大脑。所有公开方法不抛异常；不可用 → neutral 安全降级。"""

    def __init__(self, vlm, manifest, clock=time.time,
                 min_interval_s: float = 8.0, max_new_tokens: int = 96,
                 decision_timeout_s: float = 150.0, history_size: int = 60):
        self._vlm = vlm                      # HttpVLMClient（真实）或 FakeVLM（单元测试）
        self._manifest = manifest
        self._clock = clock
        self._min_interval_s = float(min_interval_s)
        self._max_new_tokens = int(max_new_tokens)
        self._timeout = float(decision_timeout_s)
        self._inflight = threading.Lock()
        self._last_start = 0.0
        self._pending = None                 # 单槽合并：{"trigger","context"}
        self._mode = "real" if getattr(vlm, "base_url", None) else "fake"
        self._history = deque(maxlen=history_size)

    def decide(self, trigger: str, context: dict = None) -> dict:
        """事件触发决策（§7.3）。返回摘要 dict；决策经 validate 后由调用方注入适配器。"""
        now = self._clock()
        # 在制时合并：最新事件占单槽，返回 skipped（防 GPU 串行锁排队雪崩）
        if self._inflight.locked():
            self._pending = {"trigger": str(trigger)[:80], "context": context or {}}
            return {"ok": False, "skipped": "in-flight-coalesced", "latency_ms": 0}
        if now - self._last_start < self._min_interval_s:
            self._pending = {"trigger": str(trigger)[:80], "context": context or {}}
            return {"ok": False, "skipped": "min-interval", "latency_ms": 0}
        acquired = self._inflight.acquire(blocking=False)
        if not acquired:
            return {"ok": False, "skipped": "in-flight", "latency_ms": 0}
        self._last_start = now
        t0 = self._clock()
        entry = {"mode": self._mode, "trigger": str(trigger)[:80], "at": now}
        try:
            messages = build_decision_messages(trigger, context or {}, self._manifest)
            try:
                raw_payload = self._vlm.generate_json(messages, max_new_tokens=self._max_new_tokens)
                raw_text = json.dumps(raw_payload, ensure_ascii=False)
            except Exception as e:  # noqa: BLE001 —— VLMError/VLMUnavailable/超时
                entry.update({"ok": False, "error": "vlm-unavailable:" + str(e)[:120],
                              "latency_ms": round((self._clock() - t0) * 1000, 1)})
                self._history.append(entry)
                return {"ok": False, "fallback": True,
                        "decision": {"state": None, "emotion": "neutral", "motion": None,
                                     "priority": 1, "duration_ms": 1200,
                                     "reason": "模型不可用，安全降级 neutral"},
                        "error": entry["error"], "latency_ms": entry["latency_ms"], "mode": self._mode}
            ok, errors, normalized = validate_avatar_decision(raw_payload, self._manifest)
            latency_ms = round((self._clock() - t0) * 1000, 1)
            entry.update({"ok": ok, "raw": raw_text[:400], "decision": normalized,
                          "validation_errors": errors, "latency_ms": latency_ms})
            if not ok:
                # 非法输出：不执行，安全默认（§7.2）
                normalized = {"state": None, "emotion": "neutral", "motion": None,
                              "priority": 1, "duration_ms": 1200,
                              "reason": "决策校验未通过，安全降级 neutral"}
            self._history.append(entry)
            return {"ok": ok, "decision": normalized, "raw": raw_text[:400],
                    "validation_errors": errors, "latency_ms": latency_ms, "mode": self._mode}
        finally:
            self._inflight.release()

    def drain_pending(self) -> dict | None:
        """取走合并槽中的最新事件（触发方在上一条决策完成后调用）。"""
        p = self._pending
        self._pending = None
        return p

    def history(self) -> list:
        return list(self._history)


class FakeVLM:
    """单元测试用固定输出桩（计划 §7.1 允许：单元测试中使用固定 JSON）。"""

    def __init__(self, payload: dict):
        self._payload = payload
        self.base_url = None  # 标记 fake 模式
        self.calls = 0

    def generate_json(self, messages, max_new_tokens=512, max_pixels=None) -> dict:
        self.calls += 1
        return dict(self._payload)
