# -*- coding: utf-8 -*-
"""启动恢复：让「进程突然退出」之后能准确说出发生了什么（M4-A4 / ADR-004）。

回答四个问题，每个都有数据支撑，不猜：

  1. 任务走到哪一步    → tasks.status + plan 快照里的步骤状态
  2. 哪些文件真实存在  → reconcile 以磁盘为真相重扫
  3. 哪些产物登记有效  → samples.status（registered / incomplete / failed）
  4. 哪些任务需要恢复  → 待确认的重新签票，执行中的需重跑

设计取舍（ADR-004）：票据不落盘。进程重启后旧票据必然失效，
因此「待确认」任务一律标记为需要重新确认，而不是假装那张票还有效。

多实例：任务的 issuer_instance_id 与当前实例不同即视为 stale。
这不是错误——它是重启的正常结果，但必须让上层看见，否则用户会
拿着一串旧票据反复点确认、只得到模糊的「无效」。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# 非终态任务分类
_NEEDS_CONFIRM = {"WAITING_FOR_CONFIRMATION"}
_INTERRUPTED = {"RUNNING"}
_WAITING_INPUT = {"WAITING_FOR_INPUT"}
_NEVER_STARTED = {"CREATED", "READY"}

ACTION_RESUME = "resume_confirm"      # 重新签票后继续
ACTION_RERUN = "rerun"                # 进程中断，需重跑或人工介入
ACTION_INPUT = "await_input"          # 等用户补参数
ACTION_NONE = "none"


@dataclass
class TaskRecovery:
    task_id: str
    status: str
    action: str
    goal: str = ""
    conversation_id: str = ""
    plan_version: int = 1
    sample_id: str = ""
    needs_confirm_step: str | None = None
    issuer_instance_id: str = ""
    stale: bool = False
    sample_exists: bool | None = None
    sample_status: str | None = None
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id, "status": self.status,
            "action": self.action, "goal": self.goal,
            "conversation_id": self.conversation_id,
            "plan_version": self.plan_version, "sample_id": self.sample_id,
            "needs_confirm_step": self.needs_confirm_step,
            "issuer_instance_id": self.issuer_instance_id,
            "stale": self.stale,
            "sample_exists": self.sample_exists,
            "sample_status": self.sample_status,
            "note": self.note,
        }


@dataclass
class StartupReport:
    instance_id: str = ""
    started_at: str = ""
    databases: dict[str, Any] = field(default_factory=dict)
    reconcile: dict[str, Any] = field(default_factory=dict)
    tasks: list[TaskRecovery] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    leftovers: list[str] = field(default_factory=list)
    ok: bool = True

    # ---- 分类视图（前端/CLI 直接用）----
    @property
    def needs_reconfirmation(self) -> list[TaskRecovery]:
        return [t for t in self.tasks if t.action == ACTION_RESUME]

    @property
    def interrupted(self) -> list[TaskRecovery]:
        return [t for t in self.tasks if t.action == ACTION_RERUN]

    @property
    def awaiting_input(self) -> list[TaskRecovery]:
        return [t for t in self.tasks if t.action == ACTION_INPUT]

    def to_dict(self) -> dict[str, Any]:
        return {
            "instance_id": self.instance_id,
            "started_at": self.started_at,
            "databases": self.databases,
            "reconcile": self.reconcile,
            "tasks": [t.to_dict() for t in self.tasks],
            "summary": {
                "needs_reconfirmation": len(self.needs_reconfirmation),
                "interrupted": len(self.interrupted),
                "awaiting_input": len(self.awaiting_input),
                "total": len(self.tasks),
            },
            "warnings": list(self.warnings),
            "leftovers": list(self.leftovers),
            "ok": self.ok,
        }

    def summary(self) -> str:
        parts = []
        if self.needs_reconfirmation:
            parts.append(f"{len(self.needs_reconfirmation)} 个任务待重新确认")
        if self.interrupted:
            parts.append(f"{len(self.interrupted)} 个任务执行中断")
        if self.awaiting_input:
            parts.append(f"{len(self.awaiting_input)} 个任务等待补充参数")
        reconcile_note = self.reconcile.get("summary") or ""
        text = "；".join(parts) if parts else "无待恢复任务"
        return f"[启动检查 {self.instance_id}] {text}" + (
            f"；{reconcile_note}" if reconcile_note else "")


def _pending_step_of(plan: dict[str, Any]) -> str | None:
    """从计划快照里找出正在等待确认的步骤。"""
    steps = plan.get("steps") or []
    for step in steps:
        if isinstance(step, dict) and step.get("status") == "needs_confirmation":
            return str(step.get("step_id") or "") or None
    return None


def _describe(task: dict[str, Any], sample_row: dict[str, Any] | None,
              *, stale: bool) -> TaskRecovery:
    status = str(task.get("status") or "")
    plan = task.get("plan") or {}
    sample_id = str(task.get("sample_id") or "")

    if status in _NEEDS_CONFIRM:
        action = ACTION_RESUME
        note = "服务重启后票据已失效，需重新发起确认"
    elif status in _INTERRUPTED:
        action = ACTION_RERUN
        note = "上次进程在执行中退出，需重跑或人工处理"
    elif status in _WAITING_INPUT:
        action = ACTION_INPUT
        note = "等待用户补充参数"
    elif status in _NEVER_STARTED:
        action = ACTION_RERUN
        note = "任务已创建但未开始执行"
    else:
        action = ACTION_NONE
        note = ""

    return TaskRecovery(
        task_id=str(task.get("task_id") or ""),
        status=status,
        action=action,
        goal=str(task.get("goal") or ""),
        conversation_id=str(task.get("conversation_id") or ""),
        plan_version=int(task.get("plan_version") or 1),
        sample_id=sample_id,
        needs_confirm_step=_pending_step_of(plan),
        issuer_instance_id=str(task.get("issuer_instance_id") or ""),
        stale=stale,
        sample_exists=(sample_row is not None) if sample_id else None,
        sample_status=(sample_row or {}).get("status") if sample_id else None,
        note=note,
    )


def recover_on_startup(root: str | Path, *,
                       tasks: Any = None,
                       artifacts: Any = None,
                       instance_id: str | None = None,
                       run_reconcile: bool = True,
                       task_limit: int = 200) -> StartupReport:
    """服务启动自检：**只读事实源**，修复派生索引，不改写任务状态。

    「只读」的准确范围（不要读成「什么都不改」）：

    · 只读——`output/` 下的真实产物文件、`tasks` / `task_events` 的行。
      启动恢复不删除、不改写任何用户产物或任务状态，也不写入任务事件。
    · 会写——派生库 `artifact_registry.sqlite3` 会被 `reconcile` 按磁盘
      真相增删样本与产物登记（磁盘上没有的登记会被清除，这正是它的职责）；
      另有 `prune_backups` 会清理过期备份文件。两者都不触碰事实源。
    · 会被构造过程触发——不注入 `tasks` / `artifacts` 时，构造它们会执行
      数据库迁移（ADR-006），那是结构变更，不是数据变更。

    `tasks` / `artifacts` 可注入（测试用）；不传则按 root 构造。
    """
    base = Path(root).expanduser().resolve()
    report = StartupReport(
        instance_id=instance_id or _current_instance(),
        started_at=time.strftime("%Y-%m-%d %H:%M:%S"))

    if tasks is None:
        from src.agent.context.store import TaskStore
        tasks = TaskStore(base)
    if artifacts is None:
        from src.imaging.artifacts import ArtifactStore
        artifacts = ArtifactStore(base / "artifacts" / "artifact_registry.sqlite3")

    # 1) 数据库版本（迁移已在构造时完成，这里只是把结果呈现出来）
    for label, path, detector in (
            ("agent_context", base / "output" / "agent" / "agent_context.db",
             _context_detector()),
            ("artifact_registry",
             base / "artifacts" / "artifact_registry.sqlite3",
             _artifact_detector())):
        try:
            from src.agent.persistence import inspect_versions
            report.databases[label] = inspect_versions(path, detector)
        except Exception as exc:  # noqa: BLE001
            report.warnings.append(f"{label} 版本检查失败：{exc}")
            report.ok = False

    # 2) 以磁盘为真相修复派生索引
    if run_reconcile:
        try:
            from src.imaging.reconcile import reconcile
            result = reconcile(artifacts, base)
            report.reconcile = result.to_dict()
            report.reconcile["summary"] = result.summary()
            if result.warnings:
                report.warnings.extend(result.warnings)
        except Exception as exc:  # noqa: BLE001
            report.warnings.append(f"reconcile 失败：{exc}")
            report.ok = False

    # 3) 扫任务
    seen: set[str] = set()
    for status_set in (_NEEDS_CONFIRM, _INTERRUPTED, _WAITING_INPUT,
                       _NEVER_STARTED):
        for status in status_set:
            try:
                rows = tasks.list(limit=task_limit, status=status)
            except Exception as exc:  # noqa: BLE001
                report.warnings.append(f"读取任务状态 {status} 失败：{exc}")
                report.ok = False
                continue
            for task in rows:
                task_id = str(task.get("task_id") or "")
                if not task_id or task_id in seen:
                    continue
                seen.add(task_id)

                sample_id = str(task.get("sample_id") or "")
                sample_row = artifacts.get_sample(sample_id) if sample_id else None
                issuer = str(task.get("issuer_instance_id") or "")
                stale = bool(issuer) and issuer != report.instance_id

                recovery = _describe(task, sample_row, stale=stale)
                if sample_id and sample_row is None:
                    recovery.note += "；样本索引缺失（需 reconcile 或重跑）"
                elif sample_row and sample_row.get("status") == "incomplete":
                    recovery.note += "；样本产物不完整（incomplete）"
                report.tasks.append(recovery)

    # 4) 汇总告警
    leftovers = _scan_leftovers(base)
    report.leftovers = leftovers
    if leftovers:
        report.warnings.append(
            f"发现 {len(leftovers)} 个上次运行遗留的临时文件（未自动删除）："
            f"{leftovers[:5]}")

    missing = [t.task_id for t in report.tasks
               if t.sample_exists is False]
    if missing:
        report.warnings.append(
            f"{len(missing)} 个任务引用的样本在派生库中不存在：{missing[:5]}")
    stale_tasks = [t.task_id for t in report.tasks if t.stale]
    if stale_tasks:
        report.warnings.append(
            f"{len(stale_tasks)} 个任务由其他实例签发（旧票据已失效）："
            f"{stale_tasks[:5]}")

    return report


def _scan_leftovers(base: Path, *, limit: int = 200) -> list[str]:
    """扫描上次进程留下的临时/半成品文件（M4-A4 场景 7）。

    **只报告，不删除**：这些文件可能是唯一能说明「上次死在哪一步」的证据，
    也可能正被另一个仍在运行的进程使用。清理是运维动作，不是启动自检该做的。
    """
    patterns = ("*.tmp", "*.part", "*.partial", "*.crdownload", "~$*")
    found: list[str] = []
    for sub in ("output", "artifacts"):
        root = base / sub
        if not root.is_dir():
            continue
        for pattern in patterns:
            for path in root.rglob(pattern):
                if len(found) >= limit:
                    return found
                if path.is_file():
                    found.append(str(path.relative_to(base)))
    return found


def _current_instance() -> str:
    try:
        from src.agent.v5.authorization import current_instance_id
        return current_instance_id()
    except Exception:  # noqa: BLE001
        return "?"


def _context_detector():
    try:
        from src.agent.persistence import detect_context_version
        return detect_context_version
    except Exception:  # noqa: BLE001
        return lambda conn: 0


def _artifact_detector():
    try:
        from src.agent.persistence import detect_artifact_version
        return detect_artifact_version
    except Exception:  # noqa: BLE001
        return lambda conn: 0
