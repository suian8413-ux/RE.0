# -*- coding: utf-8 -*-
"""Missing Tooth Analysis API 蓝图（计划书 §9 后端集成）。

设计要点：
  - 缺牙分析是真实 TaskService 任务：task_id 真实、状态后端维护、
    事件入 task_events（Character/工作台自动可见）；
  - 分析读分割产物**只读**（E1 证据），产物写独立命名空间
    output/<sample>/missing/<task_id>/（不污染分割产物，D8）；
  - 失败如实落 FAILED + 真实 error（RE0-MODEL-PRIORITY-001 §二）；
  - 人工标注走 AnnotationStore（人工确认不可被自动分析覆盖）。

注册：app.py 组合根 `register_missing_blueprint(app, task_service_provider)`。
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from flask import Blueprint, jsonify, request

from src.missing.annotations import (
    _STATE_VALUES,
    AnnotationRecord,
    AnnotationStore,
)
from src.missing.pipeline import (
    AnalysisInput,
    load_tooth_centroids,
    run_analysis,
    save_report,
)
from src.utils.paths import effective_data_root

__all__ = ["register_missing_blueprint"]

_MISSING_STATE: dict = {}  # 单例容器：task_service_provider
_ANALYSIS_GUARD = threading.Lock()
_RUNNING_ANALYSES: set[str] = set()


def _get_service():
    provider = _MISSING_STATE.get("task_service_provider")
    if provider is None:
        raise RuntimeError("missing_api 未注入 task_service_provider")
    return provider()


def _resolve_product_dir(sample_id: str) -> Path:
    """样例产物目录：<data_root>/output/<sample_id>（只读）。"""
    root = _MISSING_STATE.get("root_dir") or os.getcwd()
    p = Path(effective_data_root(root)) / "output" / sample_id
    if not p.is_dir():
        raise FileNotFoundError(f"样例产物目录不存在：{p}")
    return p


def register_missing_blueprint(app, task_service_provider=None,
                               root_dir: str | None = None) -> None:
    _MISSING_STATE["task_service_provider"] = task_service_provider
    _MISSING_STATE["root_dir"] = root_dir or os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))))

    bp = Blueprint("missing_api", __name__)

    @bp.route("/api/missing/analyze", methods=["POST"])
    def missing_analyze():
        data = request.get_json(silent=True) or {}
        sample_id = str(data.get("sample_id") or "").strip()
        if not sample_id or "/" in sample_id or "\\" in sample_id:
            return jsonify({"ok": False,
                            "error": "sample_id 不能为空且不得含路径分隔符"}), 400
        try:
            product_dir = _resolve_product_dir(sample_id)
        except FileNotFoundError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 404

        service = _get_service()
        from src.agent.planner import TaskPlan
        plan = TaskPlan(plan_id=f"mplan_{sample_id}",
                        goal=f"缺牙分析：{sample_id}",
                        kind="missing_analysis")
        payload = service.create_task(plan)
        task_id = payload["task_id"]
        service.record_event(task_id, "task_started")

        try:
            centroids = load_tooth_centroids(product_dir)
            report = run_analysis(AnalysisInput(
                sample_id=sample_id, jaw=str(data.get("jaw") or "lower"),
                tooth_centroids=centroids, product_dir=str(product_dir),
                product_manifest_sha=_manifest_model_sha(product_dir),
                raw_mesh_path=_manifest_raw_mesh(product_dir)))
            out_dir = product_dir / "missing" / task_id
            report_path = save_report(report, out_dir)
            # 同步刷新样例级标准报告：供既有只读端点 /api/v5/samples/<id>/missing
            # 与缺牙工作台读取最新结论（task 目录保留为版本历史，不覆盖删除）
            try:
                save_report(report, product_dir / "missing")
            except OSError:
                pass
            # 标注是**样例级**演化事实（§7.1）：跨分析任务共享同一
            # annotations/，人工确认才能对后续 auto 分析生效
            store = AnnotationStore(root=product_dir / "missing" / "annotations")
            store.write([AnnotationRecord(
                fdi=f["fdi"], state=f["state"], source="auto",
                updated_at=report.get("generated_at") or "", note=f["rationale"])
                for f in report["findings"]], source="auto")
            service.record_event(task_id, "step_succeeded", step_id="analysis",
                                 detail=f"{len(report['findings'])} 牙位")
            # 自动归档进现有结果包（幂等；失败不吞掉分析结论，仅记录事件，
            # 下一次登记调用按磁盘事实源恢复登记——见 dental_artifacts.py）
            try:
                from src.server.dental_artifacts import register_dental_artifacts
                reg = register_dental_artifacts(sample_id, _MISSING_STATE.get("root_dir"))
                service.record_event(task_id, "step_succeeded", step_id="result_package",
                                     detail=f"结果包登记 {reg['registered']} 件产物")
            except Exception as exc:  # noqa: BLE001 — 登记失败不影响业务成功
                service.record_event(task_id, "step_failed", step_id="result_package",
                                     detail=f"结果包登记失败（文件已落盘，可重试恢复）：{exc}")
            service.finish_task(task_id, "COMPLETED", plan_dict=plan.to_dict())
            return jsonify({"ok": True, "task_id": task_id,
                            "report_path": str(report_path),
                            "summary": report["summary"],
                            "findings": report["findings"]})
        except Exception as exc:  # noqa: BLE001 — 失败如实落库（不伪造成功）
            service.finish_task(task_id, "FAILED", error=f"{type(exc).__name__}: {exc}")
            return jsonify({"ok": False, "task_id": task_id,
                            "error": f"{type(exc).__name__}: {exc}"}), 500

    def _run_async_analysis(task_id: str, sample_id: str, jaw: str,
                            product_dir: Path, plan_dict: dict) -> None:
        """后台线程：真实阶段事件 → 批量分析 → 落盘 → 终态。

        算法仍是一次性返回；事件只来自 pipeline 中**真实存在的阶段边界**。
        """
        service = None
        try:
            service = _get_service()
            service.update_task_plan(task_id, plan_dict, status="RUNNING")
            service.record_event(task_id, "step_started", step_id="load_inputs",
                                 detail="读取分割质心与 manifest（只读）")
            centroids = load_tooth_centroids(product_dir)
            service.record_event(task_id, "step_succeeded", step_id="load_inputs",
                                 detail=f"读取到 {len(centroids)} 个分割牙位质心")

            def emit(event_type: str, step_id: str, detail: str) -> None:
                service.record_event(task_id, event_type,
                                     step_id=step_id, detail=detail)

            report = run_analysis(AnalysisInput(
                sample_id=sample_id, jaw=jaw, tooth_centroids=centroids,
                product_dir=str(product_dir),
                product_manifest_sha=_manifest_model_sha(product_dir),
                raw_mesh_path=_manifest_raw_mesh(product_dir)), emit=emit)
            out_dir = product_dir / "missing" / task_id
            save_report(report, out_dir)
            try:
                save_report(report, product_dir / "missing")
            except OSError:
                pass
            store = AnnotationStore(root=product_dir / "missing" / "annotations")
            store.write([AnnotationRecord(
                fdi=f["fdi"], state=f["state"], source="auto",
                updated_at=report.get("generated_at") or "", note=f["rationale"])
                for f in report["findings"]], source="auto")
            service.record_event(task_id, "step_succeeded", step_id="analysis",
                                 detail=f"{len(report['findings'])} 牙位")
            try:
                from src.server.dental_artifacts import register_dental_artifacts
                reg = register_dental_artifacts(sample_id, _MISSING_STATE.get("root_dir"))
                service.record_event(task_id, "step_succeeded", step_id="result_package",
                                     detail=f"结果包登记 {reg['registered']} 件产物")
            except Exception as exc:  # noqa: BLE001 — 登记失败不吞掉分析结论
                service.record_event(task_id, "step_failed", step_id="result_package",
                                     detail=f"结果包登记失败（文件已落盘，可重试恢复）：{exc}")
            service.finish_task(task_id, "COMPLETED", plan_dict=plan_dict)
        except Exception as exc:  # noqa: BLE001 — 失败如实落库
            error = f"{type(exc).__name__}: {exc}"
            if service is not None:
                service.finish_task(task_id, "FAILED", error=error,
                                    plan_dict=plan_dict)
        finally:
            with _ANALYSIS_GUARD:
                _RUNNING_ANALYSES.discard(sample_id)

    @bp.route("/api/missing/analyze-async", methods=["POST"])
    def missing_analyze_async():
        """异步分析：立即返回真实 task_id，前端通过 SSE/任务详情接收阶段事件。"""
        data = request.get_json(silent=True) or {}
        sample_id = str(data.get("sample_id") or "").strip()
        if not sample_id or "/" in sample_id or "\\" in sample_id:
            return jsonify({"ok": False,
                            "error": "sample_id 不能为空且不得含路径分隔符"}), 400
        try:
            product_dir = _resolve_product_dir(sample_id)
        except FileNotFoundError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 404
        with _ANALYSIS_GUARD:
            if sample_id in _RUNNING_ANALYSES:
                return jsonify({"ok": False,
                                "error": f"病例 {sample_id} 已有分析任务运行中"}), 409
            _RUNNING_ANALYSES.add(sample_id)
        try:
            service = _get_service()
            from src.agent.planner import TaskPlan
            plan = TaskPlan(plan_id=f"mplan_{sample_id}",
                            goal=f"缺牙分析：{sample_id}",
                            kind="missing_analysis")
            payload = service.create_task(plan, sample_id=sample_id)
            task_id = payload["task_id"]
            plan_dict = plan.to_dict()
            service.update_task_plan(task_id, plan_dict, status="RUNNING")
            service.record_event(task_id, "task_started", status="RUNNING",
                                 detail="分析任务已提交")
            thread = threading.Thread(
                target=_run_async_analysis,
                args=(task_id, sample_id, str(data.get("jaw") or "lower"),
                      product_dir, plan_dict),
                name=f"missing-analysis-{task_id}", daemon=True)
            thread.start()
            return jsonify({"ok": True, "task_id": task_id, "status": "RUNNING",
                            "mode": "async", "sample_id": sample_id,
                            "events_url": f"/api/tasks/{task_id}/events"}), 202
        except Exception as exc:  # noqa: BLE001 — 创建失败如实返回并释放占用
            with _ANALYSIS_GUARD:
                _RUNNING_ANALYSES.discard(sample_id)
            return jsonify({"ok": False,
                            "error": f"{type(exc).__name__}: {exc}"}), 500

    @bp.route("/api/missing/tasks/<task_id>", methods=["GET"])
    def missing_task_detail(task_id: str):
        service = _get_service()
        try:
            payload = service.payload(task_id)
        except Exception as exc:  # noqa: BLE001
            return jsonify({"ok": False, "error": f"{type(exc).__name__}"}), 404
        report = _load_report(service, task_id)
        return jsonify({"ok": True, "task": {"task_id": task_id,
                                             "status": payload.get("status")},
                        "report": report})

    @bp.route("/api/missing/tasks/<task_id>/annotations", methods=["GET"])
    def missing_annotations(task_id: str):
        store = _annotation_store(task_id)
        if store is None:
            return jsonify({"ok": False, "error": "标注目录不存在"}), 404
        records = store.load()
        return jsonify({"ok": True,
                        "version": store.latest_version(),
                        "records": {str(k): v.to_dict()
                                    for k, v in sorted(records.items())}})

    @bp.route("/api/missing/tasks/<task_id>/annotations", methods=["POST"])
    def missing_annotate(task_id: str):
        data = request.get_json(silent=True) or {}
        try:
            fdi = int(data.get("fdi"))
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "fdi 非法"}), 400
        # 恒牙牙位合法性（P4 对抗审计补充）：象限 1-4 × 牙位 1-8 → 11..48
        if not (11 <= fdi <= 48 and 1 <= fdi % 10 <= 8):
            return jsonify({"ok": False,
                            "error": f"非法 FDI 牙位：{fdi}（应为 11-48，个位 1-8）"}), 400
        state = str(data.get("state") or "")
        if state not in _STATE_VALUES:
            return jsonify({"ok": False,
                            "error": f"state 必须为七态之一：{sorted(_STATE_VALUES)}"}), 400
        store = _annotation_store(task_id)
        if store is None:
            return jsonify({"ok": False, "error": "标注目录不存在"}), 404
        version = store.human_confirm(fdi, state,
                                      note=str(data.get("note") or ""))
        return jsonify({"ok": True, "version": version})

    @bp.route("/api/missing/samples/<sample_id>/annotations", methods=["POST"])
    def missing_sample_annotate(sample_id: str):
        """样例级人工复核写入（历史结果复核无需发起新分析任务）。

        task_id 只标识一次分析；标注是样例级演化事实，写入必须落在
        output/<sample_id>/missing/annotations，避免复制病例/历史结果
        通过旧 task_id 写到别的样例目录。
        """
        if not sample_id or "/" in sample_id or "\\" in sample_id:
            return jsonify({"ok": False, "error": "sample_id 非法"}), 400
        data = request.get_json(silent=True) or {}
        try:
            fdi = int(data.get("fdi"))
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "fdi 非法"}), 400
        if not (11 <= fdi <= 48 and 1 <= fdi % 10 <= 8):
            return jsonify({"ok": False,
                            "error": f"非法 FDI 牙位：{fdi}（应为 11-48，个位 1-8）"}), 400
        state = str(data.get("state") or "")
        if state not in _STATE_VALUES:
            return jsonify({"ok": False,
                            "error": f"state 必须为七态之一：{sorted(_STATE_VALUES)}"}), 400
        try:
            product_dir = _resolve_product_dir(sample_id)
        except FileNotFoundError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 404
        ann_dir = product_dir / "missing" / "annotations"
        if not ann_dir.is_dir():
            return jsonify({"ok": False, "error": "该病例尚无缺牙标注目录——请先执行分析"}), 404
        store = AnnotationStore(root=ann_dir)
        version = store.human_confirm(fdi, state,
                                      note=str(data.get("note") or ""))
        try:
            from src.server.dental_artifacts import register_dental_artifacts
            register_dental_artifacts(sample_id, _MISSING_STATE.get("root_dir"))
        except Exception:  # noqa: BLE001 — 文件是事实源，登记失败不回滚复核
            pass
        return jsonify({"ok": True, "version": version, "sample_id": sample_id})

    @bp.route("/api/missing/samples/<sample_id>/annotation-history", methods=["GET"])
    def missing_annotation_history(sample_id: str):
        """标注版本链全文（P6 可视化：单牙历史修改记录的事实源）。

        只读取磁盘上真实存在的 annotations_v<n>.json；不补齐、不推算、
        不把 AI 原始判断冒充人工复核。按牙位展开 timeline 供前端详情展示。
        """
        if not sample_id or "/" in sample_id or "\\" in sample_id:
            return jsonify({"ok": False, "error": "sample_id 非法"}), 400
        try:
            product_dir = _resolve_product_dir(sample_id)
        except FileNotFoundError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 404
        ann_dir = product_dir / "missing" / "annotations"
        history: list[dict] = []
        if ann_dir.is_dir():
            paths = [p for p in ann_dir.glob("annotations_v*.json")
                     if p.stem.split("v")[-1].isdigit()]
            for path in sorted(paths, key=lambda p: int(p.stem.split("v")[-1])):
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError) as exc:
                    return jsonify({"ok": False,
                                    "error": f"标注版本文件损坏：{path.name}：{exc}"}), 500
                history.append({
                    "version": int(path.stem.split("v")[-1]),
                    "written_at": data.get("written_at") or "",
                    "written_by": data.get("written_by") or "",
                    "records": {str(k): v for k, v in
                                sorted((data.get("records") or {}).items(),
                                       key=lambda kv: int(kv[0]))},
                })
        timeline: dict[str, list[dict]] = {}
        for snap in history:
            for fdi, rec in snap["records"].items():
                timeline.setdefault(fdi, []).append({
                    "version": snap["version"],
                    "state": rec.get("state"),
                    "source": rec.get("source"),
                    "updated_at": rec.get("updated_at") or "",
                    "note": rec.get("note") or "",
                    "supersede": rec.get("supersede"),
                    "written_at": snap["written_at"],
                    "written_by": snap["written_by"],
                })
        return jsonify({"ok": True,
                        "version": history[-1]["version"] if history else 0,
                        "task_id": _latest_task_id(product_dir),
                        "history": history,
                        "timeline": timeline})

    @bp.route("/api/missing/samples/<sample_id>/annotations", methods=["GET"])
    def missing_sample_annotations(sample_id: str):
        """样例级标注读取（标注目录在但可空 → 空版本 0，不 404）。

        工作台按 sample_id 展示人工复核状态时使用；写入仍走任务端点
        （人工确认记录进版本链）。
        """
        if (not sample_id or "/" in sample_id or "\\" in sample_id):
            return jsonify({"ok": False, "error": "sample_id 非法"}), 400
        try:
            product_dir = _resolve_product_dir(sample_id)
        except FileNotFoundError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 404
        ann_dir = product_dir / "missing" / "annotations"
        if not ann_dir.is_dir():
            return jsonify({"ok": True, "version": 0, "records": {}})
        store = AnnotationStore(root=ann_dir)
        records = store.load()
        # 恢复登记（幂等）：标注版本文件已在磁盘但登记行缺失时补齐（P3 §5.5）
        try:
            from src.server.dental_artifacts import register_dental_artifacts
            register_dental_artifacts(sample_id, _MISSING_STATE.get("root_dir"))
        except Exception:  # noqa: BLE001 — 索引同步失败不影响读取
            pass
        return jsonify({"ok": True,
                        "version": store.latest_version(),
                        "task_id": _latest_task_id(product_dir),
                        "records": {str(k): v.to_dict()
                                    for k, v in sorted(records.items())}})

    app.register_blueprint(bp)


def _latest_task_id(product_dir: Path) -> str | None:
    """样例级最新分析任务 ID（历史结果复核需要真实 task_id，不能重新分析顶替）。"""
    missing_dir = product_dir / "missing"
    if not missing_dir.is_dir():
        return None
    tasks = [p for p in missing_dir.iterdir()
             if p.is_dir() and p.name.startswith("task_")
             and (p / "missing_analysis.json").is_file()]
    if not tasks:
        return None
    return max(tasks, key=lambda p: p.stat().st_mtime).name


def _manifest_model_sha(product_dir: Path) -> str | None:
    try:
        manifest = json.loads((product_dir / "manifest.json")
                              .read_text(encoding="utf-8"))
        return (manifest.get("model") or {}).get("sha256")
    except (OSError, json.JSONDecodeError):
        return None


def _manifest_raw_mesh(product_dir: Path) -> str | None:
    """从 manifest.input.path 读原始上传网格（骨证据 E2 测量对象，只读）。"""
    try:
        manifest = json.loads((product_dir / "manifest.json")
                              .read_text(encoding="utf-8"))
        path = (manifest.get("input") or {}).get("path") or ""
        return path or None
    except (OSError, json.JSONDecodeError):
        return None


def _analysis_dir(service, task_id: str) -> Path | None:
    """由任务 plan/goal 反查产物目录（missing/<task_id> 所在样例目录）。"""
    try:
        payload = service.payload(task_id)
    except Exception:  # noqa: BLE001
        return None
    goal = str((payload or {}).get("goal") or "")
    if "：" not in goal:
        return None
    sample_id = goal.split("：", 1)[1].strip()
    root = _MISSING_STATE.get("root_dir") or os.getcwd()
    p = Path(effective_data_root(root)) / "output" / sample_id / "missing" / task_id
    return p if p.is_dir() else None


def _load_report(service, task_id: str) -> dict | None:
    d = _analysis_dir(service, task_id)
    if not d:
        return None
    f = d / "missing_analysis.json"
    if not f.exists():
        return None
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _annotation_store(task_id: str) -> AnnotationStore | None:
    service = _get_service()
    d = _analysis_dir(service, task_id)
    if not d:
        return None
    # 样例级标注目录：<sample>/missing/annotations
    sample_missing = d.parent
    if not (sample_missing / "annotations").is_dir():
        return None
    return AnnotationStore(root=sample_missing / "annotations")
