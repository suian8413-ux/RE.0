# -*- coding: utf-8 -*-
"""Character Adapter 测试：Workbench 出口、Desktop 探测、零写入/零反向依赖静态守卫。

运行：
    cd D:/RE.0_v5_impl && "D:/RE.0/.venv/Scripts/python.exe" tests/test_character_adapters.py

隔离说明：
  - 不连任何数据库（第一批不含 DB adapter）；
  - 唯一的文件操作是 tempfile.NamedTemporaryFile（自动清理），不碰生产目录；
  - 静态守卫只读 src/ 源码。
"""
from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.character.adapters.desktop import DesktopCompanionAdapter  # noqa: E402
from src.character.adapters.workbench import (  # noqa: E402
    STATE_LABELS,
    WorkbenchCharacterAdapter,
)
from src.character.interfaces import ICharacterAdapter  # noqa: E402
from src.character.models import (  # noqa: E402
    CharacterEvent,
    CharacterProfile,
    CharacterState,
    CharacterStatus,
)

PASSED: list[str] = []
FAILED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        PASSED.append(name)
        print(f"  [ok]   {name}")
    else:
        FAILED.append(name)
        print(f"  [FAIL] {name}" + (f"  → {detail}" if detail else ""))


def eq(name: str, actual, expected) -> None:
    check(name, actual == expected, f"实际 {actual!r}，期望 {expected!r}")


def section(title: str) -> None:
    print(f"\n== {title} ==")


