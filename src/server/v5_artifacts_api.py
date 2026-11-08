# -*- coding: utf-8 -*-
"""V5 产物查询 API Blueprint（M4-B）。

定位（计划书 §4.1）：只为**第一条真实医学影像闭环**提供必要的产物查询，
不建设通用 BI 系统。因此本模块刻意做窄：

  - 不新建数据模型、不新建库、不引入 ORM（§4.3）；
  - 业务规则全部复用 ``ImagingToolbox``——HTTP 层只做参数解析与
    envelope 包装。理由：如果接口另写一套判断，「Agent 说 A、接口说 B」
    是迟早的事，而产物/QC 的结论必须是同一个；
  - 分页与过滤在 SQL 层完成（``ArtifactStore.query_artifacts``），
    不把全表拉到内存再切片。

**只读**：本模块不写任何表。HTTP 方法只允许 GET。

端点（5 个，对应计划书 §4.2 的 1/2/3/4/5/6/7/8）::

    GET /api/v5/samples/<sample_id>/artifacts     按样本查产物（分页/类型/牙位）
    GET /api/v5/tasks/<task_id>/artifacts         按任务查产物（task_artifacts 关联）
    GET /api/v5/artifacts/<artifact_id>           单产物详情（含文件存在性与 SHA 校验）
    GET /api/v5/samples/<sample_id>/qc            样本 QC 报告（四态不降级）
    GET /api/v5/samples/<sample_id>/viewport-manifest   三维视口 manifest（契约校验）

索引同步状态（ADR-002 / D-4 的附加要求）
--------------------------------------
``samples`` 是派生索引，可能落后于磁盘。查询响应里的 ``index_state`` 取值：

    synced      索引与磁盘一致，产物清单可当作完整
    incomplete  有 manifest 但产物不全 / 索引未完成，**不得当作完整样本**
    failed      manifest 声明失败
    unindexed   样本从未建索引——此时 ``artifacts`` 为空**不代表没有产物**，
                只代表还没扫。调用方必须区别对待这两种情况。

少了这个字段，前端会把「还没扫完」显示成「没有结果」，这正是 D-4 要防的。
"""
from __future__ import annotations

import threading
from typing import Any

from flask import Blueprint, jsonify, request

__all__ = ["register_v5_artifacts_blueprint"]

_MAX_LIMIT = 1000
_DEFAULT_LIMIT = 200

# 模块级单例：ArtifactStore 构造会跑一次迁移（幂等但非零成本），
# 每个请求都新建会白白重复；用锁保护首次构造。
_state: dict[str, Any] = {}
_lock = threading.Lock()


def _err(code: str, message: str, http: int, detail: dict | None = None):
    """与 v5_agent_api 保持同一 envelope（前端只认这一种错误形状）。"""
    return jsonify({"ok": False, "error_code": code,
                    "error_message": message, "detail": detail or {}}), http


class _BadParam(ValueError):
    pass


def _int_arg(name: str, default: int, low: int, high: int) -> int:
    raw = request.args.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise _BadParam(f"{name} 必须是整数：{raw!r}") from exc
    if value < low or value > high:
        raise _BadParam(f"{name} 必须在 [{low}, {high}] 之间，收到 {value}")
    return value


def _toolbox():
    """懒构造 ImagingToolbox（业务规则唯一来源）。"""
    toolbox = _state.get("toolbox")
    if toolbox is not None:
        return toolbox
    with _lock:
        if _state.get("toolbox") is None:
            from src.agent.tools.imaging_tools import ImagingToolbox
            _state["toolbox"] = ImagingToolbox(
                _state["root_dir"], db_path=_state.get("db_path"),
                sample_kind=_state.get("sample_kind") or "uploaded")
    return _state["toolbox"]


def _task_store():
    """事实库 TaskStore：优先复用 TaskService 的实例，避免重复迁移。"""
    store = _state.get("task_store")
    if store is not None:
        return store
    with _lock:
        if _state.get("task_store") is None:
            provider = _state.get("task_service_provider")
            candidate = None
            if provider is not None:
                try:
                    candidate = getattr(provider(), "tasks", None)
                except Exception:  # noqa: BLE001
                    candidate = None
            if candidate is None:
                from src.agent.context.store import TaskStore
                candidate = TaskStore(_state["root_dir"])
            _state["task_store"] = candidate
    return _state["task_store"]


