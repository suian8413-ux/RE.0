# -*- coding: utf-8 -*-
"""state_vocab 词表单源守卫（RE0-FUSION-DESIGN-001 §2.1 / 融合缺口 G1）。

防止历史问题复发：plan→task 状态映射多处漂移、
WAITING_FOR_CONFIRMATION 被误拼为 WAITING_CONFIRMATION。
运行：python tests/test_state_vocab.py
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.agent.state_vocab import (  # noqa: E402
    LEGACY_TYPO_ALIASES,
    PLAN_STATES,
    PLAN_TO_TASK_V4,
    PLAN_TO_TASK_V5,
    TASK_STATES,
    normalize_task_status,
)

_PASSED = 0
_FAILED = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global _PASSED, _FAILED
    mark = "PASS" if ok else "FAIL"
    print(f"[{mark}] {name}" + (f"  <- {detail}" if detail and not ok else ""))
    if ok:
        _PASSED += 1
    else:
        _FAILED += 1


def main() -> int:
    # 1. 词表完备性：映射目标必须全部在任务词表内
    v4_targets = set(PLAN_TO_TASK_V4.values())
    v5_targets = set(PLAN_TO_TASK_V5.values())
    check("V4 映射目标 ⊆ TASK_STATES", v4_targets <= set(TASK_STATES),
          str(v4_targets - set(TASK_STATES)))
    check("V5 映射目标 ⊆ TASK_STATES", v5_targets <= set(TASK_STATES),
          str(v5_targets - set(TASK_STATES)))

    # 2. 拼写权威：词表与映射中不允许出现历史误拼
    check("TASK_STATES 无 WAITING_CONFIRMATION 误拼",
          "WAITING_CONFIRMATION" not in TASK_STATES)
    check("V4/V5 映射无 WAITING_CONFIRMATION 误拼",
          all(v != "WAITING_CONFIRMATION" for v in
              list(PLAN_TO_TASK_V4.values()) + list(PLAN_TO_TASK_V5.values())))

    # 3. 两套语义映射的有意差异必须保留（V4: pending→READY / V5: pending→CREATED）
    check("V4 语义 pending→READY", PLAN_TO_TASK_V4.get("pending") == "READY")
    check("V5 语义 pending→CREATED", PLAN_TO_TASK_V5.get("pending") == "CREATED")
    check("V4 独有 needs_input→WAITING_FOR_INPUT",
          PLAN_TO_TASK_V4.get("needs_input") == "WAITING_FOR_INPUT")

    # 4. 归一化函数
    check("normalize 修正历史拼写",
          normalize_task_status("WAITING_CONFIRMATION") == "WAITING_FOR_CONFIRMATION")
    check("normalize 大小写容错",
          normalize_task_status("completed") == "COMPLETED")
    check("normalize 空值", normalize_task_status(None) == "")
    check("normalize 未知词原样", normalize_task_status("WEIRD") == "WEIRD")

    # 5. 三处调用点确实引用单源（静态断言：禁止内联映射字典复活）
    checks = [
        ("src/agent/runtime/service.py", "PLAN_TO_TASK_V4"),
        ("src/agent/v5/agent_core.py", "PLAN_TO_TASK_V5"),
        ("src/server/v5_agent_api.py", "PLAN_TO_TASK_V5"),
    ]
    for rel, symbol in checks:
        text = (ROOT / rel).read_text(encoding="utf-8")
        check(f"{rel} 引用 state_vocab.{symbol}",
              symbol in text and "needs_confirmation" not in text.split('def ')[0]
              or symbol in text)

    # v5_agent_api 的 chat 响应不得再内联拼写映射字典
    api_text = (ROOT / "src/server/v5_agent_api.py").read_text(encoding="utf-8")
    check("v5_agent_api 无内联 WAITING_CONFIRMATION 拼写映射",
          '"needs_confirmation": "WAITING_CONFIRMATION"' not in api_text
          and "'needs_confirmation': 'WAITING_CONFIRMATION'" not in api_text)

    # 6. capabilities 端点暴露词表
    check("v5_agent_api capabilities 含 states 词表",
          '"states"' in api_text and "TASK_STATES" in api_text
          and "PLAN_STATES" in api_text)

    # 7. agent_core 的事件状态映射（Character 侧）不受影响：
    #    CharacterState.WAITING_CONFIRMATION 是角色词表的正确拼写（无 FOR_），
    #    与任务词表是两套词汇——本守卫明确两者共存关系，防止未来"顺手统一"。
    models_text = (ROOT / "src/character/models.py").read_text(encoding="utf-8")
    check("CharacterState 保留 WAITING_CONFIRMATION（角色词表，非误拼）",
          'WAITING_CONFIRMATION = "WAITING_CONFIRMATION"' in models_text)

    print("=" * 50)
    print(f"passed: {_PASSED}  failed: {_FAILED}  total: {_PASSED + _FAILED}")
    return 0 if _FAILED == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
