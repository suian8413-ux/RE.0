# -*- coding: utf-8 -*-
"""补牙辅助与修复方案记录生成（RE0-DENTAL-FILLING-001 §4-5）。

职责边界（任务书 §四.3）：
  - 本模块只做「记录与方案生成」——从医生确认的需求状态生成结构化
    修复记录单（plan），供医生复核/导出/接入统一结果包；
  - **不做**充填体自动检测（DETECTOR_STATUS=NOT_IMPLEMENTED）、
    **不做** CAD 设计（冠桥嵌体的几何设计走商业 CAD 集成路线，
    见 RE0-DENTAL-RESEARCH-001/RESTORATION_SOLUTION.md）；
  - 生成的方案带 model_info 如实声明：无 trained 模型参与，
    全部结论溯源到人工记录或上游导入。
"""
from __future__ import annotations

import time
from pathlib import Path

from .states import DETECTOR_STATUS, NeedStatus, RestorationType
from .store import RestorationStore

__all__ = ["build_restoration_report", "build_plan", "save_json"]

# 需求状态 → 方案动作（记录层映射；最终以医生确认为准）
_NEED_TO_ACTION = {
    NeedStatus.CONFIRMED_NEED.value: "充填修复（直接补牙）",
    NeedStatus.SUSPECTED_NEED.value: "建议临床检查评估",
    NeedStatus.TREATED.value: "已完成修复（记录在案）",
    NeedStatus.NONE.value: "",
    NeedStatus.CANNOT_ASSESS.value: "",
}


def build_restoration_report(sample_id: str, jaw_available: bool = True) -> dict:
    """口腔现状报告骨架（能力状态如实；数据由 store 记录填充）。"""
    return {
        "schema_version": "1.0",
        "sample_id": sample_id,
        "capability": {
            "filling_detector": DETECTOR_STATUS,
            "cad_design": "NOT_IMPLEMENTED（走商业 CAD 集成路线，不自研）",
            "evidence_sources_now": ["human_annotation", "upstream_import"],
            "note": "辅助识别不构成诊断；CONFIRMED 层仅来自医生确认",
        },
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


def build_plan(sample_id: str, store: RestorationStore) -> dict:
    """由当前修复记录生成修复方案记录单（医生确认后进入结果包）。

    只收编 CONFIRMED_NEED / TREATED 牙位；SUSPECTED 牙位进入「待检查」
    清单。方案本身仍是记录，不是可执行 CAD 指令。
    """
    records = store.load()
    plan_items: list[dict] = []
    check_items: list[dict] = []
    treated_items: list[dict] = []
    for fdi, rec in sorted(records.items()):
        if rec.need_status == NeedStatus.CONFIRMED_NEED.value:
            plan_items.append({
                "fdi": fdi,
                "action": _NEED_TO_ACTION[rec.need_status],
                "restoration_type": rec.restoration_type,
                "material": rec.material or "unrecorded",
                "surfaces": rec.surfaces,
                "note": rec.note,
                "source": rec.source,
                "updated_at": rec.updated_at,
            })
        elif rec.need_status == NeedStatus.SUSPECTED_NEED.value:
            check_items.append({"fdi": fdi, "note": rec.note,
                                "restoration_type": rec.restoration_type})
        elif rec.need_status == NeedStatus.TREATED.value:
            treated_items.append({
                "fdi": fdi, "restoration_type": rec.restoration_type,
                "material": rec.material or "unrecorded",
                "surfaces": rec.surfaces, "updated_at": rec.updated_at,
            })
    return {
        "schema_version": "1.0",
        "sample_id": sample_id,
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "annotation_version": store.latest_version(),
        "plan_items": plan_items,
        "check_items": check_items,
        "treated_items": treated_items,
        "model_info": {
            "model": None,
            "source": "HUMAN_RECORDS_ONLY",
            "note": "本方案由医生确认的修复记录汇编生成；无 trained 模型参与",
        },
    }


def save_json(data: dict, out_dir: str | Path, name: str) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    import json
    path = out / name
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    return path
