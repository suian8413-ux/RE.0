# -*- coding: utf-8 -*-
"""V4.3.1：功能可用性判定（真实工具注册表 + 真实权重文件）。

只回答两件事：
  1. 这个文件现在能做什么（available_actions / unavailable_actions）；
  2. 分割能力当前是否真实可用（供 CAPABILITY 意图使用）。
不渲染按钮，不伪造状态；不可用项必须给出原因。
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

_CACHE: dict[str, dict[str, Any]] = {}
_CACHE_LOCK = threading.Lock()


def _toolbox(root_dir: str | Path):
    key = str(Path(root_dir).resolve())
    with _CACHE_LOCK:
        cached = _CACHE.get(key)
    if cached is not None:
        return cached
    from src.agent.tools.project_tools import ProjectToolbox
    box = ProjectToolbox(root_dir=root_dir)
    with _CACHE_LOCK:
        _CACHE[key] = box
    return box


def model_status(root_dir: str | Path) -> dict[str, Any]:
    root = Path(root_dir)
    lower = root / "models" / "finetuned" / "lower_unet_best.pth"
    upper = root / "models" / "finetuned" / "upper_unet_best.pth"
    return {
        "lower": lower.is_file(),
        "upper": upper.is_file(),
        "available": lower.is_file() or upper.is_file(),
    }


def segmentation_supported_types(root_dir: str | Path) -> list[str]:
    """以工具层真实白名单为准（上传/校验/分割三处必须一致）。"""
    try:
        from src.agent.tools.project_tools import _ALLOWED_INPUT_SUFFIXES
        return sorted(_ALLOWED_INPUT_SUFFIXES)
    except Exception:  # noqa: BLE001
        pass
    try:
        from src.agent.backends.segmentation import ALLOWED_EXTENSIONS
        return sorted(ALLOWED_EXTENSIONS)
    except Exception:  # noqa: BLE001
        return [".obj", ".stl", ".ply"]


def capability_answer(root_dir: str | Path) -> str:
    """能力询问的标准回答：能力 + 支持格式 + 条件 + 限制（不调度工具）。"""
    box = _toolbox(root_dir)
    names = set(box.registry.names())
    models = model_status(root_dir)
    extensions = " / ".join(segmentation_supported_types(root_dir))
    if "run_segmentation" not in names:
        return ("当前没有注册分割工具（run_segmentation），我无法执行牙齿分割。"
                "你可以让我查询病例或项目文档。")
    if not models["available"]:
        return ("分割工具已注册，但分割权重文件缺失"
                "（models/finetuned/*_unet_best.pth），当前不能执行。")
    missing = [jaw for jaw in ("lower", "upper") if not models[jaw]]
    note = (f"当前缺少 {', '.join(missing)} 权重，对应颌位无法分割。"
            if missing else "上下颌权重均已就位。")
    return (
        "可以。牙齿分割支持 " + extensions + " 网格。流程是：\n"
        "1) 上传模型文件（或告诉我服务器路径）；\n"
        "2) 我做格式与网格校验，并判定上下颌；\n"
        "3) 生成分割计划（模型完整性检查 → 判颌 → 分割 → manifest 核验 → QC）；\n"
        "4) 你确认后调用真实分割模型；\n"
        "5) 输出单牙 STL/GLB、manifest.json 和四态质检报告。\n"
        f"{note} 分割属于写操作，执行前一定会请你确认；"
        "如果你现在有文件，点输入框左侧回形针上传即可。")


def file_card(file_ctx: dict[str, Any], root_dir: str | Path) -> dict[str, Any]:
    """上传成功后的文件卡（不暴露服务器绝对路径）。"""
    actions, unavailable = available_actions(file_ctx, root_dir)
    return {
        "file_id": file_ctx["file_id"],
        "original_filename": file_ctx["original_filename"],
        "file_type": file_ctx.get("file_type"),
        "file_size": file_ctx.get("file_size"),
        "upload_status": file_ctx.get("upload_status"),
        "validation_status": file_ctx.get("validation_status"),
        "validation_detail": file_ctx.get("validation_detail", ""),
        "conversation_id": file_ctx.get("conversation_id"),
        "upload_timestamp": file_ctx.get("upload_timestamp"),
        "mesh": file_ctx.get("mesh") or {},
        "available_actions": actions,
        "unavailable_actions": unavailable,
    }


def available_actions(
        file_ctx: dict[str, Any],
        root_dir: str | Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """按真实能力/校验结果生成可执行操作；不可用项给出原因。"""
    box = _toolbox(root_dir)
    names = set(box.registry.names())
    models = model_status(root_dir)
    valid = file_ctx.get("validation_status") == "valid"
    suffix = "." + str(file_ctx.get("file_type") or "").lower().lstrip(".")
    supported = suffix in set(segmentation_supported_types(root_dir))

    actions: list[dict[str, Any]] = []
    unavailable: list[dict[str, Any]] = []

    segment_ok = valid and supported and "run_segmentation" in names \
        and models["available"]
    segment_reason = ""
    if not valid:
        segment_reason = "文件未通过网格校验：" + str(
            file_ctx.get("validation_detail") or "未知原因")
    elif not supported:
        segment_reason = f"当前不支持 {suffix} 格式"
    elif "run_segmentation" not in names:
        segment_reason = "分割工具未注册"
    elif not models["available"]:
        segment_reason = "分割权重缺失（models/finetuned/*_unet_best.pth）"

    if segment_ok:
        actions.append({
            "action_id": "segment",
            "label": "牙齿分割",
            "description": "将当前牙颌模型分割为独立牙齿，生成 STL/GLB、manifest 与质检报告",
            "enabled": True,
            "requires_confirmation": True,
            "request": {"message": "分割这个文件", "action": "segment",
                        "file_id": file_ctx["file_id"]},
        })
        actions.append({
            "action_id": "segment_and_check",
            "label": "检查后分割",
            "description": "先检查网格完整性，再分割并自动核验 manifest 与 QC",
            "enabled": True,
            "requires_confirmation": True,
            "request": {"message": "先检查这个文件的完整性，再分割并检查质量",
                        "action": "segment_and_check",
                        "file_id": file_ctx["file_id"]},
        })
    else:
        unavailable.append({
            "action_id": "segment", "label": "牙齿分割",
            "enabled": False, "reason": segment_reason,
        })

    if valid and "check_mesh" in names:
        actions.append({
            "action_id": "check",
            "label": "模型检查",
            "description": "校验网格可解析、面片数、尺度与基本拓扑",
            "enabled": True,
            "requires_confirmation": False,
            "request": {"message": "检查这个文件的网格完整性",
                        "action": "check", "file_id": file_ctx["file_id"]},
        })
    elif "check_mesh" not in names:
        unavailable.append({
            "action_id": "check", "label": "模型检查",
            "enabled": False, "reason": "网格检查工具未注册",
        })

    unavailable.append({
        "action_id": "qc", "label": "分割质量检查",
        "enabled": False, "reason": "需要先完成一次分割，QC 才有可检查的产物",
    })
    return actions, unavailable