def _check_sample_id(sample_id: str) -> str:
    """与 ImagingToolbox 同一口径，不另立更宽松的规则。"""
    from src.agent.tools.imaging_tools import _SAMPLE_ID_RE
    if not _SAMPLE_ID_RE.match(sample_id or "") or sample_id in (".", ".."):
        raise _BadParam(
            f"非法 sample_id：{sample_id!r}；只允许字母数字 . _ -")
    return sample_id


def _index_state(sample_id: str) -> tuple[str, dict | None]:
    """返回 (index_state, sample_record)。

    ``samples`` 表不存在该样本 → ``unindexed``。这**不是错误**：
    磁盘上可能刚产出、还没来得及扫。调用方据此决定「没有」还是「还没扫」。
    """
    try:
        record = _toolbox().store.get_sample(sample_id)
    except Exception:  # noqa: BLE001
        return "unindexed", None
    if not record:
        return "unindexed", None
    status = str(record.get("status") or "")
    if status in ("registered", "incomplete", "failed"):
        return ("synced" if status == "registered" else status), record
    return "incomplete", record


def register_v5_artifacts_blueprint(app, *, root_dir: str,
                                    db_path: str | None = None,
                                    sample_kind: str | None = None,
                                    task_service_provider=None) -> None:
    """注册产物查询蓝图。由 ``v5_agent_api.register_v5_blueprint`` 调用。"""
    _state["root_dir"] = root_dir
    _state["db_path"] = db_path
    _state["sample_kind"] = sample_kind
    _state["task_service_provider"] = task_service_provider
    _state["toolbox"] = None
    _state["task_store"] = None

    bp = Blueprint("v5_artifacts", __name__)

    # ── 1. 按样本查产物 ────────────────────────────────────────────
    @bp.route("/api/v5/samples/<sample_id>/artifacts")
    def sample_artifacts(sample_id: str):
        try:
            _check_sample_id(sample_id)
            limit = _int_arg("limit", _DEFAULT_LIMIT, 1, _MAX_LIMIT)
            offset = _int_arg("offset", 0, 0, 10 ** 9)
            fdi_raw = request.args.get("fdi_id")
            fdi_id = None if fdi_raw in (None, "") else int(fdi_raw)
        except _BadParam as exc:
            return _err("INVALID_PARAM", str(exc), 400)
        except (TypeError, ValueError):
            return _err("INVALID_PARAM", "fdi_id 必须是整数", 400)

        from src.agent.tools.imaging_tools import ListArtifactsArgs
        from src.agent.tools.protocol import ToolExecutionError

        try:
            payload = _toolbox()._list_artifacts(ListArtifactsArgs(
                sample_id=sample_id, kind=(request.args.get("kind") or None),
                fdi_id=fdi_id, limit=limit, offset=offset))
        except ToolExecutionError as exc:
            return _err(exc.code, exc.message, 400)

        state, record = _index_state(sample_id)
        return jsonify({
            "ok": True,
            "sample_id": sample_id,
            "index_state": state,
            "index_note": {
                "synced": "索引与磁盘一致，产物清单可当作完整",
                "incomplete": "索引不完整：此处不是全部产物",
                "failed": "manifest 声明失败：产物不可信",
                "unindexed": "该样本尚未建索引：列表为空≠没有产物",
            }[state],
            "sample": record,
            **payload,
        })

    # ── 2. 按任务查产物 ────────────────────────────────────────────
    @bp.route("/api/v5/tasks/<task_id>/artifacts")
    def task_artifacts(task_id: str):
        try:
            limit = _int_arg("limit", _DEFAULT_LIMIT, 1, _MAX_LIMIT)
            offset = _int_arg("offset", 0, 0, 10 ** 9)
        except _BadParam as exc:
            return _err("INVALID_PARAM", str(exc), 400)

        try:
            edges = _task_store().artifacts_of_task(task_id)
        except Exception as exc:  # noqa: BLE001
            return _err("TASK_STORE_UNAVAILABLE", f"读取任务产物关联失败：{exc}",
                        503)

        total = len(edges)
        page = edges[offset:offset + limit]
        rows: list[dict] = []
        missing: list[str] = []
        store = _toolbox().store
        for edge in page:
            artifact_id = str(edge.get("artifact_id") or "")
            found = next(
                (r for r in store.records(str(edge.get("sample_id") or "") or None)
                 if str(r.get("artifact_id")) == artifact_id), None)
            if found is None:
                # 关联边存在但登记行缺失 = 派生库落后于事实库，
                # 如实报告而不是假装这个产物不存在。
                missing.append(artifact_id)
                continue
            rows.append(found)
        return jsonify({
            "ok": True,
            "task_id": task_id,
            "count": len(rows),
            "total": total,
            "limit": limit,
            "offset": offset,
            "has_more": offset + len(page) < total,
            "artifacts": rows,
            "unregistered_artifact_ids": missing,
            "note": ("unregistered_artifact_ids 非空表示任务记录引用了尚未登记的产物；"
                     "执行 reconcile 可修复。这类 id 不应被当作「没有产物」。"
                     if missing else None),
        })

    # ── 3. 单产物详情 ──────────────────────────────────────────────
    @bp.route("/api/v5/artifacts/<artifact_id>")
    def artifact_detail(artifact_id: str):
        from src.agent.tools.imaging_tools import GetArtifactArgs
        from src.agent.tools.protocol import ToolExecutionError

        try:
            # artifact_id 只做长度与基础字符校验，具体存在性由工具层判定
            if not artifact_id or len(artifact_id) > 128:
                raise _BadParam("artifact_id 长度非法")
            payload = _toolbox()._get_artifact(
                GetArtifactArgs(artifact_id=artifact_id))
        except _BadParam as exc:
            return _err("INVALID_PARAM", str(exc), 400)
        except ToolExecutionError as exc:
            # 「登记了但文件不在」「SHA 不符」是数据不一致，不是 404：
            # 用 409 让调用方区分「没有这个产物」与「有这个产物但坏了」。
            status = 404 if exc.code in ("artifact_not_found",) else 409
            return _err(exc.code, exc.message, status)
        return jsonify({"ok": True, **payload})

    # ── 4. 样本 QC ─────────────────────────────────────────────────
    @bp.route("/api/v5/samples/<sample_id>/qc")
    def sample_qc(sample_id: str):
        from src.agent.tools.imaging_tools import GetQcReportArgs
        from src.agent.tools.protocol import ToolExecutionError

        try:
            _check_sample_id(sample_id)
            payload = _toolbox()._get_qc_report(GetQcReportArgs(
                sample_id=sample_id,
                overall=(request.args.get("overall") or None)))
        except _BadParam as exc:
            return _err("INVALID_PARAM", str(exc), 400)
        except ToolExecutionError as exc:
            return _err(exc.code, exc.message, 400)
        state, _record = _index_state(sample_id)
        return jsonify({"ok": True, "index_state": state, **payload})

    # ── 5. 视口 manifest ──────────────────────────────────────────
    @bp.route("/api/v5/samples/<sample_id>/viewport-manifest")
    def sample_viewport_manifest(sample_id: str):
        from src.agent.tools.imaging_tools import GetViewportManifestArgs
        from src.agent.tools.protocol import ToolExecutionError

        try:
            _check_sample_id(sample_id)
            payload = _toolbox()._get_viewport_manifest(
                GetViewportManifestArgs(sample_id=sample_id))
        except _BadParam as exc:
            return _err("INVALID_PARAM", str(exc), 400)
        except ToolExecutionError as exc:
            status = 404 if exc.code == "not_found" else 409
            return _err(exc.code, exc.message, status)
        state, _record = _index_state(sample_id)
        return jsonify({"ok": True, "index_state": state, **payload})

    app.register_blueprint(bp)
