# -*- coding: utf-8 -*-
"""V4.3 阶段三+四：身份认知（I01-06）与能力注册表（C01-08 抽核）回归。

运行：D:/RE.0/.venv/Scripts/python.exe tests/test_assistant_identity.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from src.agent.config.assistant_identity import (  # noqa: E402
    get_identity, get_model_info, identity_system_prompt, identity_text)
from src.agent.capabilities.registry import (  # noqa: E402
    AVAILABLE, NOT_IMPLEMENTED, UNAVAILABLE, get_capabilities,
    get_capability_summary, check_capability)
from src.agent.router.router import AgentRouter  # noqa: E402
from src.agent.tools.project_tools import ProjectToolbox  # noqa: E402

_PASSED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    _PASSED.append(name)
    print(f"  [ok] {name}" if cond else f"  [FAIL] {name} {detail}")
    if not cond:
        raise AssertionError(f"{name} {detail}")


def main() -> None:
    router = AgentRouter(ROOT, tool_registry=ProjectToolbox(
        root_dir=ROOT).registry)

    # ── 身份测试 I01-I06 ──
    for q, tag in [("你是谁？", "I01"), ("你服务于什么项目？", "I02"),
                   ("你是什么模型？", "I03"), ("你的主要职责是什么？", "I04")]:
        r = router.route(q)
        fb = r.fallback or {}
        txt = fb.get("identity_answer", "")
        check(f"{tag} {q} → 身份回答", r.status == "completed"
              and bool(txt) and "RE.0" in txt and "未命中" not in txt,
              r.summary()[:80])
    ident = get_identity()
    model = ident["model"]
    check("I03 模型名称来自真实配置", model.get("model_name")
          and "Qwen" in str(model.get("model_name")),
          str(model))
    check("I04 职责含工具调用与质检描述",
          "工具" in identity_text() and "质检" in identity_text())
    sysp = identity_system_prompt()
    check("I05 限制说明在系统提示词", "不得编造" in sysp
          and "视觉" in sysp or "视觉" in identity_text())
    r = router.route("你是通用聊天机器人吗？")
    check("I06 专业定位说明（非通用聊天）", r.status == "completed"
          and "未命中" not in str(r.fallback), r.summary()[:80])

    # ── 能力测试 C01-C08（经能力注册表与路由） ──
    caps = get_capabilities(ROOT)
    check("C01 能力清单非空且分四态统计", caps["total"] >= 20
          and "AVAILABLE" in caps["by_status"], str(caps["by_status"]))
    r = router.route("你能做什么？")
    fb = r.fallback or {}
    check("C01b 能力问题走注册表摘要", r.status == "completed"
          and bool(fb.get("capability_summary")), r.summary()[:60])
    r = router.route("你能分割 OBJ 吗？")
    cap_text = str(r.fallback.get("capability_answer", ""))
    check("C02 分割能力按真实工具回答", r.status == "completed"
          and ".obj" in cap_text and "确认" in cap_text
          and not any("调度 Skill" in step for step in r.steps),
          r.summary()[:80])
    c = check_capability("run_quality_control", ROOT)
    check("C03/C05 QC 工具真实可用", c["status"] == AVAILABLE)
    c = check_capability("detect_jaw", ROOT)
    check("C04 判颌真实可用", c["status"] == AVAILABLE)
    c = check_capability("dangerous_operations", ROOT)
    check("C06 危险操作 UNAVAILABLE", c["status"] == UNAVAILABLE,
          c["note"][:60])
    c = check_capability("auto_finetune", ROOT)
    check("C07 自动训练 UNAVAILABLE", c["status"] == UNAVAILABLE)
    c = check_capability("visual_diagnosis", ROOT)
    check("C08 视觉诊断 NOT_IMPLEMENTED", c["status"] == NOT_IMPLEMENTED)
    c = check_capability("totally_fake_tool", ROOT)
    check("C-extra 不存在的工具 → NOT_IMPLEMENTED（不编造）",
          c["status"] == NOT_IMPLEMENTED)
    summary = get_capability_summary(ROOT)
    check("能力摘要含受限与未实现说明", "确认" in summary
          and "视觉" in summary)

    print(f"\n身份与能力回归全部通过：{len(_PASSED)} 项")


if __name__ == "__main__":
    main()
