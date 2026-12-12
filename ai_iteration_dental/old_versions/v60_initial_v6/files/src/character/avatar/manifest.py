# -*- coding: utf-8 -*-
"""角色能力描述文件（character_manifest）加载与校验。

设计来源：RE0-AI-AVATAR-SYSTEM-END-TO-END-IMPLEMENTATION-001 §6.5 / §10.2。
要点：
  - 每个角色一份独立 manifest，描述该角色**实际拥有**的能力；
  - 上层（4B 决策/调度器）不得知道具体角色的内部参数名 —— 能力协商全部查 manifest；
  - 换角色 = 换 manifest，不改决策系统。

依赖：仅 Python 标准库。
"""
from __future__ import annotations

import json
import os

__all__ = ["ManifestError", "load_manifest", "validate_manifest", "BUNDLED_MANIFESTS_DIR"]

MANIFEST_VERSION = "1.0"
BUNDLED_MANIFESTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "manifests")


class ManifestError(Exception):
    """manifest 加载/校验失败（供调用方捕获降级，适配层不得外抛）。"""


def load_manifest(path) -> dict:
    """从路径加载 manifest。抛 ManifestError（含原因），调用方负责降级。"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except OSError as e:
        raise ManifestError("manifest-unreadable:" + str(e)) from e
    except json.JSONDecodeError as e:
        raise ManifestError("manifest-invalid-json:" + str(e)) from e
    ok, errors = validate_manifest(data)
    if not ok:
        raise ManifestError("manifest-schema:" + ";".join(errors))
    return data


def load_bundled_manifest(name) -> dict:
    """加载随包 manifest（src/character/avatar/manifests/<name>.json）。"""
    safe = os.path.basename(name)
    if not safe.endswith(".json"):
        safe += ".json"
    return load_manifest(os.path.join(BUNDLED_MANIFESTS_DIR, safe))


def validate_manifest(m) -> tuple[bool, list]:
    """结构校验。合法返回 (True, [])。"""
    if not isinstance(m, dict):
        return False, ["manifest-not-a-dict"]
    errors: list = []
    if m.get("manifest_version") != MANIFEST_VERSION:
        errors.append("manifest-version-must-be-" + MANIFEST_VERSION)
    for key in ("character_id", "display_name", "renderer"):
        if not isinstance(m.get(key), str) or not m.get(key):
            errors.append("missing-or-empty:" + key)
    caps = m.get("capabilities")
    if not isinstance(caps, dict):
        errors.append("capabilities-must-be-dict")
        caps = {}
    for key in ("expressions", "motions"):
        items = caps.get(key)
        if not isinstance(items, list) or not all(isinstance(x, dict) and x.get("id") for x in items):
            errors.append("capabilities." + key + "-must-be-id-list")
    if not isinstance(caps.get("visemes", []), list):
        errors.append("capabilities.visemes-must-be-list")
    params = caps.get("parameters")
    if not isinstance(params, dict) or not params:
        errors.append("capabilities.parameters-must-be-range-dict")
    else:
        for k, rng in params.items():
            if not (isinstance(rng, (list, tuple)) and len(rng) == 2):
                errors.append("parameter-range-must-be-2-tuple:" + k)
    emo_map = m.get("emotion_map")
    if not isinstance(emo_map, dict):
        errors.append("emotion-map-must-be-dict")
    else:
        # emotion_map 的键应为协议情绪词（值可为 None = 无对应表情）
        from .protocol import ACP_EMOTIONS
        for k in emo_map:
            if k not in ACP_EMOTIONS:
                errors.append("emotion-map-unknown-emotion:" + str(k))
    state_map = m.get("state_motion_map", {})
    if not isinstance(state_map, dict):
        errors.append("state-motion-map-must-be-dict")
    lic = m.get("license")
    if not isinstance(lic, dict):
        errors.append("license-must-be-dict")
    else:
        for key in ("commercial_use", "attribution_required", "training_allowed"):
            if not isinstance(lic.get(key), bool):
                errors.append("license." + key + "-must-be-bool")
        if lic.get("attribution_required") and not isinstance(lic.get("attribution"), str):
            errors.append("license.attribution-required-text")
    return (len(errors) == 0), errors


def known_motions(m) -> frozenset:
    """该角色支持的动作 id 集合（能力协商用）。"""
    caps = m.get("capabilities") or {}
    return frozenset(x.get("id", "") for x in caps.get("motions", []) if isinstance(x, dict))


def known_expressions(m) -> frozenset:
    """该角色支持的表情 id 集合（能力协商用）。"""
    caps = m.get("capabilities") or {}
    return frozenset(x.get("id", "") for x in caps.get("expressions", []) if isinstance(x, dict))


def motion_typical_ms(m, motion_id, default_ms=1200) -> int:
    """动作典型时长（调度器无显式 duration 时使用）。"""
    caps = m.get("capabilities") or {}
    for x in caps.get("motions", []):
        if isinstance(x, dict) and x.get("id") == motion_id:
            try:
                return int(x.get("typical_ms") or default_ms)
            except (TypeError, ValueError):
                return default_ms
    return default_ms


def emotion_to_expression(m, emotion):
    """情绪 → 该角色实际表情 id 的映射（未映射返回 None）。"""
    emo_map = m.get("emotion_map") or {}
    return emo_map.get(emotion)


def state_to_motion(m, state):
    """状态 → 默认伴随动作的映射（未映射返回 None）。"""
    return (m.get("state_motion_map") or {}).get(state)
