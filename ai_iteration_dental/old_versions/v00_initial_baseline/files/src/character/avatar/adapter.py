# -*- coding: utf-8 -*-
"""AvatarCharacterAdapter —— 实现 src/character/interfaces.py 的 ICharacterAdapter。

这是「角色系统」与现有 Character 状态机的对接点（M0 约束 C3：只加适配器，禁重写）。
硬性契约（继承自 interfaces.py，逐条遵守）：
  - 6 方法 initialize/update_state/notify/interact/probe/shutdown，任何方法不得抛异常；
  - 不得写数据库 / 发网络请求 / 起线程 —— 网络传输由独立 BridgeTransport 泵完成；
  - 不得修改 CharacterStatus 之外的全局状态。

工作方式：
  - 持有 情绪引擎 + 动作调度器 + ACP 组装器 + 桥渲染器（差分）；
  - update_state（现有 Character 词表状态变化）→ 组装 ACP → 渲染为桥命令 → 发件箱；
  - notify（task 事件）→ 对 status 有影响的事件触发一次重组；纯瞬态事件忽略；
  - interact（对话级注入点，M3 的 4B 决策从这里进来）：
      {"type":"emotion", "emotion":"curious", "hold_s":8}
      {"type":"motion",  "motion":"hop", "priority":2, "duration_ms":900}
      {"type":"state_override", "state":"responding"|"speaking"|"interrupted"}
      {"type":"speech",  "viseme":"wide_open"}
      {"type":"reset"}
    全部经 ACP 校验 + manifest 能力协商后进发件箱。

依赖：仅 Python 标准库 + 本包 + src/character.models（只读 import）。
"""
from __future__ import annotations

import time

from ..interfaces import ICharacterAdapter
from ..models import CharacterCapabilities, CharacterProfile, CharacterStatus
from .bridge_map import BridgeRenderer
from .composer import AvatarComposer, CHARACTER_STATE_TO_ACP
from .emotions import EmotionEngine
from .manifest import load_bundled_manifest, motion_typical_ms, known_motions
from .outbox import CommandOutbox
from .protocol import PRIORITY_ATTENTION, PRIORITY_NORMAL, PRIORITY_STATE, is_expired, make_acp, validate_acp
from .scheduler import MotionScheduler

__all__ = ["AvatarCharacterAdapter"]

BUNDLED_MANIFEST_NAME = "ruic2d_p01_kujira.json"


