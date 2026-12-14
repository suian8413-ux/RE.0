# -*- coding: utf-8 -*-
"""Avatar 运行时集成（M5）—— 把 AvatarCharacterAdapter 接进现有 Character 组合根。

职责（RE0-AI-AVATAR-SYSTEM-END-TO-END-IMPLEMENTATION-001 §9）：
  - attach_avatar_runtime(service, adapters)：构造 适配器 + 命令桥传输泵，
    把适配器加入现有 CharacterRuntime 的适配器列表（复用其 事件→状态→广播 管线，
    **零修改** integration.py/manager.py —— C3 落实）；
  - notify_chat_input(text)：chat 路由用户输入钩子（§7.3 事件源）——
    thinking 覆盖层 + 触发 4B 角色决策（文本节拍GPU串行锁下在制合并，输入先到先推理）；
  - notify_chat_answered()：chat 路由回答就绪钩子——responding 覆盖层
    （20s 新鲜期自动回落；覆盖 brain_deliver/任务/规则回退全部路径，
    实测 phase_hint 只在任务规划分支设置，纯聊天从不写——故弃 phase_hint 方案）；
  - 全部线程后台 daemon；RE0_AVATAR_DISABLE=1 或桥不可达时静默降级（不抛异常）。

边界：不反向控制任务状态；不触碰灵动岛；桥断了对话照常（角色侧静默）。
"""
from __future__ import annotations

import threading
import time

from .adapter import AvatarCharacterAdapter
from .brain import AvatarBrain
from .transport import BridgeTransport
from .manifest import load_bundled_manifest

__all__ = ["attach_avatar_runtime", "notify_chat_input", "avatar_snapshot",
           "avatar_state_override"]

_BUNDLED_MANIFEST = "ruic2d_p01_kujira.json"
_BRIDGE_BASE = "http://127.0.0.1:8797/__bridge"
_VLM_URL = "http://127.0.0.1:8010"

_state = {
    "adapter": None,
    "transport": None,
    "brain": None,
    "manager": None,      # PhaseHintWatcher 持有的 service 引用（只读 phase_hint）
    "watcher": None,
    "enabled": False,
    "last_errors": [],
    "input_slot_lock": threading.Lock(),
    "pending_input": None,   # {"text", "session_id", "at"}
    "last_phase": "",
}
_lock = threading.RLock()
_bridge_probe_cache = {"ts": 0.0, "ok": False}   # avatar_snapshot 活探针节流缓存


def _remember(where, what) -> None:
    _state["last_errors"].append({"at": round(time.time(), 3), "where": str(where)[:40],
                                  "what": str(what)[:160]})
    if len(_state["last_errors"]) > 30:
        _state["last_errors"].pop(0)


def attach_avatar_runtime(service, adapters: list) -> dict:
    """组合根入口：构造 avatar 适配器并加入现有 CharacterRuntime 适配器列表。

    service: TaskService（读 phase_hint）。adapters: 现有组合根的适配器列表（就地追加）。
    返回 {'enabled': bool, 'reason'?}。永不抛异常。
    """
    try:
        manifest = load_bundled_manifest(_BUNDLED_MANIFEST)
        adapter = AvatarCharacterAdapter(manifest=manifest, clock=time.time)
        from src.character.models import CharacterProfile
        caps = adapter.initialize(CharacterProfile(
            character_id="ruic2d_p01_kujira_test", display_name="Kujira", renderer="ruic2d"))
        transport = BridgeTransport(_BRIDGE_BASE, adapter.outbox, command_timeout_s=120.0)
        brain = AvatarBrain(_build_vlm(), manifest, clock=time.time,
                            min_interval_s=8.0, max_new_tokens=96)
        adapters.append(adapter)
        transport.start()
        with _lock:
            _state.update({"adapter": adapter, "transport": transport, "brain": brain,
                           "manager": service, "enabled": True})
        probe = transport.probe()
        return {"enabled": True, "bridge_online": bool(probe.get("ok")),
                "caps": str(caps.probe_result)}
    except Exception as e:  # noqa: BLE001 —— 组合根契约：失败静默降级
        _remember("attach", e)
        return {"enabled": False, "reason": str(e)[:160]}


def _build_vlm():
    """复用 RE.0 真实模型调用链（云端 API 优先，本地 VLM 回退）。"""
    try:
        from src.agent.vlm.cloud import resolve_vlm_client

        def _local():
            from src.agent.vlm.http_client import HttpVLMClient
            return HttpVLMClient(_VLM_URL, timeout=180.0)

        return resolve_vlm_client(task="avatar.decide",
                                  local_url=_VLM_URL, local_factory=_local)
    except Exception as e:  # noqa: BLE001
        _remember("vlm-init", e)
        return None