# ══════════════════════════════════════════════════════════════
# W1~W8 Workbench Adapter
# ══════════════════════════════════════════════════════════════
def test_workbench() -> None:
    section("W1 契约：issubclass")
    check("WorkbenchCharacterAdapter 实现 ICharacterAdapter",
          issubclass(WorkbenchCharacterAdapter, ICharacterAdapter))
    check("DesktopCompanionAdapter 实现 ICharacterAdapter",
          issubclass(DesktopCompanionAdapter, ICharacterAdapter))

    abstract = getattr(ICharacterAdapter, "__abstractmethods__", frozenset())
    eq("ABC 抽象方法恰好 6 个", len(abstract), 6)
    eq("ABC 方法名与规划一致", set(abstract),
       {"initialize", "update_state", "notify", "interact", "probe", "shutdown"})

    section("W2 probe 能力声明")
    wb = WorkbenchCharacterAdapter()
    caps = wb.probe()
    eq("probe_result=AVAILABLE", caps.probe_result, "AVAILABLE")
    eq("can_render=True", caps.can_render, True)
    eq("can_animate=False（第一版无动效）", caps.can_animate, False)
    eq("can_notify=True", caps.can_notify, True)
    eq("can_receive_input=False（第一版无反向输入）", caps.can_receive_input, False)
    check("probe 可重复调用且结果一致",
          wb.probe() == caps and wb.probe() == caps)

    section("W3 initialize")
    wb2 = WorkbenchCharacterAdapter()
    profile = CharacterProfile(character_id="re0-test", display_name="测试角色")
    init_caps = wb2.initialize(profile)
    eq("initialize 返回能力", init_caps.probe_result, "AVAILABLE")
    eq("initialize 后 initialized=True", wb2.initialized, True)
    wb2.shutdown()
    eq("shutdown 后 initialized=False", wb2.initialized, False)
    try:
        wb2.shutdown()
        wb2.shutdown()
        check("shutdown 可重复调用（幂等）", True)
    except Exception as exc:              # noqa: BLE001
        check("shutdown 可重复调用（幂等）", False, str(exc))

    section("W4 update_state → snapshot 字段")
    wb3 = WorkbenchCharacterAdapter()
    wb3.initialize(CharacterProfile(character_id="re0-x", display_name="X"))
    status = CharacterStatus(
        state=CharacterState.WAITING_CONFIRMATION,
        task_id="task-001",
        task_status="WAITING_FOR_CONFIRMATION",
        updated_at="2026-11-07 12:00:00",
        last_event_id="88",
        is_degraded=False,
    )
    wb3.update_state(status)
    snap = wb3.snapshot()
    eq("snapshot.state", snap["state"], "WAITING_CONFIRMATION")
    eq("snapshot.label 中文", snap["label"], "等待确认")
    eq("snapshot.task_id", snap["task_id"], "task-001")
    eq("snapshot.task_status 保留后端原词", snap["task_status"],
       "WAITING_FOR_CONFIRMATION")
    eq("snapshot.is_degraded", snap["is_degraded"], False)
    eq("snapshot.character_id 来自 profile", snap["character_id"], "re0-x")
    eq("snapshot.display_name 来自 profile", snap["display_name"], "X")

    section("W5 nav 跳转路径（纯字符串，不含 HTML）")
    eq("有 task_id 时 nav 带 ?task=", snap["nav"],
       "/v5/pages/workbench.html?task=task-001")
    check("nav 不含尖括号（非 HTML）",
          "<" not in snap["nav"] and ">" not in snap["nav"], snap["nav"])
    check("nav 不含 script", "script" not in snap["nav"].lower(), snap["nav"])

    wb4 = WorkbenchCharacterAdapter()
    wb4.update_state(CharacterStatus(state=CharacterState.IDLE))
    eq("无 task_id 时 nav 为空字符串", wb4.snapshot()["nav"], "")

    wb5 = WorkbenchCharacterAdapter(workbench_path="/v5/pages/custom.html")
    wb5.update_state(CharacterStatus(task_id="t9"))
    eq("可自定义 workbench_path", wb5.snapshot()["nav"],
       "/v5/pages/custom.html?task=t9")

    section("W6 notify 队列（maxlen=5）")
    wb6 = WorkbenchCharacterAdapter()
    for i in range(8):
        wb6.notify(f"消息{i}", "info")
    notes = wb6.snapshot()["notifications"]
    eq("通知队列上限 5", len(notes), 5)
    eq("保留最新一条", notes[-1]["message"], "消息7")
    eq("最早一条已淘汰", notes[0]["message"], "消息3")

    wb7 = WorkbenchCharacterAdapter()
    wb7.notify("x", "not-a-level")
    eq("非法 level 归一为 info", wb7.snapshot()["notifications"][0]["level"], "info")
    wb7.notify("y", "warning")
    eq("合法 level 保留", wb7.snapshot()["notifications"][-1]["level"], "warning")
    wb7.notify("z" * 500)
    check("超长消息被截断到 200",
          len(wb7.snapshot()["notifications"][-1]["message"]) == 200,
          str(len(wb7.snapshot()["notifications"][-1]["message"])))

    section("W7 interact 恒返回 None（第一版无输入通道）")
    eq("interact() is None", wb7.interact(), None)

    section("W8 异常输入不抛")
    try:
        wb8 = WorkbenchCharacterAdapter()
        wb8.update_state("not-a-status")            # type: ignore[arg-type]
        wb8.update_state(None)                      # type: ignore[arg-type]
        wb8.initialize(None)                        # type: ignore[arg-type]
        eq("非法状态被忽略，状态保持默认 IDLE",
           wb8.snapshot()["state"], "IDLE")
    except Exception as exc:                        # noqa: BLE001
        check("非法输入不抛异常", False, str(exc))

    section("W9 STATE_LABELS 覆盖 10 态")
    eq("STATE_LABELS 键数 == CharacterState 数", len(STATE_LABELS),
       len(list(CharacterState)))
    missing = [s.value for s in CharacterState if s not in STATE_LABELS]
    eq("10 态全部有中文标签", missing, [])


