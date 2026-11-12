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

端点（6 个）::

    GET /api/v5/samples/<sample_id>/artifacts     按样本查产物（分页/类型/牙位）
    GET /api/v5/tasks/<task_id>/artifacts         按任务查产物（task_artifacts 关联）
    GET /api/v5/artifacts/<artifact_id>           单产物详情（含文件存在性与 SHA 校验）
    GET /api/v5/artifacts/<artifact_id>/file      受控文件访问（M4-C：视口取 GLB/STL）
    GET /api/v5/samples/<sample_id>/qc            样本 QC 报告（四态不降级）
    GET /api/v5/samples/<sample_id>/viewport-manifest   三维视口 manifest（契约校验）

受控文件访问（计划书 §5.3 硬约束）
---------------------------------
前端**不得**按 manifest 里的路径取文件——那样 manifest 就成了「任意文件读取」
的凭据。视口要的 GLB 走 ``/api/v5/artifacts/<aid>/file``：

    1. 用 artifact_id 反查登记行（不是把 URL 里的路径直接拼到磁盘根上）；
    2. ``safe_join`` 限定在项目根内；
    3. 重算 SHA-256 与登记值比对——磁盘被换掉的文件不发；
    4. 若调用方声明了 ``sample_id`` / ``task_id``，必须与登记记录一致。

第 4 条是**一致性校验，不是访问控制**：本系统暂无身份认证层（G0 §8 已明确
本阶段不建设），所以不能宣称「只有样本主人能看」。它能挡住的是「拿了 A 样本
的产物 id 却挂在 B 样本 / C 任务下请求」这类串台，以及把错配的凭据交给前端。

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
from pathlib import Path
from typing import Any

from flask import Blueprint, jsonify, request

__all__ = ["register_v5_artifacts_blueprint"]

_MAX_LIMIT = 1000
_DEFAULT_LIMIT = 200

# 显式给出 MIME：Windows 的注册表里没有 .glb，`mimetypes.guess_type` 会返回
# None，浏览器拿到 octet-stream 就只能下载不能直接喂 GLTFLoader。
_MIME_BY_FORMAT = {
    "glb": "model/gltf-binary",
    "gltf": "model/gltf+json",
    "stl": "model/stl",
    "obj": "text/plain; charset=utf-8",
    "json": "application/json",
}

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

    # ── 4.5 缺牙分析报告（Phase 7 只读） ──────────────────────────
    @bp.route("/api/v5/samples/<sample_id>/missing")
    def sample_missing(sample_id: str):
        """缺牙分析报告（只读）。

        诚实语义：报告不存在 → 404 not_analyzed（该样本尚未执行缺牙
        分析）；绝不返回编造数据。报告由 missing_tooth_analysis 工具
        （v1 几何证据引擎）落盘 output/<sample>/missing/。
        """
        import json as _json
        try:
            _check_sample_id(sample_id)
        except _BadParam as exc:
            return _err("INVALID_PARAM", str(exc), 400)
        root = Path(_state["root_dir"])
        path = (root / "output" / sample_id / "missing"
                / "missing_analysis.json")
        if not path.is_file():
            return _err("not_analyzed",
                        "该样本尚未执行缺牙分析", 404)
        try:
            report = _json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return _err("report_corrupt", f"缺牙报告解析失败：{exc}", 409)
        return jsonify({"ok": True, "sample_id": sample_id,
                        "report": report})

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

    # ── 6. 受控文件访问（M4-C）─────────────────────────────────────
    @bp.route("/api/v5/artifacts/<artifact_id>/file")
    def artifact_file(artifact_id: str):
        """按 artifact_id 取产物文件字节。这是**唯一**的产物取文件途径。

        定位规则刻意与 ``artifact_detail`` 分开写：详情接口会返回登记记录（含
        ``rel_path``），但取文件不信 URL、只看登记行，两件事不能合并成一个
        「前端拿着路径来要文件」的接口。
        """
        from flask import send_file

        from src.agent.tools.imaging_tools import _sha256
        from src.imaging.paths import IsolationError, safe_join

        if not artifact_id or len(artifact_id) > 128:
            return _err("INVALID_PARAM", "artifact_id 长度非法", 400)

        row = _toolbox().store.get_artifact(artifact_id)
        if row is None:
            return _err("artifact_not_found",
                        f"未登记的 artifact_id：{artifact_id}", 404)

        owner_sample = str(row.get("sample_id") or "")
        want_sample = request.args.get("sample_id")
        if want_sample and want_sample != owner_sample:
            return _err(
                "artifact_sample_mismatch",
                f"artifact {artifact_id} 属于样本 {owner_sample}，"
                f"请求声明的样本是 {want_sample}", 403)

        want_task = request.args.get("task_id")
        if want_task:
            try:
                edges = _task_store().artifacts_of_task(want_task)
            except Exception as exc:  # noqa: BLE001
                return _err("TASK_STORE_UNAVAILABLE",
                            f"读取任务产物关联失败：{exc}", 503)
            linked = {str(e.get("artifact_id") or "") for e in edges}
            if artifact_id not in linked:
                return _err(
                    "artifact_task_mismatch",
                    f"artifact {artifact_id} 未关联到任务 {want_task}"
                    f"（该任务已登记 {len(linked)} 件产物）", 403)

        rel = str(row.get("rel_path") or "")
        try:
            path = safe_join(_state["root_dir"], rel)
        except IsolationError as exc:
            # rel_path 来自登记库，合法写入不会越界；越界说明数据被污染，
            # 这不是用户传了坏参数，所以是 409 而非 400。
            return _err("artifact_record_invalid",
                        f"artifact {artifact_id} 的登记路径非法（数据不一致）：{rel}",
                        409)
        if not path.is_file():
            return _err("artifact_file_missing",
                        f"artifact {artifact_id} 登记的文件不存在：{rel}", 409)
        actual = _sha256(path)
        if actual != str(row.get("sha256")):
            return _err("artifact_integrity_mismatch",
                        f"artifact {artifact_id} 的 SHA-256 与登记值不一致，"
                        "文件可能在登记之后被改动", 409)

        as_download = (request.args.get("download") or "").lower() in (
            "1", "true", "yes")
        response = send_file(
            path,
            mimetype=_MIME_BY_FORMAT.get(
                str(row.get("format") or "").lower(),
                "application/octet-stream"),
            as_attachment=as_download,
            download_name=Path(rel).name,
            conditional=True,   # 支持 Range：大 STL 可以边下边渲染
            etag=actual,        # ETag 用内容哈希，文件名/时间变了也不会误判未改
        )
        # 把「这就是你要的那件产物」写回响应头：前端与排障都能对上账，
        # 不需要再猜 URL 对应哪个文件。
        response.headers["X-Artifact-Id"] = artifact_id
        response.headers["X-Artifact-Sha256"] = actual
        response.headers["Cache-Control"] = "private, no-cache"
        return response

    app.register_blueprint(bp)