def notify_chat_input(text: str, session_id: str = "") -> bool:
    """chat 路由钩子一（add_message 后）：用户开始输入处理。

    thinking 覆盖层 + 4B 角色决策（后台线程，GPU 与主 brain 串行但不阻塞路由）。
    """
    if not _state.get("enabled"):
        return False
    try:
        adapter = _state.get("adapter")
        brain = _state.get("brain")
        if adapter is None:
            return False
        adapter.interact({"type": "state_override", "state": "thinking"})
        if brain is not None and text:
            threading.Thread(target=_decide_and_apply, args=(adapter, brain,
                             {"text": str(text)[:500], "session_id": str(session_id or "")[:64]}),
                             name="re0-avatar-decide", daemon=True).start()
        return True
    except Exception as e:  # noqa: BLE001
        _remember("notify_chat_input", e)
        return False


def notify_chat_answered() -> bool:
    """chat 路由钩子二（handle 返回后）：回答就绪 → responding 覆盖层（20s 回落）。"""
    if not _state.get("enabled"):
        return False
    try:
        adapter = _state.get("adapter")
        if adapter is None:
            return False
        adapter.interact({"type": "state_override", "state": "responding"})
        return True
    except Exception as e:  # noqa: BLE001
        _remember("notify_chat_answered", e)
        return False


def _decide_and_apply(adapter: AvatarCharacterAdapter, brain: AvatarBrain, pending: dict) -> None:
    """4B 角色决策 → ACP → 适配器（真实链路；失败安全降级在 brain 内部）。"""
    try:
        r = brain.decide("chat-user-input", {
            "user_input": pending.get("text", ""),
            "character_state": "IDLE",
            "conversation": "用户在工作站发来新消息",
            "session_id": pending.get("session_id", ""),
        })
        d = r.get("decision") or {}
        if d:
            from .protocol import make_acp
            acp = make_acp(state=d.get("state"), emotion=d.get("emotion"),
                           motion=d.get("motion"), priority=d.get("priority", 1),
                           duration_ms=d.get("duration_ms"),
                           reason=d.get("reason", "") or "chat-input")
            adapter.interact(acp)
    except Exception as e:  # noqa: BLE001
        _remember("decide_and_apply", e)


def switch_character(character_id: str) -> dict:
    """运行时切换角色（M6 · 计划 §10.5）：注册表白名单 → 新 manifest 重初始化 → 渲染端 load。

    回滚 = 切回原 id（原始角色工程永不修改，M1 校验基线在档）。
    永不抛异常；任何失败返回 {'ok': False, 'error'}。
    """
    adapter = _state.get("adapter")
    if adapter is None or not _state.get("enabled"):
        return {"ok": False, "error": "avatar-disabled"}
    transport = _state.get("transport")
    try:
        from .registry import RegistryError, load_registry, resolve
        reg = load_registry()
        item = resolve(reg, str(character_id or ""))
        manifest = item["manifest"]
        # 适配器以新 manifest 重初始化（能力协商随之切换）并复位状态
        from src.character.models import CharacterProfile
        caps = adapter.initialize(CharacterProfile(
            character_id=manifest["character_id"],
            display_name=manifest.get("display_name", character_id),
            renderer="ruic2d",
            asset_ref=item.get("manifest_path", "")))
        adapter.interact({"type": "reset"})
        # 渲染端加载新模型（同一 canvas，Player.load 原生支持换装）
        r = transport.send_now("load", {"id": str(character_id).replace("ruic2d_", "").split("_")[0]})
        # 依据工程 id 约定：ruic2d_p01_kujira_test → p01；ruic2d_char06_aoi_test → char06
        if not r.get("ok"):
            return {"ok": False, "error": "renderer-load-failed:" + str(r.get("error"))}
        return {"ok": True, "character_id": manifest["character_id"],
                "display_name": manifest.get("display_name"),
                "license": (manifest.get("license") or {}).get("license_id"),
                "caps": str(caps.probe_result)}
    except RegistryError as e:
        _remember("switch-registry", e)
        return {"ok": False, "error": str(e)[:160]}
    except Exception as e:  # noqa: BLE001
        _remember("switch", e)
        return {"ok": False, "error": str(e)[:160]}


def avatar_reset() -> dict:
    """角色回正（前端回正按钮走此通道）：适配器 reset → 命令桥 → 渲染端 resetAll。"""
    adapter = _state.get("adapter")
    if adapter is None:
        return {"ok": False, "error": "avatar-disabled"}
    try:
        r = adapter.interact({"type": "reset"})
        return {"ok": True, "reset": r}
    except Exception as e:  # noqa: BLE001
        _remember("avatar_reset", e)
        return {"ok": False, "error": str(e)[:120]}


