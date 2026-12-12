# -*- coding: utf-8 -*-
"""缺牙/补牙产物登记进现有结果包（RE0-DENTAL-FEATURES-001 主树集成 P3）。

定位（集成任务书 §五）：
  - **只登记，不重建**：复用现有 ``ArtifactStore``（artifacts/artifact_registry.sqlite3）、
    现有 ``Artifact`` 契约、现有 artifact_id 哈希方案与受控文件端点
    ``/api/v5/artifacts/<id>/file``；不新建库、不新建表、不迁移历史产物。
  - 幂等：artifact_id 由 (sample_id, kind, fdi, fmt, rel_path) 决定，同一文件
    重复登记走 ``INSERT OR REPLACE``（刷新 sha256/size），不产生重复产物；
    补牙记录/缺牙标注按版本文件各自成行，天然保留历史版本链。
  - 恢复登记：文件落盘成功但登记失败时，下一次登记调用会补齐（本模块幂等）；
    登记存在但文件丢失时，现有产物详情/文件端点已按 409 明确报异常，不伪装。
  - 登记失败不阻断业务：产物文件本身就是事实源（ADR-002），登记库只是索引。

产物类型（kind）：
  missing_analysis     缺牙分析报告（样例级 + 各任务版本目录）
  missing_annotations  缺牙标注版本链 annotations_v<n>.json
  restoration_plan     修复方案记录单 restoration_plan.json
  restoration_records  修复记录版本链 records_v<n>.json
  dental_visualization 牙位图图形化结果快照 visualization_v<n>.json（P6 专项）
"""
from __future__ import annotations

import logging
import os
import re
from pathlib import Path

from src.imaging.artifacts import Artifact, _artifact_id, _sha256
from src.utils.paths import effective_data_root

logger = logging.getLogger(__name__)

__all__ = [
    "DENTAL_KINDS",
    "dental_artifact_rows",
    "register_dental_artifacts",
]

DENTAL_KINDS = (
    "missing_analysis",
    "missing_annotations",
    "restoration_plan",
    "restoration_records",
    "dental_visualization",
)

_SAMPLE_ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")

# (相对模式相对 sample 目录, kind)——只登记真实落盘文件
_SCAN_PATTERNS = [
    ("missing/missing_analysis.json", "missing_analysis"),
    ("missing/*/missing_analysis.json", "missing_analysis"),
    ("missing/annotations/annotations_v*.json", "missing_annotations"),
    ("restoration/restoration_plan.json", "restoration_plan"),
    ("restoration/records_v*.json", "restoration_records"),
    ("dental_visualization/visualization_v*.json", "dental_visualization"),
]


def _artifact_store(root: str):
    """复用现有产物登记库（与 ImagingToolbox 同一 db 路径约定）。"""
    from src.imaging.artifacts import ArtifactStore
    return ArtifactStore(Path(root) / "artifacts" / "artifact_registry.sqlite3")


def dental_artifact_rows(sample_id: str, root_dir: str | os.PathLike | None = None
                         ) -> list[Artifact]:
    """扫描 sample 目录下真实存在的缺牙/补牙产物文件，构造登记行（不落库）。"""
    if not _SAMPLE_ID_RE.match(sample_id or "") or sample_id in (".", ".."):
        raise ValueError(f"非法 sample_id：{sample_id!r}")
    root = effective_data_root(root_dir)
    sample_dir = Path(root) / "output" / sample_id
    if not sample_dir.is_dir():
        raise FileNotFoundError(f"样例产物目录不存在：{sample_dir}")

    out: list[Artifact] = []
    for pattern, kind in _SCAN_PATTERNS:
        for path in sorted(sample_dir.glob(pattern)):
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            out.append(Artifact(
                artifact_id=_artifact_id(sample_id, kind, None, "json", rel),
                sample_id=sample_id, kind=kind, rel_path=rel, format="json",
                sha256=_sha256(path), size_bytes=path.stat().st_size,
                fdi_id=None, url_hint="",
            ))
    return out


def register_dental_artifacts(sample_id: str, root_dir: str | os.PathLike | None = None
                              ) -> dict:
    """把该病例当前磁盘上真实存在的缺牙/补牙产物登记进现有结果包（幂等）。

    返回 ``{"ok": True, "registered": <n>, "kinds": {...}}``；
    目录不存在返回 ``{"ok": True, "registered": 0, "kinds": {}}``（未分析≠错误）。
    异常如实上抛——调用方决定是否降级（业务成功不因索引失败而回滚）。
    """
    root = effective_data_root(root_dir)
    artifacts = dental_artifact_rows(sample_id, root)
    if not artifacts:
        return {"ok": True, "registered": 0, "kinds": {}}
    store = _artifact_store(root)
    store.register(artifacts)
    kinds: dict[str, int] = {}
    for a in artifacts:
        kinds[a.kind] = kinds.get(a.kind, 0) + 1
    logger.info("dental artifacts registered sample=%s kinds=%s",
                sample_id, kinds)
    return {"ok": True, "registered": len(artifacts), "kinds": kinds}
