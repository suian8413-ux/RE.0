# -*- coding: utf-8 -*-
"""V5 Phase 2-B：会话与任务上下文管理（Context Manager）。

跟踪：当前会话上传文件、当前项目/样本、当前任务与计划、已有产物、
最近指令、执行结果、未决问题。不同会话之间严格隔离（每个实例
只属于一个 conversation_id）。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class WorkspaceContext:
    conversation_id: str
    root_dir: str | Path
    files: list[str] = field(default_factory=list)          # 上传文件（按时间序）
    sample_id: str | None = None
    current_plan: dict[str, Any] | None = None              # 最近计划（to_dict）
    plan_history: list[dict[str, Any]] = field(default_factory=list)
    artifacts: list[str] = field(default_factory=list)      # 产物路径/sample
    last_instruction: str = ""
    results: list[dict[str, Any]] = field(default_factory=list)  # 步骤结果摘要
    pending_question: str | None = None                     # 尚未解决的问题
    current_task_id: str = ""                               # V5 落库任务锚点（A1）

    # ------------------------------------------------------------------
    def attach_file(self, path: str) -> None:
        """上传文件进入上下文；不覆盖历史，仅追加并指向最新。"""
        p = Path(path)
        if not p.is_file():
            raise FileNotFoundError(f"文件不存在：{path}")
        if path not in self.files:
            self.files.append(path)

    def latest_file(self) -> str | None:
        return self.files[-1] if self.files else None

    def set_plan(self, plan: dict[str, Any]) -> None:
        """登记新计划版本；旧版本进入 plan_history（不丢失）。"""
        if self.current_plan is not None:
            self.plan_history.append(self.current_plan)
        self.current_plan = plan

    def note_result(self, step_id: str, tool_id: str, ok: bool,
                    summary: dict[str, Any] | None = None) -> None:
        self.results.append({"step_id": step_id, "tool_id": tool_id,
                             "ok": ok, "summary": summary or {}})

    def note_artifact(self, reference: str) -> None:
        if reference not in self.artifacts:
            self.artifacts.append(reference)

    def unresolved(self) -> str | None:
        return self.pending_question

    def resolve_question(self) -> None:
        self.pending_question = None
