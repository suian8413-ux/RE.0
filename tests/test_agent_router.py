"""阶段五测试：Agent Router（分类 / 调度 / 检索回退 / 确认 / 恢复）。

运行：python tests/test_agent_router.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from test_agent_skills import _write_demo_mesh, make_fake_registry  # noqa: E402

from src.agent.router import (  # noqa: E402
    AgentRouter, RECOVERY_BY_CODE, classify, required_keys, validate_params)
from src.agent.skills import build_skill_registry  # noqa: E402

_PASSED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    _PASSED.append(name)
    print(f"  [ok] {name}" if cond else f"  [FAIL] {name} {detail}")
    if not cond:
        raise AssertionError(f"{name} {detail}")


def test_required_keys_and_validation() -> None:
    print("\n[1] required_keys 提取与参数验证")
    reg = build_skill_registry(ROOT)
    check("jaw-classification 必需 input_path",
          required_keys(reg, "jaw-classification") == ["input_path"])
    check("带默认值的 jaw 不算必需",
          "jaw" not in required_keys(reg, "segmentation-workflow"),
          str(required_keys(reg, "segmentation-workflow")))
    check("带默认值的 data_dir 不算必需",
          required_keys(reg, "model-training") == [],
          str(required_keys(reg, "model-training")))
    check("onboarding 无必需输入",
          required_keys(reg, "project-onboarding") == [])
    missing = validate_params(reg, "jaw-classification", {})
    check("缺 input_path 被检出", missing == ["input_path"])
    missing = validate_params(reg, "jaw-classification", {"input_path": "  "})
    check("空白字符串视为缺失", missing == ["input_path"])


def test_classifier() -> None:
    print("\n[2] 分类：唯一命中 / 歧义消解 / 未知")
    reg = build_skill_registry(ROOT)
    c = classify("帮我看看 UNet3D 的代码实现", reg.match_query)
    check("代码问题命中 codebase-exploration",
          c.kind == "skill" and c.skill == "codebase-exploration", str(c))
    c = classify("训练失败了怎么排查", reg.match_query)
    check("「训练失败」消解到 debugging",
          c.kind == "skill" and c.skill == "debugging",
          f"{c.kind}/{c.skill} {c.reason}")
    c = classify("这个病例分割结果质检一下", reg.match_query)
    check("质检命中 quality-check",
          c.kind == "skill" and c.skill == "segmentation-quality-check",
          f"{c.kind}/{c.skill}")
    c = classify("完全无关的量子术语量子纠缠xyz", reg.match_query)
    check("无命中 → unknown", c.kind == "unknown", str(c.kind))
    c = classify("", reg.match_query)
    check("空查询 → unknown", c.kind == "unknown")


def test_dispatch_flow(tmp: Path) -> None:
    print("\n[3] 调度：blocked / 确认闭环 / 完成")
    from src.agent.router.dispatcher import run_skill
    reg = build_skill_registry(tmp)
    mesh = _write_demo_mesh(tmp)
    fake = make_fake_registry(tmp)

    outcome = run_skill(reg, "jaw-classification", tmp, {},
                        registry=fake)
    check("缺输入 → blocked",
          outcome.status == "blocked"
          and outcome.missing_inputs == ["input_path"], str(outcome)[:120])
    check("blocked 附恢复建议",
          outcome.recovery == [RECOVERY_BY_CODE["missing_input"]])

    # segmentation-workflow 是 SAFE_ACTION：无回调 → needs_confirmation。
    outcome = run_skill(reg, "segmentation-workflow", tmp,
                        {"input_path": str(mesh)}, registry=fake)
    check("写操作无回调 → needs_confirmation",
          outcome.status == "needs_confirmation", str(outcome)[:140])
    check("恢复建议指向确认",
          any("确认" in r for r in outcome.recovery))

    # 确认回调拒绝 → cancelled，无写操作。
    outcome = run_skill(reg, "segmentation-workflow", tmp,
                        {"input_path": str(mesh)}, registry=fake,
                        confirm_callback=lambda s, p: False)
    check("拒绝确认 → cancelled", outcome.status == "cancelled",
          str(outcome)[:120])

    # 确认回调批准 → 重跑并以 completed 结束。
    calls: list[tuple] = []

    def approve(skill: str, params: dict) -> bool:
        calls.append((skill, dict(params)))
        return True

    outcome = run_skill(reg, "segmentation-workflow", tmp,
                        {"input_path": str(mesh)}, registry=fake,
                        confirm_callback=approve)
    check("批准确认 → completed", outcome.status == "completed",
          str(outcome)[:140])
    check("回调收到 skill 与参数", calls and calls[0][0] == "segmentation-workflow"
          and "input_path" in calls[0][1], str(calls)[:120])

    # 只读 Skill 无需确认直接完成。
    outcome = run_skill(reg, "jaw-classification", tmp,
                        {"input_path": str(mesh)}, registry=fake)
    check("只读 Skill 直接完成", outcome.status == "completed"
          and outcome.result.data["jaw"] == "upper", str(outcome)[:140])


def test_router_end_to_end(tmp: Path) -> None:
    print("\n[4] Router 端到端（真实检索回退）")
    # 给临时项目一个含 UNet3D 的代码文件，供 codebase-exploration 命中。
    src = tmp / "src"
    src.mkdir(exist_ok=True)
    (src / "demo_model.py").write_text(
        '"""演示模型。"""\n\n\nclass UNet3D:\n    """3D 分割网络。"""\n',
        encoding="utf-8")
    reg = build_skill_registry(tmp)
    mesh = _write_demo_mesh(tmp)
    fake = make_fake_registry(tmp)

    router = AgentRouter(tmp, tool_registry=fake, skill_registry=reg,
                         bridge=_OfflineBridge())
    r = router.route("UNet3D 在源码哪里定义的", {})
    check("unknown → retrieved 回退", r.status == "retrieved", r.summary())
    check("回退带真实证据", any(
        e.startswith("src/") for e in r.evidence), str(r.evidence)[:140])
    check("回退声明非模型结论",
          "未触发任何 Skill" in r.fallback.get("note", ""))

    # 文本型输入自动填充：query 缺省时用用户原话。
    r = router.route("帮我看下 UNet3D 的代码实现", {})
    check("codebase-exploration 自动填充 query",
          r.status == "completed"
          and any("自动填充 query" in s for s in r.steps), r.summary())

    r = router.route("判断这个网格是上颌还是下颌",
                     {"input_path": str(mesh)})
    check("只读任务直达 completed", r.status == "completed", r.summary())
    check("证据来自 Skill 步骤", any("jaw_classifier" in e for e in r.evidence),
          str(r.evidence)[:140])

    r = router.route("帮我分割这个网格", {"input_path": str(mesh)})
    check("写操作 → needs_confirmation", r.status == "needs_confirmation",
          r.summary())

    # 带确认回调的 Router：批准后完整跑完。
    router_c = AgentRouter(tmp, tool_registry=fake, skill_registry=reg,
                           bridge=_OfflineBridge(),
                           confirm_callback=lambda s, p: True)
    r = router_c.route("帮我分割这个网格", {"input_path": str(mesh)})
    check("回调批准 → completed", r.status == "completed", r.summary())
    check("路由步骤可审计", any(
        ("调度状态：completed" in s) or ("计划执行：completed" in s)
        for s in r.steps), str(r.steps)[:160])

    r = router.route("判断网格颌位", {})  # 缺 input_path
    check("缺文件进入 waiting_for_input", r.status == "needs_input"
          and r.evidence == ["input_path"], f"{r.status} {r.evidence}")


class _OfflineBridge:
    """测试替身：unknown 回退时避免依赖真实项目根的 MCP 桥。"""

    def __getattr__(self, name):
        raise AssertionError("本测试不应触达真实 MCP 工具")

    def search_code(self, query: str, **kwargs):
        return {"ok": True, "hits": [
            {"path": "src/train/model.py", "line": 72, "column": 1,
             "context": ["class UNet3D(nn.Module):"]}],
            "skipped": [], "truncated": False}


def main() -> int:
    test_required_keys_and_validation()
    test_classifier()
    test_dispatch_flow.__wrapped__ = None  # noqa 占位，无操作

    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        test_dispatch_flow(tmp)
        test_router_end_to_end(tmp)
    print(f"\n阶段五测试全部通过：{len(_PASSED)} 项")
    return 0


if __name__ == "__main__":
    sys.exit(main())
