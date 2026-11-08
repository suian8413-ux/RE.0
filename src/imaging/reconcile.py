"""派生库与磁盘的收敛（ADR-003）。

原则：**磁盘是唯一真相，派生库只是它的索引**。

    Level 1  output/<sample>/manifest.json + tooth_*.stl|glb + agent/viewport_manifest.json
    Level 2  artifact_registry.sqlite3（samples / artifacts / qc_reports）
    Level 3  agent_context.db（tasks / task_artifacts）

Level 2 / 3 与 Level 1 冲突时，以 Level 1 为准；本模块单向修复 Level 2。

幂等：连续执行两次，第二次不应产生任何变更。这是它敢在「服务启动」「每次
collect 之后」都跑的前提。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .artifacts import ArtifactStore, FDI_PATTERN, scan_sample, sample_from_manifest


@dataclass
class ReconcileReport:
    scope: str = "*"
    dry_run: bool = False
    checked_samples: int = 0
    added_samples: int = 0
    removed_samples: int = 0
    added_artifacts: int = 0
    removed_artifacts: int = 0
    updated_artifacts: int = 0
    marked_incomplete: list[str] = field(default_factory=list)
    marked_registered: list[str] = field(default_factory=list)
    marked_failed: list[str] = field(default_factory=list)
    orphan_samples: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    ok: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "scope": self.scope, "dry_run": self.dry_run,
            "checked_samples": self.checked_samples,
            "added_samples": self.added_samples,
            "removed_samples": self.removed_samples,
            "added_artifacts": self.added_artifacts,
            "removed_artifacts": self.removed_artifacts,
            "updated_artifacts": self.updated_artifacts,
            "marked_incomplete": list(self.marked_incomplete),
            "marked_registered": list(self.marked_registered),
            "marked_failed": list(self.marked_failed),
            "orphan_samples": list(self.orphan_samples),
            "warnings": list(self.warnings),
            "ok": self.ok,
        }

    @property
    def changed(self) -> bool:
        return bool(self.added_artifacts or self.removed_artifacts
                    or self.updated_artifacts or self.added_samples
                    or self.removed_samples)

    def summary(self) -> str:
        if not self.changed and not self.marked_incomplete:
            return f"[reconcile {self.scope}] 无需修复（检查 {self.checked_samples} 个样本）"
        parts = [f"检查 {self.checked_samples}"]
        if self.added_artifacts:
            parts.append(f"补登记 {self.added_artifacts}")
        if self.removed_artifacts:
            parts.append(f"清除孤儿 {self.removed_artifacts}")
        if self.updated_artifacts:
            parts.append(f"刷新哈希 {self.updated_artifacts}")
        if self.removed_samples:
            parts.append(f"移除失效样本 {self.removed_samples}")
        if self.marked_incomplete:
            parts.append(f"标记不完整 {len(self.marked_incomplete)}")
        return f"[reconcile {self.scope}] " + "，".join(parts)


def _expected_names(sample_dir: Path) -> set[str] | None:
    """manifest 声明的产物文件名集合；无法解析时返回 None（不假装知道）。"""
    manifest = sample_dir / "manifest.json"
    try:
        payload = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    teeth = payload.get("teeth")
    if not isinstance(teeth, list):
        return None
    names: set[str] = set()
    for tooth in teeth:
        if not isinstance(tooth, dict):
            continue
        fdi = tooth.get("fdi_id")
        if fdi is None:
            continue
        for key in ("stl_path", "glb_path"):
            raw = str(tooth.get(key) or "")
            if raw:
                names.add(Path(raw).name)
    # 没有 teeth 明细的旧 manifest：退化为「有 fdi_ids 就算完整」
    if not names:
        fdi_ids = payload.get("fdi_ids")
        if isinstance(fdi_ids, list) and fdi_ids:
            return {f"tooth_{f}.stl" for f in fdi_ids} | {f"tooth_{f}.glb" for f in fdi_ids}
    return names or None


def _actual_names(sample_dir: Path) -> set[str]:
    try:
        return {p.name for p in sample_dir.iterdir()
                if p.is_file() and FDI_PATTERN.match(p.name)}
    except OSError:
        return set()


def reconcile_sample(store: ArtifactStore, root: str | Path, sample_id: str,
                     report: ReconcileReport, *, dry_run: bool = False) -> None:
    """修复单个样本。以磁盘为准，不信任库里已有的任何记录。"""
    base = Path(root)
    sample_dir = base / "output" / sample_id

    if not sample_dir.is_dir():
        # 目录没了：库里关于它的记录全是孤儿
        existing = store.records(sample_id)
        report.removed_artifacts += len(existing)
        report.orphan_samples.append(sample_id)
        if store.get_sample(sample_id) is not None:
            report.removed_samples += 1
        if not dry_run:
            store.delete_artifacts_of_sample(sample_id)
            store.delete_sample(sample_id)
        return

    report.checked_samples += 1
    record = sample_from_manifest(sample_dir, base)
    if record is None:
        # manifest 缺失或损坏：不冒充完整样本
        report.warnings.append(f"{sample_id}: manifest 缺失或无法解析")
        existing_sample = store.get_sample(sample_id)
        if existing_sample and existing_sample["status"] != "incomplete":
            report.marked_incomplete.append(sample_id)
            if not dry_run:
                store.set_sample_status(sample_id, "incomplete")
        return

    # M5-C 新-02：区分 V5 管线产物与 V4 时代目录。
    # 判定依据是 V5 视口清单文件是否存在：没有它的目录即便有
    # manifest.json 也只是 V4 旧产物（甚至只是单测的磁盘固件），
    # 登记时如实标记 v4_legacy，防止被当成 V5 新产物参与
    # 视口联动、新旧对照等验收——端点对它 404 是正确行为。
    record.sample_kind = (
        "uploaded" if (sample_dir / "agent" / "viewport_manifest.json"
                       ).is_file() else "v4_legacy")

    # 产物双向对比
    disk_artifacts = scan_sample(sample_dir, base, None)
    disk_by_id = {a.artifact_id: a for a in disk_artifacts}
    existing = {r["artifact_id"]: r for r in store.records(sample_id)}

    to_add = [a for aid, a in disk_by_id.items() if aid not in existing]
    to_remove = [aid for aid in existing if aid not in disk_by_id]
    to_update = [
        disk_by_id[aid] for aid in disk_by_id
        if aid in existing
        and (existing[aid]["sha256"] != disk_by_id[aid].sha256
             or int(existing[aid]["size_bytes"]) != disk_by_id[aid].size_bytes)
    ]

    report.added_artifacts += len(to_add)
    report.removed_artifacts += len(to_remove)
    report.updated_artifacts += len(to_update)

    # 完整性判定：manifest 声明的文件是否真的都在
    expected = _expected_names(sample_dir)
    actual = _actual_names(sample_dir)
    missing = sorted((expected or set()) - actual)
    if missing:
        record.status = "incomplete"
        report.marked_incomplete.append(sample_id)
    elif record.status == "failed":
        report.marked_failed.append(sample_id)
    else:
        report.marked_registered.append(sample_id)

    if dry_run:
        return

    if to_add:
        store.register(to_add)
    for aid in to_remove:
        store.delete_artifact(aid)
    for artifact in to_update:
        store.refresh_artifact(artifact.artifact_id,
                               sha256=artifact.sha256,
                               size_bytes=artifact.size_bytes)

    if store.get_sample(sample_id) is None:
        report.added_samples += 1
    store.upsert_sample(record)


def reconcile(store: ArtifactStore, root: str | Path, *,
              sample_id: str | None = None,
              dry_run: bool = False) -> ReconcileReport:
    """以磁盘为真相修复派生库。幂等，可随时执行。

    `sample_id` 为 None 时扫描 `output/` 下所有含 manifest.json 的目录，
    并清理库中已不存在于磁盘的样本记录。
    """
    base = Path(root)
    report = ReconcileReport(scope=sample_id or "*", dry_run=dry_run)

    if sample_id:
        reconcile_sample(store, base, sample_id, report, dry_run=dry_run)
    else:
        output_dir = base / "output"
        on_disk: set[str] = set()
        if output_dir.is_dir():
            for child in sorted(output_dir.iterdir()):
                if child.is_dir() and (child / "manifest.json").is_file():
                    on_disk.add(child.name)
                    reconcile_sample(store, base, child.name, report,
                                     dry_run=dry_run)

        # 库里有、磁盘没有的样本
        known = {row["sample_id"] for row in store.list_samples(limit=100000)}
        for orphan in sorted(known - on_disk):
            reconcile_sample(store, base, orphan, report, dry_run=dry_run)

    return report
