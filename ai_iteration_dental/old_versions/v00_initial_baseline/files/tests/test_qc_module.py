# -*- coding: utf-8 -*-
"""V3.0 阶段四回归：QC 模块四类检查 + 工具注册 + 真实病例与坏 case。

运行：D:/RE.0/.venv/Scripts/python.exe tests/test_qc_module.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from src.agent.qc import (  # noqa: E402
    FAIL, NOT_EVALUATED, PASS, WARNING, run_full_qc, run_input_qc)

_PASSED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    _PASSED.append(name)
    print(f"  [ok] {name}" if cond else f"  [FAIL] {name} {detail}")
    if not cond:
        raise AssertionError(f"{name} {detail}")


def main() -> None:
    # ── A 输入质检：真实坏 case ──
    with tempfile.TemporaryDirectory() as tmp:
        r = run_input_qc(Path(tmp) / "no_such.obj", tmp)
        check("输入不存在 → FAIL", r.overall == FAIL
              and r.checks[0].status == FAIL, r.overall)
        bad = Path(tmp) / "empty.stl"
        bad.write_text("", encoding="utf-8")
        r = run_input_qc(bad, tmp)
        statuses = {c.name: c.status for c in r.checks}
        # M4-A5：format 不再只看扩展名。空文件的内容不是 STL，因此
        # 「格式 PASS」是旧实现的假阳性；现在要求 format FAIL 且给出
        # 结构化的拒绝原因（path_guard 里带 code）。
        check("空 STL：格式与守卫均 FAIL",
              statuses.get("format") == FAIL
              and statuses.get("path_guard") == FAIL, str(statuses))
        guard = next(c for c in r.checks if c.name == "path_guard")
        check("空 STL：拒绝原因可诊断",
              '"input_empty"' in guard.evidence or
              '"input_type_mismatch"' in guard.evidence, guard.evidence)

    # ── 真实病例：00OMSZGW（14 颗、manifest 完整） ──
    full = run_full_qc("00OMSZGW", ROOT)
    check("full_qc 返回三类报告", len(full["reports"]) == 3,
          str(len(full["reports"])))
    result = next(r for r in full["reports"] if r["qc_type"] == "result")
    names = {c["name"]: c["status"] for c in result["checks"]}
    check("牙数一致性 PASS（14=14）",
          names.get("tooth_count") == PASS, str(names))
    check("无智齿输出 PASS", names.get("no_wisdom") == PASS)
    check("单牙网格全部可解析 PASS",
          names.get("tooth_mesh_health") == PASS, str(names))
    task = next(r for r in full["reports"] if r["qc_type"] == "task")
    tnames = {c["name"]: c["status"] for c in task["checks"]}
    check("任务状态 success PASS", tnames.get("task_status") == PASS)
    check("模型版本记录存在", tnames.get("model_version") in (PASS, WARNING))
    output = next(r for r in full["reports"] if r["qc_type"] == "output")
    ostatus = {c["name"]: c["status"] for c in output["checks"]}
    check("00OMSZGW 输出齐全全 PASS",
          all(v == PASS for v in ostatus.values()), str(ostatus))
    # 真缺 metrics 的病例 → WARNING 而非 FAIL
    full3 = run_full_qc("01343APK", ROOT)
    out3 = next(r for r in full3["reports"] if r["qc_type"] == "output")
    o3 = {c["name"]: c["status"] for c in out3["checks"]}
    check("缺失 metrics 记 WARNING 而非 FAIL",
          o3.get("agent/metrics.json") == WARNING, str(o3))

    # ── 真实病例：01343APK（无 manifest）→ 诚实 FAIL ──
    full2 = run_full_qc("01343APK", ROOT)
    check("无 manifest 病例整体 FAIL", full2["overall"] == FAIL,
          full2["overall"])

    # ── 工具注册：12 个工具 + run_quality_control 可调 ──
    from src.agent.tools.project_tools import ProjectToolbox
    tb = ProjectToolbox(root_dir=ROOT)
    check("工具注册表 14 个（含 QC、网格检查与任务查询）",
          len(tb.registry._tools) == 14
          and "run_quality_control" in tb.registry._tools
          and "check_mesh" in tb.registry._tools
          and "query_task_history" in tb.registry._tools,
          str(sorted(tb.registry._tools)))
    tr = tb.registry.call("run_quality_control", {"sample_id": "00OMSZGW"})
    check("run_quality_control 经 registry 调用成功",
          tr.ok and (tr.data or {}).get("overall") in
          (PASS, WARNING, FAIL, NOT_EVALUATED), str(tr.error))
    check("READ 权限（无需确认）", tr.error is None or
          tr.error.code != "confirmation_required")

    print(f"\nQC 模块回归全部通过：{len(_PASSED)} 项")


if __name__ == "__main__":
    main()
