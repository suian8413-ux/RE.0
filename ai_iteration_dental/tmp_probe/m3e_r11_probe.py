# -*- coding: utf-8 -*-
"""M3-E r11 接手探针：验证 r10 新增牙科工具在 V5 Agent 链上的真实行为。

只读探针，不修改业务代码；使用临时目录合成夹具，不触碰真实病例产物。
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ["RE0_AGENT_BRAIN"] = "off"


def build_fixture(base: Path, sample_id: str = "synthetic_lower",
                  jaw: str | None = "lower",
                  missing_fdi: tuple[int, ...] = (36, 46)) -> Path:
    import trimesh
    from src.missing.arch import SLOT_T

    fdi_ids = [f for f in sorted(SLOT_T) if f not in missing_fdi]
    sample_dir = base / "output" / sample_id
    sample_dir.mkdir(parents=True, exist_ok=True)
    for fdi in fdi_ids:
        t = SLOT_T[fdi]
        mesh = trimesh.creation.icosphere(subdivisions=1, radius=2.0)
        mesh.apply_translation((t * 40.0, 10.0, 0.0))
        mesh.export(str(sample_dir / f"tooth_{fdi}.stl"))
    manifest = {"sample_id": sample_id, "status": "success", "mode": "cut",
                "fdi_ids": list(fdi_ids), "input": {"path": ""}}
    if jaw:
        manifest["jaw"] = jaw
    (sample_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    return sample_dir


def registry_for(base: Path):
    from src.agent.tools.v5_registry import build_v5_registry
    return build_v5_registry(base)


def run_case(name: str, text: str, base: Path, confirm: bool = False) -> dict:
    from src.agent.v5.agent_core import V5Agent
    from src.agent.v5.context import WorkspaceContext

    agent = V5Agent(root_dir=str(base), registry=registry_for(base))
    context = WorkspaceContext(conversation_id="probe", root_dir=str(base))
    out: dict = {"case": name, "text": text}
    try:
        res = agent.handle(text, context, session_id="probe")
        out["first_type"] = res.get("type")
        out["first_text"] = (res.get("text") or "")[:400]
        out["plan_actions"] = [s.get("action")
                               for s in (res.get("data", {}).get("plan") or {}).get("steps", [])]
        out["plan_status"] = [s.get("status")
                              for s in (res.get("data", {}).get("plan") or {}).get("steps", [])]
        if confirm and res.get("type") == "waiting_confirmation":
            token = (res.get("data") or {}).get("confirmation", {}).get("confirmation_token")
            out["token_present"] = bool(token)
            res2 = agent.confirm_and_continue(
                context, confirmation_token=token, session_id="probe")
            out["second_type"] = res2.get("type")
            out["second_text"] = (res2.get("text") or "")[:600]
            out["second_report"] = (res2.get("data") or {}).get("report", {}).get("status")
            out["second_steps"] = [(s.get("step_id"), s.get("status"),
                                    sorted((s.get("summary") or {}).keys()))
                                   for s in ((res2.get("data") or {}).get("report") or {}).get("steps", [])]
    except Exception as exc:  # noqa: BLE001 — 探针需要看到真实异常
        out["error"] = f"{type(exc).__name__}: {exc}"
        out["traceback"] = traceback.format_exc()[-1200:]
    return out


def main() -> int:
    base = Path(tempfile.mkdtemp(prefix="m3e_r11_"))
    build_fixture(base)
    report = []

    # 0. 能力面与契约自检
    reg = registry_for(base)
    report.append({
        "case": "capability",
        "tools": [c["tool_id"] for c in reg.capability_report()
                  if (c["tool_id"].startswith(("dental", "missing", "restoration")))],
        "dental_contract_ok": reg.dental_contracts_complete()[0],
        "dental_contract_problems": reg.dental_contracts_complete()[1],
        "status_present": {c["tool_id"]: c["status"] for c in reg.capability_report()
                           if c["tool_id"].startswith(("dental", "missing", "restoration"))},
    })

    report.append(run_case("dental_analysis_readonly",
                           "检查病例 synthetic_lower 有没有缺牙", base))
    report.append(run_case("missing_analysis_confirm",
                           "对病例 synthetic_lower 做缺牙分析", base, confirm=True))
    report.append(run_case("restoration_status",
                           "查看病例 synthetic_lower 的修复现状", base))
    report.append(run_case("restoration_record_confirm",
                           "记录病例 synthetic_lower 牙位 36 已确认需要补牙，修复类型充填",
                           base, confirm=True))
    report.append(run_case("restoration_plan_confirm",
                           "生成病例 synthetic_lower 的修复方案记录单", base, confirm=True))
    report.append(run_case("dental_workflow",
                           "对病例 synthetic_lower 做缺牙分析并查看修复现状", base, confirm=True))

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
