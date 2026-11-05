# -*- coding: utf-8 -*-
"""V4.3.1：计划 → 任务 → 确认 → 执行 → 事件。

本模块只做编排，不复制分割逻辑：所有真实执行仍经 ToolRegistry 调用
现有 run_segmentation / get_sample_info / run_quality_control。
"""
from __future__ import annotations

import json
import time
import traceback
import uuid
from pathlib import Path
from typing import Any

from src.agent.context.store import FileStore, TaskStore
from src.agent.planner import TaskPlan, execute_plan, save_plan
from src.agent.runtime.executor import TaskExecutor

_PLAN_TO_TASK = {
    "pending": "READY",
    "needs_input": "WAITING_FOR_INPUT",
    "running": "RUNNING",
    "needs_confirmation": "WAITING_FOR_CONFIRMATION",
    "completed": "COMPLETED",
    "failed": "FAILED",
    "cancelled": "CANCELLED",
}


class TaskService:
    def __init__(self, root_dir: str | Path, registry: Any,
                 files: FileStore | None = None,
                 tasks: TaskStore | None = None,
                 executor: TaskExecutor | None = None) -> None:
        self.root = Path(root_dir).resolve()
        self.registry = registry
        self.files = files or FileStore(self.root)
        self.tasks = tasks or TaskStore(self.root)
        self.executor = executor or TaskExecutor(max_workers=1)
        self._recover_stale()

    def _recover_stale(self, minutes: int = 30) -> None:
        """服务重启后，长时间无状态更新的执行中任务标记失败，避免假 RUNNING。"""
        cutoff = time.strftime(
            "%Y-%m-%d %H:%M:%S",
            time.localtime(time.time() - minutes * 60))
        for task in self.tasks.list(limit=200):
            if task.get("status") not in ("RUNNING", "CREATED", "PLANNING"):
                continue
            if str(task.get("updated_at", "")) >= cutoff:
                continue
            self.tasks.update(
                task["task_id"], status="FAILED",
                error="服务重启或执行中断（超过 30 分钟无状态更新）")
            self.tasks.add_event(
                task["task_id"], "task_failed", status="FAILED",
                detail="服务重启或执行中断，未生成完整结果")

    # ── 创建与执行 ──────────────────────────────────────

    def start(self, plan: TaskPlan, *, conversation_id: str = "",
              file_id: str = "", confirm: bool = False) -> dict[str, Any]:
        task_id = f"task_{time.strftime('%Y%m%d_%H%M%S')}_" \
                  f"{uuid.uuid4().hex[:8]}"
        plan.file_id = file_id or plan.file_id
        self.tasks.create(
            task_id=task_id, conversation_id=conversation_id,
            file_id=file_id, goal=plan.goal, kind=plan.kind,
            status="CREATED", plan=plan.to_dict(),
            plan_version=plan.plan_version)
        if confirm:
            self.tasks.update(task_id, status="RUNNING")
            self.tasks.add_event(task_id, "task_confirmed",
                                 detail="创建时已确认，进入后台执行")
            self.executor.submit(
                task_id, lambda: self._run(task_id, confirm=True))
        else:
            # 同步执行到第一个 SAFE_ACTION（判颌/检查很快），随后等待确认。
            self._run(task_id, confirm=False)
        return self.payload(task_id)

    def confirm(self, task_id: str) -> dict[str, Any]:
        task = self._require(task_id)
        if task["status"] != "WAITING_FOR_CONFIRMATION":
            raise ValueError(
                f"任务当前状态为 {task['status']}，不能确认执行")
        self.executor.clear_cancel(task_id)
        self.tasks.update(task_id, status="RUNNING")
        self.tasks.add_event(task_id, "task_confirmed",
                             detail="用户按 task_id 确认执行")
        self.executor.submit(
            task_id, lambda: self._run(task_id, confirm=True))
        return self.payload(task_id)

    def cancel(self, task_id: str) -> dict[str, Any]:
        task = self._require(task_id)
        if task["status"] in TaskStore.TERMINAL:
            return self.payload(task_id)
        if self.executor.is_running(task_id):
            self.executor.cancel(task_id)
            self.tasks.add_event(task_id, "cancel_requested",
                                 detail="将在当前步骤安全点停止")
        else:
            self.executor.cancel(task_id)
            self.tasks.update(task_id, status="CANCELLED")
            self.tasks.add_event(task_id, "task_cancelled",
                                 status="CANCELLED", detail="未执行，直接取消")
        return self.payload(task_id)

    def _run(self, task_id: str, confirm: bool) -> None:
        task = self.tasks.get(task_id)
        if not task:
            return
        plan = TaskPlan.from_dict(task.get("plan") or {})
        self.tasks.update(task_id, status="RUNNING")
        self.tasks.add_event(task_id, "task_started", status="RUNNING",
                             detail=f"confirm={confirm}")

        def _on_event(step, event_type: str, detail: str) -> None:
            self.tasks.add_event(
                task_id, event_type, step_id=step.step_id,
                status=step.status, detail=detail)

        try:
            plan = execute_plan(
                plan, self.registry, confirm=confirm, resume=True,
                on_event=_on_event,
                should_cancel=lambda: self.executor.should_cancel(task_id),
                root_dir=self.root)
            status = _PLAN_TO_TASK.get(plan.status, "FAILED")
            error = next((step.error for step in plan.steps
                          if step.status == "failed"), "")
            verification = None
            if status == "COMPLETED":
                verification = self._verify(plan)
                if verification and not verification.get("ok"):
                    status = "FAILED"
                    error = "manifest 核验失败：" + "；".join(
                        check["detail"] for check in verification["checks"]
                        if not check["ok"])
            self.tasks.update(task_id, status=status,
                              plan=plan.to_dict(), error=error)
            try:
                save_plan(plan, self.root)
            except OSError:
                pass
            self.tasks.add_event(
                task_id, "task_finished", status=status,
                detail=error or (verification or {}).get("summary", ""))
        except Exception as exc:  # noqa: BLE001 — 任务失败必须落库
            traceback.print_exc()
            self.tasks.update(task_id, status="FAILED",
                              plan=plan.to_dict(),
                              error=f"{type(exc).__name__}: {exc}")
            self.tasks.add_event(task_id, "task_failed", status="FAILED",
                                 detail=str(exc))

    # ── 查询 ────────────────────────────────────────────

    def payload(self, task_id: str) -> dict[str, Any]:
        task = self._require(task_id)
        plan = task.get("plan") or {}
        events = self.tasks.events(task_id)
        result = self._result(plan)
        verification = self._verify(
            TaskPlan.from_dict(plan)) if result.get("sample_id") else None
        steps = plan.get("steps") or []
        done = sum(1 for step in steps
                   if step.get("status") in ("succeeded", "skipped"))
        return {
            "task_id": task_id,
            "status": task["status"],
            "goal": task.get("goal", ""),
            "kind": task.get("kind", ""),
            "plan": plan,
            "plan_version": task.get("plan_version", 1),
            "file_id": task.get("file_id", ""),
            "conversation_id": task.get("conversation_id", ""),
            "created_at": task.get("created_at", ""),
            "updated_at": task.get("updated_at", ""),
            "error": task.get("error", ""),
            "events": events,
            "progress": {"total": len(steps), "done": done},
            "result": result,
            "verification": verification,
        }

    def list(self, *, limit: int = 20,
             status: str | None = None) -> dict[str, Any]:
        rows = self.tasks.list(limit=limit, status=status)
        return {"available": True, "total": len(rows), "tasks": rows,
                "note": "来自 output/agent/agent_context.db 真实任务记录"}

    def summary_text(self, payload: dict[str, Any]) -> str:
        status = payload.get("status")
        plan = payload.get("plan") or {}
        steps = plan.get("steps") or []
        if status == "WAITING_FOR_CONFIRMATION":
            pending = next((step for step in steps
                            if step.get("status") == "needs_confirmation"),
                           None)
            lines = [f"计划已生成（v{payload.get('plan_version', 1)}）："
                     f"共 {len(steps)} 步。"]
            for step in steps:
                lines.append(f"- {step.get('description') or step.get('action')}"
                             f"（{step.get('status')}）")
            if pending:
                lines.append(f"需要你确认后才会执行：{pending.get('description')}。")
            lines.append(f"任务 ID：{payload.get('task_id')}。")
            return "\n".join(lines)
        if status in ("RUNNING", "CREATED"):
            running = next((step for step in steps
                            if step.get("status") == "running"), None)
            label = (running.get("description") if running else "准备执行")
            return f"任务 {payload.get('task_id')} 正在执行：{label}…"
        if status == "COMPLETED":
            result = payload.get("result") or {}
            if not result.get("sample_id"):
                plan = payload.get("plan") or {}
                steps = plan.get("steps") or []
                check = next((step.get("result") for step in steps
                              if step.get("action") == "check_mesh"
                              and step.get("status") == "succeeded"), {})
                if check:
                    return (f"网格检查完成：{check.get('overall', 'NOT_EVALUATED')}"
                            f"（{check.get('target', '')}）。")
                return "任务完成。"
            qc = result.get("qc_overall") or "NOT_EVALUATED"
            sample = result.get("sample_id") or ""
            return (f"分割完成：{sample}，{result.get('tooth_count', 0)} 颗牙；"
                    f"QC {qc}。结果已写入唯一输出目录，可在 3D 查看器加载。")
        if status == "FAILED":
            return f"任务失败：{payload.get('error') or '未知错误'}"
        if status == "CANCELLED":
            return "任务已取消；已完成的步骤保留结果，未执行步骤未产生写入。"
        if status == "WAITING_FOR_INPUT":
            return "还缺少可用的模型文件，请先上传 .obj/.stl/.ply。"
        return f"任务状态：{status}"

    # ── 内部 ────────────────────────────────────────────

    def _require(self, task_id: str) -> dict[str, Any]:
        task = self.tasks.get(task_id)
        if not task:
            raise KeyError(task_id)
        return task

    @staticmethod
    def _result(plan: dict[str, Any]) -> dict[str, Any]:
        steps = plan.get("steps") or []
        seg = next((step for step in steps
                    if step.get("action") == "run_segmentation"
                    and step.get("status") == "succeeded"), None)
        if not seg:
            return {}
        data = seg.get("result") or {}
        info = next((step.get("result") for step in steps
                     if step.get("action") == "get_sample_info"
                     and step.get("status") == "succeeded"), {}) or {}
        qc = next((step.get("result") for step in steps
                   if step.get("action") == "run_quality_control"
                   and step.get("status") == "succeeded"), {}) or {}
        output_dir = data.get("output_dir") or ""
        sample_id = data.get("sample_id") or (
            Path(output_dir).name if output_dir else "")
        manifest = info.get("manifest") or {}
        return {
            "sample_id": sample_id,
            "output_dir": output_dir,
            "tooth_count": info.get("tooth_count")
            or len(manifest.get("fdi_ids") or []),
            "fdi_ids": manifest.get("fdi_ids") or data.get("fdi_ids") or [],
            "manifest_status": manifest.get("status"),
            "manifest": manifest,
            "qc_overall": qc.get("overall"),
            "qc": qc,
            "jaw": data.get("jaw"),
            "mode": data.get("mode"),
        }

    def _verify(self, plan: TaskPlan) -> dict[str, Any] | None:
        seg = next((step for step in plan.steps
                    if step.action == "run_segmentation"
                    and step.status == "succeeded"), None)
        if seg is None:
            return None
        data = seg.result if isinstance(seg.result, dict) else {}
        output_dir = Path(str(data.get("output_dir") or ""))
        checks: list[dict[str, Any]] = []

        def add(name: str, ok: bool, detail: str) -> None:
            checks.append({"name": name, "ok": bool(ok), "detail": detail})

        add("output_dir", output_dir.is_dir(),
            str(output_dir) if output_dir.is_dir() else "输出目录不存在")
        manifest_path = output_dir / "manifest.json"
        manifest: dict[str, Any] = {}
        if manifest_path.is_file():
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                add("manifest", True, "manifest.json 存在且可解析")
            except (OSError, ValueError) as exc:
                add("manifest", False, f"manifest 解析失败：{exc}")
        else:
            add("manifest", False, "manifest.json 不存在")

        stls = sorted(output_dir.glob("tooth_*.stl")) if output_dir.is_dir() else []
        glbs = sorted(output_dir.glob("tooth_*.glb")) if output_dir.is_dir() else []
        fdi_ids = manifest.get("fdi_ids") or []
        add("tooth_count",
            bool(stls) and len(stls) == len(fdi_ids),
            f"STL={len(stls)} manifest_fdi={len(fdi_ids)}")
        add("stl_glb_pair", len(glbs) == len(stls),
            f"STL={len(stls)} GLB={len(glbs)}")
        wisdom = [int(path.stem.split("_")[1]) for path in stls
                  if int(path.stem.split("_")[1]) in (18, 28, 38, 48)]
        add("no_wisdom", not wisdom,
            f"意外智齿：{wisdom}" if wisdom else "无 18/28/38/48")
        add("sample_id", bool(data.get("sample_id")),
            str(data.get("sample_id") or "缺少 sample_id"))
        ok = all(check["ok"] for check in checks)
        return {
            "ok": ok,
            "summary": "manifest 与产物一致" if ok else "manifest 与产物不一致",
            "checks": checks,
        }
