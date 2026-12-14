# -*- coding: utf-8 -*-
"""患者数据外发闸门（默认拒绝 + 显式授权 + 只记元数据审计）。

规则（来自本轮用户授权边界）：
- 用户已授权"允许外发影像"，但必须经本模块的显式开关，便于随时收回；
- 审计日志只记录 task / 是否含影像 / 决策 / 时间，**不写正文、路径、患者标识**；
- 未授权时：不带影像的请求照常外发；带影像的请求拒绝（AIPrivacyError）。
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from .errors import AIPrivacyError

AUDIT_DIRNAME = "aiapi"


def _audit_path(root: str | Path) -> Path:
    return Path(root) / "logs" / AUDIT_DIRNAME / "privacy_audit.jsonl"


def _audit(root: str | Path, task: str, *, has_image: bool,
           allowed: bool, reason: str) -> None:
    record = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "task": str(task)[:64],
        "has_image": bool(has_image),
        "decision": "allow" if allowed else "deny",
        "reason": str(reason)[:120],      # 固定原因枚举，不写正文/路径
    }
    path = _audit_path(root)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass    # 审计失败不阻断主链路；但绝不因此静默放行


def has_image_part(messages: list[dict[str, Any]]) -> bool:
    """检测内部消息格式里是否含 image part（不读取内容）。"""
    for msg in messages or []:
        content = msg.get("content")
        if isinstance(content, str):
            continue
        if isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and str(part.get("type", "")).lower() in (
                        "image", "image_url"):
                    return True
    return False


def enforce(root: str | Path, task: str, messages: list[dict[str, Any]],
            allow_external_patient_images: bool) -> None:
    """外发前检查：含影像且未获显式授权 → 拒绝并审计。"""
    image = has_image_part(messages)
    if image and not allow_external_patient_images:
        _audit(root, task, has_image=True, allowed=False,
               reason="external_patient_image_not_authorized")
        raise AIPrivacyError(
            "请求含患者影像，但外发未授权。设置 configs/ai_models.json 的 "
            "allow_external_patient_images=true 或 RE0_AI_ALLOW_EXTERNAL_IMAGES=1 "
            "后方可外发；拒绝已写入审计日志。")
    if image:
        _audit(root, task, has_image=True, allowed=True,
               reason="authorized_external_image")
