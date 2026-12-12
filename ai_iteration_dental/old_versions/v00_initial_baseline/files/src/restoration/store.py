# -*- coding: utf-8 -*-
"""修复记录版本化存储（RE0-DENTAL-FILLING-001 §3）。

设计纪律与 src/missing/annotations.py 同源：
  - 每次写入生成**新版本**（records_v<n>.json），不静默覆盖；
  - 人工记录（source=human）不可被自动/上游写入覆盖；
  - 损坏版本显式抛 ValueError（不静默降级）；
  - 存储位置：output/<sample>/restoration/records_v<n>.json
    （独立命名空间，不污染分割产物与缺牙分析）。
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from src.utils.filelock import store_lock as _store_lock

from .states import RestorationEvidence, RestorationRecord

__all__ = ["RestorationStore"]

_WRITE_SOURCES = ("human", "upstream_import", "auto_import")


class RestorationStore:
    """records_v<n>.json 上的版本化修复记录存储。"""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)

    # ── 版本文件 ────────────────────────────────────────────
    def _version_path(self, version: int) -> Path:
        return self.root / f"records_v{version}.json"

    def latest_version(self) -> int:
        versions = [int(p.stem.split("v")[1]) for p in
                    self.root.glob("records_v*.json")
                    if p.stem.split("v")[1].isdigit()]
        return max(versions) if versions else 0

    def load(self, version: int | None = None) -> dict[int, RestorationRecord]:
        """读指定版本（默认最新）。文件损坏时抛 ValueError（不静默降级）。"""
        v = self.latest_version() if version is None else version
        if v <= 0:
            return {}
        try:
            data = json.loads(self._version_path(v).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"修复记录版本 v{v} 损坏：{exc}") from exc
        out: dict[int, RestorationRecord] = {}
        for k, rec in data.get("records", {}).items():
            rec = dict(rec)
            ev_raw = rec.pop("evidence", [])
            rec["evidence"] = tuple(
                e if isinstance(e, RestorationEvidence)
                else RestorationEvidence(**e)
                for e in ev_raw)
            out[int(k)] = RestorationRecord(**rec)
        return out

    def write(self, records: list[RestorationRecord], source: str) -> int:
        """追加新版本（v<n+1>）。返回新版本号。

        人工覆盖保护：source != human 的写入不得改变既有 human 记录——
        human 记录原样保留到新版本。
        """
        if source not in _WRITE_SOURCES:
            raise ValueError(f"source 只允许 {_WRITE_SOURCES}：{source}")
        # 版本分配临界区（读当前版本→写新版本）——并发写互斥（P4 对抗审计修复）
        with _store_lock(self.root):
            cur_v = self.latest_version()
            current = self.load(cur_v) if cur_v else {}
            stamp = time.strftime("%Y-%m-%d %H:%M:%S")
            nxt = cur_v + 1
            merged: dict[int, RestorationRecord] = dict(current)
            for rec in records:
                if rec.source != "human" and current.get(rec.fdi) and \
                        current[rec.fdi].source == "human":
                    # 人工记录不可被自动/上游覆盖
                    continue
                merged[rec.fdi] = RestorationRecord(
                    fdi=rec.fdi, restoration_type=rec.restoration_type,
                    need_status=rec.need_status, source=rec.source,
                    updated_at=stamp, material=rec.material,
                    surfaces=rec.surfaces, note=rec.note,
                    evidence=rec.evidence,
                    supersede=f"v{cur_v}#{rec.fdi}" if cur_v else None)
            payload = {
                "schema_version": "1.0",
                "version": nxt,
                "written_at": stamp,
                "written_by": source,
                "records": {str(k): v.to_dict() for k, v in sorted(merged.items())},
            }
            tmp = self._version_path(nxt).with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
            tmp.replace(self._version_path(nxt))
        return nxt

    def human_upsert(self, fdi: int, restoration_type: str, need_status: str,
                     material: str = "", surfaces: str = "", note: str = "",
                     source: str = "human") -> int:
        """医生确认/修正入口（人工层最后写入者生效，版本链可追溯）。"""
        return self.write([RestorationRecord(
            fdi=fdi, restoration_type=restoration_type,
            need_status=need_status, source=source,
            updated_at=time.strftime("%Y-%m-%d %H:%M:%S"),
            material=material, surfaces=surfaces, note=note)], source="human")

    def history(self) -> list[dict]:
        """全部历史版本摘要（审计/追溯用）。"""
        out = []
        for p in sorted(self.root.glob("records_v*.json"),
                        key=lambda p: int(p.stem.split("v")[1])
                        if p.stem.split("v")[1].isdigit() else 0):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise ValueError(f"修复记录版本文件损坏：{p.name}：{exc}") from exc
            out.append({"version": data.get("version"),
                        "written_at": data.get("written_at"),
                        "written_by": data.get("written_by"),
                        "restored_from": data.get("restored_from"),
                        "record_count": len(data.get("records", {}))})
        return out

    def restore(self, version: int, source: str = "human") -> int:
        """恢复到指定历史版本：把 v<version> 的**精确快照**追加为新版本。

        - 快照语义：v<n+1> 的记录内容与 v<version> 完全一致（不是合并——
          恢复就是回到当时的状态，多出的记录一并退掉）；
        - 追加式：不删除/不改写任何历史版本文件，恢复动作本身留下 v<n+1>
          审计痕迹（payload.restored_from + restore_log.jsonl）；
        - 恢复属医生显式操作（source=human），不受 human 记录保护规则限制
          ——该规则防的是 auto/上游覆盖，不防医生本人回滚。
        """
        if source not in _WRITE_SOURCES:
            raise ValueError(f"source 只允许 {_WRITE_SOURCES}：{source}")
        with _store_lock(self.root):
            cur_v = self.latest_version()
            if version <= 0 or version > cur_v:
                raise ValueError(f"要恢复的版本不存在：v{version}")
            snapshot = self.load(version)   # 校验在锁内（防版本文件竞态损坏）
            stamp = time.strftime("%Y-%m-%d %H:%M:%S")
            nxt = cur_v + 1
            payload = {
                "schema_version": "1.0",
                "version": nxt,
                "written_at": stamp,
                "written_by": source,
                "restored_from": version,
                "records": {str(k): v.to_dict() for k, v in sorted(snapshot.items())},
            }
            tmp = self._version_path(nxt).with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
            tmp.replace(self._version_path(nxt))
            # 恢复日志（追加审计，不删改历史）
            entry = json.dumps({
                "restored_to_version": nxt,
                "restored_from_version": version,
                "source": source,
                "restored_at": stamp,
            }, ensure_ascii=False) + "\n"
            with open(self.root / "restore_log.jsonl", "a", encoding="utf-8") as f:
                f.write(entry)
        return nxt
