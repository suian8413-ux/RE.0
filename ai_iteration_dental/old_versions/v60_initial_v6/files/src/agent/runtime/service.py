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
from src.agent.state_vocab import PLAN_TO_TASK_V4 as _PLAN_TO_TASK


def _current_instance_id() -> str:
    """本进程实例标识；导入失败不影响任务创建（降级为空串）。"""
    try:
        from src.agent.v5.authorization import current_instance_id
        return current_instance_id()
    except Exception:  # noqa: BLE001
        return ""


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
        # 单进程部署：worker_id 用于识别"上一个进程遗留的 RUNNING 任务"
        self.worker_id = f"worker_{uuid.uuid4().hex[:12]}"
        # 阶段提示（RE0-FUSION-DESIGN-001 §2.2，融合缺口 G2）：规划期无
        # 对应事件词（15 词封闭集不动），由 V5 编排在 build_plan 前后写/
        # 清；/api/v5/character 透出给前端表达 PLANNING 态。非授权语义。
        self.phase_hint = ""
        # M4-A4：实例标识随任务落库，启动恢复据此判断票据归属（ADR-004）
        self.instance_id = _current_instance_id()
        # M3-A：只有经服务端票据授权的 task_id 才允许以 confirm=True 执行。
        # 关闭 `start(confirm=True)` HTTP 直驱与内部函数旁路（P0-02）。
        self._authorized_tasks: set[str] = set()
        self._recover_stale()

    def set_phase_hint(self, phase: str) -> None:
        """写入/清除阶段提示（""=清除）。纯展示语义，不影响任务状态机。"""
        self.phase_hint = str(phase or "")

    def _recover_stale(self, minutes: int = 30) -> None:
        """重启恢复：不盲目重跑，先看产物，再标记为 INTERRUPTED 待人工处理。

        - 新任务带 worker_id：worker_id 与当前进程不同 → 上个进程遗留，立即处理；
        - 旧库任务 worker_id 为空：保守处理，仅超过 30 分钟无更新才标记；
        - 只改任务状态与计划记录，不重新执行任何工具。
        """
        cutoff = time.strftime(
            "%Y-%m-%d %H:%M:%S",
            time.localtime(time.time() - minutes * 60))
        for task in self.tasks.list(limit=500):
            if task.get("status") not in ("RUNNING", "CREATED", "PLANNING"):
                continue
            worker = str(task.get("worker_id") or "")
            if worker == self.worker_id:
                continue
            if not worker and str(task.get("updated_at", "")) >= cutoff:
                # 旧库且刚更新：可能是另一个进程仍在执行，本轮不擅自改
                continue
            artifact = self._artifact_state(task)
            if artifact.get("manifest_ok"):
                detail = ("服务重启导致任务中断；检测到完整 manifest 与产物，"
                          "未自动重跑，需人工确认结果是否可用。")
            elif artifact.get("exists"):
                detail = ("服务重启导致任务中断；输出目录存在但产物不完整，"
                          "未自动重跑，需人工处理。")
            else:
                detail = ("服务重启导致任务中断；未检测到输出产物，"
                          "未自动重跑，需人工处理。")
            plan = task.get("plan") or {}
            for step in plan.get("steps", []):
                if step.get("status") == "running":
                    step["status"] = "interrupted"
                    step["error"] = "服务重启中断"
            plan["status"] = "interrupted"
            self.tasks.update(
                task["task_id"], status="INTERRUPTED", plan=plan,
                error=detail + "（" + artifact.get("summary", "") + "）")
            self.tasks.add_event(
                task["task_id"], "task_interrupted", status="INTERRUPTED",
                detail=json.dumps(artifact, ensure_ascii=False))

    def _artifact_state(self, task: dict[str, Any]) -> dict[str, Any]:
        """检查中断任务已有产物，决定"是否有完整结果"，不执行任何工具。"""
        plan = task.get("plan") or {}
        seg = next((step for step in plan.get("steps", [])
                    if step.get("action") == "run_segmentation"), None)
        if not seg:
            return {"exists": False, "manifest_ok": False,
                    "summary": "计划中没有分割步骤"}
        args = seg.get("args") or {}
        result = seg.get("result") or {}
        output_dir = str(args.get("output_dir")
                         or result.get("output_dir") or "")
        state: dict[str, Any] = {
            "output_dir": output_dir, "exists": False, "manifest": False,
            "manifest_ok": False, "stl": 0, "glb": 0, "fdi": 0,
        }
        if not output_dir:
            state["summary"] = "无输出目录，可能尚未开始分割"
            return state
        path = Path(output_dir)
        if not path.is_dir():
            state["summary"] = f"输出目录不存在：{output_dir}"
            return state
        state["exists"] = True
        stls = list(path.glob("tooth_*.stl"))
        glbs = list(path.glob("tooth_*.glb"))
        state["stl"] = len(stls)
        state["glb"] = len(glbs)
        manifest_path = path / "manifest.json"
        if manifest_path.is_file():
            state["manifest"] = True
            try:
                manifest = json.loads(
                    manifest_path.read_text(encoding="utf-8"))
                state["fdi"] = len(manifest.get("fdi_ids") or [])
            except (OSError, ValueError):
                state["fdi"] = 0
        state["manifest_ok"] = bool(
            state["manifest"] and state["stl"] > 0
            and state["stl"] == state["glb"] == state["fdi"])
        state["summary"] = (
            f"输出目录存在；STL={state['stl']} GLB={state['glb']} "
            f"manifest_fdi={state['fdi']}；"
            + ("manifest 与产物一致" if state["manifest_ok"]
               else "manifest 与产物不一致或不完整"))
        return state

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
            plan_version=plan.plan_version, worker_id=self.worker_id,
            issuer_instance_id=self.instance_id)
        # M3-A：客户端/CLI 提供的 confirm 布尔一律忽略（P0-02）。
        # 创建阶段永远同步执行到第一个 SAFE_ACTION 后等待确认，
        # 后台续跑只能由 confirm() 校验服务端票据后触发。
        if confirm:
            self.tasks.add_event(
                task_id, "untrusted_confirm_ignored",
                detail="客户端 confirm 布尔不构成授权，已忽略")
        self._run(task_id, confirm=False)
        return self.payload(task_id)

    def confirm(self, task_id: str, grant_token: str | None = None,
                session_id: str = "") -> dict[str, Any]:
        """确认续跑：必须出示服务端签发并绑定的票据（P0-07）。"""
        task = self._require(task_id)
        if task["status"] != "WAITING_FOR_CONFIRMATION":
            raise ValueError(
                f"任务当前状态为 {task['status']}，不能确认执行")
        if not grant_token:
            raise PermissionError("确认需要服务端签发的票据；裸 task_id 不构成授权")
        from src.agent.v5.authorization import get_authority, session_principal
        plan = task.get("plan") or {}
        grant = get_authority().consume(
            grant_token,
            principal=session_principal(session_id),
            conversation_id=session_id,
            plan_id=str(plan.get("plan_id") or task_id),
            plan_version=plan.get("plan_version") or task.get("plan_version") or 0,
            step_id=str(plan.get("pending_step_id") or task_id),
            tool_id=str(plan.get("kind") or "task"),
            arguments={}, task_id=task_id)
        if grant is None:
            raise PermissionError("确认票据无效、过期、已使用或与任务绑定不匹配")
        self._authorized_tasks.add(task_id)
        self.executor.clear_cancel(task_id)
        self.tasks.update(task_id, status="RUNNING")
        self.tasks.add_event(task_id, "task_confirmed",
                             detail="服务端票据校验通过，进入后台执行")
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
        """执行入口：任何异常都必须落库为 FAILED，绝不让任务假 RUNNING。"""
        try:
            self._run_inner(task_id, confirm)
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            try:
                self.tasks.update(
                    task_id, status="FAILED",
                    error=f"{type(exc).__name__}: {exc}")
                self.tasks.add_event(
                    task_id, "task_failed", status="FAILED", detail=str(exc))
            except Exception:  # noqa: BLE001 — 落库失败只能打印，避免掩盖原异常
                traceback.print_exc()
        finally:
            # 授权标记一次性消费，防止同一任务被重复以 confirm=True 拉起
            self._authorized_tasks.discard(task_id)

    def _run_inner(self, task_id: str, confirm: bool) -> None:
        # M3-A：V4 execute_plan(confirm=True) 是历史执行路径，不经 ToolExecutor。
        # 在此设统一守卫，关闭「内部函数旁路」与「HTTP 直驱」。
        if confirm and task_id not in self._authorized_tasks:
            raise PermissionError(
                f"任务 {task_id} 的 confirm=True 执行未经服务端票据授权，已拒绝")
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
            # 关键：执行中同步计划快照，轮询/重启恢复才能看到 running 步骤
            try:
                self.tasks.update(task_id, plan=plan.to_dict())
            except Exception:  # noqa: BLE001 — 状态落库失败不应中断执行
                pass

        try:
            # 融合统一授权（CORE-CONTRACT-FUSION-001 P4 §7.5）：confirm=True
            # 只说明「任务已凭服务端票据授权」（_run_inner 入口守卫 + 一次性
            # _authorized_tasks）；工具门禁仍只认绑定 (plan, version, step,
            # args) 的一次性票据。恢复执行时就地为每个需确认步骤签发该票据
            # （grant_provider 正是 M4-A 为此预留的接缝）——否则票据在服务层
            # 消费后步骤仍被门禁拒绝，任务弹回 WAITING 形成无限确认循环
            # （融合回归 G-P0-01 实证）。
            from src.agent.v5.authorization import get_authority
            task_grant_ctx = None
            if confirm:
                task_grant_ctx = {
                    "principal": f"task:{task_id}",
                    "conversation_id": f"task:{task_id}",
                }

                def _grant_provider(step, args):
                    try:
                        grant = get_authority().issue(
                            principal=f"task:{task_id}",
                            conversation_id=f"task:{task_id}",
                            plan_id=str(plan.plan_id),
                            plan_version=int(plan.plan_version or 0),
                            step_id=str(step.step_id),
                            tool_id=str(step.action),
                            arguments=dict(args or {}), task_id=task_id)
                        return grant.token
                    except Exception:  # noqa: BLE001 — 账本不可用 fail closed
                        return None
            else:
                _grant_provider = None
            plan = execute_plan(
                plan, self.registry, confirm=confirm, resume=True,
                on_event=_on_event,
                grant_provider=_grant_provider,
                grant_context=task_grant_ctx,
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
            # G-P8-03：任务级确认路径同样要把 collect 登记的产物关联到
            # 任务——chat 路径由 V5Agent._sync_task_artifacts 承担，本路径
            # 直接走 execute_plan，此前零关联（tasks.html 显示「0 件」，
            # 按任务下载入口随之失效）。边表是事实登记，不改变产物本身。
            self._link_plan_artifacts(task_id, plan)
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

    def _link_plan_artifacts(self, task_id: str, plan) -> None:
        """把 collect 真实登记的产物关联到任务（G-P8-03）。

        artifact_id 从产物库按 sample_id 查真实登记行（与
        V5Agent._sync_task_artifacts 同一事实源），不从步骤 summary 拼。
        关联失败不阻断主链路：产物已登记，边可由 reconcile 重建。
        """
        collect = next((s for s in plan.steps
                        if getattr(s, "action", "") == "collect_imaging_result"
                        and getattr(s, "status", "") == "succeeded"), None)
        if collect is None or not task_id:
            return
        result = collect.result if isinstance(collect.result, dict) else {}
        sample_id = str(result.get("sample_id") or "")
        if not sample_id:
            return
        try:
            from src.imaging.artifacts import ArtifactStore
            db = Path(self.root) / "artifacts" / "artifact_registry.sqlite3"
            rows = ArtifactStore(db).records(sample_id)
            ids = [str(r.get("artifact_id")) for r in rows
                   if r.get("artifact_id")]
            if ids:
                self.tasks.link_artifacts(task_id, sample_id, ids,
                                          step_id=collect.step_id)
        except Exception:  # noqa: BLE001 — 边缺失不回滚任务状态
            pass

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
            "artifact_state": (self._artifact_state(task)
                               if task["status"] == "INTERRUPTED" else None),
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
        if status == "INTERRUPTED":
            artifact = payload.get("artifact_state") or {}
            return ("任务因服务重启中断，未自动重跑，需人工复核。"
                    + artifact.get("summary", ""))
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

    # ── V5 包装方法（A1：A1U3_task_service_contract §1.2 实施项）──
    # 职责：为 V5Agent 编排（V5Executor 执行链）提供统一落库入口，
    #       不复制 V4 start/confirm/cancel 编排，不创建第二 TaskStore。

    def create_task(self, plan: TaskPlan, *, conversation_id: str = "",
                    file_id: str = "", sample_id: str = "") -> dict[str, Any]:
        """创建 V5 任务记录（CREATED + task_created 事件），不启动执行。

        ``sample_id`` 是**跨库逻辑引用**（样本在派生库）：这里只记录
        「本任务声称处理的是哪个样本」，不保证该样本已登记——是否真实
        存在由 reconcile 以磁盘为准判定（ADR-003）。
        """
        task_id = f"task_{time.strftime('%Y%m%d_%H%M%S')}_" \
                  f"{uuid.uuid4().hex[:8]}"
        plan.file_id = file_id or plan.file_id
        self.tasks.create(
            task_id=task_id, conversation_id=conversation_id,
            file_id=file_id, goal=plan.goal, kind=plan.kind,
            status="CREATED", plan=plan.to_dict(),
            plan_version=plan.plan_version, worker_id=self.worker_id,
            sample_id=sample_id or "", issuer_instance_id=self.instance_id)
        return self.payload(task_id)

    def record_event(self, task_id: str, event_type: str, *,
                     step_id: str = "", status: str = "",
                     detail: str = "") -> None:
        self.tasks.add_event(task_id, event_type, step_id=step_id,
                             status=status, detail=detail)

    def update_task_plan(self, task_id: str, plan_dict: dict[str, Any], *,
                         status: str | None = None,
                         error: str | None = None) -> None:
        """同步计划快照（可选推进状态）；执行中由 V5 编排调用。"""
        self.tasks.update(task_id, plan=plan_dict, status=status, error=error)

    def set_task_sample(self, task_id: str, sample_id: str) -> None:
        """回写任务对应的样本（分割完成后由编排层调用，M4-A4）。

        与 `update_task_plan` 分开：样本是**执行中才确定**的事实，
        混进 plan 更新会让「计划快照」与「产物归属」两件事互相牵连。
        """
        if not task_id or not sample_id:
            return
        self.tasks.update(task_id, sample_id=sample_id)

    def finish_task(self, task_id: str, status: str,
                    error: str = "", plan_dict: dict[str, Any] | None = None
                    ) -> None:
        """写入终态（COMPLETED/FAILED/CANCELLED/INTERRUPTED）与对应事件。"""
        self.tasks.update(task_id, status=status, error=error,
                          plan=plan_dict)
        event = {"COMPLETED": "task_finished",
                 "FAILED": "task_failed",
                 "CANCELLED": "task_cancelled",
                 "INTERRUPTED": "task_interrupted"}.get(status)
        if event:
            self.tasks.add_event(task_id, event, status=status,
                                 detail=error or "")