# ══════════════════════════════════════════════════════════════
# D1~D5 Desktop Adapter
# ══════════════════════════════════════════════════════════════
def test_desktop() -> None:
    section("D1 默认环境：无桌宠 → NONE")
    desktop = DesktopCompanionAdapter()
    caps = desktop.probe()
    eq("probe_result=NONE", caps.probe_result, "NONE")
    eq("can_render=False", caps.can_render, False)
    eq("can_notify=False", caps.can_notify, False)
    eq("available 属性 False", desktop.available, False)
    check("probe 可重复调用且不升级为 AVAILABLE",
          desktop.probe().probe_result == "NONE"
          and desktop.probe().probe_result == "NONE")

    section("D2 目标不存在 → 仍是 NONE")
    d2 = DesktopCompanionAdapter(targets=[str(ROOT / "no_such_companion.exe")])
    eq("不存在的目标 → NONE", d2.probe().probe_result, "NONE")

    section("D3 目标存在 → NOT_IMPLEMENTED（绝不 AVAILABLE）")
    with tempfile.NamedTemporaryFile(suffix=".exe", delete=True) as handle:
        d3 = DesktopCompanionAdapter(targets=[handle.name])
        caps3 = d3.probe()
        eq("目标存在 → NOT_IMPLEMENTED", caps3.probe_result, "NOT_IMPLEMENTED")
        check("永不返回 AVAILABLE", caps3.probe_result != "AVAILABLE",
              caps3.probe_result)
        eq("即使目标存在也不声明可渲染", caps3.can_render, False)
        eq("available 仍为 False", d3.available, False)

    section("D4 全部方法 no-op 且不抛")
    d4 = DesktopCompanionAdapter()
    try:
        d4.initialize(CharacterProfile())
        d4.update_state(CharacterStatus(state=CharacterState.ERROR))
        d4.notify("x", "error")
        eq("interact 返回 None", d4.interact(), None)
        d4.shutdown()
        d4.shutdown()
        check("Desktop 全部方法不抛异常", True)
    except Exception as exc:                       # noqa: BLE001
        check("Desktop 全部方法不抛异常", False, str(exc))

    section("D5 与环境变量协同")
    import os

    from src.character.adapters import desktop as desktop_mod
    old = os.environ.get(desktop_mod.ENV_TARGETS)
    try:
        os.environ[desktop_mod.ENV_TARGETS] = str(ROOT / "no_such_file")
        d5 = DesktopCompanionAdapter()
        eq("环境变量指向不存在路径 → NONE", d5.probe().probe_result, "NONE")
    finally:
        if old is None:
            os.environ.pop(desktop_mod.ENV_TARGETS, None)
        else:
            os.environ[desktop_mod.ENV_TARGETS] = old


# ══════════════════════════════════════════════════════════════
# C1~C4 静态守卫
# ══════════════════════════════════════════════════════════════
FORBIDDEN_WRITE = re.compile(
    r"\b(add_event|INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM|DROP\s+TABLE)\b",
    re.IGNORECASE,
)
FORBIDDEN_IMPORT = re.compile(
    r"^\s*(?:from|import)\s+(torch|numpy|cv2|scipy|flask|requests|sqlite3|pandas)\b",
    re.MULTILINE,
)
REVERSE_DEP = re.compile(
    r"^\s*(?:(?:from|import)\s+.*\bcharacter\b"
    r"|importlib\.import_module\(\s*[\"']src\.character"
    r"|__import__\(\s*[\"']src\.character)",
    re.MULTILINE)


