# -*- coding: utf-8 -*-
"""缺牙标注存储测试：版本链、人工保护、损坏检测。"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.missing.annotations import AnnotationRecord, AnnotationStore  # noqa: E402

_PASSED = 0
_FAILED = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global _PASSED, _FAILED
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  <- {detail}" if detail and not ok else ""))
    if ok:
        _PASSED += 1
    else:
        _FAILED += 1


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        store = AnnotationStore(root=Path(td) / "annotations")
        check("空库最新版本=0", store.latest_version() == 0)

        # 自动写入 v1
        v1 = store.write([AnnotationRecord(36, "UNDETERMINED", "auto",
                                           "2026-11-11 00:00:00")], source="auto")
        check("首写 v1", v1 == 1)
        recs = store.load()
        check("v1 可读回", recs[36].state == "UNDETERMINED"
              and recs[36].source == "auto")

        # 自动写入 v2（同牙位新证据）
        v2 = store.write([AnnotationRecord(36, "MISSING", "auto",
                                           "2026-11-11 00:01:00")], source="auto")
        check("覆写进 v2 且 supersede 指向 v1",
              v2 == 2 and store.load()[36].supersede == "v1#36")

        # 人工确认 v3
        v3 = store.human_confirm(36, "PRESENT", "临床检查为种植修复冠")
        recs3 = store.load()
        check("人工确认 v3=PRESENT/human",
              v3 == 3 and recs3[36].state == "PRESENT"
              and recs3[36].source == "human")

        # 人工保护：auto 分析不得覆盖 human 确认
        v4 = store.write([AnnotationRecord(36, "MISSING", "auto",
                                           "2026-11-11 00:02:00")], source="auto")
        recs4 = store.load(v4)
        check("人工确认不被 auto 覆盖",
              recs4[36].source == "human" and recs4[36].state == "PRESENT")

        # 人工可再修正（last-write-wins 仅限 human 层）
        v5 = store.human_confirm(36, "MISSING", "复核确认拔除")
        check("人工可再修正", store.load()[36].state == "MISSING")

        # 历史版本仍可读（不覆盖）
        check("历史 v1/v2 可回溯",
              store.load(1)[36].state == "UNDETERMINED"
              and store.load(2)[36].state == "MISSING")
        files = sorted(p.name for p in Path(td).joinpath("annotations").glob("*.json"))
        check("五个版本文件齐备", len(files) == 5, str(files))

        # 非法状态词
        try:
            AnnotationRecord(36, "GONE", "human", "x")
            check("非法状态词应抛 ValueError", False)
        except ValueError:
            check("非法状态词抛 ValueError", True)

        # 损坏版本文件：显式报错不静默
        p2 = Path(td) / "annotations" / "annotations_v6.json"
        p2.write_text("{broken", encoding="utf-8")
        try:
            store.load(6)
            check("损坏版本应抛错", False)
        except (ValueError, json.JSONDecodeError):
            check("损坏版本显式报错（不静默降级）", True)

    print("=" * 50)
    print(f"passed: {_PASSED}  failed: {_FAILED}  total: {_PASSED + _FAILED}")
    return 0 if _FAILED == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