_INTERACT_PRESETS = {
    # P1-C（RE.0 P2）点击互动预设：动作+表情组合均取自 manifest 已声明资产
    # （motions: nod/hop/shy/tilt；emotion 走 emotion_map 已知映射），不伪造
    # 不存在的动画资源。四组可区分组合，满足「≥2 种反馈组合」验收。
    "greet":   {"motion": "nod",  "motion_ms": 950,  "emotion": "happy",     "hold_s": 4},
    "hop":     {"motion": "hop",  "motion_ms": 650,  "emotion": "happy",     "hold_s": 3},
    "shy":     {"motion": "shy",  "motion_ms": 2400, "emotion": "surprised", "hold_s": 5},
    "curious": {"motion": "tilt", "motion_ms": 1800, "emotion": "happy",     "hold_s": 4},
}


def avatar_interact(kind: str) -> dict:
    """P1-C：全身形象点击互动（前端点击看板娘时走此通道）。

    服务端白名单预设（动作+表情组合），经现有 adapter.interact 链路下发，
    与状态伴随动作/大脑决策共用同一调度器（注意力优先级可抢占）。
    永不抛异常；avatar 未启用返回 {'ok': False}（前端静默降级为纯气泡）。
    """
    adapter = _state.get("adapter")
    if adapter is None or not _state.get("enabled"):
        return {"ok": False, "error": "avatar-disabled"}
    preset = _INTERACT_PRESETS.get(str(kind or ""))
    if preset is None:
        return {"ok": False,
                "error": "unknown-kind:" + str(kind)[:32],
                "known": sorted(_INTERACT_PRESETS)}
    try:
        results = {}
        results["motion"] = adapter.interact({
            "type": "motion", "motion": preset["motion"],
            "priority": 2, "duration_ms": preset["motion_ms"]})
        results["emotion"] = adapter.interact({
            "type": "emotion", "emotion": preset["emotion"],
            "hold_s": preset["hold_s"]})
        return {"ok": True, "kind": str(kind), "results": results}
    except Exception as e:  # noqa: BLE001 —— 互动失败不影响工作流
        _remember("avatar_interact", e)
        return {"ok": False, "error": str(e)[:120]}


def avatar_state_override(state: str) -> dict:
    """前端状态覆盖（RE0-GLOBAL-ASSISTANT-VOICE-INTEGRATION-001 M8 接口缺口）。

    全局助手在语音播放中上报 speaking（全局助手 Event Coordinator 调用）；
    白名单与 composer.OVERRIDE_SET 一致（composer 20s 新鲜期自动回落，
    权威硬状态——执行/等待确认/错误——永远压过覆盖层）。
    永不抛异常；avatar 未启用返回 {'ok': False}（调用方静默降级）。
    """
    adapter = _state.get("adapter")
    if adapter is None or not _state.get("enabled"):
        return {"ok": False, "error": "avatar-disabled"}
    st = str(state or "")
    if st not in ("responding", "speaking", "interrupted", "thinking", "listening"):
        return {"ok": False, "error": "unknown-state:" + st[:32]}
    try:
        r = adapter.interact({"type": "state_override", "state": st})
        return {"ok": True, "state": st, "result": r if isinstance(r, dict) else None}
    except Exception as e:  # noqa: BLE001
        _remember("state-override", e)
        return {"ok": False, "error": str(e)[:120]}


def avatar_snapshot() -> dict:
    """/api/v5/character 透出用（app.py 侧可选调用）：avatar 运行时健康快照。"""
    adapter = _state.get("adapter")
    transport = _state.get("transport")
    out = {"enabled": bool(_state.get("enabled")),
           "character_id": "ruic2d_p01_kujira_test",
           "renderer": "ruic2d-lab(8797)"}
    if adapter is not None:
        try:
            p = adapter.probe()
            out.update({"manifest": p.get("manifest"), "emotion": p.get("emotion"),
                        "outbox": p.get("outbox"), "last_errors": p.get("last_errors", [])[-3:]})
        except Exception as e:  # noqa: BLE001
            out["probe_error"] = str(e)[:120]
    if transport is not None:
        try:
            out["transport"] = transport.stats()
            # bridge_online 活探针（审计修复：attach 时静态值会被缓存整场，
            # 渲染器恢复/掉线后快照说谎）。带节流：状态端点被前端 2s 轮询，
            # 探针最短间隔 5s，超时 1s，失败不抛（快照契约：永不异常）。
            now = time.time()
            if now - _bridge_probe_cache["ts"] >= 5.0:
                _bridge_probe_cache["ts"] = now
                _bridge_probe_cache["ok"] = bool(transport.probe().get("ok"))
            out["bridge_online"] = _bridge_probe_cache["ok"]
        except Exception:  # noqa: BLE001
            pass
    return out