def test_static_guards() -> None:
    section("C1 零写入：src/character 不含任何写库语句")
    char_files = sorted((ROOT / "src" / "character").rglob("*.py"))
    check("src/character 存在 Python 文件", len(char_files) >= 7,
          str(len(char_files)))
    violations = []
    for path in char_files:
        text = path.read_text(encoding="utf-8")
        hits = FORBIDDEN_WRITE.findall(text)
        if hits:
            violations.append(f"{path.name}: {hits}")
    eq("零写入检查通过", violations, [])
    print(f"         扫描 {len(char_files)} 个文件")

    section("C2 零重量级依赖 import")
    heavy = []
    for path in char_files:
        text = path.read_text(encoding="utf-8")
        hits = FORBIDDEN_IMPORT.findall(text)
        if hits:
            heavy.append(f"{path.name}: {hits}")
    eq("无 torch/numpy/flask/sqlite3 等 import", heavy, [])

    section("C3 反向依赖契约（M3 演化版）：Agent 零引用；Server 仅组合根单点")
    # 契约演化记录（RE0-CHARACTER-MIGRATION-001 M3，经用户任务书授权）：
    # M3 要求"Task System 通知 Character System"——组合根 src/server/app.py
    # 成为全服务唯一允许引用 character 的位置，且该引用必须满足安全形态：
    #   ① import 位于 try/except Exception 内（character 是可选组件，不可用
    #     时服务静默降级启动）；
    #   ② 仅经 attach_character_runtime 单入口挂接（单向数据流的可审计锚点）。
    # src/agent 仍然**零引用**：TaskStore 只提供通用监听器列表，不知道
    # Character 存在（"通知而不被控制"的结构保障）。
    reverse = []

    def _unguarded_character_imports(path: Path) -> list[int]:
        """AST 校验：character 相关 import 是否全部位于 try 保护内（F-N6）。"""
        import ast as _ast
        bad: list[int] = []
        tree = _ast.parse(path.read_text(encoding="utf-8"))

        def walk(node: "_ast.AST", guarded: bool) -> None:
            for child in _ast.iter_child_nodes(node):
                child_guarded = guarded or isinstance(node, _ast.Try)
                if isinstance(child, (_ast.Import, _ast.ImportFrom)):
                    mod = getattr(child, "module", None) or ""
                    names = " ".join(a.name for a in getattr(child, "names", []))
                    # 判定用 child_guarded（本子节点的受保护状态）——
                    # 若误用入参 guarded，父节点是 Try 时子 import 会被误判
                    if "character" in (mod + " " + names) and not child_guarded:
                        bad.append(getattr(child, "lineno", 0))
                walk(child, child_guarded)

        walk(tree, False)
        return bad

    for path in (ROOT / "src").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if not REVERSE_DEP.search(text):
            continue
        rel = str(path.relative_to(ROOT))
        if rel == str(Path("src") / "server" / "app.py"):
            # 组合根单点：AST 校验 import 必须在 try 保护内（豁免形态实质化）
            if (not _unguarded_character_imports(path)
                    and "attach_character_runtime" in text):
                continue
        reverse.append(rel)
    eq("src/ 全树零 character 引用（唯一豁免：server/app.py 组合根且 import 实质受 try 保护）",
       reverse, [])

    section("C4 无新增依赖声明")
    req = ROOT / "requirements.txt"
    if req.exists():
        text = req.read_text(encoding="utf-8").lower()
        banned = [pkg for pkg in ("pytest", "pytest-cov", "character", "pet")
                  if pkg in text]
        eq("requirements.txt 未新增测试/角色依赖", banned, [])
    else:
        check("requirements.txt 不存在（跳过）", True)

    section("C5 双模块名防护：包内只用相对导入")
    # 实测证据：同一份 models.py 以 src.character.models 与 character.models 两种名字
    # 导入时，会生成两份 CharacterState 枚举（is 判定为 False）。
    # 唯一防线是包内一律用相对导入，外部一律用 src.character.*。
    abs_import = re.compile(
        r"^\s*(?:from|import)\s+(?:src\.)?character\b", re.MULTILINE)
    offenders2 = []
    for path in char_files:
        text = path.read_text(encoding="utf-8")
        hits = abs_import.findall(text)
        if hits:
            offenders2.append(f"{path.name}: {hits}")
    eq("包内无绝对名导入（from character / from src.character）", offenders2, [])

    rel_import_count = sum(
        len(re.findall(r"^\s*from\s+\.", path.read_text(encoding="utf-8"),
                       re.MULTILINE))
        for path in char_files
    )
    check("包内确有相对导入（>=6 处）", rel_import_count >= 6, str(rel_import_count))
    print(f"         相对导入 {rel_import_count} 处，绝对导入 0 处")


# ══════════════════════════════════════════════════════════════
def main() -> int:
    print("=" * 66)
    print("Character Adapter 测试（第一批）")
    print("worktree:", ROOT)
    print("=" * 66)

    test_workbench()
    test_desktop()
    test_static_guards()

    total = len(PASSED) + len(FAILED)
    print("\n" + "=" * 66)
    print(f"passed: {len(PASSED)}   failed: {len(FAILED)}   total: {total}")
    if FAILED:
        print("失败用例：")
        for name in FAILED:
            print("  -", name)
    print("=" * 66)
    return 0 if not FAILED else 1


if __name__ == "__main__":
    sys.exit(main())
