# -*- coding: utf-8 -*-
"""M3-E 只读审计探针：Agent 工具链路真实状态。

只做读取与断言，不写业务数据（不执行任何需确认工具、不落产物）。
输出 JSON 到 stdout，供审计报告引用。
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main() -> int:
    out: dict = {"root": str(ROOT), "cwd": os.getcwd()}

    from src.agent.tools.v5_registry import build_v5_registry
    registry = build_v5_registry(ROOT)

    names = registry.names()
    out["tool_count"] = len(names)
    out["tools"] = names

    caps = registry.capability_report()
    out["capabilities"] = [
        {"tool_id": c["tool_id"], "status": c["status"],
         "requires_confirmation": c["requires_confirmation"],
         "domain": (registry.contract_of(c["tool_id"])
                    .get("audit_metadata") or {}).get("domain")
         or (registry.contract_of(c["tool_id"]).get("audit_metadata")
             or {}).get("toolbox")}
        for c in caps
    ]

    ok, problems = registry.contracts_complete()
    out["contracts_complete_all"] = {"ok": ok, "problems": problems}
    ok_mi, problems_mi = registry.contracts_complete(domain="medical_imaging")
    out["contracts_complete_medical_imaging"] = {"ok": ok_mi,
                                                 "problems": problems_mi}

    # ---- 能力解析器别名覆盖 ----
    from src.agent.v5.capability_resolver import CapabilityResolver, _ACTION_ALIASES
    resolver = CapabilityResolver(registry)
    out["resolver_aliases"] = dict(_ACTION_ALIASES)
    unmapped = [n for n in names
                if n not in set(_ACTION_ALIASES.values())]
    out["tools_without_action_alias"] = sorted(unmapped)
    out["resolve_missing_alias"] = resolver.resolve_action("missing")
    out["resolve_chain_alias"] = resolver.resolve_action("pipeline")
    out["resolve_restoration_alias"] = resolver.resolve_action("restoration")

    # ---- 意图分类：医学任务措辞 ----
    from src.agent.v5.intent import classify
    probes = [
        "检查这个病例有没有缺牙",
        "病例 00OMSZGW_upper 有没有缺牙",
        "帮我看看这个病例的缺牙和修复方案",
        "生成修复方案",
        "给我补牙方案",
        "跑一遍病例全链路检查",
        "查看修复记录",
        "这个病例 36 号牙要不要补",
    ]
    out["intents"] = []
    for text in probes:
        it = classify(text, ROOT)
        out["intents"].append({"text": text, "kind": it.kind,
                               "sample_id": it.sample_id,
                               "is_task": bool(it.is_task),
                               "missing": it.missing})

    # ---- UnifiedToolService 别名面 ----
    from src.agent.tools.unified import UnifiedToolService
    unified = UnifiedToolService(registry)
    out["unified_tool_ids"] = unified.tool_ids()

    # ---- Brain 目录（模型可见工具面）----
    from src.agent.v5.brain.prompts import build_tool_catalog
    catalog = build_tool_catalog(registry)
    out["brain_catalog_count"] = len(catalog)
    out["brain_catalog_ids"] = [c["tool_id"] for c in catalog]

    # ---- 规划器：能否为医学目标生成计划 ----
    from src.agent.v5.context import WorkspaceContext
    from src.agent.v5.planner_v5 import PlanningError, V5Planner
    planner = V5Planner(resolver)
    ctx = WorkspaceContext(conversation_id="probe", root_dir=str(ROOT))
    ctx.sample_id = "00OMSZGW_upper"
    plan_probes = [
        ("缺牙分析", "检查病例 00OMSZGW_upper 有没有缺牙"),
        ("全链路", "跑一遍病例 00OMSZGW_upper 全链路检查"),
        ("修复现状", "查看病例 00OMSZGW_upper 的修复现状"),
    ]
    out["plans"] = []
    for label, text in plan_probes:
        it = classify(text, ROOT)
        row = {"label": label, "text": text, "kind": it.kind}
        try:
            plan = planner.build_plan(it, ctx)
            row["plan"] = [{"step_id": s.step_id, "action": s.action,
                            "args": s.args, "status": s.status}
                           for s in plan.steps]
        except PlanningError as exc:
            row["planning_error"] = str(exc)
        except Exception as exc:  # noqa: BLE001
            row["error"] = f"{type(exc).__name__}: {exc}"
        out["plans"].append(row)

    # ---- Executor 评估器覆盖面 ----
    import inspect
    from src.agent.v5 import executor_v5
    src = inspect.getsource(executor_v5.V5Executor._evaluate)
    handled = sorted(set(
        line.split('"')[1] for line in src.splitlines()
        if 'step.action == "' in line or 'step.action in ("' in line
        for _ in [0]
    )) if False else None
    import re
    handled = sorted(set(re.findall(r'step\.action\s*(?:==|in)\s*\(?"([a-z_0-9]+)"',
                                    src)))
    out["evaluator_handled_tools"] = handled
    out["evaluator_fallback_tools"] = sorted(
        n for n in names if n not in handled)

    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