class AvatarCharacterAdapter(ICharacterAdapter):
    """RuiC-2D 形象适配器：Character 事件流 → ACP → 桥命令发件箱。永不抛异常。"""

    def __init__(self, manifest=None, clock=time.time, outbox=None):
        self._clock = clock
        self._manifest = manifest  # initialize() 时加载
        self._manifest_error = None
        self._outbox = outbox if outbox is not None else CommandOutbox()  # 可注入（与传输泵共享同一实例）
        self._emotions = EmotionEngine(clock=clock)
        self._scheduler = MotionScheduler(clock=clock)
        self._composer = None
        self._renderer = None
        self._state_override = None   # {"state": str, "at": ts}
        self._speaking = False
        self._speech = None
        self._last_status_state = None
        self._last_motion_started_at = 0.0  # 新调度轮次检测（重发同类动作须重渲染）
        self._errors = []             # 最近错误记录（probe 用）
        self._motion_ids = frozenset()

    @property
    def outbox(self) -> CommandOutbox:
        """只读访问：与 BridgeTransport 共享的发件箱实例。"""
        return self._outbox

    # ---------- ICharacterAdapter 6 方法 ----------

    def initialize(self, profile: CharacterProfile) -> CharacterCapabilities:
        """加载 manifest。profile.asset_ref 可指向自定义 manifest 路径（.json）。"""
        try:
            ref = getattr(profile, "asset_ref", "") or ""
            if ref and str(ref).lower().endswith(".json"):
                from .manifest import load_manifest
                self._manifest = load_manifest(ref)
            else:
                self._manifest = load_bundled_manifest(BUNDLED_MANIFEST_NAME)
            self._manifest_error = None
        except Exception as e:  # noqa: BLE001 —— 契约：不得抛异常
            self._manifest = None
            self._manifest_error = str(e)[:160]
            self._remember("initialize", self._manifest_error)
            return CharacterCapabilities(can_notify=True, probe_result="ERROR")
        self._composer = AvatarComposer(self._manifest)
        self._renderer = BridgeRenderer(self._manifest)
        self._motion_ids = known_motions(self._manifest)
        return CharacterCapabilities(can_render=True, can_animate=True, can_notify=True,
                                     can_receive_input=True, probe_result="NOT_IMPLEMENTED")

    def update_state(self, status: CharacterStatus) -> None:
        """现有 Character 状态机的状态快照变化 → 重组 ACP。"""
        try:
            state_word = getattr(status.state, "value", str(getattr(status, "state", "IDLE")))
            if state_word == self._last_status_state:
                return  # 状态未变，不重复下发（去重）
            changed_from = self._last_status_state
            self._last_status_state = state_word
            self._emit(reason=f"state-change:{changed_from}->{state_word}", state_changed=True)
        except Exception as e:  # noqa: BLE001
            self._remember("update_state", e)

    def notify(self, event) -> None:
        """Character 事件（task_events 词表）。仅对影响表现的事件做动作强调。"""
        try:
            et = getattr(event, "event_type", "") or ""
            # 终态强调：任务失败/中断即使状态机未切，也立即给出视觉反馈
            if et in ("task_failed", "task_interrupted"):
                self._scheduler.clear(reason="event-" + et)
                if et == "task_interrupted":
                    self._state_override = {"state": "interrupted", "at": self._clock()}
                self._emit(reason="event:" + et, priority=4)
            elif et in ("step_failed",):
                self._emit(reason="event:" + et, priority=3)
        except Exception as e:  # noqa: BLE001
            self._remember("notify", e)

    def interact(self, request) -> dict:
        """对话级注入点（4B 决策 / 前端 / 测试）。返回执行摘要，不抛异常。"""
        try:
            if not isinstance(request, dict):
                return {"ok": False, "error": "request-not-a-dict"}
            # ACP 直通模式：完整 ACP dict（M3 大脑的输出形态）
            if request.get("protocol_version"):
                return self._ingest_acp(request)
            rtype = request.get("type")
            if rtype == "emotion":
                ok = self._emotions.set(request.get("emotion"), hold_s=request.get("hold_s"),
                                        source=request.get("source", "model"))
                if not ok:
                    return {"ok": False, "error": "unknown-emotion:" + str(request.get("emotion"))}
                self._emit(reason="interact-emotion:" + str(request.get("emotion")))
                return {"ok": True, "emotion": self._emotions.current()}
            if rtype == "motion":
                mid = request.get("motion")
                if mid not in self._motion_ids:
                    return {"ok": False, "error": "motion-not-in-manifest:" + str(mid),
                            "known": sorted(self._motion_ids)}
                pri = request.get("priority", PRIORITY_NORMAL)
                res = self._scheduler.submit(mid, priority=pri,
                                             duration_ms=request.get("duration_ms"),
                                             typical_ms=motion_typical_ms(self._manifest, mid),
                                             source=request.get("source", "model"))
                if res.get("accepted"):
                    self._emit(reason="interact-motion:" + str(mid))
                return {"ok": bool(res.get("accepted")), "scheduler": res}
            if rtype == "state_override":
                st = request.get("state")
                if st in (None, "", "clear"):
                    self._state_override = None  # 生命周期结束：清除覆盖层，回归权威状态
                    self._emit(reason="interact-override-clear")
                    return {"ok": True, "override": None}
                if st not in ("responding", "speaking", "interrupted", "thinking", "listening"):
                    return {"ok": False, "error": "invalid-override-state:" + str(st)}
                self._state_override = {"state": st, "at": self._clock()}
                if st == "speaking":
                    self._speaking = True
                self._emit(reason="interact-override:" + str(st))
                return {"ok": True, "override": self._state_override}
            if rtype == "interrupt":
                # 用户打断：清动作队列 + interrupted 覆盖层 + 停止说话表现（计划 §6.2/§8.4——
                # 口型时间线随 speak-stop 立即终止，不允许延迟口型继续执行）
                self._scheduler.clear(reason="user-interrupt")
                self._speaking = False
                self._speech = None
                self._state_override = {"state": "interrupted", "at": self._clock()}
                self._outbox.put({"kind": "bridge", "op": "speak-stop", "args": {},
                                  "acp_ref": {"reason": "interrupt"}})
                self._emit(reason="event:user-interrupt", priority=4)
                return {"ok": True, "override": self._state_override}
            if rtype == "speech":
                # M4 §8.4：立即停止（清空过期口型事件由渲染端 speak-stop 完成）
                if request.get("stop"):
                    self._speaking = False
                    self._speech = None
                    self._outbox.put({"kind": "bridge", "op": "speak-stop", "args": {},
                                      "acp_ref": {"reason": "speech-stop"}})
                    self._emit(reason="interact-speech-stop")
                    return {"ok": True, "speaking": False}
                # M4 §8.2/§8.3：viseme 时间线（文本节拍近似或真实音素数据均走此通道）
                visemes = request.get("visemes")
                if visemes:
                    known = {v.get("id") for v in (self._manifest or {}).get("capabilities", {}).get("visemes", [])}
                    if not isinstance(visemes, list) or len(visemes) > 400:
                        return {"ok": False, "error": "invalid-viseme-timeline"}
                    for v in visemes:
                        if not isinstance(v, dict) or v.get("id") not in known:
                            return {"ok": False, "error": "unknown-viseme:" + str((v or {}).get("id"))}
                    self._speaking = True
                    self._speech = {"enabled": True, "viseme": "timeline", "count": len(visemes)}
                    self._outbox.put({"kind": "bridge", "op": "speak", "args": {"visemes": visemes},
                                      "acp_ref": {"reason": "speech-timeline:" + str(request.get("reason", ""))[:40]}})
                    return {"ok": True, "speaking": True, "steps": len(visemes)}
                vis = request.get("viseme")
                if vis is not None:
                    visemes_map = {v.get("id"): v.get("params") for v in (self._manifest or {}).get("capabilities", {}).get("visemes", [])}
                    if vis not in visemes_map:
                        return {"ok": False, "error": "unknown-viseme:" + str(vis)}
                    self._speech = {"enabled": True, "viseme": vis, "params": visemes_map[vis]}
                else:
                    self._speech = {"enabled": bool(request.get("enabled", False)), "viseme": None}
                self._speaking = bool(self._speech.get("enabled"))
                self._emit(reason="interact-speech:" + str(vis))
                return {"ok": True, "speaking": self._speaking}
            if rtype == "reset":
                return self._do_reset("interact-reset")
            return {"ok": False, "error": "unknown-interact-type:" + str(rtype)}
        except Exception as e:  # noqa: BLE001
            self._remember("interact", e)
            return {"ok": False, "error": "adapter-internal-error"}

    def probe(self) -> dict:
        """健康探测（不发网络请求：只报告适配器内部状态）。"""
        return {
            "adapter": "AvatarCharacterAdapter",
            "manifest": (self._manifest or {}).get("character_id"),
            "manifest_error": self._manifest_error,
            "motions": sorted(self._motion_ids),
            "outbox": self._outbox.stats(),
            "emotion": self._emotions.current(),
            "scheduler": self._scheduler.stats(),
            "state_override": self._state_override,
            "speaking": self._speaking,
            "last_errors": self._errors[-5:],
        }

    def shutdown(self) -> None:
        try:
            self._do_reset("shutdown-reset")
        except Exception as e:  # noqa: BLE001
            self._remember("shutdown", e)

    # ---------- 内部 ----------

    def _ingest_acp(self, acp: dict) -> dict:
        """4B 大脑直出的 ACP 命令入口：校验 → 过期检查 → 各通道落地。"""
        ok, errors = validate_acp(acp)
        if not ok:
            self._remember("ingest-acp-invalid", ";".join(errors))
            return {"ok": False, "error": "invalid-acp", "errors": errors}
        if is_expired(acp, now=self._clock()):
            self._remember("ingest-acp-expired", acp.get("event_id", ""))
            return {"ok": False, "error": "expired-event"}
        if acp.get("emotion"):
            self._emotions.set(acp["emotion"], hold_s=(acp.get("duration_ms") or 8000) / 1000.0,
                               source="acp:" + str(acp.get("reason", ""))[:40])
        motion = acp.get("motion")
        if motion:
            if motion not in self._motion_ids:
                return {"ok": False, "error": "motion-not-in-manifest:" + str(motion),
                        "known": sorted(self._motion_ids)}
            self._scheduler.submit(motion, priority=acp.get("priority", PRIORITY_NORMAL),
                                   duration_ms=acp.get("duration_ms"),
                                   typical_ms=motion_typical_ms(self._manifest, motion),
                                   source="acp")
        if acp.get("state") in ("responding", "speaking", "interrupted"):
            self._state_override = {"state": acp["state"], "at": self._clock()}
        if acp.get("state") in ("idle", "listening", "thinking", "executing",
                                "waiting_confirmation", "success", "warning", "error"):
            # 权威状态回归：清掉对话级覆盖层
            self._state_override = None
        self._speaking = bool(acp.get("speaking"))
        if isinstance(acp.get("speech"), dict):
            self._speech = acp["speech"]
        self._emit(reason="ingest-acp:" + str(acp.get("reason", ""))[:60],
                   priority=acp.get("priority", PRIORITY_NORMAL))
        return {"ok": True, "event_id": acp.get("event_id")}

    def _do_reset(self, reason: str) -> dict:
        self._emotions.reset()
        self._scheduler.clear(reason=reason)
        self._state_override = None
        self._speaking = False
        self._speech = None
        self._last_status_state = None
        self._renderer.reset_cache()
        # 复位命令：直通 ACP + shutdown-reset 标记（渲染层据此发 resetAll）
        acp = make_acp(state="idle", emotion="neutral", expression=None, motion=None,
                       speaking=False, priority=PRIORITY_STATE, reason=reason)
        entry = self._outbox.put({"kind": "reset", "acp": acp})
        return {"ok": True, "reason": reason, "seq": entry.get("seq")}

    def _emit(self, reason: str, priority=None, state_changed: bool = False) -> None:
        """组装当前 ACP → 渲染为增量桥命令 → 发件箱。"""
        if self._composer is None or self._renderer is None:
            self._remember("emit-before-init", reason)
            return
        status_state = self._last_status_state or "IDLE"
        eff_state = CHARACTER_STATE_TO_ACP.get(str(status_state), "idle")
        # 状态伴随动作（manifest.state_motion_map）：
        #  - 权威状态**切换**时：以 PRIORITY_ATTENTION 提交（计划 §6.2：等待确认/错误 >
        #    任务执行 > 说话）——可抢占模型层刚提交的常规动作，状态表达不被吞掉；
        #  - 调度器空闲时：以 PRIORITY_STATE 提交（常规伴随）。
        from .manifest import motion_typical_ms, state_to_motion
        sm = state_to_motion(self._manifest, eff_state)
        if sm and sm in self._motion_ids:
            if state_changed:
                self._scheduler.submit(sm, priority=PRIORITY_ATTENTION,
                                       typical_ms=motion_typical_ms(self._manifest, sm),
                                       source="state-motion")
            elif self._scheduler.current() is None:
                self._scheduler.submit(sm, priority=PRIORITY_STATE,
                                       typical_ms=motion_typical_ms(self._manifest, sm),
                                       source="state-motion")
        # 新调度轮次（同一动作重新提交）必须重渲染：清渲染差分缓存
        cur = self._scheduler.current()
        if cur is not None and cur.get("started_at", 0) > self._last_motion_started_at:
            self._last_motion_started_at = cur["started_at"]
            self._renderer.invalidate_motion()
        acp = self._composer.compose(
            status_state=status_state,
            emotion_engine=self._emotions,
            scheduler=self._scheduler,
            now=self._clock(),
            state_override=self._state_override,
            speaking=self._speaking,
            speech=self._speech,
            reason=reason,
            priority=priority,
        )
        ok, errors = validate_acp(acp)
        if not ok:
            self._remember("emit-invalid-acp", ";".join(errors))
            return
        bridge_cmds = self._renderer.render(acp)
        if bridge_cmds:
            for bc in bridge_cmds:
                self._outbox.put({"kind": "bridge", "op": bc["op"], "args": bc.get("args", {}),
                                  "acp_ref": {"event_id": acp.get("event_id"), "state": acp.get("state"),
                                              "emotion": acp.get("emotion"), "motion": acp.get("motion"),
                                              "reason": acp.get("reason")}})

    def _remember(self, where, what) -> None:
        self._errors.append({"at": round(self._clock(), 3), "where": str(where)[:40], "what": str(what)[:160]})
        if len(self._errors) > 50:
            self._errors.pop(0)
