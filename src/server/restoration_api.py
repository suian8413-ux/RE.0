# -*- coding: utf-8 -*-
"""Restoration API 蓝图（RE0-DENTAL-FILLING-001 §6 后端集成）。

设计要点：
  - 修复记录是**样例级**演化事实：output/<sample>/restoration/records_v<n>.json
    版本链；医生（human）写入不可被自动/上游覆盖（store 层保护）；
  - 口腔现状/需求/方案三类读端点 + 记录写端点 + 方案生成端点；
  - CONFIRMED_NEED/TREATED 只接受 human（医生确认）——store/record 双层校验；
  - 失败如实返回真实错误，不伪造成功。

注册：app.py 组合根 `register_restoration_blueprint(app)`。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from flask import Blueprint, jsonify, request

from src.restoration.plan import build_plan, build_restoration_report, save_json
from src.restoration.states import (
    HUMAN_WRITABLE_NEEDS,
    HUMAN_WRITABLE_TYPES,
    NeedStatus,
    RestorationEvidence,
    RestorationRecord,
    RestorationType,
)
from src.restoration.store import RestorationStore
from src.utils.paths import effective_data_root

__all__ = ["register_restoration_blueprint"]

_STATE: dict = {}


def _resolve_sample_dir(sample_id: str) -> Path:
    root = _STATE.get("root_dir") or os.getcwd()
    p = Path(effective_data_root(root)) / "output" / sample_id
    if not p.is_dir():
        raise FileNotFoundError(f"样例产物目录不存在：{p}")
    return p


def _store_for(sample_id: str) -> RestorationStore:
    return RestorationStore(_resolve_sample_dir(sample_id) / "restoration")


def _records_payload(store: RestorationStore) -> dict:
    records = store.load()
    return {
        "version": store.latest_version(),
        "records": {str(k): v.to_dict() for k, v in sorted(records.items())},
    }


def register_restoration_blueprint(app, root_dir: str | None = None) -> None:
    _STATE["root_dir"] = root_dir or os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))))

    bp = Blueprint("restoration_api", __name__)

    # ── 读：口腔现状（含能力状态声明） ──────────────────────
    @bp.route("/api/restoration/samples/<sample_id>/state", methods=["GET"])
    def restoration_state(sample_id: str):
        if not sample_id or "/" in sample_id or "\\" in sample_id:
            return jsonify({"ok": False, "error": "sample_id 非法"}), 400
        try:
            store = _store_for(sample_id)
        except FileNotFoundError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 404
        report = build_restoration_report(sample_id)
        report.update(_records_payload(store))
        return jsonify({"ok": True, **report})

    # ── 读：补牙需求清单（五态视图） ────────────────────────
    @bp.route("/api/restoration/samples/<sample_id>/needs", methods=["GET"])
    def restoration_needs(sample_id: str):
        try:
            store = _store_for(sample_id)
        except FileNotFoundError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 404
        records = store.load()
        buckets: dict[str, list[int]] = {s.value: [] for s in NeedStatus}
        for fdi, rec in records.items():
            buckets[rec.need_status].append(fdi)
        return jsonify({"ok": True, "version": store.latest_version(),
                        "needs": {k: sorted(v) for k, v in buckets.items()}})

    # ── 读：指定版本的记录快照（P6 可视化：历史版本→牙位图联动） ──
    @bp.route("/api/restoration/samples/<sample_id>/records", methods=["GET"])
    def restoration_records_at(sample_id: str):
        """读取 v<n> 的真实快照（不合并、不推算；版本不存在显式 404）。"""
        try:
            version_raw = request.args.get("version")
            version = int(version_raw) if version_raw not in (None, "") else None
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "version 非法"}), 400
        try:
            store = _store_for(sample_id)
        except FileNotFoundError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 404
        latest = store.latest_version()
        if version is None:
            version = latest
        if version < 0 or version > latest:
            return jsonify({"ok": False,
                            "error": f"要读取的版本不存在：v{version}（当前 v{latest}）"}), 404
        try:
            records = store.load(version) if version else {}
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 500
        return jsonify({"ok": True, "version": version, "latest_version": latest,
                        "records": {str(k): v.to_dict()
                                    for k, v in sorted(records.items())}})

    # ── 写：医生记录（修复现状 + 需求 + 材料/面位/备注） ────
    @bp.route("/api/restoration/samples/<sample_id>/records", methods=["POST"])
    def restoration_record(sample_id: str):
        data = request.get_json(silent=True) or {}
        try:
            fdi = int(data.get("fdi"))
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "fdi 非法"}), 400
        rtype = str(data.get("restoration_type") or "")
        need = str(data.get("need_status") or "")
        if rtype not in HUMAN_WRITABLE_TYPES:
            return jsonify({"ok": False, "error":
                            f"restoration_type 必须为 {sorted(HUMAN_WRITABLE_TYPES)} 之一"}), 400
        if need not in HUMAN_WRITABLE_NEEDS:
            return jsonify({"ok": False, "error":
                            f"need_status 必须为 {sorted(HUMAN_WRITABLE_NEEDS)} 之一"}), 400
        source = str(data.get("source") or "human")
        if source not in ("human", "upstream_import"):
            return jsonify({"ok": False, "error":
                            "source 只允许 human / upstream_import（无自动检测器）"}), 400
        try:
            evidence = (RestorationEvidence(
                kind="human_annotation" if source == "human" else "upstream_import",
                value=1.0, source=source,
                detail=str(data.get("evidence_note") or
                           ("医生记录" if source == "human" else "上游牙位图导入"))),)
            store = _store_for(sample_id)
            version = store.write([RestorationRecord(
                fdi=fdi, restoration_type=rtype, need_status=need,
                source=source,
                updated_at="",
                material=str(data.get("material") or ""),
                surfaces=str(data.get("surfaces") or ""),
                note=str(data.get("note") or ""),
                evidence=evidence)], source=source)
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400
        # 自动归档进现有结果包（幂等；登记失败不吞掉保存结果，文件是事实源）
        registration_error = None
        try:
            from src.server.dental_artifacts import register_dental_artifacts
            register_dental_artifacts(sample_id, _STATE.get("root_dir"))
        except Exception as exc:  # noqa: BLE001
            registration_error = f"{type(exc).__name__}: {exc}"
        resp = {"ok": True, "version": version}
        if registration_error:
            resp["registration_error"] = registration_error
        return jsonify(resp)

    # ── 读：版本历史（追溯） ────────────────────────────────
    @bp.route("/api/restoration/samples/<sample_id>/history", methods=["GET"])
    def restoration_history(sample_id: str):
        try:
            store = _store_for(sample_id)
        except FileNotFoundError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 404
        try:
            # 恢复登记（幂等）：版本文件已在磁盘但登记行缺失时补齐（P3 §5.5）
            try:
                from src.server.dental_artifacts import register_dental_artifacts
                register_dental_artifacts(sample_id, _STATE.get("root_dir"))
            except Exception:  # noqa: BLE001 — 索引同步失败不影响读取
                pass
            return jsonify({"ok": True, "history": store.history()})
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 500

    # ── 写：恢复历史版本（追加式——生成新版本，不删改任何历史文件） ──
    @bp.route("/api/restoration/samples/<sample_id>/records/restore", methods=["POST"])
    def restoration_restore(sample_id: str):
        data = request.get_json(silent=True) or {}
        try:
            version = int(data.get("version"))
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "version 非法"}), 400
        try:
            store = _store_for(sample_id)
            if version <= 0 or version > store.latest_version():
                return jsonify({"ok": False,
                                "error": f"要恢复的版本不存在：v{version}"}), 404
            new_version = store.restore(version, source="human")
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400
        # 恢复产生新版本文件 → 自动归档进现有结果包（幂等）
        try:
            from src.server.dental_artifacts import register_dental_artifacts
            register_dental_artifacts(sample_id, _STATE.get("root_dir"))
        except Exception:  # noqa: BLE001 — 登记失败不影响恢复落盘
            pass
        return jsonify({"ok": True, "version": new_version,
                        "restored_from": version})

    # ── 写：生成修复方案记录单（进入结果包） ────────────────
    @bp.route("/api/restoration/samples/<sample_id>/plan", methods=["POST"])
    def restoration_plan(sample_id: str):
        try:
            store = _store_for(sample_id)
        except FileNotFoundError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 404
        plan = build_plan(sample_id, store)
        if not plan["plan_items"]:
            return jsonify({"ok": False,
                            "error": "无已确认（CONFIRMED_NEED）牙位——"
                                     "方案生成需要医生确认记录，不自动生成"}), 400
        out_dir = _resolve_sample_dir(sample_id) / "restoration"
        path = save_json(plan, out_dir, "restoration_plan.json")
        # 自动归档进现有结果包（幂等）
        try:
            from src.server.dental_artifacts import register_dental_artifacts
            register_dental_artifacts(sample_id, _STATE.get("root_dir"))
        except Exception:  # noqa: BLE001 — 登记失败不影响方案落盘
            pass
        return jsonify({"ok": True, "plan_path": str(path), "plan": plan})

    app.register_blueprint(bp)
