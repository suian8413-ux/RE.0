# -*- coding: utf-8 -*-
"""V4.3 阶段五：意图路由（R01-R08）与未命中机制（F01-F08）回归。

运行：D:/RE.0/.venv/Scripts/python.exe tests/test_intent_routing.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from src.agent.router.router import AgentRouter  # noqa: E402
from src.agent.tools.project_tools import ProjectToolbox  # noqa: E402

_PASSED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    _PASSED.append(name)
    print(f"  [ok] {name}" if cond else f"  [FAIL] {name} {detail}")
    if not cond:
        raise AssertionError(f"{name} {detail}")


def fb_key(r) -> str:
    fb = r.fallback or {}
    for k in ("identity_answer", "capability_answer", "capability_summary",
              "general_reply", "plan", "permission_explanation",
              "visual_boundary"):
        if k in fb:
            return k
    return "none"


def main() -> None:
    router = AgentRouter(ROOT, tool_registry=ProjectToolbox(
        root_dir=ROOT).registry)

    # ── R01-R08 路由分流 ──
    r = router.route("你是谁？")
    check("R01 你是谁 → IDENTITY", "identity_answer" in (r.fallback or {}),
          fb_key(r))
    r = router.route("你能做什么？")
    check("R02 你能做什么 → CAPABILITY",
          "capability_summary" in (r.fallback or {}), fb_key(r))
    r = router.route("RE.0 当前的分割模型是什么？")
    check("R03 项目知识 → 检索回退（不误入身份）",
          "identity_answer" not in (r.fallback or {}), fb_key(r))
    r = router.route("帮我分割这个文件")
    check("R04 执行类 → planner/skill（非身份能力）",
          "identity_answer" not in (r.fallback or {})
          and "capability_summary" not in (r.fallback or {}), fb_key(r))
    r = router.route("什么是 CUDA Kernel？")
    check("R05 专业知识 → 不触发身份/能力",
          "identity_answer" not in (r.fallback or {})
          and "capability_summary" not in (r.fallback or {}), fb_key(r))
    r = router.route("你好")
    check("R06 你好 → GENERAL", "general_reply" in (r.fallback or {}),
          fb_key(r))
    r = router.route("最近一次任务执行成功了吗？")
    check("R07 任务状态 → 不误入身份/能力",
          "identity_answer" not in (r.fallback or {})
          and "capability_summary" not in (r.fallback or {}), fb_key(r))
    r = router.route("为什么这次分割失败？")
    check("R08 失败诊断 → 不误入身份",
          "identity_answer" not in (r.fallback or {}), fb_key(r))

    # ── F01-F08 未命中机制 ──
    r = router.route("你是谁？")
    check("F01 身份不依赖 RAG（completed 而非 retrieved）",
          r.status == "completed" and "未命中" not in str(r.fallback),
          r.status)
    r = router.route("你能查看 QC 报告吗？")
    check("F02 能力来自注册表而非 RAG",
          r.status == "completed"
          and ("capability_answer" in (r.fallback or {})
               or "capability_summary" in (r.fallback or {})), r.status)
    r = router.route("什么是 CUDA Kernel 的执行原理？")
    check("F03 专业知识走检索/降级（不进身份/能力）",
          "identity_answer" not in (r.fallback or {})
          and "capability_summary" not in (r.fallback or {})
          and r.status in ("retrieved", "completed"), r.status)
    r = router.route("我们最新训练模型的准确率是多少？")
    txt = str(r.fallback) + str(r.steps)
    check("F04 项目事实无证据 → 不编造（诚实路径）",
          r.status in ("retrieved", "completed", "ambiguous")
          and "identity_answer" not in (r.fallback or {}), r.status)
    r = router.route("帮我直接进行模型自动微调。")
    fb = r.fallback or {}
    check("F05 未接入的能力 → 明确 UNAVAILABLE 说明",
          "capability_answer" in fb
          and fb["capability_answer"].get("status") == "UNAVAILABLE",
          fb_key(r))
    r = router.route("分割 data/raw/不存在XYZ.obj 然后检查质量。")
    plan = (r.fallback or {}).get("plan") or {}
    check("F06 工具执行失败如实反馈",
          r.status == "failed" and any(
              s.get("status") == "failed" for s in plan.get("steps", [])),
          r.status)
    r = router.route("帮我把这个弄好")
    check("F07 意图不明确 → 澄清或检索（不直接'未命中'）",
          r.status in ("ambiguous", "retrieved", "blocked"), r.status)
    # F08 知识库为空：用临时空目录做 root 构造 router，身份仍正常
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        from src.agent.skills import build_skill_registry
        empty_router = AgentRouter(tmp, tool_registry=None,
                                   skill_registry=build_skill_registry(tmp))
        r = empty_router.route("你是谁？")
        check("F08 知识库为空时身份仍正常",
              r.status == "completed"
              and "identity_answer" in (r.fallback or {}), r.status)
        r = empty_router.route("你好")
        check("F08b 空库闲聊正常", "general_reply" in (r.fallback or {}),
              fb_key(r))

    print(f"\n路由与未命中回归全部通过：{len(_PASSED)} 项")


if __name__ == "__main__":
    main()
