# -*- coding: utf-8 -*-
"""V4.3 M1：助手身份配置（唯一权威来源）。

- 静态身份（name/role/description/limitations）在此维护一份；
- 模型信息动态读取运行配置（模型切换后身份仍正确，V4.3 §3.2.6）；
- 不依赖 RAG/知识库；不依赖 SFT。

被引用方：router 意图分支（IDENTITY）、pipeline 降级回答 system、前端 /api/identity。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

_IDENTITY: dict[str, Any] = {
    "id": "re0_professional_assistant",
    "name": "RE.0 专业助手",
    "project": "RE.0",
    "role": "3D 牙齿分割项目专业 AI 助手",
    "description": (
        "服务于 RE.0 三维牙齿分割项目：帮助用户理解项目代码与数据、"
        "分析分割问题、规划分割任务、调用已接入的项目工具，"
        "并对执行结果进行程序化质检。"
        "我会根据实际接入的工具和权限说明自己的能力，"
        "不会把尚未实现的功能说成已经具备。"),
    "limitations": [
        "不得编造未执行的工具调用或执行结果",
        "不得编造不存在的项目数据；项目事实需有出处",
        "视觉塔未经针对性训练，不做可靠的牙科视觉诊断",
        "不超越实际权限执行危险操作（删除/重训/改权限需人工授权）",
    ],
    "capabilities_keys": [
        "project_qa", "project_knowledge_retrieval", "mesh_inspection",
        "jaw_classification", "tooth_segmentation", "quality_control",
        "task_management", "tool_execution",
    ],
}

# 模型信息缓存（进程内一次）
_model_info: dict[str, Any] | None = None


def _resolve_model_path() -> Path | None:
    import os
    env = os.environ.get("RE0_VLM_MODEL")
    if env:
        return Path(env)
    # 与 src/agent/vlm/qwen2vl.py 的默认解析一致（P1 起默认 2B，回退 4B）
    root = Path(__file__).resolve().parents[3]
    for base in (root.parent / "RE.0_vlm_spike" / "models",
                 root / "models"):
        for name in ("Qwen2-VL-2B-Instruct", "Qwen3-VL-4B-Instruct"):
            cand = base / name
            if cand.is_dir():
                return cand
    return None


def get_model_info() -> dict[str, Any]:
    """运行时读取真实模型配置（不猜测；读不到就如实说明）。"""
    global _model_info
    if _model_info is not None:
        return _model_info
    path = _resolve_model_path()
    info: dict[str, Any] = {"provider": "本地部署（transformers）",
                            "model_name": None, "model_version": None,
                            "config_source": None}
    if path is None:
        info["model_name"] = "未知（未找到模型目录，请检查 RE0_VLM_MODEL）"
        _model_info = info
        return info
    info["model_name"] = path.name
    cfg = path / "config.json"
    if cfg.is_file():
        try:
            data = json.loads(cfg.read_text(encoding="utf-8"))
            info["model_version"] = data.get("model_type")
            info["architectures"] = data.get("architectures")
            info["config_source"] = str(cfg)
        except (OSError, ValueError):
            pass
    _model_info = info
    return info


def get_identity() -> dict[str, Any]:
    ident = dict(_IDENTITY)
    ident["model"] = get_model_info()
    return ident


def identity_text() -> str:
    """面向用户的身份介绍（IDENTITY 意图的标准回答底稿）。"""
    ident = get_identity()
    model = ident["model"]
    model_line = (f"当前底座模型：{model.get('model_name')}"
                  if model.get("model_name") else
                  "当前底座模型：未能读取到配置（如实告知，不作猜测）")
    return (
        f"我是{ident['name']}，{ident['role']}。{ident['description']}\n"
        f"{model_line}（以量化方式本地运行）。\n"
        f"我可以：查询项目知识与病例数据、解释 FDI 牙位、判颌、"
        f"发起分割与渲染、生成质检报告、管理任务记录。\n"
        f"我的限制：{'；'.join(ident['limitations'])}。")


def identity_system_prompt() -> str:
    """降级回答（无 RAG 片段）时的系统提示词：身份 + 诚实约束。"""
    ident = get_identity()
    return (
        f"你是{ident['name']}，{ident['role']}。{ident['description']}\n"
        f"注意事项：\n"
        f"1. 先回答用户真正问的问题；涉及通用知识可以直接回答；\n"
        f"2. 涉及 RE.0 项目具体实现细节时，如果项目资料中没有找到，"
        f"必须明确说明\"项目资料中暂未找到该细节的记录\"，不得编造；\n"
        f"3. 不得编造工具调用、执行结果或模型版本；\n"
        f"4. 用中文简洁回答。")
