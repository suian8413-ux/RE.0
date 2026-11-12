# -*- coding: utf-8 -*-
"""病例上下文组装器（RE0-V5-CENTRAL-INTELLIGENCE-FOUNDATION-001 Phase 6）。

职责：把散落在四处的病例事实聚合成给决策模型看的**紧凑摘要**——

  1. output/<sample>/manifest.json          病例身份 / jaw / mode / fdi_ids
  2. artifacts/artifact_registry.sqlite3    产物登记 / QC 报告（经 ArtifactStore）
  3. output/agent/agent_context.db          历史任务（经 TaskStore.tasks_of_sample）
  4. output/<sample>/missing/               缺牙分析报告摘要（若存在）

纪律（任务书 §10.2/§10.3）：

  - **只读**：绝不写库、绝不加载网格几何进内存（只取元数据与计数）；
  - **数据与记忆分离**：产出是"结构化事实 + 摘要文本"，不是全库倾倒；
  - **可追溯**：每个字段带来源标注（manifest / artifact_registry / tasks）；
  - **诚实**：任何来源读取失败都如实标注 unavailable，不静默跳过；
  - 隐私：不包含绝对路径之外的敏感信息，绝对路径截断为相对引用。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

_MAX_TASKS = 5
_MAX_QC = 3
_MAX_FINDINGS = 32


def _manifest_facts(sample_dir: Path) -> dict[str, Any]:
    out: dict[str, Any] = {"source": "manifest.json", "available": False}
    path = sample_dir / "manifest.json"
    if not path.is_file():
        out["reason"] = "manifest 不存在（可能从未成功分割）"
        return out
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        out["reason"] = f"manifest 解析失败：{exc}"
        return out
    out.update({
        "available": True,
        "jaw": manifest.get("jaw"),
        "mode": manifest.get("mode"),
        "status": manifest.get("status"),
        "fdi_ids": list(manifest.get("fdi_ids") or []),
        "tooth_count": len(manifest.get("teeth") or []),
        "model_source": (manifest.get("model") or {}).get("source"),
        "model_path_present": bool((manifest.get("model") or {}).get("path")),
        "re0_git": manifest.get("re0_git"),
        "input_ref": "manifest.input 已登记"
        if (manifest.get("input") or {}).get("path") else None,
        "warnings": list(manifest.get("warnings") or [])[:5],
    })
    return out


def _artifact_facts(root: Path, sample_id: str) -> dict[str, Any]:
    out: dict[str, Any] = {"source": "artifact_registry", "available": False}
    db = root / "artifacts" / "artifact_registry.sqlite3"
    if not db.is_file():
        out["reason"] = "产物注册库不存在（collect 未执行）"
        return out
    try:
        from src.imaging.artifacts import ArtifactStore
        store = ArtifactStore(db)
        sample = store.get_sample(sample_id)
        artifacts = store.records(sample_id)
        qc = store.qc_reports(sample_id)[-_MAX_QC:]
    except Exception as exc:  # noqa: BLE001
        out["reason"] = f"产物注册库读取失败：{type(exc).__name__}"
        return out
    out.update({
        "available": True,
        "sample_registered": sample is not None,
        "sample_status": (sample or {}).get("status"),
        "artifact_count": len(artifacts),
        "artifact_kinds": sorted({a.get("kind") for a in artifacts
                                  if a.get("kind")}),
        "qc_reports": [
            {"qc_type": q.get("qc_type"), "overall": q.get("overall"),
             "created_at": q.get("created_at")} for q in qc],
    })
    return out


def _task_facts(root: Path, sample_id: str) -> dict[str, Any]:
    out: dict[str, Any] = {"source": "agent_context.tasks", "available": False}
    db = root / "output" / "agent" / "agent_context.db"
    if not db.is_file():
        out["reason"] = "任务库不存在"
        return out
    try:
        from src.agent.context.store import TaskStore
        store = TaskStore(db)
        tasks = store.tasks_of_sample(sample_id, limit=_MAX_TASKS)
    except Exception as exc:  # noqa: BLE001
        out["reason"] = f"任务库读取失败：{type(exc).__name__}"
        return out
    out.update({
        "available": True,
        "recent_tasks": [
            {"task_id": t.get("task_id"), "goal": (t.get("goal") or "")[:80],
             "status": t.get("status"), "kind": t.get("kind"),
             "updated_at": t.get("updated_at")}
            for t in tasks],
    })
    return out


def _missing_facts(sample_dir: Path) -> dict[str, Any]:
    out: dict[str, Any] = {"source": "missing_analysis", "available": False}
    path = sample_dir / "missing" / "missing_analysis.json"
    if not path.is_file():
        out["reason"] = "尚未执行缺牙分析"
        return out
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        out["reason"] = f"缺牙报告解析失败：{exc}"
        return out
    findings = report.get("findings") or []
    counts: dict[str, int] = {}
    for f in findings[:_MAX_FINDINGS]:
        state = f.get("state") or "?"
        counts[state] = counts.get(state, 0) + 1
    out.update({
        "available": True,
        "state_counts": counts,
        "non_present": [
            {"fdi": f.get("fdi"), "state": f.get("state"),
             "confidence": f.get("confidence")}
            for f in findings
            if f.get("state") not in ("PRESENT", "UNSUPPORTED")][:12],
        "warnings": list(report.get("warnings") or [])[:3],
    })
    return out


def assemble_case_context_dict(root_dir: str | Path,
                               sample_id: str | None) -> dict[str, Any]:
    """结构化病例上下文（四源聚合，全部只读）。"""
    root = Path(root_dir).resolve()
    ctx: dict[str, Any] = {
        "sample_id": sample_id,
        "case_exists": False,
        "sources": {},
    }
    if not sample_id:
        ctx["note"] = "当前会话未关联病例；可先上传网格或询问 sample_id"
        return ctx
    sample_dir = root / "output" / sample_id
    ctx["case_exists"] = sample_dir.is_dir()
    ctx["sources"]["manifest"] = _manifest_facts(sample_dir)
    ctx["sources"]["artifacts"] = _artifact_facts(root, sample_id)
    ctx["sources"]["tasks"] = _task_facts(root, sample_id)
    ctx["sources"]["missing"] = _missing_facts(sample_dir)
    return ctx


def summarize_case_context(ctx: dict[str, Any]) -> str:
    """把结构化上下文压成给决策模型看的紧凑中文摘要（~600 字内）。"""
    if not ctx.get("sample_id"):
        return str(ctx.get("note") or "无病例上下文")
    sid = ctx["sample_id"]
    if not ctx.get("case_exists"):
        return f"sample_id={sid}：output 下不存在该病例目录（可能尚未分割或 ID 有误）。"
    lines = [f"sample_id={sid}："]
    src = ctx.get("sources") or {}
    m = src.get("manifest") or {}
    if m.get("available"):
        teeth = m.get("fdi_ids") or []
        lines.append(
            f"- 分割已完成（{m.get('status')}）：jaw={m.get('jaw')} "
            f"mode={m.get('mode')} 牙数={m.get('tooth_count')} "
            f"fdi={teeth[:20]}{'…' if len(teeth) > 20 else ''} "
            f"model={m.get('model_source') or '未登记'}")
        if m.get("warnings"):
            lines.append(f"- manifest 警告：{'; '.join(m['warnings'][:3])}")
    else:
        lines.append(f"- manifest 不可用：{m.get('reason')}")
    a = src.get("artifacts") or {}
    if a.get("available"):
        qc = a.get("qc_reports") or []
        qc_text = ("；".join(f"{q['qc_type']}={q['overall']}" for q in qc)
                   or "无 QC 报告")
        lines.append(
            f"- 产物登记：{a.get('artifact_count')} 个"
            f"（{','.join(a.get('artifact_kinds') or [])}）；QC：{qc_text}")
    else:
        lines.append(f"- 产物登记不可用：{a.get('reason')}")
    t = src.get("tasks") or {}
    if t.get("available") and t.get("recent_tasks"):
        recent = t["recent_tasks"][:3]
        lines.append("- 近期任务：" + "；".join(
            f"{x['goal']}→{x['status']}" for x in recent))
    ms = src.get("missing") or {}
    if ms.get("available"):
        counts = ms.get("state_counts") or {}
        np_ = ms.get("non_present") or []
        detail = (", ".join(f"{x['fdi']}={x['state']}"
                            for x in np_[:8]) or "无异常位")
        lines.append(
            f"- 缺牙分析（v1 几何证据）：{counts}；非在位：{detail}")
    else:
        lines.append(f"- 缺牙分析：{ms.get('reason')}")
    return "\n".join(lines)


def assemble_case_context(root_dir: str | Path,
                          sample_id: str | None) -> str:
    """一步到位：给决策模型的病例上下文文本。"""
    return summarize_case_context(
        assemble_case_context_dict(root_dir, sample_id))
