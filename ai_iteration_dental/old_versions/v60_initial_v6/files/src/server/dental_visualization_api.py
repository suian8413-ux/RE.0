# -*- coding: utf-8 -*-
"""缺牙/补牙图形化结果的数据绑定与结果包接入（P6 可视化专项）。

设计纪律：
  - 图形不做第二事实源：所有字段直接来自 missing/restoration 的落盘报告、
    标注版本链、修复记录版本链与方案单；快照只做「可追溯的引用 + 数据副本」；
  - 不生成牙面几何：surfaces 只按医生自由文本逐字引用，前端只标记可识别的
    面位字母，不把示意标注说成 CAD 设计；
  - 复用现有 ArtifactStore 登记机制（dental_artifacts.register_dental_artifacts），
    不新建结果包系统。
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

from flask import Blueprint, jsonify

from src.imaging.artifacts import _sha256
from src.restoration.store import RestorationStore
from src.server.dental_artifacts import register_dental_artifacts
from src.utils.paths import effective_data_root

__all__ = ["register_dental_visualization_blueprint"]

SNAPSHOT_SCHEMA_VERSION = "1.0"
_SAMPLE_ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_STATE: dict = {}


def _sample_dir(sample_id: str) -> Path:
    if not _SAMPLE_ID_RE.match(sample_id or "") or sample_id in (".", ".."):
        raise ValueError(f"非法 sample_id：{sample_id!r}")
    root = effective_data_root(_STATE.get("root_dir") or os.getcwd())
    path = Path(root) / "output" / sample_id
    if not path.is_dir():
        raise FileNotFoundError(f"样例产物目录不存在：{path}")
    return path


def _read_json(path: Path) -> dict | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _versions(path: Path, pattern: str) -> list[int]:
    return sorted(int(p.stem.split("v")[-1]) for p in path.glob(pattern)
                  if p.stem.split("v")[-1].isdigit())


def _annotation_timeline(ann_dir: Path) -> tuple[int, dict, list[dict]]:
    """按真实版本文件展开人工/自动标注时间线（无推断）。"""
    history: list[dict] = []
    for version in _versions(ann_dir, "annotations_v*.json"):
        data = _read_json(ann_dir / f"annotations_v{version}.json")
        if data is None:
            continue
        history.append({"version": version,
                        "written_at": data.get("written_at") or "",
                        "written_by": data.get("written_by") or "",
                        "records": data.get("records") or {}})
    timeline: dict[str, list[dict]] = {}
    for snap in history:
        for fdi, rec in snap["records"].items():
            timeline.setdefault(str(fdi), []).append({
                "version": snap["version"],
                "state": rec.get("state"),
                "source": rec.get("source"),
                "updated_at": rec.get("updated_at") or "",
                "note": rec.get("note") or "",
                "supersede": rec.get("supersede"),
                "written_at": snap["written_at"],
                "written_by": snap["written_by"],
            })
    latest = history[-1] if history else None
    return (latest["version"] if latest else 0,
            latest["records"] if latest else {}, history)


def build_visualization_snapshot(sample_id: str, root_dir: str | os.PathLike | None = None
                                 ) -> dict:
    """从磁盘事实源构造图形快照；只读，不写文件。"""
    root = effective_data_root(root_dir or _STATE.get("root_dir") or os.getcwd())
    sample_dir = _sample_dir(sample_id)
    provenance: list[dict] = []

    def track(rel: str) -> None:
        path = Path(root) / rel
        if path.is_file():
            provenance.append({"path": rel, "sha256": _sha256(path),
                               "size_bytes": path.stat().st_size})

    # ── 缺牙：标准报告 + 标注版本链 ─────────────────────────
    report_rel = f"output/{sample_id}/missing/missing_analysis.json"
    report = _read_json(Path(root) / report_rel) or {}
    if report:
        track(report_rel)
    ann_dir = sample_dir / "missing" / "annotations"
    ann_version, latest_annotations, ann_history = _annotation_timeline(ann_dir)
    for version in _versions(ann_dir, "annotations_v*.json"):
        track(f"output/{sample_id}/missing/annotations/annotations_v{version}.json")

    missing = {
        "available": bool(report),
        "report_path": report_rel if report else None,
        "report_generated_at": report.get("generated_at") or None,
        "analysis_schema_version": report.get("schema_version") or None,
        "jaw": report.get("jaw") or None,
        "findings": report.get("findings") or [],
        "summary": report.get("summary") or {},
        "annotation_version": ann_version,
        "annotations": latest_annotations,
        "annotation_timeline": ann_history,
        "source_files": [p["path"] for p in provenance
                         if p["path"].startswith(f"output/{sample_id}/missing/")],
    }

    # ── 补牙：记录版本链 + 方案单 ───────────────────────────
    resto_dir = sample_dir / "restoration"
    store = RestorationStore(resto_dir)
    r_version = store.latest_version()
    records = {str(k): v.to_dict() for k, v in
               (store.load() if r_version else {}).items()}
    for version in _versions(resto_dir, "records_v*.json"):
        track(f"output/{sample_id}/restoration/records_v{version}.json")
    hist_file = resto_dir / "restore_log.jsonl"
    if hist_file.is_file():
        track(f"output/{sample_id}/restoration/restore_log.jsonl")

    plan_rel = f"output/{sample_id}/restoration/restoration_plan.json"
    plan_data = _read_json(Path(root) / plan_rel)
    if plan_data:
        track(plan_rel)
    restoration = {
        "available": r_version > 0 or bool(plan_data),
        "version": r_version,
        "records": records,
        "history": store.history(),
        "plan": plan_data,
        "plan_path": plan_rel if plan_data else None,
        "source_files": [p["path"] for p in provenance
                         if p["path"].startswith(f"output/{sample_id}/restoration/")],
    }

    # ── P7 三维：只引用真实口扫与单牙网格，不生成修复体几何 ──
    raw_model = None
    try:
        manifest = json.loads((sample_dir / "manifest.json").read_text(encoding="utf-8"))
        raw_ref = str(((manifest.get("input") or {}).get("path") or "")).strip()
        if raw_ref:
            rp = Path(raw_ref)
            if not rp.is_absolute():
                rp = Path(root) / rp
            rp = rp.resolve()
            if rp.is_file() and Path(os.path.commonpath([str(Path(root).resolve()), str(rp)])) \
                    == Path(root).resolve():
                rel = rp.relative_to(Path(root).resolve()).as_posix()
                track(rel)
                raw_model = {
                    "path": rel, "format": rp.suffix.lower().lstrip("."),
                    "sha256": _sha256(rp), "size_bytes": rp.stat().st_size,
                    "jaw": manifest.get("jaw"), "source": "manifest.input.path",
                }
    except (OSError, ValueError, json.JSONDecodeError):
        raw_model = None

    tooth_models = []
    for fmt in ("glb", "stl"):
        for path in sorted(sample_dir.glob(f"tooth_*.{fmt}")):
            try:
                fdi = int(path.stem.split("_")[1])
            except (IndexError, ValueError):
                continue
            if any(m["fdi"] == fdi for m in tooth_models):
                continue
            rel = path.relative_to(root).as_posix()
            track(rel)
            tooth_models.append({"fdi": fdi, "format": fmt, "path": rel,
                                 "sha256": _sha256(path),
                                 "size_bytes": path.stat().st_size})
    tooth_models.sort(key=lambda m: m["fdi"])

    three_d = {
        "available": bool(raw_model or tooth_models),
        "raw_model": raw_model,
        "tooth_models": tooth_models,
        "preview_level": "L1",
        "geometry_generated": False,
        "compare_method": "two real-mesh views + synchronized camera; plan overlay is non-clinical L1 marker",
        "cad_claim": "NONE · L1 方案级示意，不生成修复体几何，不是 CAD 设计或临床验证结果",
    }

    return {
        "schema_version": SNAPSHOT_SCHEMA_VERSION,
        "sample_id": sample_id,
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "missing": missing,
        "restoration": restoration,
        "three_d": three_d,
        "bindings": {
            "missing_tooth_color": "human annotation.state if source=human else findings.state",
            "restoration_tooth_color": "restoration.records[fdi].restoration_type + need_status",
            "surface_marks": "restoration.records[fdi].surfaces（自由文本，仅逐字标记可识别字母；无几何测量）",
            "history": "missing.annotation_timeline / restoration.history + records_v<n>.json",
            "cad_claim": "NONE · 牙位图为状态示意，不是 CAD 修复体，也不代表临床设计结果",
        },
        "provenance": provenance,
    }


def register_dental_visualization_blueprint(app, root_dir: str | None = None) -> None:
    _STATE["root_dir"] = root_dir or os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))))
    bp = Blueprint("dental_visualization_api", __name__)

    @bp.route("/api/v5/samples/<sample_id>/dental-visualization", methods=["GET"])
    def dental_visualization(sample_id: str):
        """实时从磁盘读回图形绑定数据（与页面刷新后展示完全一致）。"""
        try:
            return jsonify({"ok": True,
                            "snapshot": build_visualization_snapshot(sample_id)})
        except (ValueError, FileNotFoundError) as exc:
            return jsonify({"ok": False, "error": str(exc)}), 404

    @bp.route("/api/v5/samples/<sample_id>/dental-visualization/snapshot", methods=["POST"])
    def dental_visualization_snapshot(sample_id: str):
        """落盘可视化快照并登记进现有结果包（幂等版本链，不覆盖历史）。"""
        try:
            sample_dir = _sample_dir(sample_id)
        except (ValueError, FileNotFoundError) as exc:
            return jsonify({"ok": False, "error": str(exc)}), 404
        snapshot = build_visualization_snapshot(sample_id)
        out_dir = sample_dir / "dental_visualization"
        out_dir.mkdir(parents=True, exist_ok=True)
        versions = _versions(out_dir, "visualization_v*.json")
        version = (versions[-1] + 1) if versions else 1
        snapshot["snapshot_version"] = version
        path = out_dir / f"visualization_v{version}.json"
        try:
            path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
        except OSError as exc:
            return jsonify({"ok": False, "error": f"快照落盘失败：{exc}"}), 500
        registration = None
        try:
            registration = register_dental_artifacts(sample_id, _STATE.get("root_dir"))
        except Exception as exc:  # noqa: BLE001 — 文件是事实源；登记失败如实上报
            registration = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        return jsonify({"ok": True, "version": version,
                        "path": str(path), "snapshot": snapshot,
                        "registration": registration})

    app.register_blueprint(bp)
