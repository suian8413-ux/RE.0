# -*- coding: utf-8 -*-
"""缺牙标注存储（计划书 §7.1 独立标注体系）。

设计要点：
  - 每次人工/自动写标注生成**新版本**（annotations_v<n>.json），不静默覆盖；
  - 人工确认（source=human）记录不可被自动分析覆盖：自动分析只追加
    auto 版本，confirmed 状态由人工层 last-write-wins；
  - 每条记录带 supersede 链（指向被替代版本），保留完整历史；
  - 存储位置：output/<sample>/missing/<task_id>/annotations/（D8 独立
    命名空间，不污染分割产物）。
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

from .states import ToothState

__all__ = ["AnnotationRecord", "AnnotationStore"]

_STATE_VALUES = {s.value for s in ToothState}


@dataclass(frozen=True)
class AnnotationRecord:
    """单牙位标注（07 设计书 §7.1）。"""

    fdi: int
    state: str                       # ToothState 值
    source: str                      # auto / human
    updated_at: str
    note: str = ""
    supersede: str | None = None     # 被替代的版本号（如 "v2#36"）

    def __post_init__(self) -> None:
        if self.state not in _STATE_VALUES:
            raise ValueError(f"非法状态词：{self.state}")
        if self.source not in ("auto", "human"):
            raise ValueError(f"source 只允许 auto/human：{self.source}")

    def to_dict(self) -> dict:
        return {"fdi": self.fdi, "state": self.state, "source": self.source,
                "updated_at": self.updated_at, "note": self.note,
                "supersede": self.supersede}


@dataclass
class AnnotationStore:
    """annotations/ 目录上的版本化存储。"""

    root: Path                       # .../missing/<task_id>/annotations
    history: list[dict] = field(default_factory=list)  # 全部历史版本快照

    def __post_init__(self) -> None:
        self.root = Path(self.root)

    # ── 版本文件 ────────────────────────────────────────────
    def _version_path(self, version: int) -> Path:
        return self.root / f"annotations_v{version}.json"

    def latest_version(self) -> int:
        versions = [int(p.stem.split("v")[1]) for p in
                    self.root.glob("annotations_v*.json")
                    if p.stem.split("v")[1].isdigit()]
        return max(versions) if versions else 0

    def load(self, version: int | None = None) -> dict[int, AnnotationRecord]:
        """读指定版本（默认最新）。文件损坏时抛 ValueError（不静默降级）。"""
        v = self.latest_version() if version is None else version
        if v <= 0:
            return {}
        data = json.loads(self._version_path(v).read_text(encoding="utf-8"))
        self.history.append({"version": v, "loaded_at": _now()})
        return {int(k): AnnotationRecord(**rec)
                for k, rec in data.get("records", {}).items()}

    def write(self, records: list[AnnotationRecord], source: str) -> int:
        """追加新版本（v<n+1>）。返回新版本号。

        人工覆盖保护：source=auto 的写入不得改变既有 human 确认的状态——
        human 记录原样保留到新版本（自动分析结果与之并存时以 human 为准）。
        写入临界区带目录级互斥锁（P4 对抗审计修复：并发写丢更新窗口；
        与 src/restoration/store.py 同一模式，共享 src/utils/filelock.py）。
        """
        if source not in ("auto", "human"):
            raise ValueError(f"source 只允许 auto/human：{source}")
        from src.utils.filelock import store_lock
        with store_lock(self.root):
            cur_v = self.latest_version()
            current = self.load(cur_v) if cur_v else {}
            stamp = _now()
            nxt = cur_v + 1
            merged: dict[int, AnnotationRecord] = dict(current)
            for rec in records:
                if rec.source == "auto" and current.get(rec.fdi) and \
                        current[rec.fdi].source == "human":
                    # 人工确认不可被自动分析覆盖：保留 human，自动结果记入
                    # note 链（不替换状态）
                    continue
                merged[rec.fdi] = AnnotationRecord(
                    fdi=rec.fdi, state=rec.state, source=rec.source,
                    updated_at=stamp, note=rec.note,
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

    def human_confirm(self, fdi: int, state: str, note: str = "") -> int:
        """人工确认/修正入口（§8.3：人工操作必须真实持久化）。"""
        return self.write([AnnotationRecord(
            fdi=fdi, state=state, source="human",
            updated_at=_now(), note=note)], source="human")


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")
