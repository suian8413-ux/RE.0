# -*- coding: utf-8 -*-
"""ACP → RuiC-2D lab 桥命令 的渲染映射（纯函数 + 差分去重）。

这是"角色适配器"里唯一知道 RuiC-2D 具体实现的部分（计划 §3.4）。
M1 已验证的桥操作面（/__bridge/*）：
  setExpression{ id, weight } / act{ id } / setParams{ params } / setAttention{...}
  / neutral / resetAll / saveShot / status / getParams / mouthState ...

差分规则：compose 每次状态变化都会产出新 ACP；本层对照"上次已渲染"的 ACP，
只下发发生变化的通道，避免高频重复命令打爆桥（桥为串行队列）。

依赖：仅 Python 标准库。
"""
from __future__ import annotations

from .manifest import known_expressions, known_motions

__all__ = ["BridgeRenderer"]

RENDERABLE_MOTION_OPS = {"act"}          # 桥上可执行的动作 op
RENDERABLE_EXPR_OPS = {"setExpression"}


class BridgeRenderer:
    """持有一份「上次渲染」缓存，把 ACP 翻译成增量桥命令列表。不抛异常。"""

    def __init__(self, manifest: dict):
        self._manifest = manifest
        self._motions = known_motions(manifest)
        self._expressions = known_expressions(manifest)
        self._last = {"expression": None, "motion": None, "attention": False, "reset": False}
        self._negotiation_log = []  # 能力协商记录（M6 审计用）

    def reset_cache(self) -> None:
        self._last = {"expression": None, "motion": None, "attention": False, "reset": False}

    def invalidate_motion(self) -> None:
        """动作通道缓存失效：同一动作的新一轮提交需要重新下发 act。"""
        self._last["motion"] = None

    def render(self, acp: dict) -> list:
        """ACP → 桥命令列表（仅增量）。非法/能力外条目降级并记录，不抛异常。"""
        if not isinstance(acp, dict):
            return []
        cmds: list = []
        # 1) 表情（能力协商：manifest 外的表情降级为 neutral 并记录）
        expr = acp.get("expression")
        if expr != self._last["expression"]:
            if expr is None or expr in self._expressions:
                cmds.append({"op": "setExpression", "args": {"id": expr, "weight": 1}})
                self._last["expression"] = expr
            else:
                self._negotiation(acp.get("event_id", ""), "expression", expr, "not-in-manifest")
                if self._last["expression"] is not None:
                    cmds.append({"op": "setExpression", "args": {"id": None, "weight": 1}})
                    self._last["expression"] = None
        # 2) 动作（能力协商：manifest 外的动作降级为相近合法动作或忽略并记录）
        motion = acp.get("motion")
        if motion != self._last["motion"]:
            if motion is None:
                pass  # 无动作 = 自然待机，无需命令
            elif motion in self._motions:
                cmds.append({"op": "act", "args": {"id": motion}})
            else:
                fallback = self._fallback_motion(motion)
                self._negotiation(acp.get("event_id", ""), "motion", motion,
                                  "fallback:" + fallback if fallback else "dropped-not-in-manifest")
                if fallback:
                    cmds.append({"op": "act", "args": {"id": fallback}})
                    motion = fallback
            self._last["motion"] = motion
        # 3) 注意力/复位（一次性语义：resetAll 只在显式 reason 时发）
        if str(acp.get("reason", "")).startswith("shutdown-reset") and not self._last["reset"]:
            cmds.append({"op": "resetAll", "args": {}})
            self._last["reset"] = True
        return cmds

    def _fallback_motion(self, requested):
        """相近动作降级表（能力协商 §10.3：选择相近合法动作或安全降级）。"""
        table = {
            "head_tilt": "tilt", "tilt_head": "tilt", "wave": None, "jump": "hop",
            "bounce": "hop", "nod_head": "nod", "shake_head": "shake",
            "clap": None, "think": "tilt", "confused": "tilt", "greet": "nod",
        }
        return table.get(requested)

    def _negotiation(self, event_id, channel, requested, decision) -> None:
        self._negotiation_log.append({"event_id": event_id, "channel": channel,
                                      "requested": requested, "decision": decision})
        if len(self._negotiation_log) > 200:
            self._negotiation_log.pop(0)

    def negotiation_log(self) -> list:
        return list(self._negotiation_log)
