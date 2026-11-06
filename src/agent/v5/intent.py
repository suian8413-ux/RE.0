# -*- coding: utf-8 -*-
"""V5 Phase 2-A：意图与目标理解（规则驱动）。

区分九类意图（总授权书 §2-A）：
  identity/chitchat（普通问答与身份）、knowledge_query、capability_query、
  model_inspect、jaw_classify、segmentation、qc、export、workflow，
以及信息不足时的 clarification。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# 与 planner 保持一致的样本/文件识别
_SAMPLE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{4,}")
_FILE_RE = re.compile(r"([\w./\\-]+\.(?:obj|stl|ply))", re.IGNORECASE)

IDENTITY = "identity"
CHITCHAT = "chitchat"
KNOWLEDGE = "knowledge_query"
CAPABILITY = "capability_query"
MODEL_INSPECT = "model_inspect"
JAW_CLASSIFY = "jaw_classify"
SEGMENTATION = "segmentation"
QC = "qc"
EXPORT = "export"
WORKFLOW = "workflow"
CLARIFICATION = "clarification"

_IDENTITY_PAT = re.compile(r"你是谁|你叫什么|介绍一下自己|你能做什么|自我介绍")
_GREETING_PAT = re.compile(r"^(你好|您好|hi|hello|嗨|早上好|晚上好)[\s！!。.~]*$", re.IGNORECASE)
_CAPABILITY_PAT = re.compile(
    r"(有哪些|有什么|哪些|什么)(工具|功能|能力)|工具列表|能力列表"
    r"|能(做|处理|执行|用)(什么|哪些)|可以帮我(做|处理)什么|你会(什么|做什么)")
_KNOWLEDGE_PAT = re.compile(r"文档|指南|说明|怎么用|使用方法|是什么意思|FDI|文献|手册")
_QC_PAT = re.compile(r"(检查|核查|质检|qc|质量)\s*(一下|结果|质量)?", re.IGNORECASE)
_EXPORT_PAT = re.compile(r"(导出|打包|下载).*(zip|报告|结果)|export", re.IGNORECASE)
_SEGMENT_PAT = re.compile(r"分割|segment|切分牙齿|分牙", re.IGNORECASE)
# 分割"请求"动词（排除"分割质量/分割结果/分割产物"这类质检宾语）
_SEGMENT_REQUEST_PAT = re.compile(
    r"分割(?!质量|结果|产物)|segment(?! quality| result)|切分牙齿|分牙",
    re.IGNORECASE)
_JAW_PAT = re.compile(r"(上颌|下颌|上牙|下牙|jaw).*(判断|识别|分类)|判断.*(上颌|下颌)", re.IGNORECASE)
_INSPECT_PAT = re.compile(r"(查看|检查|读取|看看).*(信息|manifest|病例|模型|牙数)|(病例|模型)信息", re.IGNORECASE)


@dataclass
class Intent:
    kind: str
    confidence: float
    goal: str = ""
    sample_id: str | None = None
    input_path: str | None = None
    missing: list[str] = field(default_factory=list)
    raw: str = ""

    @property
    def is_task(self) -> bool:
        return self.kind in (MODEL_INSPECT, JAW_CLASSIFY, SEGMENTATION,
                             QC, EXPORT, WORKFLOW)


def _detect_sample(text: str, root: Path) -> str | None:
    out_root = root / "output"
    if not out_root.is_dir():
        return None
    for token in sorted(set(_SAMPLE_RE.findall(text)), key=len, reverse=True):
        token = token.strip(".,!?;:，。？")
        if len(token) < 5 or token.lower() in ("output", "agent"):
            continue
        if (out_root / token).is_dir():
            return token
    return None


def classify(text: str, root_dir: str | Path,
             context_files: list[str] | None = None) -> Intent:
    """规则意图分类。context_files 为当前会话已上传文件路径。"""
    raw = (text or "").strip()
    low = raw.lower()
    root = Path(root_dir)

    sample = _detect_sample(raw, root)
    file_match = _FILE_RE.search(raw)
    input_path = file_match.group(1) if file_match else None
    if not input_path and context_files:
        # 上下文中的最近文件（2-B Context Manager 语义）
        input_path = context_files[-1]

    if _IDENTITY_PAT.search(raw):
        return Intent(IDENTITY, 0.95, goal=raw, raw=raw)
    if _GREETING_PAT.match(low):
        return Intent(CHITCHAT, 0.9, goal=raw, raw=raw)
    if _CAPABILITY_PAT.search(raw):
        return Intent(CAPABILITY, 0.85, goal=raw, sample_id=sample, raw=raw)
    if _KNOWLEDGE_PAT.search(raw):
        return Intent(KNOWLEDGE, 0.8, goal=raw, sample_id=sample, raw=raw)

    # 任务类：按特异性排序（导出/QC 优先于泛化"检查"）
    if _EXPORT_PAT.search(raw):
        kind, missing = EXPORT, []
        if not (sample or input_path):
            missing = ["sample_id 或输入文件"]
        return Intent(kind, 0.85, goal=raw, sample_id=sample,
                      input_path=input_path, missing=missing, raw=raw)
    if (_QC_PAT.search(raw) and not _INSPECT_PAT.search(raw)
            and not _SEGMENT_REQUEST_PAT.search(raw)):
        # 分割+质检是同一工作流（QC 步骤由分割计划自动携带），
        # QC 意图只负责独立的"仅质量检查"请求；
        # "分割质量/分割结果"是对产物的质检，仍属 QC（exclusion 不生效）
        missing = [] if (sample or input_path) else ["sample_id 或输入文件"]
        return Intent(QC, 0.85, goal=raw, sample_id=sample,
                      input_path=input_path, missing=missing, raw=raw)
    if _JAW_PAT.search(raw):
        missing = [] if (input_path or sample) else ["输入文件路径"]
        return Intent(JAW_CLASSIFY, 0.85, goal=raw, sample_id=sample,
                      input_path=input_path, missing=missing, raw=raw)
    if _INSPECT_PAT.search(raw):
        missing = [] if (sample or input_path) else ["sample_id 或输入文件"]
        return Intent(MODEL_INSPECT, 0.85, goal=raw, sample_id=sample,
                      input_path=input_path, missing=missing, raw=raw)
    if _SEGMENT_PAT.search(raw):
        missing = [] if input_path else (
            [] if sample else ["输入文件路径（.obj/.stl/.ply）"])
        return Intent(SEGMENTATION, 0.9, goal=raw, sample_id=sample,
                      input_path=input_path, missing=missing, raw=raw)

    # 多步工作流兜底：出现多个任务动词
    verb_hits = sum(bool(p.search(raw)) for p in
                    (_QC_PAT, _EXPORT_PAT, _SEGMENT_PAT, _INSPECT_PAT))
    if verb_hits >= 2:
        return Intent(WORKFLOW, 0.7, goal=raw, sample_id=sample,
                      input_path=input_path, raw=raw)

    # 无法安全归类 → 需要澄清（不编造）
    return Intent(CLARIFICATION, 0.4, goal=raw, sample_id=sample,
                  input_path=input_path, raw=raw)
